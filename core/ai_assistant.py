"""
AI 助手核心模块
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
功能：
  1. 自然语言 → 意图识别（结构化 JSON）→ 白名单 SQL 模板执行
  2. 统计数据 → AI 生成中文分析报告
API :  OpenAI Responses API (openai>=1.0)
Key :  从环境变量 OPENAI_API_KEY 读取
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
"""
import os
import json
import datetime
import pymysql
from dotenv import load_dotenv

load_dotenv()

# ── 动态导入 openai（未安装时给出友好提示）──────────────────────────
try:
    from openai import OpenAI
    _openai_available = True
except ImportError:
    _openai_available = False

# ── 白名单 SQL 模板（AI 只能选择意图，不能自由拼 SQL）──────────────
SQL_TEMPLATES = {
    "top_violation": """
        SELECT violation_type, COUNT(*) AS cnt
        FROM alerts
        WHERE timestamp >= %(start_date)s AND timestamp < %(end_date)s
        GROUP BY violation_type
        ORDER BY cnt DESC
        LIMIT %(limit)s
    """,
    "daily_trend": """
        SELECT DATE(timestamp) AS day, COUNT(*) AS count
        FROM alerts
        WHERE timestamp >= %(start_date)s AND timestamp < %(end_date)s
        GROUP BY DATE(timestamp)
        ORDER BY day
    """,
    "count_by_type": """
        SELECT violation_type, COUNT(*) AS cnt
        FROM alerts
        WHERE timestamp >= %(start_date)s AND timestamp < %(end_date)s
        GROUP BY violation_type
    """,
    "recent_alerts": """
        SELECT id, timestamp, violation_type, description
        FROM alerts
        ORDER BY id DESC
        LIMIT %(limit)s
    """,
    "total_count": """
        SELECT COUNT(*) AS total FROM alerts
        WHERE timestamp >= %(start_date)s AND timestamp < %(end_date)s
    """,
}

# ── 意图识别的 JSON Schema（结构化输出保证合规）──────────────────────
INTENT_SCHEMA = {
    "type": "object",
    "properties": {
        "intent": {
            "type": "string",
            "enum": list(SQL_TEMPLATES.keys()),
            "description": "要执行的查询意图"
        },
        "start_date": {
            "type": "string",
            "description": "查询起始日期，格式 YYYY-MM-DD，默认 7 天前"
        },
        "end_date": {
            "type": "string",
            "description": "查询截止日期，格式 YYYY-MM-DD，默认明天"
        },
        "limit": {
            "type": "integer",
            "description": "最多返回条数，默认 10"
        },
        "answer": {
            "type": "string",
            "description": "若问题可直接回答（不需要 SQL 查询），请在此字段给出简短回答，intent 可选任意值"
        }
    },
    "required": ["intent"]
}

def _get_db_conn():
    return pymysql.connect(
        host=os.getenv("DB_HOST", "localhost"),
        user=os.getenv("DB_USER", "root"),
        password=os.getenv("DB_PASSWORD", "123456"),
        database=os.getenv("DB_NAME", "workshop_safety_db"),
        cursorclass=pymysql.cursors.DictCursor
    )

def _default_dates():
    today = datetime.date.today()
    return {
        "start_date": str(today - datetime.timedelta(days=7)),
        "end_date":   str(today + datetime.timedelta(days=1)),
        "limit": 10,
    }

def _execute_intent(intent_json: dict) -> list:
    """根据 AI 返回的结构化意图，执行对应 SQL 模板"""
    intent = intent_json.get("intent", "recent_alerts")
    defaults = _default_dates()
    params = {
        "start_date": intent_json.get("start_date") or defaults["start_date"],
        "end_date":   intent_json.get("end_date")   or defaults["end_date"],
        "limit":      intent_json.get("limit")      or defaults["limit"],
    }
    sql = SQL_TEMPLATES.get(intent, SQL_TEMPLATES["recent_alerts"])
    try:
        conn = _get_db_conn()
        with conn.cursor() as cur:
            cur.execute(sql, params)
            rows = cur.fetchall()
        conn.close()
        # 序列化 date/datetime 对象
        result = []
        for r in rows:
            row = {}
            for k, v in r.items():
                row[k] = v.isoformat() if hasattr(v, 'isoformat') else v
            result.append(row)
        return result
    except Exception as e:
        return [{"error": str(e)}]

