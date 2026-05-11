import json
import os
import re
from typing import Any, Dict, List, Optional

from core.ai_assistant import run_structured_query, save_ai_message
from core.llm_utils import chat_text, is_llm_available
from core.mcp_client import mcp_client
from core.redis_rag import redis_rag
from core.session_memory import build_session_context, refresh_long_term_memory, refresh_session_summary


MAX_AGENT_STEPS = 6


def _safe_json(value: Any) -> str:
    try:
        return json.dumps(value, ensure_ascii=False, indent=2)
    except Exception:
        return str(value)


def _build_rag_observation(task: str, top_k: int = 5) -> Dict[str, Any]:
    result = redis_rag.search(task, top_k=top_k)
    items = result.get("items") or []
    citations = []
    for idx, item in enumerate(items, start=1):
        metadata = item.get("metadata") if isinstance(item.get("metadata"), dict) else {}
        citations.append(
            {
                "id": f"R{idx}",
                "doc_id": item.get("doc_id") or item.get("key"),
                "title": metadata.get("title") or metadata.get("source") or item.get("doc_id") or f"R{idx}",
                "text": str(item.get("text") or "")[:400],
                "metadata": metadata,
                "score": item.get("score"),
            }
        )
    return {"items": items, "citations": citations}


def _build_memory_observation(task: str, session_id: Optional[str]) -> Dict[str, Any]:
    if not session_id:
        return {"summary": "", "memories": []}
    from core.ai_assistant import _get_db_conn  # local import to avoid circular import at module load

    return build_session_context(_get_db_conn, session_id, task)


def _has_meaningful_memory(memory_context: Dict[str, Any]) -> bool:
    if not memory_context:
        return False
    if str(memory_context.get("summary") or "").strip():
        return True
    memories = memory_context.get("memories") or []
    return bool(memories)


def _summarize_rag_observation(observation: Dict[str, Any]) -> Dict[str, Any]:
    citations = observation.get("citations") or []
    items = []
    for item in citations[:3]:
        items.append(
            {
                "id": item.get("id"),
                "title": item.get("title"),
                "text": str(item.get("text") or "")[:120],
                "score": item.get("score"),
            }
        )
    return {
        "mode": observation.get("mode"),
        "items_count": len(observation.get("items") or []),
        "citations": items,
    }


def _summarize_sql_observation(observation: Dict[str, Any]) -> Dict[str, Any]:
    rows = observation.get("rows") or []
    compact_rows = []
    for row in rows[:5]:
        compact_rows.append(
            {
                "timestamp": row.get("timestamp") or row.get("day") or "",
                "violation_type": row.get("violation_type") or "",
                "description": str(row.get("description") or "")[:80],
                "count": row.get("count", row.get("cnt", row.get("total"))),
            }
        )
    return {
        "intent": observation.get("intent") or {},
        "rows_count": len(rows),
        "rows_preview": compact_rows,
        "citations_count": len(observation.get("citations") or []),
    }


def _summarize_memory_observation(observation: Dict[str, Any]) -> Dict[str, Any]:
    memories = observation.get("memories") or []
    return {
        "summary": str(observation.get("summary") or "")[:180],
        "memories_count": len(memories),
        "memories_preview": [
            {
                "category": item.get("category"),
                "memory_text": str(item.get("memory_text") or "")[:80],
            }
            for item in memories[:3]
        ],
    }


def _contains_any(text: str, patterns: List[str]) -> bool:
    lowered = text.lower()
    return any(pattern in lowered for pattern in patterns)


def _infer_agent_needs(task: str, use_rag: bool, use_sql: bool, mcp_tool: Optional[str]) -> Dict[str, bool]:
    lowered = task.lower()
    sql_patterns = [
        "最近", "告警", "报警", "统计", "趋势", "多少", "次数", "记录", "数据",
        "latest", "recent", "count", "stats", "trend", "table",
    ]
    rag_patterns = [
        "规范", "要求", "流程", "制度", "处理", "怎么做", "依据", "sop", "知识", "规定",
        "policy", "rule", "standard", "guideline",
    ]
    needs_sql = use_sql and _contains_any(lowered, sql_patterns)
    needs_rag = use_rag and _contains_any(lowered, rag_patterns)
    if use_sql and not needs_sql and not needs_rag:
        needs_sql = True
    if use_rag and not needs_rag and not needs_sql:
        needs_rag = True
    return {
        "memory": False,
        "rag": needs_rag,
        "sql": needs_sql,
        "mcp": bool(mcp_tool),
    }


