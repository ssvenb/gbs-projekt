"""Small public views of tool calls; full results remain in the LLM/session trace."""

import json
import re
from typing import Any

MCP_FAILURE_MESSAGE = "Der Regestendienst ist derzeit nicht verfügbar. Bitte versuche es später erneut."

MAX_ARGUMENT_BYTES = 2048
MAX_SUMMARY_BYTES = 2048
_PRIVATE_KEY = re.compile(r"key|secret|token|password|authorization|credential|url", re.I)


def _clip(value: str, length: int = 160) -> str:
    return value[:length] + ("…" if len(value) > length else "")


def _safe(value: object, depth: int = 0) -> object:
    if depth >= 3:
        return "…"
    if isinstance(value, dict):
        return {str(k)[:64]: _safe(v, depth + 1) for k, v in list(value.items())[:12]
                if not _PRIVATE_KEY.search(str(k))}
    if isinstance(value, list):
        return [_safe(v, depth + 1) for v in value[:5]]
    if isinstance(value, str):
        if re.search(r"https?://|Bearer\s|api[_-]?key|password", value, re.I):
            return "[ausgeblendet]"
        return _clip(value)
    if isinstance(value, (int, float, bool)) or value is None:
        return value
    return None


def public_arguments(raw: str) -> dict[str, Any]:
    try:
        value = json.loads(raw)
    except (ValueError, TypeError):
        return {}
    if not isinstance(value, dict):
        return {}
    safe = _safe(value)
    if len(json.dumps(safe, ensure_ascii=False).encode()) > MAX_ARGUMENT_BYTES:
        return {"hinweis": "Argumente gekürzt"}
    return safe


def _data(content: str) -> object:
    try:
        value = json.loads(content)
    except ValueError:
        try:
            value = json.loads(content.split("\n", 1)[1])
        except (ValueError, IndexError):
            return None
    if isinstance(value, list) and len(value) == 1:
        return value[0]
    return value


def public_summary(content: str, status: str) -> dict[str, Any]:
    if status == "unavailable":
        return {"error": {"message": MCP_FAILURE_MESSAGE}}
    data = _data(content)
    if status == "error":
        error = data.get("error") if isinstance(data, dict) else None
        if isinstance(error, dict) and error.get("code") == "invalid_parameter":
            detail = {"code": "invalid_parameter"}
            if isinstance(error.get("parameter"), str):
                detail["parameter"] = _clip(error["parameter"], 64)
            if isinstance(error.get("message"), str):
                message = error["message"]
                detail["message"] = (_clip(message, 240) if not re.search(r"https?://|Bearer\s|api[_-]?key", message, re.I)
                                     else "Ungültiger Tool-Parameter.")
            return {"error": detail}
        return {"error": {"message": "Der Tool-Aufruf ist fehlgeschlagen."}}
    if isinstance(data, list):
        if len(data) == 1 and isinstance(data[0], dict):
            data = data[0]
        else:
            return {"returned": len(data)}
    if not isinstance(data, dict):
        return {"message": "Keine verwertbaren Treffer."}
    summary: dict[str, Any] = {}
    for key in ("total", "total_regesta", "without_place", "offset", "limit"):
        value = data.get(key)
        if type(value) is int and value >= 0:
            summary[key] = value
    if isinstance(data.get("truncated"), bool):
        summary["truncated"] = data["truncated"]
    for key in ("items", "nodes", "edges"):
        if isinstance(data.get(key), list):
            summary[f"{key}_returned"] = len(data[key])
    items = data.get("items")
    if isinstance(items, list):
        identifiers = [item.get("identifier") for item in items[:10] if isinstance(item, dict)]
        signatures = [_clip(v, 120) for v in identifiers if isinstance(v, str)][:3]
        if signatures:
            summary["signatures"] = signatures
        groups = [item.get("group") for item in items[:3] if isinstance(item, dict)]
        if groups and all(isinstance(v, str) for v in groups):
            summary["groups"] = [_clip(v, 80) for v in groups]
    if isinstance(data.get("identifier"), str):
        summary["identifier"] = _clip(data["identifier"], 120)
    if not summary:
        summary["message"] = "Ergebnis empfangen."
    if len(json.dumps(summary, ensure_ascii=False).encode()) > MAX_SUMMARY_BYTES:
        return {"message": "Ergebnis gekürzt."}
    return summary