def _summarize_intent(intent_json: dict, rows: list) -> str:
    intent = intent_json.get("intent", "")
    defaults = _default_dates()
    start_date = intent_json.get("start_date") or defaults["start_date"]
    end_date = intent_json.get("end_date") or defaults["end_date"]
    limit = intent_json.get("limit") or defaults["limit"]

    if not rows:
        return f"{start_date} 至 {end_date} 期间暂无相关记录。"

    if rows and isinstance(rows[0], dict) and rows[0].get("error"):
        return f"查询失败：{rows[0].get('error')}"

    if intent == "top_violation":
        top = rows[0]
        vt = top.get("violation_type", "unknown")
        cnt = top.get("cnt", 0)
        return f"{start_date} 至 {end_date} 期间，违规最多的是 {vt}，共 {cnt} 次（取前 {limit} 条）。"

    if intent == "count_by_type":
        total = sum(r.get("cnt", 0) for r in rows)
        top = rows[0]
        return f"{start_date} 至 {end_date} 共 {total} 次违规，最多的是 {top.get('violation_type','unknown')}（{top.get('cnt',0)} 次）。"

    if intent == "daily_trend":
        counts = [r.get("count", 0) for r in rows]
        peak = max(counts) if counts else 0
        return f"{start_date} 至 {end_date} 共 {len(rows)} 天有记录，单日最高 {peak} 次。"

    if intent == "recent_alerts":
        return f"以下是最新 {limit} 条违规记录。"

    if intent == "total_count":
        total = rows[0].get("total", 0) if rows else 0
        return f"{start_date} 至 {end_date} 期间总告警 {total} 次。"

    return f"{start_date} 至 {end_date} 的查询结果如下。"

def _ensure_ai_chat_table():
    conn = _get_db_conn()
    with conn.cursor() as cur:
        cur.execute('''
            CREATE TABLE IF NOT EXISTS ai_chat_logs (
                id INT AUTO_INCREMENT PRIMARY KEY,
                ts DATETIME NOT NULL,
                question TEXT,
                answer TEXT,
                intent VARCHAR(50),
                rows_json JSON,
                mode VARCHAR(20)
            )
        ''')
    conn.commit()
    conn.close()

def _ensure_ai_session_table():
    conn = _get_db_conn()
    with conn.cursor() as cur:
        cur.execute('''
            CREATE TABLE IF NOT EXISTS ai_chat_messages (
                id INT AUTO_INCREMENT PRIMARY KEY,
                session_id VARCHAR(64) NOT NULL,
                role VARCHAR(10) NOT NULL,
                content TEXT,
                ts DATETIME NOT NULL,
                INDEX idx_session_time (session_id, ts)
            )
        ''')
    conn.commit()
    conn.close()

def save_ai_chat_log(question: str, answer: str, intent: str, rows: list, mode: str = "query"):
    try:
        _ensure_ai_chat_table()
        conn = _get_db_conn()
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO ai_chat_logs (ts, question, answer, intent, rows_json, mode) VALUES (NOW(), %s, %s, %s, %s, %s)",
                (question, answer, intent, json.dumps(rows, ensure_ascii=False), mode)
            )
        conn.commit()
        conn.close()
    except Exception:
        pass

def save_ai_message(session_id: str, role: str, content: str):
    try:
        _ensure_ai_session_table()
        conn = _get_db_conn()
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO ai_chat_messages (session_id, role, content, ts) VALUES (%s, %s, %s, NOW())",
                (session_id, role, content)
            )
        conn.commit()
        conn.close()
    except Exception:
        pass

