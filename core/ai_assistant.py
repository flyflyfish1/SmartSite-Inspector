"""
AI assistant core:
1. natural language question -> intent -> SQL template execution
2. inject session memory and RAG snippets into answer generation
3. persist chat history, summaries, and long-term memories
4. stream query/report responses
"""

import datetime
import json
import os
from typing import Any, Dict, List, Optional

import pymysql
from dotenv import load_dotenv

from core.llm_utils import chat_json, chat_text, is_llm_available
from core.redis_rag import redis_rag
from core.session_memory import (
    build_session_context,
    ensure_memory_tables,
    refresh_long_term_memory,
    refresh_session_summary,
)

load_dotenv()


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
        SELECT COUNT(*) AS total
        FROM alerts
        WHERE timestamp >= %(start_date)s AND timestamp < %(end_date)s
    """,
}

_AI_SESSION_TABLE_READY = False
_MEMORY_SUPPORT_READY = False


def _get_db_conn():
    return pymysql.connect(
        host=os.getenv("DB_HOST", "localhost"),
        user=os.getenv("DB_USER", "root"),
        password=os.getenv("DB_PASSWORD", "123456"),
        database=os.getenv("DB_NAME", "workshop_safety_db"),
        cursorclass=pymysql.cursors.DictCursor,
    )


def _default_dates():
    today = datetime.date.today()
    return {
        "start_date": str(today - datetime.timedelta(days=7)),
        "end_date": str(today + datetime.timedelta(days=1)),
        "limit": 10,
    }


def _ensure_ai_chat_table():
    conn = _get_db_conn()
    with conn.cursor() as cur:
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS ai_chat_logs (
                id INT AUTO_INCREMENT PRIMARY KEY,
                ts DATETIME NOT NULL,
                question TEXT,
                answer TEXT,
                intent VARCHAR(50),
                rows_json JSON,
                mode VARCHAR(20)
            )
            """
        )
    conn.commit()
    conn.close()


def _ensure_ai_session_table():
    global _AI_SESSION_TABLE_READY
    if _AI_SESSION_TABLE_READY:
        return
    conn = _get_db_conn()
    with conn.cursor() as cur:
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS ai_chat_messages (
                id INT AUTO_INCREMENT PRIMARY KEY,
                session_id VARCHAR(64) NOT NULL,
                role VARCHAR(10) NOT NULL,
                content TEXT,
                ts DATETIME NOT NULL,
                INDEX idx_session_time (session_id, ts)
            )
            """
        )
    conn.commit()
    conn.close()
    _AI_SESSION_TABLE_READY = True


def _ensure_memory_support():
    global _MEMORY_SUPPORT_READY
    if _MEMORY_SUPPORT_READY:
        return
    _ensure_ai_session_table()
    ensure_memory_tables(_get_db_conn)
    _MEMORY_SUPPORT_READY = True


def save_ai_chat_log(question: str, answer: str, intent: str, rows: list, mode: str = "query"):
    try:
        _ensure_ai_chat_table()
        conn = _get_db_conn()
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO ai_chat_logs (ts, question, answer, intent, rows_json, mode)
                VALUES (NOW(), %s, %s, %s, %s, %s)
                """,
                (question, answer, intent, json.dumps(rows, ensure_ascii=False), mode),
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
                """
                INSERT INTO ai_chat_messages (session_id, role, content, ts)
                VALUES (%s, %s, %s, NOW())
                """,
                (session_id, role, content),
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
                """
                SELECT role, content
                FROM ai_chat_messages
                WHERE session_id=%s
                ORDER BY id DESC
                LIMIT %s
                """,
                (session_id, int(limit)),
            )
            rows = cur.fetchall() or []
        conn.close()
        rows.reverse()
        return rows
    except Exception:
        return []


