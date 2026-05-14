import json
import threading
import traceback
import xml.etree.ElementTree as ET

from core.ai_assistant import generate_report, natural_language_query, save_ai_message
from core.notifier import notifier


def _clip_text(text: str, limit: int = 900) -> str:
    clean = str(text or "").strip()
    if len(clean) <= limit:
        return clean
    return clean[: limit - 3] + "..."


def _build_help_text() -> str:
    return (
        "已连接车间安全 AI 助手。\n"
        "你可以直接发送：\n"
        "1. 查询问题，例如“最近7天哪类违规最多”\n"
        "2. “日报”查看最近1天总结\n"
        "3. “周报”查看最近7天总结"
    )


def _extract_reply_text(result: dict) -> str:
    if not isinstance(result, dict):
        return "AI 暂时没有返回有效结果，请稍后再试。"

    for key in ("answer", "report", "summary", "text"):
        value = str(result.get(key) or "").strip()
        if value:
            return _clip_text(value)

    rows = result.get("rows")
    if rows:
        return _clip_text(json.dumps(rows, ensure_ascii=False, indent=2), 700)

    error = str(result.get("error") or "").strip()
    if error:
        return _clip_text(f"处理失败：{error}")

    return "AI 暂时没有返回有效结果，请稍后再试。"


def _handle_text_message(from_user: str, content: str) -> None:
    session_id = f"wecom_{from_user}"
    user_text = (content or "").strip()
    if not user_text:
        notifier.send_wecom_to_user("AI 助手回复", "收到空消息，请直接输入你的问题。", from_user)
        return

    save_ai_message(session_id, "user", user_text)

    lowered = user_text.lower()
    if user_text in {"帮助", "help", "菜单"}:
        reply_text = _build_help_text()
    elif "日报" in user_text:
        reply_text = _extract_reply_text(generate_report(date_range_days=1))
    elif "周报" in user_text or "weekly" in lowered:
        reply_text = _extract_reply_text(generate_report(date_range_days=7))
    elif "月报" in user_text or "monthly" in lowered:
        reply_text = _extract_reply_text(generate_report(date_range_days=30))
    else:
        reply_text = _extract_reply_text(
            natural_language_query(user_text, session_id=session_id)
        )

    save_ai_message(session_id, "assistant", reply_text)
    notifier.send_wecom_to_user("AI 助手回复", reply_text, from_user)


def _worker(message_root: ET.Element) -> None:
    try:
        msg_type = (message_root.findtext("MsgType", default="") or "").strip()
        from_user = (message_root.findtext("FromUserName", default="") or "").strip()
        if not from_user:
            return

        if msg_type == "text":
            content = message_root.findtext("Content", default="")
            _handle_text_message(from_user, content)
            return

        if msg_type == "event":
            event = (message_root.findtext("Event", default="") or "").strip().lower()
            if event in {"enter_agent", "subscribe"}:
                notifier.send_wecom_to_user("AI 助手回复", _build_help_text(), from_user)
            return

        notifier.send_wecom_to_user(
            "AI 助手回复",
            "当前优先支持文本消息。你可以直接发送查询问题，或发送“日报”“周报”。",
            from_user,
        )
    except Exception as exc:
        print(f"[WeCom auto reply] failed: {exc}")
        traceback.print_exc()


def dispatch_wecom_auto_reply(message_root: ET.Element) -> None:
    thread = threading.Thread(target=_worker, args=(message_root,), daemon=True)
    thread.start()