def get_session_messages(session_id: str, limit: int = 10):
    try:
        _ensure_ai_session_table()
        conn = _get_db_conn()
        with conn.cursor() as cur:
            cur.execute(
                "SELECT role, content FROM ai_chat_messages WHERE session_id=%s ORDER BY id DESC LIMIT %s",
                (session_id, int(limit))
            )
            rows = cur.fetchall()
        conn.close()
        rows.reverse()
        return rows
    except Exception:
        return []

def get_sessions(limit: int = 20):
    """
    返回会话列表：session_id + 最近一条消息摘要 + 时间
    """
    try:
        _ensure_ai_session_table()
        conn = _get_db_conn()
        with conn.cursor() as cur:
            cur.execute(
                "SELECT session_id, role, content, ts FROM ai_chat_messages ORDER BY ts DESC LIMIT 500"
            )
            rows = cur.fetchall()
        conn.close()
        seen = set()
        sessions = []
        for r in rows:
            sid = r.get("session_id")
            if not sid or sid in seen:
                continue
            seen.add(sid)
            preview = r.get("content") or ""
            preview = preview.replace("\n", " ")[:80]
            ts = r.get("ts")
            if hasattr(ts, "strftime"):
                ts = ts.strftime("%Y-%m-%d %H:%M:%S")
            sessions.append({
                "session_id": sid,
                "preview": preview or "（无内容）",
                "ts": ts or ""
            })
            if len(sessions) >= limit:
                break
        return sessions
    except Exception:
        return []

def get_ai_chat_logs(limit: int = 50):
    try:
        _ensure_ai_chat_table()
        conn = _get_db_conn()
        with conn.cursor() as cur:
            cur.execute(
                "SELECT id, ts, question, answer, intent, mode FROM ai_chat_logs ORDER BY id DESC LIMIT %s",
                (int(limit),)
            )
            rows = cur.fetchall()
        conn.close()
        result = []
        for r in rows:
            if hasattr(r.get("ts"), "isoformat"):
                r["ts"] = r["ts"].strftime("%Y-%m-%d %H:%M:%S")
            result.append(r)
        return result
    except Exception:
        return []

def clear_ai_chat_logs():
    try:
        _ensure_ai_chat_table()
        conn = _get_db_conn()
        with conn.cursor() as cur:
            cur.execute("DELETE FROM ai_chat_logs")
        conn.commit()
        conn.close()
        return True
    except Exception:
        return False

def delete_ai_chat_log(log_id: int):
    try:
        _ensure_ai_chat_table()
        conn = _get_db_conn()
        with conn.cursor() as cur:
            cur.execute("DELETE FROM ai_chat_logs WHERE id = %s", (int(log_id),))
            affected = cur.rowcount
        conn.commit()
        conn.close()
        return affected > 0
    except Exception:
        return False

def _get_report_data() -> dict:
    """聚合用于生成报告的统计数据"""
    try:
        conn = _get_db_conn()
        today = datetime.date.today()
        week_ago = today - datetime.timedelta(days=7)
        with conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) AS total FROM alerts WHERE timestamp >= %s", (week_ago,))
            total = cur.fetchone()["total"]
            cur.execute(
                "SELECT violation_type, COUNT(*) AS cnt FROM alerts "
                "WHERE timestamp >= %s GROUP BY violation_type ORDER BY cnt DESC",
                (week_ago,)
            )
            by_type = cur.fetchall()
            cur.execute(
                "SELECT DATE(timestamp) AS day, COUNT(*) AS count FROM alerts "
                "WHERE timestamp >= %s GROUP BY DATE(timestamp) ORDER BY day",
                (week_ago,)
            )
            daily = cur.fetchall()
            cur.execute(
                "SELECT timestamp, violation_type, description FROM alerts "
                "ORDER BY id DESC LIMIT 3"
            )
            recent = cur.fetchall()
        conn.close()
        # 序列化
        for r in recent:
            if hasattr(r.get('timestamp'), 'isoformat'):
                r['timestamp'] = r['timestamp'].isoformat()
        for r in by_type:
            pass  # int，直接用
        for r in daily:
            if hasattr(r.get('day'), 'isoformat'):
                r['day'] = r['day'].isoformat()
        return {
            "period":  f"{week_ago} ~ {today}",
            "total":   total,
            "by_type": list(by_type),
            "daily":   list(daily),
            "recent":  list(recent),
        }
    except Exception as e:
        return {"error": str(e)}

