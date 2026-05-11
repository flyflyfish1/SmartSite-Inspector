from fastapi import FastAPI, Request, UploadFile, File, Depends, HTTPException, Header
from fastapi.responses import StreamingResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field
from typing import List, Optional
from contextlib import asynccontextmanager
import os, shutil, uuid, cv2, io, csv, threading, json
from dotenv import load_dotenv
load_dotenv()

# ── 禁用 OpenMP/MKL 多线程冲突 ──
os.environ["OMP_NUM_THREADS"] = "1"
os.environ["MKL_NUM_THREADS"] = "1"

# ── 注册 CBAM 模块（P2-CBAM 改进模型必须在导入 YOLO 前完成注册）──
from core.cbam import CBAM
import ultralytics.nn.modules as _ult_m
import ultralytics.nn.tasks  as _ult_t
_ult_m.CBAM = CBAM
_ult_t.CBAM = CBAM

from core.detector import VideoDetector
from core.alert_manager import alert_manager

# ── 从 .env 读取 Token 和管理员账号 ──
API_TOKEN      = os.getenv("API_TOKEN", "workshop_safety_admin_token_2026")
ADMIN_USERNAME = os.getenv("ADMIN_USERNAME", "admin")
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "admin123")

_detector_lock = threading.Lock()

def require_token(authorization: Optional[str] = Header(None)):
    """API 鉴权：所有 /api/* 路由都需要 Authorization: Bearer <token>"""
    if authorization != f"Bearer {API_TOKEN}":
        raise HTTPException(status_code=401, detail="未授权：请先登录")

# ── lifespan 替代已弃用的 on_event ──
@asynccontextmanager
async def lifespan(app_: FastAPI):
    global detector
    detector = VideoDetector(source=0)
    yield
    if detector:
        detector.release()

app = FastAPI(title="Workshop Safety API", lifespan=lifespan)

# Mount static folders
os.makedirs("static", exist_ok=True)
os.makedirs("alerts", exist_ok=True)
os.makedirs("uploads", exist_ok=True)
os.makedirs("outputs", exist_ok=True)

app.mount("/static", StaticFiles(directory="static"), name="static")
app.mount("/alerts", StaticFiles(directory="alerts"), name="alerts")
app.mount("/outputs", StaticFiles(directory="outputs"), name="outputs")

templates = Jinja2Templates(directory="static")

detector = None



class Point(BaseModel):
    x: float
    y: float

class PolygonRequest(BaseModel):
    points: List[Point]

@app.get("/")
def index(request: Request):
    return templates.TemplateResponse("index.html", {"request": request})

@app.get("/favicon.ico", include_in_schema=False)
def favicon():
    """消除浏览器 favicon 404 警告"""
    from fastapi.responses import Response
    return Response(status_code=204)

@app.get("/video_feed")
def video_feed():
    # 注意：img 标签无法发送自定义请求头，此接口不做 Token 鉴权
    # 安全性依赖：仅在已登录页面内呈现且不暴露敏感数据
    return StreamingResponse(detector.generate_frames(), media_type="multipart/x-mixed-replace; boundary=frame")

@app.post("/api/polygon")
def set_polygon(req: PolygonRequest, deps=Depends(require_token)):
    points = [{"x": p.x, "y": p.y} for p in req.points]
    detector.set_polygon(points)
    return {"status": "success", "message": "Polygon updated"}

@app.get("/api/alerts")
def get_alerts(limit: int = 50, deps=Depends(require_token)):
    alerts = alert_manager.get_alerts(limit)
    return {"status": "success", "data": alerts}

@app.get("/api/stats")
def get_stats(deps=Depends(require_token)):
    return {"status": "success", "data": alert_manager.get_stats()}

class LoginRequest(BaseModel):
    username: str
    password: str

@app.post("/api/login")
def login(req: LoginRequest):
    if req.username == ADMIN_USERNAME and req.password == ADMIN_PASSWORD:
        return {"status": "success", "token": API_TOKEN}
    return {"status": "error", "message": "用户名或密码错误"}

class SettingsRequest(BaseModel):
    email: str
    conf_threshold: float

from core.notifier import notifier
@app.post("/api/settings")
def update_settings(req: SettingsRequest, deps=Depends(require_token)):
    notifier.receiver_email = req.email
    # conf_threshold 现在真正生效：动态更新检测器的信度阈值
    if detector and 0.01 <= req.conf_threshold <= 0.99:
        detector.conf = req.conf_threshold
    return {"status": "success", "message": "设置已更新"}

