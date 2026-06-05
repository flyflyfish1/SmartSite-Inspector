from fastapi import FastAPI, Request, UploadFile, File, Depends, HTTPException, Header
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse, FileResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field
from typing import List, Optional
from contextlib import asynccontextmanager
import os, secrets, shutil, time, uuid, cv2, io, csv, threading, json
from dotenv import load_dotenv, set_key
load_dotenv()

# 鈹€鈹€ 绂佺敤 OpenMP/MKL 澶氱嚎绋嬪啿绐?鈹€鈹€
os.environ["OMP_NUM_THREADS"] = "1"
os.environ["MKL_NUM_THREADS"] = "1"

# 鈹€鈹€ 娉ㄥ唽 CBAM 妯″潡锛圥2-CBAM 鏀硅繘妯″瀷蹇呴』鍦ㄥ鍏?YOLO 鍓嶅畬鎴愭敞鍐岋級鈹€鈹€
from core.cbam import CBAM
import ultralytics.nn.modules as _ult_m
import ultralytics.nn.tasks  as _ult_t
_ult_m.CBAM = CBAM
_ult_t.CBAM = CBAM

from core.detector import VideoDetector
from core.multi_camera_manager import MultiCameraManager
from core.alert_manager import alert_manager
from core.wecom_callback import build_wecom_crypto_from_env
from core.wecom_auto_reply import dispatch_wecom_auto_reply
from core.report_scheduler import daily_report_scheduler
from core.incident_scheduler import incident_escalation_scheduler

# Read credentials from .env. Development keeps safe defaults; production fails fast.
APP_ENV = os.getenv("APP_ENV", "development").strip().lower()
DEFAULT_API_TOKEN = "workshop_safety_admin_token_2026"
DEFAULT_ADMIN_PASSWORD = "admin123"
API_TOKEN = os.getenv("API_TOKEN", DEFAULT_API_TOKEN).strip()
ADMIN_USERNAME = os.getenv("ADMIN_USERNAME", "admin").strip()
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", DEFAULT_ADMIN_PASSWORD).strip()
WECOM_CALLBACK_TOKEN = os.getenv("WECOM_CALLBACK_TOKEN", "")
WECOM_CALLBACK_AES_KEY = os.getenv("WECOM_CALLBACK_AES_KEY", "")
MAX_UPLOAD_MB = int(os.getenv("MAX_UPLOAD_MB", "200"))
MAX_UPLOAD_BYTES = MAX_UPLOAD_MB * 1024 * 1024
MAX_VIDEO_FRAMES = int(os.getenv("MAX_VIDEO_FRAMES", "3000"))
LOGIN_MAX_ATTEMPTS = int(os.getenv("LOGIN_MAX_ATTEMPTS", "5"))
LOGIN_WINDOW_SECONDS = int(os.getenv("LOGIN_WINDOW_SECONDS", "300"))
ALLOWED_ORIGINS = [
    item.strip()
    for item in os.getenv("ALLOWED_ORIGINS", "").split(",")
    if item.strip()
]


def _is_insecure_value(value: str, insecure_values: set[str]) -> bool:
    normalized = (value or "").strip()
    return not normalized or normalized in insecure_values


def _validate_startup_config():
    if APP_ENV not in {"production", "prod"}:
        return
    problems = []
    if _is_insecure_value(API_TOKEN, {DEFAULT_API_TOKEN, "change_me_to_a_strong_random_string"}):
        problems.append("API_TOKEN must be a strong random value")
    if _is_insecure_value(ADMIN_PASSWORD, {DEFAULT_ADMIN_PASSWORD, "admin", "password"}):
        problems.append("ADMIN_PASSWORD must be changed")
    if problems:
        raise RuntimeError("Invalid production configuration: " + "; ".join(problems))


_validate_startup_config()

_detector_lock = threading.Lock()
_login_attempts: dict[str, list[float]] = {}
_login_attempt_lock = threading.Lock()

def _extract_access_token(request: Request, authorization: Optional[str]) -> str:
    if authorization:
        scheme, _, token = authorization.partition(" ")
        if scheme.lower() == "bearer" and token:
            return token.strip()
    return request.query_params.get("access_token", "").strip()


def require_token(request: Request, authorization: Optional[str] = Header(None)):
    """Require a valid API token from a Bearer header or same-origin media query string."""
    token = _extract_access_token(request, authorization)
    if not token or not secrets.compare_digest(token, API_TOKEN):
        raise HTTPException(status_code=401, detail="未授权：请先登录")


def _login_identifier(request: Request, username: str) -> str:
    forwarded_for = request.headers.get("x-forwarded-for", "")
    client_ip = forwarded_for.split(",", 1)[0].strip() if forwarded_for else ""
    if not client_ip and request.client:
        client_ip = request.client.host or "unknown"
    return f"{client_ip or 'unknown'}:{(username or '').strip().lower()}"


def _get_login_rate_state(identifier: str) -> dict:
    now = time.time()
    with _login_attempt_lock:
        failures = [
            failed_at
            for failed_at in _login_attempts.get(identifier, [])
            if now - failed_at < LOGIN_WINDOW_SECONDS
        ]
        _login_attempts[identifier] = failures
        retry_after = 0
        if len(failures) >= LOGIN_MAX_ATTEMPTS and failures:
            retry_after = max(1, int(LOGIN_WINDOW_SECONDS - (now - failures[0])))
        return {
            "blocked": retry_after > 0,
            "retry_after": retry_after,
            "remaining_attempts": max(0, LOGIN_MAX_ATTEMPTS - len(failures)),
        }


def _record_login_failure(identifier: str) -> dict:
    now = time.time()
    with _login_attempt_lock:
        failures = [
            failed_at
            for failed_at in _login_attempts.get(identifier, [])
            if now - failed_at < LOGIN_WINDOW_SECONDS
        ]
        failures.append(now)
        _login_attempts[identifier] = failures
    return _get_login_rate_state(identifier)


def _clear_login_failures(identifier: str):
    with _login_attempt_lock:
        _login_attempts.pop(identifier, None)


def _constant_time_equal(left: str, right: str) -> bool:
    return secrets.compare_digest(
        (left or "").encode("utf-8"),
        (right or "").encode("utf-8"),
    )

# 鈹€鈹€ lifespan 鏇夸唬宸插純鐢ㄧ殑 on_event 鈹€鈹€
@asynccontextmanager
async def lifespan(app_: FastAPI):
    global detector, camera_manager
    camera_manager = MultiCameraManager(default_model_path=_current_model_path())
    alert_manager.purge_demo_devices()
    detector = None
    try:
        if detector:
            detector.conf = float(os.getenv("DETECTOR_CONF_THRESHOLD", str(getattr(detector, "conf", 0.3))))
    except Exception:
        pass
    daily_report_scheduler.start()
    incident_escalation_scheduler.start()
    yield
    daily_report_scheduler.stop()
    incident_escalation_scheduler.stop()
    if camera_manager:
        camera_manager.stop_all()

app = FastAPI(title="Workshop Safety API", lifespan=lifespan)

if ALLOWED_ORIGINS:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=ALLOWED_ORIGINS,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type"],
    )


@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "same-origin")
    if request.url.path.startswith("/api/"):
        response.headers.setdefault("Cache-Control", "no-store")
    return response

# Mount static folders
os.makedirs("static", exist_ok=True)
os.makedirs("alerts", exist_ok=True)
os.makedirs("uploads", exist_ok=True)
os.makedirs("outputs", exist_ok=True)

app.mount("/static", StaticFiles(directory="static"), name="static")

templates = Jinja2Templates(directory="static")

detector = None
camera_manager = None
wecom_crypto = build_wecom_crypto_from_env()



class Point(BaseModel):
    x: float
    y: float

class PolygonRequest(BaseModel):
    points: List[Point]


class DeviceCreateRequest(BaseModel):
    device_code: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=128)
    source: str = Field(min_length=1, max_length=255)
    location: str = Field(default="", max_length=128)
    zone_name: str = Field(default="", max_length=128)
    device_group: str = Field(default="production", max_length=64)
    status: str = "offline"
    enabled: bool = True
    risk_score: int = Field(default=20, ge=0, le=100)
    notes: str = ""


class DeviceUpdateRequest(BaseModel):
    name: Optional[str] = None
    source: Optional[str] = None
    location: Optional[str] = None
    zone_name: Optional[str] = None
    device_group: Optional[str] = None
    status: Optional[str] = None
    enabled: Optional[bool] = None
    risk_score: Optional[int] = None
    notes: Optional[str] = None


class DeviceRuntimeStartRequest(BaseModel):
    model_key: Optional[str] = None
    restart: bool = False


class DeviceProbeRequest(BaseModel):
    read_frame: bool = True


class VideoSourceProbeRequest(BaseModel):
    source: str = Field(min_length=1, max_length=255)
    read_frame: bool = True


class RuleCreateRequest(BaseModel):
    rule_code: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=128)
    category: str = Field(default="ppe", max_length=64)
    severity: str = Field(default="medium", max_length=32)
    condition_summary: str = Field(min_length=1, max_length=255)
    camera_scope: str = Field(default="all", max_length=128)
    zone_name: str = Field(default="", max_length=128)
    dwell_seconds: int = Field(default=0, ge=0)
    priority: int = Field(default=50, ge=1, le=100)
    enabled: bool = True
    hit_count: int = 0


class RuleUpdateRequest(BaseModel):
    name: Optional[str] = None
    category: Optional[str] = None
    severity: Optional[str] = None
    condition_summary: Optional[str] = None
    camera_scope: Optional[str] = None
    zone_name: Optional[str] = None
    dwell_seconds: Optional[int] = None
    priority: Optional[int] = None
    enabled: Optional[bool] = None
    hit_count: Optional[int] = None


class IncidentUpdateRequest(BaseModel):
    status: Optional[str] = None
    severity: Optional[str] = None
    owner_name: Optional[str] = None
    action_notes: Optional[str] = None
    rule_name: Optional[str] = None
    zone_name: Optional[str] = None


class DetectionReviewRequest(BaseModel):
    approved: bool
    reviewer: str = ""
    note: str = ""


class RetrainingBatchCreateRequest(BaseModel):
    batch_type: str = "false_positive"
    limit: int = Field(default=50, ge=1, le=500)
    note_text: str = ""


class TrainingPlanDraftCreateRequest(BaseModel):
    source_batch_id: Optional[int] = None


class SampleCollectionTaskGenerateRequest(BaseModel):
    source_plan_id: Optional[int] = None


class SampleCollectionTaskUpdateRequest(BaseModel):
    collected_samples: Optional[int] = Field(default=None, ge=0)
    status: Optional[str] = None
    priority: Optional[str] = None
    assignee: Optional[str] = None
    checklist_text: Optional[str] = None
    note_text: Optional[str] = None