def get_sessions(limit: int = 20):
    try:
        _ensure_ai_session_table()
        conn = _get_db_conn()
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT session_id, role, content, ts
                FROM ai_chat_messages
                ORDER BY ts DESC
                LIMIT 500
                """
            )
            rows = cur.fetchall() or []
        conn.close()
        seen = set()
        sessions = []
        for row in rows:
            session_id = row.get("session_id")
            if not session_id or session_id in seen:
                continue
            seen.add(session_id)
            preview = str(row.get("content") or "").replace("\n", " ")[:80]
            ts = row.get("ts")
            if hasattr(ts, "strftime"):
                ts = ts.strftime("%Y-%m-%d %H:%M:%S")
            sessions.append(
                {
                    "session_id": session_id,
                    "preview": preview or "（无内容）",
                    "ts": ts or "",
                }
            )
            if len(sessions) >= limit:
                break
        return sessions
    except Exception:
        return []


def delete_ai_session(session_id: str) -> bool:
    try:
        _ensure_memory_support()
        conn = _get_db_conn()
        with conn.cursor() as cur:
            cur.execute("DELETE FROM ai_chat_messages WHERE session_id = %s", (session_id,))
            message_count = cur.rowcount
            cur.execute("DELETE FROM ai_session_state WHERE session_id = %s", (session_id,))
            cur.execute("DELETE FROM ai_long_term_memories WHERE session_id = %s", (session_id,))
        conn.commit()
        conn.close()
        return message_count > 0
    except Exception:
        return False


def get_ai_chat_logs(limit: int = 50):
    try:
        _ensure_ai_chat_table()
        conn = _get_db_conn()
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT id, ts, question, answer, intent, mode
                FROM ai_chat_logs
                ORDER BY id DESC
                LIMIT %s
                """,
                (int(limit),),
            )
            rows = cur.fetchall() or []
        conn.close()
        result = []
        for row in rows:
            ts = row.get("ts")
            if hasattr(ts, "strftime"):
                row["ts"] = ts.strftime("%Y-%m-%d %H:%M:%S")
            result.append(row)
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