# ─────────────────────────────────────────────
# 模型切换：列出可用模型 + 热替换
# ─────────────────────────────────────────────
AVAILABLE_MODELS = {
    "original": {
        "label": "原始模型 (YOLOv8n 标准版) mAP50: 97%",
        "path":  "runs/detect/workshop_safety_model6/weights/best.pt",
        "cbam":  False,
    },
    "improved": {
        "label": "改进模型 (P2小目标头 + CBAM 注意力)",
        "path":  "runs/detect/runs/detect/workshop_safety_v3_p2cbam/weights/best.pt",
        "cbam":  True,
    },
}
current_model_key = "original"   # 默认使用原始模型（mAP50=97%）

@app.get("/api/models")
def list_models(deps=Depends(require_token)):
    """' 列出所有可用模型"""
    import os
    result = []
    for key, info in AVAILABLE_MODELS.items():
        result.append({
            "key":     key,
            "label":   info["label"],
            "exists":  os.path.exists(info["path"]),
            "current": key == current_model_key,
        })
    return {"status": "success", "data": result}

class SwitchModelRequest(BaseModel):
    model_key: str

@app.post("/api/switch-model")
def switch_model(req: SwitchModelRequest):
    """hot-swap：释放旧检测器，用新模型初始化"""
    global detector, current_model_key

    if req.model_key not in AVAILABLE_MODELS:
        return {"status": "error", "message": f"未知模型: {req.model_key}"}

    info = AVAILABLE_MODELS[req.model_key]
    import os
    if not os.path.exists(info["path"]):
        return {"status": "error", "message": f"权重文件不存在: {info['path']}"}

    try:
        with _detector_lock:               # 并发防护：影子实例先加载再原子替换
            new_det = VideoDetector(source=0, model_path=info["path"])
            old_det = detector
            globals()['detector'] = new_det
            current_model_key = req.model_key
            if old_det:
                old_det.release()
        return {"status": "success", "message": f"已切换到：{info['label']}"}
    except Exception as e:
        return {"status": "error", "message": str(e)}

# ─────────────────────────────────────────────
# 离线检测：上传图片或视频，返回标注后的文件
# ─────────────────────────────────────────────
IMAGE_EXTS = {'.jpg', '.jpeg', '.png', '.bmp', '.webp'}
VIDEO_EXTS = {'.mp4', '.avi', '.mov', '.mkv'}

@app.post("/api/upload")
def upload_detect(file: UploadFile = File(...)):
    """
    接收上传的图片或视频文件，使用独立的 YOLO 模型进行检测（防止阻塞事件循环和并发冲突），
    返回标注了边界框的输出文件 URL。
    """
    ext = os.path.splitext(file.filename)[1].lower()
    uid = str(uuid.uuid4())[:8]
    input_path = f"uploads/{uid}{ext}"

    # 保存上传文件
    with open(input_path, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)

    try:
        from ultralytics import YOLO
        local_model = YOLO(AVAILABLE_MODELS[current_model_key]["path"])

        if ext in IMAGE_EXTS:
            # ── 图片检测 ──
            output_path = f"outputs/{uid}_result{ext}"
            results = local_model.predict(input_path, conf=0.3, verbose=False)[0]
            annotated = results.plot()
            cv2.imwrite(output_path, annotated)
            return {
                "status": "success",
                "type": "image",
                "output_url": f"/outputs/{uid}_result{ext}",
                "detections": len(results.boxes)
            }

        elif ext in VIDEO_EXTS:
            # ── 视频检测（逐帧推理）──
            output_path = f"outputs/{uid}_result.mp4"
            cap = cv2.VideoCapture(input_path)
            fps = cap.get(cv2.CAP_PROP_FPS) or 25
            w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
            h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
            fourcc = cv2.VideoWriter_fourcc(*'mp4v')
            out = cv2.VideoWriter(output_path, fourcc, fps, (w, h))

            total_detections = 0
            frame_count = 0
            while True:
                ret, frame = cap.read()
                if not ret:
                    break
                frame_count += 1
                results = local_model.predict(frame, conf=0.3, verbose=False)[0]
                total_detections += len(results.boxes)
                annotated = results.plot()
                out.write(annotated)

            cap.release()
            out.release()
            return {
                "status": "success",
                "type": "video",
                "output_url": f"/outputs/{uid}_result.mp4",
                "frames": frame_count,
                "detections": total_detections
            }

        else:
            return {"status": "error", "message": f"不支持的文件格式: {ext}"}

    except Exception as e:
        return {"status": "error", "message": str(e)}