class ExperimentRecordCreateRequest(BaseModel):
    name: str = "Model iteration experiment"
    baseline_model: str = "baseline"
    candidate_model: str = "candidate"
    source_plan_id: Optional[int] = None
    dataset_scope: str = "validation split"
    precision_before: float = 0.0
    precision_after: float = 0.0
    recall_before: float = 0.0
    recall_after: float = 0.0
    map50_before: float = 0.0
    map50_after: float = 0.0
    false_positive_rate_before: float = 0.0
    false_positive_rate_after: float = 0.0
    status: str = "completed"


class ModelVersionSyncRequest(BaseModel):
    activate_current: bool = True


class DataQualityCheckCreateRequest(BaseModel):
    source_plan_id: Optional[int] = None


class ModelReleaseReviewCreateRequest(BaseModel):
    model_key: str
    experiment_record_id: Optional[int] = None
    data_quality_check_id: Optional[int] = None


class ModelReleaseDecisionRequest(BaseModel):
    decision: str
    reviewer: str = ""
    note: str = ""


class ModelRolloutRequest(BaseModel):
    model_key: str
    rollout_type: str = "full"
    traffic_ratio: int = Field(default=100, ge=1, le=100)
    operator_name: str = ""
    note_text: str = ""


class ModelRollbackRequest(BaseModel):
    target_model_key: str
    operator_name: str = ""
    note_text: str = ""


class MaintenanceRunRequest(BaseModel):
    seed_platform: bool = False
    seed_templates: bool = False
    sync_incidents: bool = False
    operator_name: str = ""
    dry_run: bool = False
    confirm_high_risk: bool = False


class IncidentSuggestionRefreshRequest(BaseModel):
    incident_id: int


class PatrolTaskCreateRequest(BaseModel):
    task_type: str = "zone_patrol"
    title: str
    priority: str = "medium"
    zone_name: str = ""
    source_device_code: str = ""
    related_incident_id: Optional[int] = None
    assignee: str = ""
    checklist_text: str = ""
    result_notes: str = ""
    due_at: Optional[str] = None
    context: str = ""


class PatrolTaskUpdateRequest(BaseModel):
    status: Optional[str] = None
    priority: Optional[str] = None
    assignee: Optional[str] = None
    checklist_text: Optional[str] = None
    result_notes: Optional[str] = None
    due_at: Optional[str] = None


class EmergencyRunUpdateRequest(BaseModel):
    action: Optional[str] = None
    status: Optional[str] = None
    current_stage_index: Optional[int] = None
    ack_by: Optional[str] = None
    ack_note: Optional[str] = None


class TrainingCardUpdateRequest(BaseModel):
    status: Optional[str] = None
    summary_text: Optional[str] = None
    followup_action: Optional[str] = None


class CorrectiveActionUpdateRequest(BaseModel):
    status: Optional[str] = None
    priority: Optional[str] = None
    assignee: Optional[str] = None
    root_cause: Optional[str] = None
    measures_text: Optional[str] = None
    verification_note: Optional[str] = None
    due_at: Optional[str] = None


class VerificationReviewUpdateRequest(BaseModel):
    reviewer: Optional[str] = None
    result: Optional[str] = None
    score: Optional[int] = Field(default=None, ge=0, le=100)
    evidence_note: Optional[str] = None
    next_action: Optional[str] = None


class AccountabilityEscalationUpdateRequest(BaseModel):
    owner_name: Optional[str] = None
    severity: Optional[str] = None
    status: Optional[str] = None
    reason_text: Optional[str] = None
    action_required: Optional[str] = None
    due_at: Optional[str] = None


class CrossCameraClusterUpdateRequest(BaseModel):
    severity: Optional[str] = None
    status: Optional[str] = None
    reason_text: Optional[str] = None


class DispatchRecommendationUpdateRequest(BaseModel):
    status: Optional[str] = None


class ZoneResponsibilityProfileUpsertRequest(BaseModel):
    zone_name: str = Field(min_length=1, max_length=128)
    team_name: str = Field(default="", max_length=128)
    owner_name: str = Field(default="", max_length=128)
    deputy_owner: str = Field(default="", max_length=128)
    owner_phone: str = Field(default="", max_length=64)
    owner_wecom_userid: str = Field(default="", max_length=128)
    escalation_contact: str = Field(default="", max_length=128)
    notify_enabled: bool = True
    urgent_notify_enabled: bool = True
    notes: str = ""

@app.get("/")
def index(request: Request):
    return templates.TemplateResponse("index.html", {"request": request})

@app.get("/favicon.ico", include_in_schema=False)
def favicon():
    """娑堥櫎娴忚鍣?favicon 404 璀﹀憡"""
    from fastapi.responses import Response
    return Response(status_code=204)


@app.get("/healthz", include_in_schema=False)
def healthz():
    return {
        "status": "ok",
        "service": "workshop-safety",
        "environment": APP_ENV,
    }


@app.get("/readyz", include_in_schema=False)
def readyz():
    health = alert_manager.get_health_summary()
    model_path = _current_model_path()
    checks = {
        "database": health.get("database"),
        "model": "ok" if os.path.exists(model_path) else "missing",
        "model_path": model_path,
    }
    ready = checks["database"] == "ok" and checks["model"] == "ok"
    if not ready:
        raise HTTPException(status_code=503, detail={"status": "not_ready", "checks": checks})
    return {"status": "ready", "checks": checks}


def _serve_protected_runtime_file(base_dir: str, file_path: str) -> FileResponse:
    base_abs = os.path.abspath(base_dir)
    target_abs = os.path.abspath(os.path.join(base_abs, file_path))
    try:
        if os.path.commonpath([base_abs, target_abs]) != base_abs:
            raise ValueError("path escapes base directory")
    except ValueError:
        raise HTTPException(status_code=404, detail="file not found")
    if not os.path.isfile(target_abs):
        raise HTTPException(status_code=404, detail="file not found")
    return FileResponse(target_abs)


@app.get("/alerts/{file_path:path}")
def serve_alert_file(file_path: str, deps=Depends(require_token)):
    return _serve_protected_runtime_file("alerts", file_path)


@app.get("/outputs/{file_path:path}")
def serve_output_file(file_path: str, deps=Depends(require_token)):
    return _serve_protected_runtime_file("outputs", file_path)

@app.get("/wecom/callback")
def wecom_callback_verify(msg_signature: str, timestamp: str, nonce: str, echostr: str):
    if not wecom_crypto:
        raise HTTPException(status_code=400, detail="企业微信回调未配置 Token / EncodingAESKey / CorpID")
    if not wecom_crypto.verify_signature(msg_signature, timestamp, nonce, echostr):
        raise HTTPException(status_code=401, detail="企业微信回调签名校验失败")
    try:
        plain_echo = wecom_crypto.decrypt_echo(echostr)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"企业微信回调解密失败: {exc}")
    return PlainTextResponse(plain_echo)

@app.post("/wecom/callback")
async def wecom_callback_receive(request: Request, msg_signature: str, timestamp: str, nonce: str):
    if not wecom_crypto:
        raise HTTPException(status_code=400, detail="企业微信回调未配置 Token / EncodingAESKey / CorpID")
    body = await request.body()
    if not body:
        return PlainTextResponse("success")
    try:
        import xml.etree.ElementTree as ET
        root = ET.fromstring(body.decode("utf-8"))
        encrypt_text = root.findtext("Encrypt", default="")
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"企业微信回调解析失败: {exc}")
    if not wecom_crypto.verify_signature(msg_signature, timestamp, nonce, encrypt_text):
        raise HTTPException(status_code=401, detail="企业微信回调签名校验失败")
    try:
        message_root = wecom_crypto.parse_incoming_xml(body)
        msg_type = message_root.findtext("MsgType", default="")
        event = message_root.findtext("Event", default="")
        from_user = message_root.findtext("FromUserName", default="")
        print(f"[WeCom callback] msg_type={msg_type} event={event} from={from_user}")
        dispatch_wecom_auto_reply(message_root)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"企业微信回调解密失败: {exc}")
    return PlainTextResponse("success")

@app.get("/video_feed")
def video_feed(request: Request, deps=Depends(require_token)):
    # Browser image tags cannot set Authorization headers, so the frontend passes
    # the logged-in token as a same-origin query string for protected media streams.
    active_detector = _get_primary_detector()
    if not active_detector:
        raise HTTPException(status_code=404, detail="no running device; start a real video source in device center first")
    return StreamingResponse(active_detector.generate_frames(), media_type="multipart/x-mixed-replace; boundary=frame")

@app.post("/api/polygon")
def set_polygon(req: PolygonRequest, deps=Depends(require_token)):
    points = [{"x": p.x, "y": p.y} for p in req.points]
    active_detector = _get_primary_detector()
    if not active_detector:
        raise HTTPException(status_code=404, detail="no running device; start a real video source in device center first")
    active_detector.set_polygon(points)
    return {"status": "success", "message": "Polygon updated"}

@app.get("/api/alerts")
def get_alerts(limit: int = 50, deps=Depends(require_token)):
    alerts = alert_manager.get_alerts(limit)
    return {"status": "success", "data": alerts}

@app.get("/api/stats")
def get_stats(deps=Depends(require_token)):
    return {"status": "success", "data": alert_manager.get_stats()}


@app.get("/api/platform/overview")
def get_platform_overview(deps=Depends(require_token)):
    return {"status": "success", "data": alert_manager.get_platform_overview()}


@app.get("/api/platform/health")
def get_platform_health(deps=Depends(require_token)):
    return {"status": "success", "data": alert_manager.get_health_summary()}


@app.get("/api/platform/devices")
def get_platform_devices(deps=Depends(require_token)):
    return {"status": "success", "data": alert_manager.get_devices()}


@app.post("/api/platform/devices")
def create_platform_device(req: DeviceCreateRequest, deps=Depends(require_token)):
    try:
        created = alert_manager.create_device(req.model_dump())
        return {"status": "success", "data": created}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.patch("/api/platform/devices/{device_id}")
def update_platform_device(device_id: int, req: DeviceUpdateRequest, deps=Depends(require_token)):
    ok = alert_manager.update_device(device_id, req.model_dump(exclude_none=True))
    if not ok:
        raise HTTPException(status_code=404, detail="device update failed")
    return {"status": "success"}


@app.get("/api/platform/devices/runtime")
def get_platform_device_runtimes(deps=Depends(require_token)):
    manager = _ensure_camera_manager()
    runtimes = {item["device_code"]: item for item in manager.list_runtime_statuses()}
    devices = alert_manager.get_devices()
    merged = []
    for device in devices:
        runtime = runtimes.get(device.get("device_code") or "", {})
        merged.append(
            {
                **device,
                "runtime_status": runtime.get("status", "stopped"),
                "capture_open": runtime.get("capture_open", False),
                "runtime_source": runtime.get("source", device.get("source") or ""),
                "started_at": runtime.get("started_at"),
            }
        )
    return {"status": "success", "data": merged}


def _normalize_video_source(source: str):
    return int(source) if str(source).isdigit() else source