def _plan_agent(
    task: str,
    session_id: Optional[str],
    use_rag: bool,
    use_sql: bool,
    mcp_tool: Optional[str],
    memory_context: Dict[str, Any],
) -> List[Dict[str, Any]]:
    has_memory = _has_meaningful_memory(memory_context)
    needs = _infer_agent_needs(task, use_rag, use_sql, mcp_tool)
    plan: List[Dict[str, Any]] = []
    if has_memory:
        plan.append({"tool": "memory", "reason": "load session context", "name": None})
    if needs["rag"]:
        plan.append({"tool": "rag", "reason": "retrieve relevant knowledge", "name": None})
    if needs["sql"]:
        plan.append({"tool": "sql", "reason": "query recent alert data", "name": None})
    if needs["mcp"]:
        plan.append({"tool": "mcp", "reason": "invoke external tool", "name": mcp_tool})
    plan.append({"tool": "respond", "reason": "synthesize final answer", "name": None})
    plan = plan[:MAX_AGENT_STEPS]
    if not is_llm_available():
        return plan
    return plan


def _observe_step(
    step: Dict[str, Any],
    task: str,
    session_id: Optional[str],
    mcp_args: Optional[Dict[str, Any]],
) -> Dict[str, Any]:
    tool = step["tool"]
    if tool == "memory":
        observation = _build_memory_observation(task, session_id)
        return {
            "tool": tool,
            "status": "ok",
            "observation": observation,
            "summary_observation": _summarize_memory_observation(observation),
        }
    if tool == "rag":
        observation = _build_rag_observation(task, top_k=5)
        return {
            "tool": tool,
            "status": "ok",
            "observation": observation,
            "summary_observation": _summarize_rag_observation(observation),
            "items": len(observation.get("items") or []),
        }
    if tool == "sql":
        observation = run_structured_query(
            task,
            session_id=session_id,
            use_rag=False,
            persist=False,
            force_sql=True,
        )
        status = "error" if observation.get("error") else "ok"
        return {
            "tool": tool,
            "status": status,
            "observation": observation,
            "summary_observation": _summarize_sql_observation(observation),
        }
    if tool == "mcp":
        name = step.get("name")
        observation = mcp_client.call_tool(name, mcp_args or {})
        return {
            "tool": tool,
            "status": "ok",
            "name": name,
            "observation": observation,
            "summary_observation": {"name": name, "keys": list((observation or {}).keys())[:10]},
        }
    return {"tool": tool, "status": "ok", "observation": {"message": "ready to respond"}}