# ─────────────────────────────────────────────
# CSV 导出：将所有违规记录导出为可下载文件
# ─────────────────────────────────────────────
@app.get("/api/export-alerts")
def export_alerts():
    """将数据库中所有告警记录导出为 CSV 文件"""
    alerts = alert_manager.get_alerts(limit=10000)

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["序号", "时间", "违规类型描述", "截图路径"])

    for i, a in enumerate(alerts, 1):
        writer.writerow([
            i,
            a.get("timestamp", ""),
            a.get("description", ""),
            a.get("image_path", "")
        ])

    csv_bytes = output.getvalue().encode("utf-8-sig")  # utf-8-sig 让 Excel 正确显示中文
    from fastapi.responses import Response
    return Response(
        content=csv_bytes,
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=violations_export.csv"}
    )

# ─────────────────────────────────────────────
# AI 助手：自然语言查询 + 自动报告生成
# ─────────────────────────────────────────────
from core.ai_assistant import natural_language_query, generate_report, stream_report_text, stream_query_events, save_ai_chat_log, get_ai_chat_logs, clear_ai_chat_logs, delete_ai_chat_log, save_ai_message, get_session_messages, get_sessions
from core.redis_rag import redis_rag
from core.mcp_client import mcp_client
from core.agent_service import run_agent

class AIQueryRequest(BaseModel):
    question: str
    session_id: str | None = None

class AIReportRequest(BaseModel):
    days: int = 7
    session_id: str | None = None

class RAGDocument(BaseModel):
    id: str
    text: str
    metadata: dict = Field(default_factory=dict)

class RAGIndexRequest(BaseModel):
    docs: List[RAGDocument]

class RAGSearchRequest(BaseModel):
    query: str
    top_k: int = 5

class MCPCallRequest(BaseModel):
    name: str
    arguments: dict = Field(default_factory=dict)

class AgentRunRequest(BaseModel):
    task: str
    session_id: str | None = None
    use_rag: bool = True
    use_sql: bool = True
    mcp_tool: str | None = None
    mcp_args: dict = Field(default_factory=dict)

class AIEmailRequest(BaseModel):
    subject: str
    body: str

class AIReportEmailRequest(BaseModel):
    days: int = 7
    session_id: str | None = None

@app.post("/api/ai/query", dependencies=[Depends(require_token)])
def ai_query(req: AIQueryRequest):
    """自然语言 → 结构化意图 → 白名单 SQL → 返回结果"""
    result = natural_language_query(req.question, session_id=req.session_id)
    return {"status": "success", "data": result}

@app.post("/api/ai/report", dependencies=[Depends(require_token)])
def ai_report(req: AIReportRequest):
    """聚合统计数据 → AI 生成中文分析报告"""
    result = generate_report(date_range_days=req.days)
    if req.session_id and result.get("report"):
        save_ai_message(req.session_id, "user", "生成报告")
        save_ai_message(req.session_id, "assistant", result.get("report", ""))
    return {"status": "success", "data": result}

@app.get("/api/ai/sessions", dependencies=[Depends(require_token)])
def ai_sessions(limit: int = 20):
    """获取会话列表"""
    return {"status": "success", "data": get_sessions(limit)}

@app.get("/api/ai/sessions/{session_id}/messages", dependencies=[Depends(require_token)])
def ai_session_messages(session_id: str, limit: int = 30):
    """获取某会话的消息列表"""
    return {"status": "success", "data": get_session_messages(session_id, limit)}

@app.get("/api/ai/logs", dependencies=[Depends(require_token)])
def ai_logs(limit: int = 50):
    """获取 AI 聊天历史记录"""
    return {"status": "success", "data": get_ai_chat_logs(limit)}

@app.delete("/api/ai/logs", dependencies=[Depends(require_token)])
def ai_logs_clear():
    """清空 AI 聊天历史记录"""
    ok = clear_ai_chat_logs()
    if not ok:
        raise HTTPException(status_code=500, detail="清空失败")
    return {"status": "success"}

@app.delete("/api/ai/logs/{log_id}", dependencies=[Depends(require_token)])
def ai_log_delete(log_id: int):
    """删除单条 AI 聊天记录"""
    ok = delete_ai_chat_log(log_id)
    if not ok:
        raise HTTPException(status_code=404, detail="记录不存在或删除失败")
    return {"status": "success"}