def _current_conf_threshold() -> float:
    try:
        value = float(os.getenv("DETECTOR_CONF_THRESHOLD", "0.3"))
    except ValueError:
        value = 0.3
    return max(0.01, min(value, 0.99))


def _probe_video_source(source: str, read_frame: bool = True) -> dict:
    started_at = time.time()
    normalized_source = _normalize_video_source(source)
    cap = cv2.VideoCapture(normalized_source, cv2.CAP_DSHOW) if isinstance(normalized_source, int) else cv2.VideoCapture(normalized_source)
    try:
        opened = bool(cap and cap.isOpened())
        frame_ok = False
        if opened and read_frame:
            frame_ok, frame = cap.read()
            if frame_ok and frame is not None:
                height, width = frame.shape[:2]
            else:
                width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
                height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
        else:
            width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0) if opened else 0
            height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0) if opened else 0
        fps = float(cap.get(cv2.CAP_PROP_FPS) or 0) if opened else 0.0
        return {
            "source_open": opened,
            "frame_read": frame_ok if read_frame else None,
            "width": width,
            "height": height,
            "fps": round(fps, 2),
            "elapsed_ms": int((time.time() - started_at) * 1000),
        }
    finally:
        if cap:
            cap.release()


@app.get("/api/platform/video/summary")
def get_platform_video_summary(deps=Depends(require_token)):
    manager = _ensure_camera_manager()
    runtimes = manager.list_runtime_statuses()
    running = [item for item in runtimes if item.get("status") == "running"]
    capture_open = [item for item in running if item.get("capture_open")]
    model_info = AVAILABLE_MODELS.get(current_model_key, {})
    try:
        review_queue = alert_manager.get_detection_review_queue(limit=20)
    except Exception:
        review_queue = []
    return {
        "status": "success",
        "data": {
            "running_devices": len(running),
            "capture_open": len(capture_open),
            "runtime_total": len(runtimes),
            "current_model_key": current_model_key,
            "current_model_label": model_info.get("label", current_model_key),
            "current_model_path": model_info.get("path", ""),
            "current_model_exists": os.path.exists(model_info.get("path", "")),
            "conf_threshold": _current_conf_threshold(),
            "review_queue_count": len(review_queue),
            "max_upload_mb": MAX_UPLOAD_MB,
            "max_video_frames": MAX_VIDEO_FRAMES,
        },
    }


@app.post("/api/platform/video/probe")
def probe_platform_video_source(req: VideoSourceProbeRequest, deps=Depends(require_token)):
    source = req.source.strip()
    result = _probe_video_source(source, read_frame=req.read_frame)
    result["source"] = source
    return {"status": "success", "data": result}


@app.post("/api/platform/devices/{device_id}/probe")
def probe_platform_device(device_id: int, req: DeviceProbeRequest, deps=Depends(require_token)):
    device = _get_device_or_404(device_id)
    source = str(device.get("source") or "").strip()
    if not source:
        raise HTTPException(status_code=400, detail="device source is empty")
    result = _probe_video_source(source, read_frame=req.read_frame)
    result.update(
        {
            "device_id": device_id,
            "device_code": device.get("device_code") or f"CAM-{device_id}",
            "source": source,
        }
    )
    return {"status": "success", "data": result}


@app.post("/api/platform/devices/{device_id}/start")
def start_platform_device(device_id: int, req: DeviceRuntimeStartRequest, deps=Depends(require_token)):
    global detector
    device = _get_device_or_404(device_id)
    manager = _ensure_camera_manager()
    model_key = req.model_key or current_model_key
    if model_key not in AVAILABLE_MODELS:
        raise HTTPException(status_code=400, detail=f"unknown model: {model_key}")
    model_path = AVAILABLE_MODELS[model_key]["path"]
    source = str(device.get("source") or "").strip()
    if not source:
        raise HTTPException(status_code=400, detail="device source is empty; configure a real video source first")
    runtime = manager.start_device(
        device_code=device.get("device_code") or f"CAM-{device_id}",
        source=source,
        model_path=model_path,
        zone_name=device.get("zone_name") or "",
        restart=req.restart,
        conf=_current_conf_threshold(),
    )
    alert_manager.mark_device_heartbeat(int(device_id), status="online")
    detector = _get_primary_detector()
    alert_manager.add_audit_log("device_runtime_started", "device", str(device_id), detail_text=device.get("device_code") or "")
    return {"status": "success", "data": runtime}


@app.post("/api/platform/devices/{device_id}/stop")
def stop_platform_device(device_id: int, deps=Depends(require_token)):
    global detector
    device = _get_device_or_404(device_id)
    manager = _ensure_camera_manager()
    device_code = device.get("device_code") or f"CAM-{device_id}"
    stopped = manager.stop_device(device_code)
    if not stopped:
        raise HTTPException(status_code=404, detail="device runtime not running")
    alert_manager.update_device(int(device_id), {"status": "offline"})
    detector = _get_primary_detector()
    alert_manager.add_audit_log("device_runtime_stopped", "device", str(device_id), detail_text=device_code)
    return {"status": "success", "data": {"device_code": device_code, "stopped": True}}


@app.get("/api/platform/devices/{device_id}/stream")
def get_platform_device_stream(device_id: int, request: Request, deps=Depends(require_token)):
    device = _get_device_or_404(device_id)
    manager = _ensure_camera_manager()
    device_code = device.get("device_code") or f"CAM-{device_id}"
    if not manager.get_detector(device_code):
        raise HTTPException(status_code=404, detail="device runtime not running")
    return StreamingResponse(manager.generate_stream(device_code), media_type="multipart/x-mixed-replace; boundary=frame")


@app.post("/api/platform/devices/{device_id}/polygon")
def set_platform_device_polygon(device_id: int, req: PolygonRequest, deps=Depends(require_token)):
    device = _get_device_or_404(device_id)
    manager = _ensure_camera_manager()
    points = [{"x": p.x, "y": p.y} for p in req.points]
    ok = manager.set_polygon(device.get("device_code") or f"CAM-{device_id}", points)
    if not ok:
        raise HTTPException(status_code=404, detail="device runtime not running")
    return {"status": "success", "message": "Polygon updated"}


@app.get("/api/platform/rules")
def get_platform_rules(deps=Depends(require_token)):
    return {"status": "success", "data": alert_manager.get_rules()}


@app.post("/api/platform/rules")
def create_platform_rule(req: RuleCreateRequest, deps=Depends(require_token)):
    try:
        created = alert_manager.create_rule(req.model_dump())
        return {"status": "success", "data": created}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.patch("/api/platform/rules/{rule_id}")
def update_platform_rule(rule_id: int, req: RuleUpdateRequest, deps=Depends(require_token)):
    ok = alert_manager.update_rule(rule_id, req.model_dump(exclude_none=True))
    if not ok:
        raise HTTPException(status_code=404, detail="rule update failed")
    return {"status": "success"}


@app.get("/api/platform/incidents")
def get_platform_incidents(limit: int = 100, status: Optional[str] = None, deps=Depends(require_token)):
    return {"status": "success", "data": alert_manager.get_incidents(limit=limit, status=status)}


@app.get("/api/platform/review-queue")
def get_platform_review_queue(limit: int = 100, deps=Depends(require_token)):
    return {"status": "success", "data": alert_manager.get_detection_review_queue(limit=limit)}


@app.patch("/api/platform/incidents/{incident_id}")
def update_platform_incident(incident_id: int, req: IncidentUpdateRequest, deps=Depends(require_token)):
    ok = alert_manager.update_incident(incident_id, req.model_dump(exclude_none=True))
    if not ok:
        raise HTTPException(status_code=404, detail="incident update failed")
    return {"status": "success"}


@app.post("/api/platform/incidents/{incident_id}/review")
def review_platform_incident_detection(incident_id: int, req: DetectionReviewRequest, deps=Depends(require_token)):
    result = alert_manager.review_incident_detection(
        incident_id,
        approved=req.approved,
        reviewer=req.reviewer,
        note=req.note,
    )
    if not result:
        raise HTTPException(status_code=404, detail="incident not found")
    return {"status": "success", "data": result}


@app.get("/api/platform/detection-feedback")
def get_platform_detection_feedback(
    limit: int = 100,
    feedback_type: Optional[str] = None,
    deps=Depends(require_token),
):
    return {
        "status": "success",
        "data": alert_manager.get_detection_feedback(limit=limit, feedback_type=feedback_type),
    }


@app.get("/api/platform/detection-feedback/stats")
def get_platform_detection_feedback_stats(deps=Depends(require_token)):
    return {"status": "success", "data": alert_manager.get_detection_feedback_stats()}


@app.get("/api/platform/model-optimization-report")
def get_platform_model_optimization_report(deps=Depends(require_token)):
    return {"status": "success", "data": alert_manager.get_model_optimization_report()}


@app.post("/api/platform/training-plan-drafts")
def create_platform_training_plan_draft(req: TrainingPlanDraftCreateRequest, deps=Depends(require_token)):
    result = alert_manager.create_training_plan_draft(source_batch_id=req.source_batch_id)
    if not result:
        raise HTTPException(status_code=400, detail="unable to create training plan draft")
    return {"status": "success", "data": result}


@app.get("/api/platform/training-plan-drafts")
def get_platform_training_plan_drafts(
    limit: int = 100,
    status: Optional[str] = None,
    deps=Depends(require_token),
):
    return {"status": "success", "data": alert_manager.get_training_plan_drafts(limit=limit, status=status)}


@app.post("/api/platform/sample-collection-tasks/generate")
def generate_platform_sample_collection_tasks(req: SampleCollectionTaskGenerateRequest, deps=Depends(require_token)):
    return {"status": "success", "data": alert_manager.create_sample_collection_tasks(source_plan_id=req.source_plan_id)}


@app.get("/api/platform/sample-collection-tasks")
def get_platform_sample_collection_tasks(
    limit: int = 100,
    status: Optional[str] = None,
    deps=Depends(require_token),
):
    return {"status": "success", "data": alert_manager.get_sample_collection_tasks(limit=limit, status=status)}


@app.patch("/api/platform/sample-collection-tasks/{task_id}")
def update_platform_sample_collection_task(
    task_id: int,
    req: SampleCollectionTaskUpdateRequest,
    deps=Depends(require_token),
):
    ok = alert_manager.update_sample_collection_task(task_id, req.model_dump(exclude_none=True))
    if not ok:
        raise HTTPException(status_code=404, detail="sample collection task update failed")
    return {"status": "success"}


@app.post("/api/platform/experiment-records")
def create_platform_experiment_record(req: ExperimentRecordCreateRequest, deps=Depends(require_token)):
    result = alert_manager.create_experiment_record(req.model_dump())
    if not result:
        raise HTTPException(status_code=400, detail="unable to create experiment record")
    return {"status": "success", "data": result}


@app.get("/api/platform/experiment-records")
def get_platform_experiment_records(
    limit: int = 100,
    status: Optional[str] = None,
    deps=Depends(require_token),
):
    return {"status": "success", "data": alert_manager.get_experiment_records(limit=limit, status=status)}