def _compact_steps_for_synthesis(steps: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    compact: List[Dict[str, Any]] = []
    for step in steps:
        compact.append(
            {
                "tool": step.get("tool"),
                "status": step.get("status"),
                "reason": step.get("reason"),
                "name": step.get("name"),
                "summary_observation": step.get("summary_observation"),
                "error": step.get("error"),
            }
        )
    return compact


def _extract_rag_summary(steps: List[Dict[str, Any]]) -> Dict[str, Any]:
    rag_step = next((step for step in steps if step.get("tool") == "rag" and step.get("status") == "ok"), {})
    summary = (rag_step.get("summary_observation") or {}) if rag_step else {}
    citations = summary.get("citations") or []
    primary = citations[0] if citations else {}
    return {
        "has_rag": bool(citations),
        "primary_title": primary.get("title") or "",
        "primary_text": primary.get("text") or "",
        "primary_id": primary.get("id") or "",
        "citations": citations,
    }


def _extract_sql_summary(steps: List[Dict[str, Any]]) -> Dict[str, Any]:
    sql_step = next((step for step in steps if step.get("tool") == "sql" and step.get("status") == "ok"), {})
    summary = (sql_step.get("summary_observation") or {}) if sql_step else {}
    rows_preview = summary.get("rows_preview") or []
    return {
        "has_sql": bool(sql_step),
        "rows_count": int(summary.get("rows_count") or 0),
        "intent": (summary.get("intent") or {}).get("intent") or "",
        "rows_preview": rows_preview,
    }


def _build_local_final_answer(task: str, steps: List[Dict[str, Any]]) -> Optional[str]:
    rag = _extract_rag_summary(steps)
    sql = _extract_sql_summary(steps)
    if not rag["has_rag"] and not sql["has_sql"]:
        return None

    lines: List[str] = []
    if rag["has_rag"]:
        citation = f" [{rag['primary_id']}]" if rag["primary_id"] else ""
        lines.append("### 处理要求")
        if rag["primary_text"]:
            lines.append(f"{rag['primary_text']}{citation}")
        else:
            lines.append(f"请按相关安全规范执行{citation}。")

    if sql["has_sql"]:
        lines.append("")
        lines.append("### 近期告警情况")
        if sql["rows_count"] <= 0:
            lines.append("SQL 查询结果显示最近没有命中相关告警记录。")
        else:
            lines.append(f"SQL 查询结果显示最近共有 **{sql['rows_count']} 条** 告警记录。")
            for idx, row in enumerate(sql["rows_preview"][:5], start=1):
                timestamp = row.get("timestamp") or ""
                violation_type = row.get("violation_type") or ""
                description = row.get("description") or ""
                detail = description or violation_type or "告警"
                lines.append(f"{idx}. {timestamp} | {detail}")

    lines.append("")
    lines.append("### 建议")
    if sql["rows_count"] > 0:
        lines.append("1. 立即核查最近告警涉及人员和现场情况。")
        lines.append("2. 对高频违规时段增加巡查和入口检查。")
        lines.append("3. 对重复违规类型开展专项安全培训。")
    else:
        lines.append("1. 继续保持当前巡查频率并抽查 PPE 穿戴。")
        lines.append("2. 定期复盘安全规范执行情况，防止违规回升。")

    joined = "\n".join(lines).strip()
    if len(joined) > 1200:
        return None
    complex_markers = ["对比", "分析原因", "根因", "方案", "报告", "汇报", "总结趋势", "预测", "复盘"]
    lowered = task.lower()
    if any(marker in task or marker in lowered for marker in complex_markers):
        return None
    return joined


def _synthesize_answer(task: str, steps: List[Dict[str, Any]]) -> str:
    local_answer = _build_local_final_answer(task, steps)
    if local_answer:
        return local_answer
    if not is_llm_available():
        return f"已完成多步执行。\n任务：{task}\n结果摘要：{_safe_json(steps)[:1800]}"
    sql_observation = next(
        ((step.get("observation") or {}) for step in steps if step.get("tool") == "sql"),
        {},
    )
    sql_rows = sql_observation.get("rows") or []
    sql_intent = sql_observation.get("intent") or {}
    sql_fact_block = (
        f"SQL 事实：intent={sql_intent.get('intent')}，rows={len(sql_rows)}。"
        if sql_observation
        else "SQL 事实：本次未执行 SQL。"
    )
    compact_steps = _compact_steps_for_synthesis(steps)
    return chat_text(
        [
            {
                "role": "system",
                "content": (
                    "你是工业安全多工具 agent。"
                    "请基于规划-执行-观察结果输出最终中文答复。"
                    "如果引用了 RAG 片段，保留 [R1] 这类引用。"
                    "回答要简洁、明确，并给出结论或下一步建议。"
                    "必须严格遵守 SQL 事实：如果 rows>0，不能说没有告警；如果 rows=0，不能虚构告警数量。"
                ),
            },
            {
                "role": "user",
                "content": f"任务：{task}\n\n{sql_fact_block}\n\n执行摘要：\n{_safe_json(compact_steps)}",
            },
        ],
        model=os.getenv("AGENT_MODEL", "gpt-4o-mini"),
        temperature=0.2,
    )


def run_agent(
    task: str,
    session_id: Optional[str] = None,
    use_rag: bool = True,
    use_sql: bool = True,
    mcp_tool: Optional[str] = None,
    mcp_args: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    steps: List[Dict[str, Any]] = []
    memory_context = _build_memory_observation(task, session_id)
    plan = _plan_agent(task, session_id, use_rag, use_sql, mcp_tool, memory_context)

    for planned_step in plan:
        tool = planned_step["tool"]
        if tool == "respond":
            steps.append({"tool": "respond", "status": "pending", "reason": planned_step.get("reason", "")})
            break
        try:
            executed = _observe_step(planned_step, task, session_id, mcp_args)
            executed["reason"] = planned_step.get("reason", "")
            steps.append(executed)
        except Exception as exc:
            steps.append(
                {
                    "tool": tool,
                    "status": "error",
                    "reason": planned_step.get("reason", ""),
                    "error": str(exc),
                }
            )

    final_answer = _synthesize_answer(task, steps)
    if session_id:
        from core.ai_assistant import _get_db_conn  # local import to avoid module cycle surprises

        save_ai_message(session_id, "user", task)
        save_ai_message(session_id, "assistant", final_answer)
        refresh_session_summary(_get_db_conn, session_id, force=True)
        refresh_long_term_memory(_get_db_conn, session_id, force=True)
    return {
        "plan": plan,
        "steps": steps,
        "final_answer": final_answer,
        "context": {
            "task": task,
            "session_id": session_id,
            "memory": memory_context,
        },
    }
