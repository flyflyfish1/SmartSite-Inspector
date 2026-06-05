import os
from typing import Any, Dict, List, Optional

try:
    from openai import OpenAI
except ImportError:  # pragma: no cover
    OpenAI = None


DEFAULT_BASE_URL = "https://api.openai-proxy.org/v1"
_TRUE_VALUES = {"1", "true", "yes", "on"}


def is_llm_available() -> bool:
    remote_enabled = os.getenv("AI_REMOTE_ENABLED", "").strip().lower() in _TRUE_VALUES
    return remote_enabled and OpenAI is not None and bool(os.getenv("OPENAI_API_KEY", "").strip())


def get_openai_client() -> Optional["OpenAI"]:
    if not is_llm_available():
        return None
    api_key = os.getenv("OPENAI_API_KEY", "").strip()
    base_url = os.getenv("OPENAI_BASE_URL", DEFAULT_BASE_URL).strip() or None
    timeout = float(os.getenv("OPENAI_TIMEOUT_SECONDS", "8") or 8)
    return OpenAI(api_key=api_key, base_url=base_url, timeout=timeout, max_retries=0)


def chat_json(
    messages: List[Dict[str, str]],
    model: Optional[str] = None,
    temperature: float = 0,
) -> Dict[str, Any]:
    client = get_openai_client()
    if client is None:
        raise RuntimeError("OPENAI_API_KEY is not configured or openai is unavailable")
    response = client.chat.completions.create(
        model=model or os.getenv("QUERY_INTENT_MODEL", "deepseek-v3.2"),
        messages=messages,
        response_format={"type": "json_object"},
        temperature=temperature,
    )
    content = (response.choices[0].message.content or "").strip()
    if not content:
        raise RuntimeError("empty json response from llm")
    import json
    import re

    match = re.search(r"```(?:json)?\s*(.*?)\s*```", content, re.DOTALL)
    if match:
        content = match.group(1)
    elif "{" in content and "}" in content:
        start = content.find("{")
        end = content.rfind("}")
        if end > start:
            content = content[start : end + 1]
    return json.loads(content)


def chat_text(
    messages: List[Dict[str, str]],
    model: Optional[str] = None,
    temperature: float = 0.2,
) -> str:
    client = get_openai_client()
    if client is None:
        raise RuntimeError("OPENAI_API_KEY is not configured or openai is unavailable")
    response = client.chat.completions.create(
        model=model or os.getenv("AGENT_MODEL", "gpt-4o-mini"),
        messages=messages,
        temperature=temperature,
    )
    return (response.choices[0].message.content or "").strip()