@app.get("/api/platform/experiment-records/comparison-summary")
def get_platform_experiment_comparison_summary(limit: int = 50, deps=Depends(require_token)):
    return {"status": "success", "data": alert_manager.get_experiment_comparison_summary(limit=limit)}


@app.post("/api/platform/model-versions/sync")
def sync_platform_model_versions(req: ModelVersionSyncRequest, deps=Depends(require_token)):
    synced = []
    for key, info in AVAILABLE_MODELS.items():
        metric_map50 = 0.97 if key == "original" else 0.0
        note_text = "Auto-synced from local model registry."
        if info.get("cbam"):
            note_text += " Includes CBAM-related improvement path."
        item = alert_manager.upsert_model_version(
            {
                "version_code": f"MV-{key}",
                "model_key": key,
                "name": info.get("label") or key,
                "model_path": info.get("path") or "",
                "backbone_tag": "CBAM" if info.get("cbam") else "YOLOv8n",
                "status": "active" if req.activate_current and key == current_model_key else "candidate",
                "metric_map50": metric_map50,
                "note_text": note_text,
            }
        )
        if item:
            synced.append(item)
    if req.activate_current:
        alert_manager.set_active_model_version(current_model_key)
    return {"status": "success", "data": {"synced": synced, "current_model_key": current_model_key}}


@app.get("/api/platform/model-versions")
def get_platform_model_versions(limit: int = 100, status: Optional[str] = None, deps=Depends(require_token)):
    return {"status": "success", "data": alert_manager.get_model_versions(limit=limit, status=status)}


@app.post("/api/platform/model-rollouts")
def create_platform_model_rollout(req: ModelRolloutRequest, deps=Depends(require_token)):
    if req.rollout_type == "gray":
        event = alert_manager.record_model_rollout_event(
            target_model_key=req.model_key,
            previous_model_key=current_model_key,
            rollout_type="gray",
            traffic_ratio=req.traffic_ratio,
            status="planned",
            operator_name=req.operator_name,
            note_text=req.note_text or "Gray rollout recorded for staged verification; active detector not switched automatically.",
        )
        return {
            "status": "success",
            "data": {
                "event": event,
                "previous_model_key": current_model_key,
                "current_model_key": current_model_key,
                "label": AVAILABLE_MODELS.get(current_model_key, {}).get("label", current_model_key),
                "effective_switch": False,
            },
        }
    try:
        previous_model_key, info = _activate_model_key(req.model_key)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    event = alert_manager.record_model_rollout_event(
        target_model_key=req.model_key,
        previous_model_key=previous_model_key,
        rollout_type="full",
        traffic_ratio=req.traffic_ratio,
        status="executed",
        operator_name=req.operator_name,
        note_text=req.note_text or f"Rollout to {req.model_key}",
    )
    return {
        "status": "success",
        "data": {
            "event": event,
            "previous_model_key": previous_model_key,
            "current_model_key": req.model_key,
            "label": info.get("label", req.model_key),
            "effective_switch": True,
        },
    }


@app.post("/api/platform/model-rollbacks")
def create_platform_model_rollback(req: ModelRollbackRequest, deps=Depends(require_token)):
    try:
        previous_model_key, info = _activate_model_key(req.target_model_key)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    event = alert_manager.record_model_rollout_event(
        target_model_key=req.target_model_key,
        previous_model_key=previous_model_key,
        rollout_type="rollback",
        traffic_ratio=100,
        status="rolled_back",
        operator_name=req.operator_name,
        note_text=req.note_text or f"Rollback to {req.target_model_key}",
    )
    return {
        "status": "success",
        "data": {
            "event": event,
            "previous_model_key": previous_model_key,
            "current_model_key": req.target_model_key,
            "label": info.get("label", req.target_model_key),
        },
    }


@app.get("/api/platform/model-rollout-events")
def get_platform_model_rollout_events(
    limit: int = 100,
    rollout_type: Optional[str] = None,
    status: Optional[str] = None,
    deps=Depends(require_token),
):
    return {
        "status": "success",
        "data": alert_manager.get_model_rollout_events(limit=limit, rollout_type=rollout_type, status=status),
    }


@app.get("/api/platform/model-governance-summary")
def get_platform_model_governance_summary(deps=Depends(require_token)):
    return {"status": "success", "data": alert_manager.get_model_governance_summary()}


@app.get("/api/platform/maintenance/health")
def get_platform_maintenance_health(deps=Depends(require_token)):
    return {"status": "success", "data": alert_manager.get_operational_health()}


@app.post("/api/platform/maintenance/run")
def run_platform_maintenance(req: MaintenanceRunRequest, deps=Depends(require_token)):
    result = alert_manager.run_maintenance_actions(
        seed_platform=req.seed_platform,
        seed_templates=req.seed_templates,
        sync_incidents=req.sync_incidents,
        operator_name=req.operator_name,
        dry_run=req.dry_run,
        confirm_high_risk=req.confirm_high_risk,
    )
    return {"status": "success", "data": result}


@app.post("/api/platform/data-quality-checks")
def create_platform_data_quality_check(req: DataQualityCheckCreateRequest, deps=Depends(require_token)):
    result = alert_manager.create_data_quality_check(source_plan_id=req.source_plan_id)
    if not result:
        raise HTTPException(status_code=400, detail="unable to create data quality check")
    return {"status": "success", "data": result}


@app.get("/api/platform/data-quality-checks")
def get_platform_data_quality_checks(limit: int = 100, status: Optional[str] = None, deps=Depends(require_token)):
    return {"status": "success", "data": alert_manager.get_data_quality_checks(limit=limit, status=status)}


@app.post("/api/platform/model-release-reviews")
def create_platform_model_release_review(req: ModelReleaseReviewCreateRequest, deps=Depends(require_token)):
    result = alert_manager.create_model_release_review(
        model_key=req.model_key,
        experiment_record_id=req.experiment_record_id,
        data_quality_check_id=req.data_quality_check_id,
    )
    if not result:
        raise HTTPException(status_code=400, detail="unable to create model release review")
    return {"status": "success", "data": result}


@app.get("/api/platform/model-release-reviews")
def get_platform_model_release_reviews(limit: int = 100, decision: Optional[str] = None, deps=Depends(require_token)):
    return {"status": "success", "data": alert_manager.get_model_release_reviews(limit=limit, decision=decision)}


@app.post("/api/platform/model-release-reviews/{review_id}/decision")
def decide_platform_model_release_review(review_id: int, req: ModelReleaseDecisionRequest, deps=Depends(require_token)):
    ok = alert_manager.decide_model_release_review(review_id, decision=req.decision, reviewer=req.reviewer, note=req.note)
    if not ok:
        raise HTTPException(status_code=400, detail="unable to decide model release review")
    return {"status": "success"}


@app.post("/api/platform/retraining-batches")
def create_platform_retraining_batch(req: RetrainingBatchCreateRequest, deps=Depends(require_token)):
    result = alert_manager.create_retraining_batch(
        batch_type=req.batch_type,
        limit=req.limit,
        note_text=req.note_text,
    )
    if not result:
        raise HTTPException(status_code=400, detail="no eligible feedback samples")
    return {"status": "success", "data": result}


@app.get("/api/platform/retraining-batches")
def get_platform_retraining_batches(
    limit: int = 100,
    status: Optional[str] = None,
    deps=Depends(require_token),
):
    return {"status": "success", "data": alert_manager.get_retraining_batches(limit=limit, status=status)}


@app.post("/api/platform/incidents/{incident_id}/refresh-suggestion")
def refresh_platform_incident_suggestion(incident_id: int, deps=Depends(require_token)):
    result = alert_manager.refresh_incident_suggestion(incident_id)
    if not result:
        raise HTTPException(status_code=404, detail="incident not found")
    return {"status": "success", "data": result}


@app.get("/api/platform/risk-engine/summary")
def get_risk_engine_summary(deps=Depends(require_token)):
    return {"status": "success", "data": alert_manager.get_risk_engine_summary()}


@app.post("/api/platform/risk-engine/run-overdue-scan")
def run_risk_engine_overdue_scan(deps=Depends(require_token)):
    result = alert_manager.run_overdue_incident_scan()
    return {"status": "success", "data": result}


@app.get("/api/platform/zone-profiles")
def get_platform_zone_profiles(deps=Depends(require_token)):
    return {"status": "success", "data": alert_manager.get_zone_profiles()}


@app.get("/api/platform/zone-responsibility-profiles")
def get_platform_zone_responsibility_profiles(deps=Depends(require_token)):
    return {"status": "success", "data": alert_manager.get_zone_responsibility_profiles()}


@app.post("/api/platform/zone-responsibility-profiles")
def upsert_platform_zone_responsibility_profile(req: ZoneResponsibilityProfileUpsertRequest, deps=Depends(require_token)):
    try:
        data = alert_manager.upsert_zone_responsibility_profile(req.model_dump())
        return {"status": "success", "data": data}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.get("/api/platform/risk-forecast")
def get_platform_risk_forecast(deps=Depends(require_token)):
    return {"status": "success", "data": alert_manager.get_risk_forecast()}


@app.get("/api/platform/patrol-tasks")
def get_platform_patrol_tasks(limit: int = 100, status: Optional[str] = None, deps=Depends(require_token)):
    return {"status": "success", "data": alert_manager.get_patrol_tasks(limit=limit, status=status)}


@app.post("/api/platform/patrol-tasks")
def create_platform_patrol_task(req: PatrolTaskCreateRequest, deps=Depends(require_token)):
    try:
        created = alert_manager.create_patrol_task(req.model_dump())
        return {"status": "success", "data": created}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.patch("/api/platform/patrol-tasks/{task_id}")
def update_platform_patrol_task(task_id: int, req: PatrolTaskUpdateRequest, deps=Depends(require_token)):
    ok = alert_manager.update_patrol_task(task_id, req.model_dump(exclude_none=True))
    if not ok:
        raise HTTPException(status_code=404, detail="patrol task update failed")
    return {"status": "success"}


@app.post("/api/platform/patrol-tasks/generate")
def generate_platform_patrol_tasks(deps=Depends(require_token)):
    return {"status": "success", "data": alert_manager.generate_patrol_tasks()}


@app.get("/api/platform/trajectory-records")
def get_platform_trajectory_records(limit: int = 100, incident_id: Optional[int] = None, deps=Depends(require_token)):
    return {"status": "success", "data": alert_manager.get_trajectory_records(limit=limit, incident_id=incident_id)}


@app.get("/api/platform/behavior-insights")
def get_platform_behavior_insights(deps=Depends(require_token)):
    return {"status": "success", "data": alert_manager.get_behavior_insights()}


@app.get("/api/platform/emergency-templates")
def get_platform_emergency_templates(deps=Depends(require_token)):
    return {"status": "success", "data": alert_manager.get_emergency_templates()}