def _sse(data: dict) -> str:
    return f"data: {json.dumps(data, ensure_ascii=False)}\n\n"

@app.post("/api/ai/query/stream", dependencies=[Depends(require_token)])
def ai_query_stream(req: AIQueryRequest):
    """AI 查询流式输出（SSE）"""
    def event_gen():
        try:
            for event in stream_query_events(req.question, session_id=req.session_id):
                yield _sse(event)
        except Exception as e:
            yield _sse({"type": "error", "message": str(e)})
        yield "data: [DONE]\n\n"
    return StreamingResponse(event_gen(), media_type="text/event-stream")

@app.post("/api/ai/report/stream", dependencies=[Depends(require_token)])
def ai_report_stream(req: AIReportRequest):
    """AI 报告流式输出（SSE）"""
    def event_gen():
        full_text = ""
        try:
            for delta in stream_report_text(date_range_days=req.days):
                full_text += delta
                yield _sse({"type": "text", "delta": delta})
        except Exception as e:
            yield _sse({"type": "error", "message": str(e)})
        if req.session_id and full_text:
            save_ai_message(req.session_id, "user", "生成报告")
            save_ai_message(req.session_id, "assistant", full_text)
        if full_text:
            save_ai_chat_log("生成报告", full_text, "report", {"days": req.days}, mode="report")
        yield "data: [DONE]\n\n"
    return StreamingResponse(event_gen(), media_type="text/event-stream")

@app.post("/api/ai/rag/index", dependencies=[Depends(require_token)])
def ai_rag_index(req: RAGIndexRequest):
    docs = [{"id": d.id, "text": d.text, "metadata": d.metadata} for d in req.docs]
    result = redis_rag.upsert_documents(docs)
    return {"status": "success", "data": result}

@app.post("/api/ai/rag/search", dependencies=[Depends(require_token)])
def ai_rag_search(req: RAGSearchRequest):
    result = redis_rag.search(req.query, top_k=req.top_k)
    return {"status": "success", "data": result}

@app.get("/api/ai/mcp/tools", dependencies=[Depends(require_token)])
def ai_mcp_tools():
    result = mcp_client.list_tools()
    return {"status": "success", "data": result}

@app.post("/api/ai/mcp/call", dependencies=[Depends(require_token)])
def ai_mcp_call(req: MCPCallRequest):
    result = mcp_client.call_tool(req.name, req.arguments)
    return {"status": "success", "data": result}

@app.post("/api/ai/agent/run", dependencies=[Depends(require_token)])
def ai_agent_run(req: AgentRunRequest):
    result = run_agent(
        task=req.task,
        session_id=req.session_id,
        use_rag=req.use_rag,
        use_sql=req.use_sql,
        mcp_tool=req.mcp_tool,
        mcp_args=req.mcp_args,
    )
    return {"status": "success", "data": result}

@app.post("/api/ai/email/send", dependencies=[Depends(require_token)])
def ai_email_send(req: AIEmailRequest):
    if not notifier.is_configured():
        raise HTTPException(status_code=400, detail="邮箱未配置，无法发送")
    subject = (req.subject or "").strip()[:200]
    body = (req.body or "").strip()
    if not subject or not body:
        raise HTTPException(status_code=400, detail="邮件主题和内容不能为空")
    notifier.send_text(subject, body)
    return {"status": "success", "data": {"receiver": notifier.receiver_email, "subject": subject}}

@app.post("/api/ai/report/email", dependencies=[Depends(require_token)])
def ai_report_email(req: AIReportEmailRequest):
    if not notifier.is_configured():
        raise HTTPException(status_code=400, detail="邮箱未配置，无法发送")
    result = generate_report(date_range_days=req.days)
    if result.get("error"):
        raise HTTPException(status_code=500, detail=result["error"])
    report_text = str(result.get("report") or "").strip()
    if not report_text:
        raise HTTPException(status_code=500, detail="AI 报告为空，无法发送")
    subject = f"[车间安全 AI] 最近{req.days}天安全分析报告"
    notifier.send_text(subject, report_text)
    if req.session_id:
        save_ai_message(req.session_id, "user", "发送报告到邮箱")
        save_ai_message(req.session_id, "assistant", report_text)
    return {
        "status": "success",
        "data": {
            "receiver": notifier.receiver_email,
            "subject": subject,
            "report": report_text,
        },
    }

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
