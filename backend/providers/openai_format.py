"""OpenAI-compatible chat format, shared by the Groq and Together adapters (JAR-02).

- ``to_openai_messages``: internal history -> API messages (assistant message with its
  tool_calls, then one ``tool`` message per tool_call_id). Never any reasoning field:
  the internal history has none.
- ``tool_schemas``: flat schemas of ``ToolRegistry.schemas()`` -> ``tools`` of the API.
- ``parse_arguments``: tool call arguments; unreadable JSON is returned as an error
  text (``ToolCall.arguments_error``) instead of raising.
"""

from __future__ import annotations

import json
from typing import Any


def to_openai_messages(messages: list[dict]) -> list[dict]:
    converted = []
    for message in messages:
        role = message["role"]
        if role == "assistant":
            out = {"role": "assistant", "content": message.get("content") or ""}
            if message.get("tool_calls"):
                out["tool_calls"] = [
                    {
                        "id": call.id,
                        "type": "function",
                        "function": {
                            "name": call.name,
                            "arguments": json.dumps(call.arguments, ensure_ascii=False),
                        },
                    }
                    for call in message["tool_calls"]
                ]
            converted.append(out)
        elif role == "tool":
            converted.append(
                {"role": "tool", "tool_call_id": message["tool_call_id"], "content": message["content"]}
            )
        else:
            converted.append(dict(message))
    return converted


def tool_schemas(tools: list[dict]) -> list[dict]:
    return [{"type": "function", "function": schema} for schema in tools]


def parse_arguments(raw: str | None) -> tuple[dict[str, Any], str]:
    if raw is None or raw.strip() == "":
        return {}, ""
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError as exc:
        return {}, f"JSON invalide ({exc.msg})"
    if not isinstance(parsed, dict):
        return {}, "les arguments doivent être un objet JSON"
    return parsed, ""