@app.get("/api/platform/emergency-runs")
def get_platform_emergency_runs(limit: int = 100, status: Optional[str] = None, deps=Depends(require_token)):
    return {"status": "success", "data": alert_manager.get_emergency_runs(limit=limit, status=status)}


@app.patch("/api/platform/emergency-runs/{run_id}")
def update_platform_emergency_run(run_id: int, req: EmergencyRunUpdateRequest, deps=Depends(require_token)):
    ok = alert_manager.update_emergency_run(run_id, req.model_dump(exclude_none=True))
    if not ok:
        raise HTTPException(status_code=404, detail="emergency run update failed")
    return {"status": "success"}


@app.get("/api/platform/training-cards")
def get_platform_training_cards(limit: int = 100, status: Optional[str] = None, deps=Depends(require_token)):
    return {"status": "success", "data": alert_manager.get_training_cards(limit=limit, status=status)}


@app.patch("/api/platform/training-cards/{card_id}")
def update_platform_training_card(card_id: int, req: TrainingCardUpdateRequest, deps=Depends(require_token)):
    ok = alert_manager.update_training_card(card_id, req.model_dump(exclude_none=True))
    if not ok:
        raise HTTPException(status_code=404, detail="training card update failed")
    return {"status": "success"}


@app.post("/api/platform/incidents/{incident_id}/corrective-action")
def sync_platform_corrective_action(incident_id: int, deps=Depends(require_token)):
    result = alert_manager.ensure_corrective_action_for_incident(incident_id, use_llm=False)
    if not result:
        raise HTTPException(status_code=404, detail="incident not found")
    return {"status": "success", "data": result}


@app.get("/api/platform/corrective-actions")
def get_platform_corrective_actions(
    limit: int = 100,
    status: Optional[str] = None,
    priority: Optional[str] = None,
    deps=Depends(require_token),
):
    return {
        "status": "success",
        "data": alert_manager.get_corrective_actions(limit=limit, status=status, priority=priority),
    }


@app.get("/api/platform/corrective-actions/summary")
def get_platform_corrective_action_summary(deps=Depends(require_token)):
    return {"status": "success", "data": alert_manager.get_corrective_action_summary()}


@app.patch("/api/platform/corrective-actions/{action_id}")
def update_platform_corrective_action(
    action_id: int,
    req: CorrectiveActionUpdateRequest,
    deps=Depends(require_token),
):
    ok = alert_manager.update_corrective_action(action_id, req.model_dump(exclude_none=True))
    if not ok:
        raise HTTPException(status_code=404, detail="corrective action update failed")
    return {"status": "success"}


@app.post("/api/platform/incidents/{incident_id}/verification-review")
def sync_platform_verification_review(incident_id: int, deps=Depends(require_token)):
    result = alert_manager.ensure_verification_review_for_incident(incident_id)
    if not result:
        raise HTTPException(status_code=404, detail="incident not found")
    return {"status": "success", "data": result}


@app.get("/api/platform/verification-reviews")
def get_platform_verification_reviews(
    limit: int = 100,
    result: Optional[str] = None,
    deps=Depends(require_token),
):
    return {"status": "success", "data": alert_manager.get_verification_reviews(limit=limit, result=result)}


@app.patch("/api/platform/verification-reviews/{review_id}")
def update_platform_verification_review(
    review_id: int,
    req: VerificationReviewUpdateRequest,
    deps=Depends(require_token),
):
    ok = alert_manager.update_verification_review(review_id, req.model_dump(exclude_none=True))
    if not ok:
        raise HTTPException(status_code=404, detail="verification review update failed")
    return {"status": "success"}


@app.get("/api/platform/team-safety-scores")
def get_platform_team_safety_scores(deps=Depends(require_token)):
    return {"status": "success", "data": alert_manager.get_team_safety_scores()}


@app.post("/api/platform/team-safety-scores/snapshot")
def snapshot_platform_team_safety_scores(deps=Depends(require_token)):
    return {"status": "success", "data": alert_manager.snapshot_team_scores()}


@app.get("/api/platform/team-safety-scores/history")
def get_platform_team_safety_score_history(
    team_name: Optional[str] = None,
    limit: int = 30,
    deps=Depends(require_token),
):
    return {"status": "success", "data": alert_manager.get_team_score_history(team_name=team_name, limit=limit)}


@app.get("/api/platform/risk-heatmap")
def get_platform_risk_heatmap(
    zone_name: Optional[str] = None,
    window_hours: int = 24,
    grid_size: int = 6,
    deps=Depends(require_token),
):
    return {
        "status": "success",
        "data": alert_manager.get_risk_heatmap(zone_name=zone_name, window_hours=window_hours, grid_size=grid_size),
    }


@app.get("/api/platform/emergency-resources")
def get_platform_emergency_resources(status: Optional[str] = None, deps=Depends(require_token)):
    return {"status": "success", "data": alert_manager.get_emergency_resources(status=status)}


@app.post("/api/platform/incidents/{incident_id}/dispatch-recommendation")
def sync_platform_dispatch_recommendation(incident_id: int, deps=Depends(require_token)):
    result = alert_manager.recommend_dispatch_for_incident(incident_id)
    if not result:
        raise HTTPException(status_code=404, detail="incident not found or no resources available")
    return {"status": "success", "data": result}


@app.get("/api/platform/dispatch-recommendations")
def get_platform_dispatch_recommendations(
    limit: int = 100,
    status: Optional[str] = None,
    deps=Depends(require_token),
):
    return {"status": "success", "data": alert_manager.get_dispatch_recommendations(limit=limit, status=status)}


@app.patch("/api/platform/dispatch-recommendations/{recommendation_id}")
def update_platform_dispatch_recommendation(
    recommendation_id: int,
    req: DispatchRecommendationUpdateRequest,
    deps=Depends(require_token),
):
    ok = alert_manager.update_dispatch_recommendation(recommendation_id, req.model_dump(exclude_none=True))
    if not ok:
        raise HTTPException(status_code=404, detail="dispatch recommendation update failed")
    return {"status": "success"}


@app.get("/api/platform/risk-trend-anomalies")
def get_platform_risk_trend_anomalies(deps=Depends(require_token)):
    return {"status": "success", "data": alert_manager.get_risk_trend_anomalies()}


@app.post("/api/platform/cross-camera-clusters/run-scan")
def run_platform_cross_camera_scan(
    window_hours: int = 24,
    bucket_minutes: int = 10,
    deps=Depends(require_token),
):
    return {
        "status": "success",
        "data": alert_manager.run_cross_camera_scan(window_hours=window_hours, bucket_minutes=bucket_minutes),
    }


@app.get("/api/platform/cross-camera-clusters")
def get_platform_cross_camera_clusters(
    limit: int = 100,
    status: Optional[str] = None,
    deps=Depends(require_token),
):
    return {"status": "success", "data": alert_manager.get_cross_camera_clusters(limit=limit, status=status)}


@app.patch("/api/platform/cross-camera-clusters/{cluster_id}")
def update_platform_cross_camera_cluster(
    cluster_id: int,
    req: CrossCameraClusterUpdateRequest,
    deps=Depends(require_token),
):
    ok = alert_manager.update_cross_camera_cluster(cluster_id, req.model_dump(exclude_none=True))
    if not ok:
        raise HTTPException(status_code=404, detail="cross camera cluster update failed")
    return {"status": "success"}


@app.post("/api/platform/accountability-escalations/run-scan")
def run_platform_accountability_scan(deps=Depends(require_token)):
    return {"status": "success", "data": alert_manager.run_accountability_scan()}


@app.get("/api/platform/accountability-escalations")
def get_platform_accountability_escalations(
    limit: int = 100,
    status: Optional[str] = None,
    deps=Depends(require_token),
):
    return {"status": "success", "data": alert_manager.get_accountability_escalations(limit=limit, status=status)}


@app.patch("/api/platform/accountability-escalations/{escalation_id}")
def update_platform_accountability_escalation(
    escalation_id: int,
    req: AccountabilityEscalationUpdateRequest,
    deps=Depends(require_token),
):
    ok = alert_manager.update_accountability_escalation(escalation_id, req.model_dump(exclude_none=True))
    if not ok:
        raise HTTPException(status_code=404, detail="accountability escalation update failed")
    return {"status": "success"}


@app.get("/api/platform/audit-logs")
def get_platform_audit_logs(
    limit: int = 100,
    action_type: Optional[str] = None,
    deps=Depends(require_token),
):
    return {"status": "success", "data": alert_manager.get_audit_logs(limit=limit, action_type=action_type)}


@app.get("/api/platform/incidents/{incident_id}/timeline")
def get_platform_incident_timeline(incident_id: int, deps=Depends(require_token)):
    return {"status": "success", "data": alert_manager.get_incident_timeline(incident_id)}


@app.get("/api/platform/incidents/{incident_id}/accountability-chain")
def get_platform_incident_accountability_chain(incident_id: int, deps=Depends(require_token)):
    return {"status": "success", "data": alert_manager.get_incident_accountability_chain(incident_id)}


@app.get("/api/platform/defense")
def get_platform_defense(deps=Depends(require_token)):
    snapshot = alert_manager.get_defense_snapshot()
    model_info = AVAILABLE_MODELS.get(current_model_key, {})
    snapshot["model_info"] = {
        "key": current_model_key,
        "label": model_info.get("label", current_model_key),
        "path": model_info.get("path", ""),
        "cbam": bool(model_info.get("cbam")),
        "exists": os.path.exists(model_info.get("path", "")) if model_info.get("path") else False,
    }
    return {"status": "success", "data": snapshot}

class LoginRequest(BaseModel):
    username: str
    password: str

@app.post("/api/login")
def login(req: LoginRequest, request: Request):
    identifier = _login_identifier(request, req.username)
    rate_state = _get_login_rate_state(identifier)
    if rate_state["blocked"]:
        raise HTTPException(
            status_code=429,
            detail=f"登录失败次数过多，请 {rate_state['retry_after']} 秒后重试",
            headers={"Retry-After": str(rate_state["retry_after"])},
        )

    if _constant_time_equal(req.username, ADMIN_USERNAME) and _constant_time_equal(req.password, ADMIN_PASSWORD):
        _clear_login_failures(identifier)
        return {"status": "success", "token": API_TOKEN}

    rate_state = _record_login_failure(identifier)
    return {
        "status": "error",
        "message": "用户名或密码错误",
        "remaining_attempts": rate_state["remaining_attempts"],
    }

class SettingsRequest(BaseModel):
    email: str = ""
    wecom_webhook: str = ""
    wecom_mentions: str = ""
    wecom_corp_id: str = ""
    wecom_agent_id: str = ""
    wecom_app_secret: str = ""
    wecom_touser: str = ""
    wecom_callback_token: str = ""
    wecom_callback_aes_key: str = ""
    report_enabled: bool = False
    report_time: str = "09:00"
    report_days: int = Field(default=1, ge=1, le=30)
    conf_threshold: float = Field(default=0.3, ge=0.01, le=0.99)