def _serialize_rows(rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    serialized: List[Dict[str, Any]] = []
    for row in rows:
        current = {}
        for key, value in row.items():
            current[key] = value.isoformat() if hasattr(value, "isoformat") else value
        serialized.append(current)
    return serialized


def _execute_intent(intent_json: dict) -> list:
    intent = intent_json.get("intent", "recent_alerts")
    defaults = _default_dates()
    params = {
        "start_date": intent_json.get("start_date") or defaults["start_date"],
        "end_date": intent_json.get("end_date") or defaults["end_date"],
        "limit": intent_json.get("limit") or defaults["limit"],
    }
    sql = SQL_TEMPLATES.get(intent, SQL_TEMPLATES["recent_alerts"])
    try:
        conn = _get_db_conn()
        with conn.cursor() as cur:
            cur.execute(sql, params)
            rows = cur.fetchall() or []
        conn.close()
        return _serialize_rows(rows)
    except Exception as exc:
        return [{"error": str(exc)}]


def _fallback_summary(intent_json: dict, rows: list) -> str:
    intent = intent_json.get("intent", "")
    defaults = _default_dates()
    start_date = intent_json.get("start_date") or defaults["start_date"]
    end_date = intent_json.get("end_date") or defaults["end_date"]
    limit = intent_json.get("limit") or defaults["limit"]
    if not rows:
        return f"{start_date} 到 {end_date} 期间没有相关记录。"
    if rows and isinstance(rows[0], dict) and rows[0].get("error"):
        return f"查询失败：{rows[0].get('error')}"
    if intent == "top_violation":
        top = rows[0]
        return f"{start_date} 到 {end_date} 期间，违规最多的是 {top.get('violation_type', 'unknown')}，共 {top.get('cnt', 0)} 次。"
    if intent == "count_by_type":
        total = sum(int(row.get("cnt", 0) or 0) for row in rows)
        return f"{start_date} 到 {end_date} 期间共发现 {total} 次违规。"
    if intent == "daily_trend":
        peak = max(int(row.get("count", 0) or 0) for row in rows)
        return f"{start_date} 到 {end_date} 期间共有 {len(rows)} 天有记录，单日峰值 {peak} 次。"
    if intent == "recent_alerts":
        return f"下面是最近 {limit} 条违规记录。"
    if intent == "total_count":
        return f"{start_date} 到 {end_date} 期间总告警 {rows[0].get('total', 0)} 次。"
    return f"{start_date} 到 {end_date} 的查询结果如下。"


def _build_rows_fact_block(intent_json: Dict[str, Any], rows: List[Dict[str, Any]]) -> str:
    if not rows:
        return "数据库事实：本次查询返回 0 条记录。"
    if rows and isinstance(rows[0], dict) and rows[0].get("error"):
        return f"数据库事实：查询失败，错误为 {rows[0].get('error')}。"

    intent = str(intent_json.get("intent") or "")
    if intent == "recent_alerts":
        lines = [f"数据库事实：本次查询返回 {len(rows)} 条最近告警记录。"]
        for idx, row in enumerate(rows[:10], start=1):
            lines.append(
                f"{idx}. {row.get('timestamp', '')} | {row.get('violation_type', '')} | {row.get('description', '')}"
            )
        return "\n".join(lines)
    if intent == "total_count":
        total = rows[0].get("total", 0) if rows else 0
        return f"数据库事实：总告警数为 {total}。"
    if intent == "top_violation":
        top = rows[0] if rows else {}
        return (
            f"数据库事实：违规最多的是 {top.get('violation_type', 'unknown')}，"
            f"次数为 {top.get('cnt', 0)}。"
        )
    if intent == "count_by_type":
        lines = [f"数据库事实：共返回 {len(rows)} 类违规统计。"]
        for row in rows:
            lines.append(f"- {row.get('violation_type', 'unknown')}: {row.get('cnt', 0)}")
        return "\n".join(lines)
    if intent == "daily_trend":
        lines = [f"数据库事实：共返回 {len(rows)} 天趋势数据。"]
        for row in rows[:10]:
            lines.append(f"- {row.get('day', '')}: {row.get('count', 0)}")
        return "\n".join(lines)
    return f"数据库事实：本次查询返回 {len(rows)} 条记录。"


def _format_memory_context(memory_context: Dict[str, Any]) -> str:
    parts: List[str] = []
    summary = str(memory_context.get("summary") or "").strip()
    if summary:
        parts.append(f"会话摘要：{summary}")
    memories = memory_context.get("memories") or []
    if memories:
        lines = []
        for item in memories:
            category = item.get("category") or "general"
            text = item.get("memory_text") or ""
            if text:
                lines.append(f"- ({category}) {text}")
        if lines:
            parts.append("长期记忆：\n" + "\n".join(lines))
    return "\n\n".join(parts).strip()


def _retrieve_rag_context(query: str, top_k: int = 4) -> Dict[str, Any]:
    if not is_llm_available():
        return {"items": [], "citations": [], "mode": "disabled", "reason": "llm_unavailable"}
    if not redis_rag.is_available():
        return {"items": [], "citations": [], "mode": "disabled", "reason": "rag_runtime_unavailable"}
    try:
        result = redis_rag.search(query, top_k=top_k)
    except Exception as exc:
        return {"error": str(exc), "items": [], "citations": []}

    citations: List[Dict[str, Any]] = []
    items = result.get("items") or []
    for idx, item in enumerate(items, start=1):
        metadata = item.get("metadata") if isinstance(item.get("metadata"), dict) else {}
        label = f"R{idx}"
        citations.append(
            {
                "id": label,
                "doc_id": item.get("doc_id") or item.get("key"),
                "text": str(item.get("text") or "")[:400],
                "metadata": metadata,
                "score": item.get("score"),
                "title": metadata.get("title") or metadata.get("source") or item.get("doc_id") or label,
            }
        )
    return {"items": items, "citations": citations, "mode": result.get("mode")}


def _normalize_question(question: str) -> str:
    return str(question or "").strip().lower()


def _plan_query_intent_locally(user_question: str) -> Dict[str, Any]:
    normalized = _normalize_question(user_question)
    defaults = _default_dates()
    intent = "recent_alerts"
    requires_sql = True
    answer = ""
    reason = "default recent alerts"

    if any(token in normalized for token in ("趋势", "每天", "daily", "trend")):
        intent = "daily_trend"
        reason = "question mentions trend"
    elif any(token in normalized for token in ("最多", "top", "排行", "highest")):
        intent = "top_violation"
        reason = "question asks for top violation"
    elif any(token in normalized for token in ("统计", "分类", "各类", "count by type")):
        intent = "count_by_type"
        reason = "question asks for grouped counts"
    elif any(token in normalized for token in ("总数", "多少条", "total", "count")):
        intent = "total_count"
        reason = "question asks for total count"
    elif any(token in normalized for token in ("最新", "最近", "latest", "recent")):
        intent = "recent_alerts"
        reason = "question asks for latest alerts"

    limit = 10
    for size in (3, 5, 10, 20, 30):
        if str(size) in normalized:
            limit = size
            break
    return {
        "intent": intent,
        "start_date": defaults["start_date"],
        "end_date": defaults["end_date"],
        "limit": limit,
        "requires_sql": requires_sql,
        "answer": answer,
        "reason": reason,
        "planner_mode": "local_fallback",
    }


def _compose_local_answer(
    user_question: str,
    intent_json: Dict[str, Any],
    rows: List[Dict[str, Any]],
    memory_context: Dict[str, Any],
    rag_context: Dict[str, Any],
) -> str:
    summary = _fallback_summary(intent_json, rows)
    memory_summary = str(memory_context.get("summary") or "").strip()
    citations = rag_context.get("citations") or []
    parts = [summary]
    if memory_summary:
        parts.append(f"会话延续：{memory_summary}")
    if citations:
        cite_labels = " ".join(f"[{item['id']}]" for item in citations)
        parts.append(f"知识参考：{cite_labels}")
    return "\n\n".join(part for part in parts if part)


def _generate_local_report(data: Dict[str, Any]) -> str:
    by_type = data.get("by_type") or []
    daily = data.get("daily") or []
    recent = data.get("recent") or []
    days = int(data.get("days") or 7)
    total = int(data.get("total") or 0)
    top_type = by_type[0]["violation_type"] if by_type else "unknown"
    top_count = int(by_type[0]["cnt"] or 0) if by_type else 0
    peak_day = None
    if daily:
        peak_day = max(daily, key=lambda item: int(item.get("count") or 0))
    trend_text = "近几天波动平稳"
    if peak_day and int(peak_day.get("count") or 0) > 0:
        trend_text = f"峰值出现在 {peak_day.get('day')}，当天 {peak_day.get('count')} 次"
    suggestion = "建议继续优化重点区域巡检与个体防护提醒。"
    if str(top_type) in {"no_helmet", "no_vest"}:
        suggestion = "建议加强 PPE 穿戴抽检、班前教育和重点工位复核。"
    elif str(top_type) in {"fire", "smoke"}:
        suggestion = "建议优先排查火源管理、烟雾泄漏点和动火审批执行情况。"
    elif str(top_type) in {"loitering", "wandering", "deep_entry"}:
        suggestion = "建议加强重点区域门禁联动、轨迹复盘和异常行为干预。"
    recent_text = ""
    if recent:
        latest = recent[0]
        recent_text = f" 最近一条告警为 {latest.get('timestamp')} 的 {latest.get('violation_type')}。"
    return (
        f"最近 {days} 天系统共记录 {total} 条告警，"
        f"其中高频类型为 {top_type}，共 {top_count} 条。"
        f"{trend_text}。{suggestion}{recent_text}"
    )


def _format_rag_context(rag_context: Dict[str, Any]) -> str:
    citations = rag_context.get("citations") or []
    if not citations:
        return ""
    lines = []
    for item in citations:
        title = item.get("title") or item.get("id")
        text = item.get("text") or ""
        lines.append(f"[{item['id']}] {title}\n{text}")
    return "\n\n".join(lines)


def _plan_query_intent(
    user_question: str,
    session_id: str | None = None,
    memory_context: Optional[Dict[str, Any]] = None,
    rag_context: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    if not is_llm_available():
        raise RuntimeError("OPENAI_API_KEY is not configured")
    today = datetime.date.today().isoformat()
    memory_text = _format_memory_context(memory_context or {})
    rag_text = _format_rag_context(rag_context or {})
    return chat_json(
        [
            {
                "role": "system",
                "content": (
                    "你是工厂安全系统的查询规划器。"
                    "数据库里有 alerts 表，字段为 id, timestamp, image_path, violation_type, description。"
                    "violation_type 可能为 no_helmet, no_vest, fire, smoke, unknown。"
                    "请只返回 JSON，结构为："
                    "{\"intent\":\"top_violation|daily_trend|count_by_type|recent_alerts|total_count|knowledge_answer\","
                    "\"start_date\":\"YYYY-MM-DD|null\","
                    "\"end_date\":\"YYYY-MM-DD|null\","
                    "\"limit\":10,"
                    "\"requires_sql\":true|false,"
                    "\"answer\":\"如果无需查库可直接回答，否则留空\","
                    "\"reason\":\"简短说明为什么这样选\"}"
                    "如果用户问题同时包含知识说明和最近告警/统计/趋势/数量/记录查询，requires_sql 必须为 true。"
                ),
            },
            {
                "role": "user",
                "content": (
                    f"今天是 {today}。\n"
                    f"会话ID：{session_id or 'none'}\n\n"
                    f"{'会话上下文：\n' + memory_text + '\n\n' if memory_text else ''}"
                    f"{'知识库上下文：\n' + rag_text + '\n\n' if rag_text else ''}"
                    f"用户问题：{user_question}"
                ),
            },
        ],
        temperature=0,
    )


def _compose_answer(
    user_question: str,
    intent_json: Dict[str, Any],
    rows: List[Dict[str, Any]],
    memory_context: Dict[str, Any],
    rag_context: Dict[str, Any],
) -> str:
    rag_text = _format_rag_context(rag_context)
    memory_text = _format_memory_context(memory_context)
    answer_hint = str(intent_json.get("answer") or "").strip()
    if not is_llm_available():
        summary = answer_hint or _fallback_summary(intent_json, rows)
        citations = rag_context.get("citations") or []
        if citations:
            labels = " ".join(f"[{item['id']}]" for item in citations)
            return f"{summary}\n\n参考：{labels}"
        return summary

    rows_text = json.dumps(rows, ensure_ascii=False, indent=2) if rows else "[]"
    facts_text = _build_rows_fact_block(intent_json, rows)
    return chat_text(
        [
            {
                "role": "system",
                "content": (
                    "你是工厂安全系统助手。"
                    "请结合数据库结果、会话记忆和知识库片段给出简洁、可执行的中文回答。"
                    "如果使用了知识库片段，必须在相关句子后添加引用标记，如 [R1]。"
                    "不要编造不存在的引用。"
                    "必须严格服从“数据库事实”。如果数据库事实说返回 0 条记录，就不能写成有记录；"
                    "如果数据库事实列出了记录，就不能写成没有记录。"
                ),
            },
            {
                "role": "user",
                "content": (
                    f"用户问题：{user_question}\n\n"
                    f"查询意图：{json.dumps(intent_json, ensure_ascii=False)}\n\n"
                    f"{'会话记忆：\n' + memory_text + '\n\n' if memory_text else ''}"
                    f"{'知识库片段：\n' + rag_text + '\n\n' if rag_text else ''}"
                    f"{facts_text}\n\n"
                    f"数据库结果：\n{rows_text}\n\n"
                    f"{'如果你认为无需查库，优先参考这个直答提示：' + answer_hint if answer_hint else ''}"
                ),
            },
        ],
        model="gpt-4o-mini",
        temperature=0.2,
    )


def _persist_query_turn(
    user_question: str,
    answer_text: str,
    intent_json: Dict[str, Any],
    rows: List[Dict[str, Any]],
    session_id: str | None,
):
    save_ai_chat_log(user_question, answer_text, intent_json.get("intent", ""), rows, mode="query")
    if session_id:
        save_ai_message(session_id, "user", user_question)
        save_ai_message(session_id, "assistant", answer_text)
        _ensure_memory_support()
        if is_llm_available():
            refresh_session_summary(_get_db_conn, session_id, force=True)
            refresh_long_term_memory(_get_db_conn, session_id, force=True)


def run_structured_query(
    user_question: str,
    session_id: str | None = None,
    *,
    use_rag: bool = True,
    rag_top_k: int = 4,
    persist: bool = False,
    force_sql: bool = False,
) -> Dict[str, Any]:
    _ensure_memory_support()
    memory_context = build_session_context(_get_db_conn, session_id, user_question)
    rag_context = _retrieve_rag_context(user_question, top_k=rag_top_k) if use_rag else {"items": [], "citations": [], "mode": "disabled"}

    if is_llm_available():
        try:
            intent_json = _plan_query_intent(
                user_question,
                session_id=session_id,
                memory_context=memory_context,
                rag_context=rag_context,
            )
        except Exception as exc:
            return {"error": f"AI 查询规划失败: {exc}"}
    else:
        intent_json = _plan_query_intent_locally(user_question)

    answer_hint = str(intent_json.get("answer") or "").strip()
    intent_name = str(intent_json.get("intent") or "")
    requires_sql = bool(intent_json.get("requires_sql"))
    if force_sql:
        requires_sql = True
        if intent_name == "knowledge_answer":
            intent_name = "recent_alerts"
            intent_json["intent"] = "recent_alerts"
    elif intent_name in {"top_violation", "daily_trend", "count_by_type", "recent_alerts", "total_count"}:
        requires_sql = True
    rows: List[Dict[str, Any]] = []
    if requires_sql:
        rows = _execute_intent(intent_json)

    if is_llm_available():
        try:
            answer_text = _compose_answer(
                user_question=user_question,
                intent_json=intent_json,
                rows=rows,
                memory_context=memory_context,
                rag_context=rag_context,
            )
        except Exception as exc:
            answer_text = answer_hint or _fallback_summary(intent_json, rows)
            answer_text = f"{answer_text}\n\n生成润色失败：{exc}"
    else:
        answer_text = _compose_local_answer(
            user_question=user_question,
            intent_json=intent_json,
            rows=rows,
            memory_context=memory_context,
            rag_context=rag_context,
        )

    result = {
        "rows": rows,
        "intent": intent_json,
        "answer": answer_text,
        "summary": answer_text,
        "citations": rag_context.get("citations") or [],
        "session_memory": {
            "summary": memory_context.get("summary") or "",
            "memories": memory_context.get("memories") or [],
        },
        "rag": rag_context,
        "rag_mode": rag_context.get("mode"),
        "llm_enabled": is_llm_available(),
    }
    if persist:
        _persist_query_turn(user_question, answer_text, intent_json, rows, session_id)
    return result


def natural_language_query(
    user_question: str,
    session_id: str | None = None,
    *,
    use_rag: bool = True,
    rag_top_k: int = 4,
) -> Dict[str, Any]:
    return run_structured_query(
        user_question,
        session_id=session_id,
        use_rag=use_rag,
        rag_top_k=rag_top_k,
        persist=True,
    )


def _get_report_data(date_range_days: int = 7) -> dict:
    try:
        conn = _get_db_conn()
        today = datetime.date.today()
        safe_days = max(1, min(int(date_range_days or 7), 30))
        start_day = today - datetime.timedelta(days=safe_days)
        with conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) AS total FROM alerts WHERE timestamp >= %s", (start_day,))
            total = cur.fetchone()["total"]
            cur.execute(
                """
                SELECT violation_type, COUNT(*) AS cnt
                FROM alerts
                WHERE timestamp >= %s
                GROUP BY violation_type
                ORDER BY cnt DESC
                """,
                (start_day,),
            )
            by_type = cur.fetchall() or []
            cur.execute(
                """
                SELECT DATE(timestamp) AS day, COUNT(*) AS count
                FROM alerts
                WHERE timestamp >= %s
                GROUP BY DATE(timestamp)
                ORDER BY day
                """,
                (start_day,),
            )
            daily = cur.fetchall() or []
            cur.execute(
                """
                SELECT timestamp, violation_type, description
                FROM alerts
                ORDER BY id DESC
                LIMIT 3
                """
            )
            recent = cur.fetchall() or []
        conn.close()
        return {
            "period": f"{start_day} ~ {today}",
            "days": safe_days,
            "total": total,
            "by_type": _serialize_rows(by_type),
            "daily": _serialize_rows(daily),
            "recent": _serialize_rows(recent),
        }
    except Exception as exc:
        return {"error": str(exc)}


def generate_report(date_range_days: int = 7) -> dict:
    safe_days = max(1, min(int(date_range_days or 7), 30))
    data = _get_report_data(safe_days)
    if "error" in data:
        return data
    if not is_llm_available():
        report_text = _generate_local_report(data)
        save_ai_chat_log("生成报告", report_text, "report_local_fallback", data, mode="report")
        return {"report": report_text, "data": data, "llm_enabled": False}
    try:
        report_text = chat_text(
            [
                {
                    "role": "system",
                    "content": (
                        "你是工厂安全分析师。"
                        "请根据统计数据生成一段不超过300字的中文报告，"
                        "包含总体情况、主要违规类型、趋势判断和改进建议。"
                    ),
                },
                {
                    "role": "user",
                    "content": (
                        f"请基于最近 {safe_days} 天的数据生成报告：\n\n"
                        f"{json.dumps(data, ensure_ascii=False, indent=2)}"
                    ),
                },
            ],
            model="gpt-4o-mini",
            temperature=0.3,
        )
    except Exception as exc:
        return {"error": f"AI 调用失败: {exc}"}
    save_ai_chat_log("生成报告", report_text, "report", data, mode="report")
    return {"report": report_text, "data": data, "llm_enabled": True}


def _chunk_text(text: str, size: int = 20):
    for i in range(0, len(text), size):
        yield text[i : i + size]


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
    citations = result.get("citations", [])
    if citations:
        yield {"type": "citations", "items": citations}


def stream_report_text(date_range_days: int = 7):
    result = generate_report(date_range_days=date_range_days)
    if result.get("error"):
        raise RuntimeError(result["error"])
    report_text = str(result.get("report") or "")
    for chunk in _chunk_text(report_text):
        yield chunk