# ── 公共函数：自然语言查询 ──────────────────────────────────────────
def natural_language_query(user_question: str, session_id: str | None = None) -> dict:
    """
    输入自然语言问题，返回 {intent_json, rows, answer}
    """
    if not _openai_available:
        return {"error": "openai 未安装，请运行 pip install openai"}

    api_key = os.getenv("OPENAI_API_KEY", "")
    if not api_key:
        return {"error": "OPENAI_API_KEY 未配置，请在 .env 中设置"}

    client = OpenAI(
        api_key=api_key,
        base_url=os.getenv("OPENAI_BASE_URL", "https://api.openai-proxy.org/v1")
    )

    system_prompt = (
        "你是一个工厂安全监控系统的 AI 助手。\n"
        "数据库中有一张 alerts 表，字段：id, timestamp, image_path, violation_type, description。\n"
        "violation_type 的枚举值为：no_helmet（未戴安全帽）, no_vest（未穿工作服）, "
        "fire（明火）, smoke（烟雾）, unknown。\n\n"
        "请根据用户的自然语言问题，返回一个严格的 JSON 对象，包含以下字段：\n"
        '- "intent": 必须是 ["top_violation", "daily_trend", "count_by_type", "recent_alerts", "total_count"] 之一\n'
        '- "start_date" 和 "end_date": 格式 YYYY-MM-DD，若用户未指定则留空null（系统默认查最近7天）\n'
        '- "limit": 最多返回条数，数值型\n'
        '- "answer": 若问题可直接回答（无需查数据库），在此给出回答，此时 intent 随意即可\n\n'
        "请务必且只能输出一段合法的 JSON，不要输出任何其他解释文字。"
    )

    today = datetime.date.today()
    user_msg = (
        f"今天是 {today}。\n用户问题：{user_question}"
    )

    # 会话级记忆：带上最近 N 轮对话
    messages = [{"role": "system", "content": system_prompt}]
    if session_id:
        history = get_session_messages(session_id, limit=10)
        for m in history:
            messages.append({"role": m.get("role", "user"), "content": m.get("content", "")})
    messages.append({"role": "user", "content": user_msg})

    try:
        response = client.chat.completions.create(
            model="deepseek-v3.2",
            messages=messages,
            response_format={"type": "json_object"},
            temperature=0
        )
        content = response.choices[0].message.content.strip()

        # 兜底解析：去除可能的 markdown ```json ... ``` 包装
        import re
        match = re.search(r"```(?:json)?\s*(.*?)\s*```", content, re.DOTALL)
        if match:
            content = match.group(1)
        elif content.find("{") != -1:
            # 再兜底：如果连 ``` 都没有，只找第一个 { 到最后一个 }
            start = content.find("{")
            end = content.rfind("}")
            if start != -1 and end != -1 and end > start:
                content = content[start:end+1]

        intent_json = json.loads(content)

    except json.JSONDecodeError as e:
        return {"error": f"AI 返回的格式错误 (非预期JSON): {e}\n原始返回: {content[:100]}..."}
    except Exception as e:
        if "AuthenticationError" in str(type(e)):
            return {"error": "系统环境未配置 API Key 或 Key 无效"}
        return {"error": f"AI 调用失败: {e}"}

    # 若 AI 直接回答了（不需要 SQL）
    if intent_json.get("answer"):
        answer = intent_json["answer"]
        save_ai_chat_log(user_question, answer, intent_json.get("intent",""), [], mode="query")
        if session_id:
            save_ai_message(session_id, "user", user_question)
            save_ai_message(session_id, "assistant", answer)
        return {"answer": answer, "rows": [], "intent": intent_json, "summary": answer}

    rows = _execute_intent(intent_json)
    summary = _summarize_intent(intent_json, rows)
    save_ai_chat_log(user_question, summary, intent_json.get("intent",""), rows, mode="query")
    if session_id:
        save_ai_message(session_id, "user", user_question)
        save_ai_message(session_id, "assistant", summary)
    return {"rows": rows, "intent": intent_json, "answer": None, "summary": summary}