def _persist_env_value(key: str, value: str):
    env_path = os.path.join(os.getcwd(), ".env")
    set_key(env_path, key, str(value), quote_mode="never")


def _read_callback_url():
    path = os.path.join(os.getcwd(), "wecom_callback_url.txt")
    if not os.path.exists(path):
        return ""
    try:
        with open(path, "r", encoding="utf-8") as file_obj:
            return file_obj.read().strip()
    except Exception:
        return ""


def _get_settings_snapshot():
    current_conf = 0.3
    if detector and hasattr(detector, "conf"):
        try:
            current_conf = float(detector.conf)
        except Exception:
            current_conf = 0.3
    else:
        try:
            current_conf = float(os.getenv("DETECTOR_CONF_THRESHOLD", "0.3"))
        except Exception:
            current_conf = 0.3

    return {
        "email": notifier.receiver_email or "",
        "wecom_webhook": notifier.wecom_webhook or "",
        "wecom_mentions": notifier.wecom_mentions or "",
        "wecom_corp_id": notifier.wecom_corp_id or "",
        "wecom_agent_id": notifier.wecom_agent_id or "",
        "wecom_app_secret": notifier.wecom_app_secret or "",
        "wecom_touser": notifier.wecom_touser or "",
        "wecom_callback_token": os.getenv("WECOM_CALLBACK_TOKEN", ""),
        "wecom_callback_aes_key": os.getenv("WECOM_CALLBACK_AES_KEY", ""),
        "report_enabled": os.getenv("WECOM_REPORT_ENABLED", "0").strip().lower() in {"1", "true", "yes", "on"},
        "report_time": os.getenv("WECOM_REPORT_TIME", "09:00"),
        "report_days": int(os.getenv("WECOM_REPORT_DAYS", "1") or 1),
        "conf_threshold": current_conf,
        "callback_url": _read_callback_url(),
    }

from core.notifier import notifier
@app.get("/api/settings")
def get_settings(deps=Depends(require_token)):
    return {"status": "success", "data": _get_settings_snapshot()}

@app.post("/api/settings")
def update_settings(req: SettingsRequest, deps=Depends(require_token)):
    global wecom_crypto
    notifier.set_runtime_config(
        email=req.email,
        wecom_webhook=req.wecom_webhook,
        wecom_mentions=req.wecom_mentions,
        wecom_corp_id=req.wecom_corp_id,
        wecom_agent_id=req.wecom_agent_id,
        wecom_app_secret=req.wecom_app_secret,
        wecom_touser=req.wecom_touser,
    )
    os.environ["WECOM_CALLBACK_TOKEN"] = req.wecom_callback_token.strip()
    os.environ["WECOM_CALLBACK_AES_KEY"] = req.wecom_callback_aes_key.strip()
    os.environ["WECOM_REPORT_ENABLED"] = "1" if req.report_enabled else "0"
    os.environ["WECOM_REPORT_TIME"] = req.report_time.strip() or "09:00"
    os.environ["WECOM_REPORT_DAYS"] = str(max(1, min(int(req.report_days), 30)))
    os.environ["DETECTOR_CONF_THRESHOLD"] = str(req.conf_threshold)
    if req.wecom_corp_id.strip():
        os.environ["WECOM_CORP_ID"] = req.wecom_corp_id.strip()
    _persist_env_value("EMAIL_RECEIVER", notifier.receiver_email or "")
    _persist_env_value("WECOM_WEBHOOK", notifier.wecom_webhook or "")
    _persist_env_value("WECOM_MENTIONED_MOBILES", notifier.wecom_mentions or "")
    _persist_env_value("WECOM_CORP_ID", notifier.wecom_corp_id or "")
    _persist_env_value("WECOM_AGENT_ID", notifier.wecom_agent_id or "")
    _persist_env_value("WECOM_APP_SECRET", notifier.wecom_app_secret or "")
    _persist_env_value("WECOM_TOUSER", notifier.wecom_touser or "")
    _persist_env_value("WECOM_CALLBACK_TOKEN", os.environ["WECOM_CALLBACK_TOKEN"])
    _persist_env_value("WECOM_CALLBACK_AES_KEY", os.environ["WECOM_CALLBACK_AES_KEY"])
    _persist_env_value("WECOM_REPORT_ENABLED", os.environ["WECOM_REPORT_ENABLED"])
    _persist_env_value("WECOM_REPORT_TIME", os.environ["WECOM_REPORT_TIME"])
    _persist_env_value("WECOM_REPORT_DAYS", os.environ["WECOM_REPORT_DAYS"])
    _persist_env_value("DETECTOR_CONF_THRESHOLD", os.environ["DETECTOR_CONF_THRESHOLD"])
    wecom_crypto = build_wecom_crypto_from_env()
    if 0.01 <= req.conf_threshold <= 0.99:
        if detector:
            detector.conf = req.conf_threshold
        if camera_manager:
            for runtime in camera_manager.list_runtime_statuses():
                det = camera_manager.get_detector(runtime.get("device_code") or "")
                if det:
                    det.conf = req.conf_threshold
    return {"status": "success", "message": "settings updated"}

# 鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€
# 妯″瀷鍒囨崲锛氬垪鍑哄彲鐢ㄦā鍨?+ 鐑浛鎹?# 鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€
def _first_existing_model(paths: list[str]) -> str:
    for path in paths:
        if path and os.path.exists(path):
            return path
    return paths[0]


DEFAULT_WORKSHOP_MODEL_PATH = os.getenv("WORKSHOP_MODEL_PATH", "runs/detect/workshop_safety_model6/weights/best.pt")
FALLBACK_MODEL_PATH = _first_existing_model([
    DEFAULT_WORKSHOP_MODEL_PATH,
    "yolo26n.pt",
    "yolov8n.pt",
])

AVAILABLE_MODELS = {
    "original": {
        "label": "生产检测模型",
        "path": FALLBACK_MODEL_PATH,
        "cbam":  False,
    },
    "improved": {
        "label": "改进模型（P2 小目标头 + CBAM 注意力）",
        "path": os.getenv("IMPROVED_MODEL_PATH", "runs/detect/workshop_safety_v3_p2cbam/weights/best.pt"),
        "cbam":  True,
    },
}
current_model_key = os.getenv("MODEL_KEY", "original")


def _current_model_path() -> str:
    return AVAILABLE_MODELS.get(current_model_key, {}).get("path", FALLBACK_MODEL_PATH)


def _ensure_camera_manager():
    global camera_manager
    if camera_manager is None:
        camera_manager = MultiCameraManager(default_model_path=_current_model_path())
    else:
        camera_manager.update_model_path(_current_model_path())
    return camera_manager


def _ensure_default_camera():
    return None


def _get_primary_detector():
    global detector
    manager = _ensure_camera_manager()
    running = [item for item in manager.list_runtime_statuses() if item.get("status") == "running"]
    if not running:
        detector = None
        return None
    running.sort(key=lambda item: item.get("started_at") or "", reverse=True)
    primary_code = running[0].get("device_code") or ""
    detector = manager.get_detector(primary_code)
    return detector


def _get_device_or_404(device_id: int) -> dict:
    device = alert_manager.get_device_by_id(device_id)
    if not device:
        raise HTTPException(status_code=404, detail="device not found")
    return device
@app.get("/api/models")
def list_models(deps=Depends(require_token)):
    import os
    result = []
    for key, info in AVAILABLE_MODELS.items():
        result.append({
            "key": key,
            "label": info["label"],
            "exists": os.path.exists(info["path"]),
            "current": key == current_model_key,
        })
    return {"status": "success", "data": result}


class SwitchModelRequest(BaseModel):
    model_key: str


def _activate_model_key(target_model_key: str):
    global detector, current_model_key
    if target_model_key not in AVAILABLE_MODELS:
        raise ValueError(f"unknown model: {target_model_key}")
    info = AVAILABLE_MODELS[target_model_key]
    if not os.path.exists(info["path"]):
        raise FileNotFoundError(info["path"])
    previous_model_key = current_model_key
    manager = _ensure_camera_manager()
    with _detector_lock:
        running_statuses = manager.list_runtime_statuses()
        current_model_key = target_model_key
        manager.update_model_path(info["path"])
        for runtime in running_statuses:
            if runtime.get("status") != "running":
                continue
            device_code = runtime.get("device_code") or ""
            source = str(runtime.get("source") or "").strip()
            if not source:
                continue
            zone_name = runtime.get("zone_name") or ""
            manager.start_device(
                device_code=device_code,
                source=source,
                model_path=info["path"],
                zone_name=zone_name,
                restart=True,
                conf=float(os.getenv("DETECTOR_CONF_THRESHOLD", "0.3")),
            )
        globals()["detector"] = _get_primary_detector()
    alert_manager.set_active_model_version(target_model_key)
    return previous_model_key, info


@app.post("/api/switch-model")
def switch_model(req: SwitchModelRequest, deps=Depends(require_token)):
    try:
        previous_model_key, info = _activate_model_key(req.model_key)
        alert_manager.record_model_rollout_event(
            target_model_key=req.model_key,
            previous_model_key=previous_model_key,
            rollout_type="full",
            traffic_ratio=100,
            status="executed",
            operator_name="switch-model",
            note_text="Legacy switch-model endpoint",
        )
        return {"status": "success", "message": f"switched to {info['label']}"}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

# 鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€
# 绂荤嚎妫€娴嬶細涓婁紶鍥剧墖鎴栬棰戯紝杩斿洖鏍囨敞鍚庣殑鏂囦欢
# 鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€
IMAGE_EXTS = {'.jpg', '.jpeg', '.png', '.bmp', '.webp'}
VIDEO_EXTS = {'.mp4', '.avi', '.mov', '.mkv'}


def _remove_quietly(path: str):
    try:
        if path and os.path.exists(path):
            os.remove(path)
    except Exception:
        pass


def _save_upload_with_limit(upload: UploadFile, output_path: str) -> int:
    total = 0
    chunk_size = 1024 * 1024
    with open(output_path, "wb") as buffer:
        while True:
            chunk = upload.file.read(chunk_size)
            if not chunk:
                break
            total += len(chunk)
            if total > MAX_UPLOAD_BYTES:
                buffer.close()
                _remove_quietly(output_path)
                raise HTTPException(status_code=413, detail=f"文件过大，最大允许 {MAX_UPLOAD_MB} MB")
            buffer.write(chunk)
    if total == 0:
        _remove_quietly(output_path)
        raise HTTPException(status_code=400, detail="上传文件为空")
    return total


def _summarize_yolo_results(results) -> dict[str, int]:
    boxes = getattr(results, "boxes", None)
    class_values = getattr(boxes, "cls", None) if boxes is not None else None
    if class_values is None:
        return {}
    if hasattr(class_values, "cpu"):
        class_values = class_values.cpu()
    if hasattr(class_values, "tolist"):
        class_values = class_values.tolist()
    names = getattr(results, "names", {}) or {}
    counts: dict[str, int] = {}
    for raw_class_id in class_values or []:
        class_id = int(raw_class_id)
        label = str(names.get(class_id) or names.get(str(class_id)) or class_id)
        counts[label] = counts.get(label, 0) + 1
    return counts


