import datetime
import hashlib
import json
import re
from typing import Any, Dict, List

from core.llm_utils import chat_json, chat_text, is_llm_available


SUMMARY_REFRESH_BATCH = 6
MEMORY_REFRESH_BATCH = 8
_MEMORY_TABLES_READY = False


def ensure_memory_tables(conn_factory):
    global _MEMORY_TABLES_READY
    if _MEMORY_TABLES_READY:
        return
    conn = conn_factory()
    with conn.cursor() as cur:
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS ai_session_state (
                session_id VARCHAR(64) PRIMARY KEY,
                summary_text TEXT,
                last_summary_message_id INT NOT NULL DEFAULT 0,
                last_memory_message_id INT NOT NULL DEFAULT 0,
                updated_at DATETIME NOT NULL
            )
            """
        )
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS ai_long_term_memories (
                id INT AUTO_INCREMENT PRIMARY KEY,
                session_id VARCHAR(64) NOT NULL,
                memory_hash CHAR(40) NOT NULL,
                memory_text TEXT NOT NULL,
                category VARCHAR(32) NOT NULL DEFAULT 'general',
                importance INT NOT NULL DEFAULT 3,
                created_at DATETIME NOT NULL,
                updated_at DATETIME NOT NULL,
                last_used_at DATETIME NULL,
                UNIQUE KEY uniq_session_memory (session_id, memory_hash),
                INDEX idx_session_importance (session_id, importance, updated_at)
            )
            """
        )
    conn.commit()
    conn.close()
    _MEMORY_TABLES_READY = True


def get_session_state(conn_factory, session_id: str) -> Dict[str, Any]:
    ensure_memory_tables(conn_factory)
    conn = conn_factory()
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT session_id, summary_text, last_summary_message_id, last_memory_message_id, updated_at
            FROM ai_session_state
            WHERE session_id = %s
            """,
            (session_id,),
        )
        row = cur.fetchone() or {}
    conn.close()
    return row


def upsert_session_state(
    conn_factory,
    session_id: str,
    *,
    summary_text: str | None = None,
    last_summary_message_id: int | None = None,
    last_memory_message_id: int | None = None,
):
    ensure_memory_tables(conn_factory)
    current = get_session_state(conn_factory, session_id)
    next_summary = summary_text if summary_text is not None else current.get("summary_text")
    next_summary_id = (
        int(last_summary_message_id)
        if last_summary_message_id is not None
        else int(current.get("last_summary_message_id") or 0)
    )
    next_memory_id = (
        int(last_memory_message_id)
        if last_memory_message_id is not None
        else int(current.get("last_memory_message_id") or 0)
    )

    conn = conn_factory()
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO ai_session_state (
                session_id, summary_text, last_summary_message_id, last_memory_message_id, updated_at
            ) VALUES (%s, %s, %s, %s, %s)
            ON DUPLICATE KEY UPDATE
                summary_text = VALUES(summary_text),
                last_summary_message_id = VALUES(last_summary_message_id),
                last_memory_message_id = VALUES(last_memory_message_id),
                updated_at = VALUES(updated_at)
            """,
            (
                session_id,
                next_summary,
                next_summary_id,
                next_memory_id,
                datetime.datetime.now(),
            ),
        )
    conn.commit()
    conn.close()