# 流式报告：逐步输出模型生成文本
def stream_report_text(date_range_days: int = 7):
    if not _openai_available:
        raise RuntimeError("openai 未安装，请运行 pip install openai")

    api_key = os.getenv("OPENAI_API_KEY", "")
    if not api_key:
        raise RuntimeError("OPENAI_API_KEY 未配置，请在 .env 中设置")

    data = _get_report_data()
    if "error" in data:
        raise RuntimeError(data["error"])

    client = OpenAI(
        api_key=api_key,
        base_url=os.getenv("OPENAI_BASE_URL", "https://api.openai-proxy.org/v1")
    )

    system_prompt = (
        "你是一个工厂安全监控系统的 AI 分析师。"
        "根据提供的统计数据，生成一份简洁的中文安全分析报告（不超过 300 字）。"
        "报告包括：期间总结、主要违规类型分析、趋势判断、改善建议。"
        "语言专业、客观，适合向管理层汇报。"
    )

    data_text = json.dumps(data, ensure_ascii=False, indent=2)
    user_msg = f"请根据以下最近 {date_range_days} 天的安全违规数据生成报告：\n\n{data_text}"

    try:
        stream = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user",   "content": user_msg},
            ],
            temperature=0.3,
            stream=True
        )
        for chunk in stream:
            delta = chunk.choices[0].delta.content if chunk.choices else None
            if delta:
                yield delta
    except Exception as e:
        if "AuthenticationError" in str(type(e)):
            raise RuntimeError("系统环境未配置 API Key 或 Key 无效")
        raise RuntimeError(f"AI 调用失败: {e}")

def _chunk_text(text: str, size: int = 20):
    for i in range(0, len(text), size):
        yield text[i:i + size]

def stream_query_events(user_question: str, session_id: str | None = None):
    yield {"type": "status", "message": "正在查询，请稍候..."}
    result = natural_language_query(user_question, session_id=session_id)
    if result.get("error"):
        yield {"type": "error", "message": result["error"]}
        return

    summary = result.get("summary") or result.get("answer")
    if summary:
        for chunk in _chunk_text(summary):
            yield {"type": "text", "delta": chunk}

    rows = result.get("rows", [])
    if rows:
        yield {"type": "table", "rows": rows}

# ── 公共函数：生成分析报告 ────────────────────────────────────────
def generate_report(date_range_days: int = 7) -> dict:
    """
    聚合最近 N 天数据，让 AI 生成一段中文分析报告
    """
    if not _openai_available:
        return {"error": "openai 未安装，请运行 pip install openai"}

    api_key = os.getenv("OPENAI_API_KEY", "")
    if not api_key:
        return {"error": "OPENAI_API_KEY 未配置，请在 .env 中设置"}

    data = _get_report_data()
    if "error" in data:
        return data

    client = OpenAI(
        api_key=api_key,
        base_url=os.getenv("OPENAI_BASE_URL", "https://api.openai-proxy.org/v1")
    )

    system_prompt = (
        "你是一个工厂安全监控系统的 AI 分析师。"
        "根据提供的统计数据，生成一份简洁的中文安全分析报告（不超过 300 字）。"
        "报告包括：期间总结、主要违规类型分析、趋势判断、改善建议。"
        "语言专业、客观，适合向管理层汇报。"
    )

    data_text = json.dumps(data, ensure_ascii=False, indent=2)
    user_msg = f"请根据以下最近 {date_range_days} 天的安全违规数据生成报告：\n\n{data_text}"

    try:
        response = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user",   "content": user_msg},
            ],
            temperature=0.3
        )
        report_text = response.choices[0].message.content
        save_ai_chat_log("生成报告", report_text, "report", data, mode="report")
        return {"report": report_text, "data": data}
    except Exception as e:
        if "AuthenticationError" in str(type(e)):
            return {"error": "系统环境未配置 API Key 或 Key 无效"}
        return {"error": f"AI 调用失败: {e}"}