def _merge_class_counts(target: dict[str, int], current: dict[str, int]):
    for label, count in current.items():
        target[label] = target.get(label, 0) + int(count)


def _format_class_counts(class_counts: dict[str, int]) -> list[dict[str, int | str]]:
    return [
        {"label": label, "count": count}
        for label, count in sorted(class_counts.items(), key=lambda item: item[1], reverse=True)
    ]


@app.post("/api/upload")
def upload_detect(file: UploadFile = File(...), deps=Depends(require_token)):
    """
    鎺ユ敹涓婁紶鐨勫浘鐗囨垨瑙嗛鏂囦欢锛屼娇鐢ㄧ嫭绔嬬殑 YOLO 妯″瀷杩涜妫€娴嬶紙闃叉闃诲浜嬩欢寰幆鍜屽苟鍙戝啿绐侊級锛?    杩斿洖鏍囨敞浜嗚竟鐣屾鐨勮緭鍑烘枃浠?URL銆?    """
    ext = os.path.splitext(file.filename or "")[1].lower()
    if ext not in IMAGE_EXTS | VIDEO_EXTS:
        raise HTTPException(status_code=400, detail=f"不支持的文件格式: {ext or 'unknown'}")

    model_path = AVAILABLE_MODELS[current_model_key]["path"]
    if not os.path.exists(model_path):
        raise HTTPException(status_code=503, detail=f"当前模型文件不存在: {model_path}")

    uid = uuid.uuid4().hex
    input_path = f"uploads/{uid}{ext}"

    file_size = _save_upload_with_limit(file, input_path)

    try:
        from ultralytics import YOLO
        local_model = YOLO(model_path)
        conf_threshold = _current_conf_threshold()
        started_at = time.time()
        model_info = AVAILABLE_MODELS.get(current_model_key, {})

        if ext in IMAGE_EXTS:
            # 鈹€鈹€ 鍥剧墖妫€娴?鈹€鈹€
            output_path = f"outputs/{uid}_result{ext}"
            results = local_model.predict(input_path, conf=conf_threshold, verbose=False)[0]
            annotated = results.plot()
            cv2.imwrite(output_path, annotated)
            height, width = annotated.shape[:2]
            class_counts = _summarize_yolo_results(results)
            return {
                "status": "success",
                "type": "image",
                "output_url": f"/outputs/{uid}_result{ext}",
                "detections": len(results.boxes),
                "summary": {
                    "source_name": file.filename or "",
                    "file_size_bytes": file_size,
                    "model_key": current_model_key,
                    "model_label": model_info.get("label", current_model_key),
                    "conf_threshold": conf_threshold,
                    "width": width,
                    "height": height,
                    "class_counts": _format_class_counts(class_counts),
                    "processing_seconds": round(time.time() - started_at, 2),
                },
            }

        elif ext in VIDEO_EXTS:
            # 鈹€鈹€ 瑙嗛妫€娴嬶紙閫愬抚鎺ㄧ悊锛夆攢鈹€
            output_path = f"outputs/{uid}_result.mp4"
            cap = cv2.VideoCapture(input_path)
            if not cap.isOpened():
                raise HTTPException(status_code=400, detail="无法读取上传的视频文件")
            fps = cap.get(cv2.CAP_PROP_FPS) or 25
            w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
            h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
            if w <= 0 or h <= 0:
                cap.release()
                raise HTTPException(status_code=400, detail="视频尺寸无效，无法检测")
            fourcc = cv2.VideoWriter_fourcc(*'mp4v')
            out = cv2.VideoWriter(output_path, fourcc, fps, (w, h))

            total_detections = 0
            frame_count = 0
            class_counts: dict[str, int] = {}
            while True:
                ret, frame = cap.read()
                if not ret:
                    break
                if frame_count >= MAX_VIDEO_FRAMES:
                    break
                frame_count += 1
                results = local_model.predict(frame, conf=conf_threshold, verbose=False)[0]
                total_detections += len(results.boxes)
                _merge_class_counts(class_counts, _summarize_yolo_results(results))
                annotated = results.plot()
                out.write(annotated)

            cap.release()
            out.release()
            if frame_count == 0:
                _remove_quietly(output_path)
                raise HTTPException(status_code=400, detail="视频没有可读取帧")
            return {
                "status": "success",
                "type": "video",
                "output_url": f"/outputs/{uid}_result.mp4",
                "frames": frame_count,
                "detections": total_detections,
                "truncated": frame_count >= MAX_VIDEO_FRAMES,
                "summary": {
                    "source_name": file.filename or "",
                    "file_size_bytes": file_size,
                    "model_key": current_model_key,
                    "model_label": model_info.get("label", current_model_key),
                    "conf_threshold": conf_threshold,
                    "width": w,
                    "height": h,
                    "fps": round(float(fps), 2),
                    "processed_seconds": round(frame_count / float(fps or 25), 2),
                    "class_counts": _format_class_counts(class_counts),
                    "processing_seconds": round(time.time() - started_at, 2),
                },
            }

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# 鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€
# CSV 瀵煎嚭锛氬皢鎵€鏈夎繚瑙勮褰曞鍑轰负鍙笅杞芥枃浠?# 鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€
@app.get("/api/export-alerts")
def export_alerts(deps=Depends(require_token)):
    """灏嗘暟鎹簱涓墍鏈夊憡璀﹁褰曞鍑轰负 CSV 鏂囦欢"""
    alerts = alert_manager.get_alerts(limit=10000)

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["搴忓彿", "鏃堕棿", "杩濊绫诲瀷鎻忚堪", "鎴浘璺緞"])

    for i, a in enumerate(alerts, 1):
        writer.writerow([
            i,
            a.get("timestamp", ""),
            a.get("description", ""),
            a.get("image_path", "")
        ])

    csv_bytes = output.getvalue().encode("utf-8-sig")  # utf-8-sig 璁?Excel 姝ｇ‘鏄剧ず涓枃
    from fastapi.responses import Response
    return Response(
        content=csv_bytes,
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=violations_export.csv"}
    )

# 鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€
# AI 鍔╂墜锛氳嚜鐒惰瑷€鏌ヨ + 鑷姩鎶ュ憡鐢熸垚
# 鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€
from core.ai_assistant import natural_language_query, generate_report, stream_report_text, stream_query_events, save_ai_chat_log, get_ai_chat_logs, clear_ai_chat_logs, delete_ai_chat_log, save_ai_message, get_session_messages, get_sessions, delete_ai_session
from core.llm_utils import is_llm_available
from core.redis_rag import redis_rag
from core.mcp_client import mcp_client
from core.agent_service import run_agent

class AIQueryRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    session_id: str | None = None

class AIReportRequest(BaseModel):
    days: int = Field(default=7, ge=1, le=30)
    session_id: str | None = None

class RAGDocument(BaseModel):
    id: str
    text: str
    metadata: dict = Field(default_factory=dict)

class RAGIndexRequest(BaseModel):
    docs: List[RAGDocument]

class RAGSearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=1000)
    top_k: int = Field(default=5, ge=1, le=20)

class MCPCallRequest(BaseModel):
    name: str
    arguments: dict = Field(default_factory=dict)

class AgentRunRequest(BaseModel):
    task: str = Field(min_length=1, max_length=3000)
    session_id: str | None = None
    use_rag: bool = True
    use_sql: bool = True
    mcp_tool: str | None = None
    mcp_args: dict = Field(default_factory=dict)

class AIEmailRequest(BaseModel):
    subject: str
    body: str

class AIReportEmailRequest(BaseModel):
    days: int = Field(default=7, ge=1, le=30)
    session_id: str | None = None

class AIWeComRequest(BaseModel):
    title: str
    body: str


def _readiness_check(category: str, key: str, label: str, status: str, detail: str, action: str = "", blocking: bool = False):
    return {
        "category": category,
        "key": key,
        "label": label,
        "status": status,
        "detail": detail,
        "action": action,
        "blocking": blocking,
    }


def _storage_check(path: str, label: str):
    abs_path = os.path.abspath(path)
    exists = os.path.isdir(abs_path)
    writable = exists and os.access(abs_path, os.W_OK)
    try:
        usage = shutil.disk_usage(abs_path if exists else os.getcwd())
        free_gb = round(usage.free / 1024 / 1024 / 1024, 2)
    except Exception:
        free_gb = 0
    status = "ok" if exists and writable and free_gb >= 1 else "error"
    detail = f"{abs_path} | free {free_gb} GB"
    action = "" if status == "ok" else "确认目录存在、可写，并至少保留 1GB 可用空间"
    return _readiness_check("storage", path, label, status, detail, action, status == "error")


def _credential_is_strong(value: str, insecure_values: set[str], min_length: int = 16) -> bool:
    normalized = (value or "").strip()
    return len(normalized) >= min_length and normalized not in insecure_values