def fetch_messages_after(conn_factory, session_id: str, after_id: int, limit: int = 20) -> List[Dict[str, Any]]:
    conn = conn_factory()
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT id, role, content, ts
            FROM ai_chat_messages
            WHERE session_id = %s AND id > %s
            ORDER BY id ASC
            LIMIT %s
            """,
            (session_id, int(after_id), int(limit)),
        )
        rows = cur.fetchall() or []
    conn.close()
    return rows


def _format_messages(messages: List[Dict[str, Any]]) -> str:
    lines: List[str] = []
    for msg in messages:
        role = "user" if msg.get("role") == "user" else "assistant"
        content = str(msg.get("content") or "").strip()
        if content:
            lines.append(f"{role}: {content}")
    return "\n".join(lines)


def refresh_session_summary(conn_factory, session_id: str, force: bool = False) -> str:
    state = get_session_state(conn_factory, session_id)
    last_id = int(state.get("last_summary_message_id") or 0)
    pending = fetch_messages_after(conn_factory, session_id, last_id, limit=20)
    current_summary = str(state.get("summary_text") or "").strip()

    if not pending:
        return current_summary
    if not force and current_summary and len(pending) < SUMMARY_REFRESH_BATCH:
        return current_summary

    if is_llm_available():
        summary = chat_text(
            [
                {
                    "role": "system",
                    "content": (
                        "你负责维护会话摘要。"
                        "请把旧摘要与新增对话整合成一段不超过180字的中文摘要，"
                        "保留用户目标、已确认事实、未完成事项和重要约束。"
                    ),
                },
                {
                    "role": "user",
                    "content": (
                        f"旧摘要：\n{current_summary or '无'}\n\n"
                        f"新增对话：\n{_format_messages(pending)}"
                    ),
                },
            ],
            model="gpt-4o-mini",
            temperature=0.1,
        )
    else:
        recent = " ".join(str(msg.get("content") or "").strip() for msg in pending[-4:])
        summary = (current_summary + " " + recent).strip()[:180]

    upsert_session_state(
        conn_factory,
        session_id,
        summary_text=summary,
        last_summary_message_id=int(pending[-1]["id"]),
    )
    return summary


def _normalize_memory_text(text: str) -> str:
    normalized = re.sub(r"\s+", " ", text.strip())
    return normalized[:500]


def _memory_hash(text: str) -> str:
    return hashlib.sha1(text.encode("utf-8")).hexdigest()


def save_long_term_memories(conn_factory, session_id: str, memories: List[Dict[str, Any]]):
    ensure_memory_tables(conn_factory)
    if not memories:
        return
    now = datetime.datetime.now()
    conn = conn_factory()
    with conn.cursor() as cur:
        for item in memories:
            text = _normalize_memory_text(str(item.get("memory") or ""))
            if not text:
                continue
            category = str(item.get("category") or "general")[:32]
            importance = int(item.get("importance") or 3)
            cur.execute(
                """
                INSERT INTO ai_long_term_memories (
                    session_id, memory_hash, memory_text, category, importance,
                    created_at, updated_at, last_used_at
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, NULL)
                ON DUPLICATE KEY UPDATE
                    memory_text = VALUES(memory_text),
                    category = VALUES(category),
                    importance = GREATEST(importance, VALUES(importance)),
                    updated_at = VALUES(updated_at)
                """,
                (
                    session_id,
                    _memory_hash(text),
                    text,
                    category,
                    max(1, min(5, importance)),
                    now,
                    now,
                ),
            )
    conn.commit()
    conn.close()


def refresh_long_term_memory(conn_factory, session_id: str, force: bool = False):
    state = get_session_state(conn_factory, session_id)
    last_id = int(state.get("last_memory_message_id") or 0)
    pending = fetch_messages_after(conn_factory, session_id, last_id, limit=20)
    if not pending:
        return
    if not force and len(pending) < MEMORY_REFRESH_BATCH:
        return

    memories: List[Dict[str, Any]] = []
    if is_llm_available():
        result = chat_json(
            [
                {
                    "role": "system",
                    "content": (
                        "你负责抽取长期记忆。"
                        "只保留稳定、未来仍有价值的信息，例如用户偏好、固定术语、环境约束、长期目标。"
                        "不要保存一次性的寒暄。"
                        "返回 JSON: {\"memories\":[{\"memory\":\"...\",\"category\":\"preference|constraint|goal|fact|task\",\"importance\":1-5}]}"
                    ),
                },
                {
                    "role": "user",
                    "content": f"请从下面对话里提取长期记忆：\n{_format_messages(pending)}",
                },
            ],
            model="gpt-4o-mini",
            temperature=0,
        )
        if isinstance(result, dict):
            raw_items = result.get("memories") or []
            if isinstance(raw_items, list):
                memories = [item for item in raw_items if isinstance(item, dict)]

    save_long_term_memories(conn_factory, session_id, memories)
    upsert_session_state(
        conn_factory,
        session_id,
        last_memory_message_id=int(pending[-1]["id"]),
    )


def list_long_term_memories(conn_factory, session_id: str, limit: int = 50) -> List[Dict[str, Any]]:
    ensure_memory_tables(conn_factory)
    conn = conn_factory()
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT id, memory_text, category, importance, created_at, updated_at, last_used_at
            FROM ai_long_term_memories
            WHERE session_id = %s
            ORDER BY importance DESC, updated_at DESC
            LIMIT %s
            """,
            (session_id, int(limit)),
        )
        rows = cur.fetchall() or []
    conn.close()
    return rows


def search_long_term_memories(conn_factory, session_id: str, query: str, limit: int = 5) -> List[Dict[str, Any]]:
    memories = list_long_term_memories(conn_factory, session_id, limit=100)
    if not memories:
        return []
    query_tokens = {token for token in re.split(r"[\W_]+", query.lower()) if len(token) > 1}
    ranked: List[tuple[int, Dict[str, Any]]] = []
    for memory in memories:
        text = str(memory.get("memory_text") or "")
        tokens = {token for token in re.split(r"[\W_]+", text.lower()) if len(token) > 1}
        overlap = len(query_tokens & tokens)
        importance = int(memory.get("importance") or 0)
        score = overlap * 10 + importance
        if overlap or importance >= 4:
            ranked.append((score, memory))
    ranked.sort(key=lambda item: item[0], reverse=True)
    return [item[1] for item in ranked[:limit]]


def mark_memories_used(conn_factory, memory_ids: List[int]):
    if not memory_ids:
        return
    conn = conn_factory()
    with conn.cursor() as cur:
        cur.execute(
            f"UPDATE ai_long_term_memories SET last_used_at = %s WHERE id IN ({','.join(['%s'] * len(memory_ids))})",
            [datetime.datetime.now(), *memory_ids],
        )
    conn.commit()
    conn.close()


def build_session_context(conn_factory, session_id: str | None, query: str) -> Dict[str, Any]:
    if not session_id:
        return {"summary": "", "memories": []}
    refresh_session_summary(conn_factory, session_id)
    refresh_long_term_memory(conn_factory, session_id)
    state = get_session_state(conn_factory, session_id)
    memories = search_long_term_memories(conn_factory, session_id, query, limit=5)
    mark_memories_used(conn_factory, [int(item["id"]) for item in memories if item.get("id")])
    return {
        "summary": str(state.get("summary_text") or "").strip(),
        "memories": memories,
    }