def _build_system_readiness() -> dict:
    checks = []
    actions = []
    operational = alert_manager.get_operational_health()
    database_status = "ok" if operational.get("database", {}).get("status") == "up" else "error"
    checks.append(
        _readiness_check(
            "core",
            "database",
            "数据库连接",
            database_status,
            operational.get("database", {}).get("name") or os.getenv("DB_NAME", ""),
            "检查 MySQL 服务、账号密码和库名配置",
            database_status == "error",
        )
    )

    model_path = _current_model_path()
    model_exists = os.path.exists(model_path)
    checks.append(
        _readiness_check(
            "core",
            "model",
            "检测模型",
            "ok" if model_exists else "error",
            model_path,
            "确认模型权重路径存在，或在 .env 中配置 WORKSHOP_MODEL_PATH",
            not model_exists,
        )
    )

    for folder, label in (
        ("alerts", "告警证据目录"),
        ("uploads", "上传缓存目录"),
        ("outputs", "检测输出目录"),
        ("static", "前端静态目录"),
    ):
        checks.append(_storage_check(folder, label))

    api_token_ok = _credential_is_strong(API_TOKEN, {DEFAULT_API_TOKEN, "change_me_to_a_strong_random_string"}, 24)
    checks.append(
        _readiness_check(
            "security",
            "api_token",
            "API Token",
            "ok" if api_token_ok else "error",
            "已配置" if api_token_ok else "仍为默认值或强度不足",
            "上线前在 .env 中写入 24 位以上随机 API_TOKEN",
            not api_token_ok,
        )
    )

    admin_password_ok = _credential_is_strong(ADMIN_PASSWORD, {DEFAULT_ADMIN_PASSWORD, "admin", "password"}, 12)
    checks.append(
        _readiness_check(
            "security",
            "admin_password",
            "管理员密码",
            "ok" if admin_password_ok else "error",
            "已配置" if admin_password_ok else "仍为默认值或强度不足",
            "上线前在 .env 中写入 12 位以上复杂 ADMIN_PASSWORD",
            not admin_password_ok,
        )
    )

    is_production = APP_ENV in {"production", "prod"}
    checks.append(
        _readiness_check(
            "security",
            "app_env",
            "运行环境",
            "ok" if is_production else "warn",
            APP_ENV,
            "正式部署时将 APP_ENV 设置为 production",
            False,
        )
    )
    checks.append(
        _readiness_check(
            "security",
            "login_rate_limit",
            "登录限流",
            "ok" if LOGIN_MAX_ATTEMPTS > 0 and LOGIN_WINDOW_SECONDS >= 60 else "warn",
            f"{LOGIN_MAX_ATTEMPTS} 次 / {LOGIN_WINDOW_SECONDS} 秒",
            "建议保留登录限流，生产环境不要设置过大的尝试次数",
            False,
        )
    )

    checks.append(
        _readiness_check(
            "ai",
            "llm",
            "大模型服务",
            "ok" if is_llm_available() else "warn",
            os.getenv("AGENT_MODEL", "gpt-4o-mini"),
            "配置 OPENAI_API_KEY 或兼容网关后启用 AI 问答和报告",
            False,
        )
    )
    checks.append(
        _readiness_check(
            "ai",
            "rag",
            "知识库检索",
            "ok" if redis_rag.is_available() else "warn",
            "Redis 可用" if redis_rag.is_available() else "Redis 未连接",
            "配置 REDIS_URL 后启用知识库检索",
            False,
        )
    )
    checks.append(
        _readiness_check(
            "integration",
            "notify",
            "通知通道",
            "ok" if notifier.is_email_configured() or notifier.is_wecom_configured() else "warn",
            f"email={notifier.is_email_configured()} wecom={notifier.is_wecom_configured()}",
            "至少配置邮箱或企业微信，保证告警和报告可送达",
            False,
        )
    )

    try:
        runtime_statuses = _ensure_camera_manager().list_runtime_statuses()
    except Exception:
        runtime_statuses = []
    running_devices = [item for item in runtime_statuses if item.get("status") == "running"]
    checks.append(
        _readiness_check(
            "video",
            "runtime",
            "视频运行实例",
            "ok" if running_devices else "warn",
            f"{len(running_devices)} running / {len(runtime_statuses)} total",
            "接入真实摄像头后，在设备中心启动检测实例",
            False,
        )
    )

    table_counts = operational.get("table_counts") or {}
    checks.append(
        _readiness_check(
            "data",
            "baseline",
            "基础数据",
            "ok" if int(table_counts.get("devices") or 0) > 0 and int(table_counts.get("rules") or 0) > 0 else "warn",
            f"devices={table_counts.get('devices', 0)} rules={table_counts.get('rules', 0)} alerts={table_counts.get('alerts', 0)}",
            "上线前录入真实设备、规则，并完成至少一次检测链路验证",
            False,
        )
    )

    for item in checks:
        if item["status"] != "ok" and item.get("action"):
            actions.append(
                {
                    "label": item["label"],
                    "status": item["status"],
                    "blocking": item["blocking"],
                    "action": item["action"],
                }
            )

    error_count = sum(1 for item in checks if item["status"] == "error")
    warning_count = sum(1 for item in checks if item["status"] == "warn")
    blocking_count = sum(1 for item in checks if item.get("blocking"))
    runtime_ready = database_status == "ok" and model_exists
    production_ready = blocking_count == 0
    return {
        "overall_status": "ready" if production_ready else "blocked",
        "runtime_ready": runtime_ready,
        "production_ready": production_ready,
        "environment": APP_ENV,
        "updated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "summary": {
            "total": len(checks),
            "ok": sum(1 for item in checks if item["status"] == "ok"),
            "warn": warning_count,
            "error": error_count,
            "blocking": blocking_count,
        },
        "limits": {
            "max_upload_mb": MAX_UPLOAD_MB,
            "max_video_frames": MAX_VIDEO_FRAMES,
            "conf_threshold": _current_conf_threshold(),
            "login_max_attempts": LOGIN_MAX_ATTEMPTS,
            "login_window_seconds": LOGIN_WINDOW_SECONDS,
        },
        "checks": checks,
        "actions": actions,
        "table_counts": table_counts,
    }


@app.get("/api/ai/status", dependencies=[Depends(require_token)])
def ai_status():
    sessions = get_sessions(10)
    return {
        "status": "success",
        "data": {
            "llm_available": is_llm_available(),
            "agent_model": os.getenv("AGENT_MODEL", "gpt-4o-mini"),
            "query_model": os.getenv("QUERY_INTENT_MODEL", "deepseek-v3.2"),
            "rag_available": redis_rag.is_available(),
            "mcp_configured": mcp_client.configured(),
            "email_configured": notifier.is_email_configured(),
            "wecom_configured": notifier.is_wecom_configured(),
            "recent_sessions": len(sessions),
        },
    }


@app.get("/api/system/readiness", dependencies=[Depends(require_token)])
def system_readiness():
    return {"status": "success", "data": _build_system_readiness()}


@app.post("/api/ai/query", dependencies=[Depends(require_token)])
def ai_query(req: AIQueryRequest):
    """鑷劧璇█ 鈫?缁撴瀯鍖栨剰鍥?鈫?鐧藉悕鍗?SQL 鈫?杩斿洖缁撴灉"""
    result = natural_language_query(req.question, session_id=req.session_id)
    return {"status": "success", "data": result}

@app.post("/api/ai/report", dependencies=[Depends(require_token)])
def ai_report(req: AIReportRequest):
    """鑱氬悎缁熻鏁版嵁 鈫?AI 鐢熸垚涓枃鍒嗘瀽鎶ュ憡"""
    result = generate_report(date_range_days=req.days)
    if req.session_id and result.get("report"):
        save_ai_message(req.session_id, "user", "生成报告")
        save_ai_message(req.session_id, "assistant", result.get("report", ""))
    return {"status": "success", "data": result}

@app.get("/api/ai/sessions", dependencies=[Depends(require_token)])
def ai_sessions(limit: int = 20):
    """鑾峰彇浼氳瘽鍒楄〃"""
    return {"status": "success", "data": get_sessions(limit)}

@app.get("/api/ai/sessions/{session_id}/messages", dependencies=[Depends(require_token)])
def ai_session_messages(session_id: str, limit: int = 30):
    """鑾峰彇鏌愪細璇濈殑娑堟伅鍒楄〃"""
    return {"status": "success", "data": get_session_messages(session_id, limit)}

@app.delete("/api/ai/sessions/{session_id}", dependencies=[Depends(require_token)])
def ai_session_delete(session_id: str):
    """Delete one AI conversation and its derived memory state."""
    if not session_id or len(session_id) > 64:
        raise HTTPException(status_code=400, detail="invalid session id")
    delete_ai_session(session_id)
    return {"status": "success"}

@app.get("/api/ai/logs", dependencies=[Depends(require_token)])
def ai_logs(limit: int = 50):
    """鑾峰彇 AI 鑱婂ぉ鍘嗗彶璁板綍"""
    return {"status": "success", "data": get_ai_chat_logs(limit)}

@app.delete("/api/ai/logs", dependencies=[Depends(require_token)])
def ai_logs_clear():
    """娓呯┖ AI 鑱婂ぉ鍘嗗彶璁板綍"""
    ok = clear_ai_chat_logs()
    if not ok:
        raise HTTPException(status_code=500, detail="清空失败")
    return {"status": "success"}

@app.delete("/api/ai/logs/{log_id}", dependencies=[Depends(require_token)])
def ai_log_delete(log_id: int):
    """鍒犻櫎鍗曟潯 AI 鑱婂ぉ璁板綍"""
    ok = delete_ai_chat_log(log_id)
    if not ok:
        raise HTTPException(status_code=404, detail="记录不存在或删除失败")
    return {"status": "success"}

def _sse(data: dict) -> str:
    return f"data: {json.dumps(data, ensure_ascii=False)}\n\n"

@app.post("/api/ai/query/stream", dependencies=[Depends(require_token)])
def ai_query_stream(req: AIQueryRequest):
    """Stream AI query output via SSE."""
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
    """Stream AI report output via SSE."""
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
        raise HTTPException(status_code=400, detail="email is not configured")
    subject = (req.subject or "").strip()[:200]
    body = (req.body or "").strip()
    if not subject or not body:
        raise HTTPException(status_code=400, detail="subject and body are required")
    notifier.send_text(subject, body)
    return {"status": "success", "data": {"receiver": notifier.receiver_email, "subject": subject}}

@app.post("/api/ai/report/email", dependencies=[Depends(require_token)])
def ai_report_email(req: AIReportEmailRequest):
    if not notifier.is_configured():
        raise HTTPException(status_code=400, detail="email is not configured")
    result = generate_report(date_range_days=req.days)
    if result.get("error"):
        raise HTTPException(status_code=500, detail=result["error"])
    report_text = str(result.get("report") or "").strip()
    if not report_text:
        raise HTTPException(status_code=500, detail="AI report is empty")
    subject = f"[Workshop Safety AI] last {req.days} days report"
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

@app.post("/api/ai/wecom/send", dependencies=[Depends(require_token)])
def ai_wecom_send(req: AIWeComRequest):
    if not notifier.is_wecom_configured():
        raise HTTPException(status_code=400, detail="wecom webhook is not configured")
    title = (req.title or "").strip()[:200]
    body = (req.body or "").strip()
    if not title or not body:
        raise HTTPException(status_code=400, detail="title and body are required")
    notifier.send_wecom(title, body)
    return {"status": "success", "data": {"channel": "wecom", "title": title}}

@app.post("/api/ai/report/wecom", dependencies=[Depends(require_token)])
def ai_report_wecom(req: AIReportEmailRequest):
    if not notifier.is_wecom_configured():
        raise HTTPException(status_code=400, detail="wecom webhook is not configured")
    result = generate_report(date_range_days=req.days)
    if result.get("error"):
        raise HTTPException(status_code=500, detail=result["error"])
    report_text = str(result.get("report") or "").strip()
    if not report_text:
        raise HTTPException(status_code=500, detail="AI report is empty")
    title = f"Workshop Safety AI report: last {req.days} days"
    notifier.send_wecom(title, report_text)
    if req.session_id:
        save_ai_message(req.session_id, "user", "发送报告到企业微信")
        save_ai_message(req.session_id, "assistant", report_text)
    return {
        "status": "success",
        "data": {
            "channel": "wecom",
            "title": title,
            "report": report_text,
        },
    }

@app.post("/api/wecom/test", dependencies=[Depends(require_token)])
def wecom_test():
    if not notifier.is_wecom_configured():
        raise HTTPException(status_code=400, detail="wecom webhook is not configured")
    notifier.send_wecom(
        "WeCom channel test",
        "WeCom robot is connected to the workshop safety platform.\nSubsequent alerts, AI reports, and key incident messages can be delivered here.",
    )
    return {"status": "success", "message": "wecom test message sent"}

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
