"""Chat sessions as JSON files (#116).

One file per session, logs/sessions/<date>/<session id>.json, with every question of the session
in order. Writing is switched on with SESSION_LOG; a failure is only logged and never reaches
the user. Tool arguments, tool results and answers are stored, credentials are not.
"""

import json
import logging
import os
import tempfile
import threading
import time
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

from backend.config import settings
from backend.models import ChatResponse, ChatTokenUsage, Source

logger = logging.getLogger("uvicorn.error.session_log")

SESSION_ID_PATTERN = r"^[A-Za-z0-9-]{8,64}$"

_lock = threading.Lock()


def _json_or_text(raw: str) -> object:
    try:
        return json.loads(raw)
    except ValueError:
        return raw


def _source(source: Source) -> dict[str, Any]:
    return {"identifier": source.identifier, "url": source.url, "cited": source.cited}


class SessionEntry:
    """One question of a session, filled while the request runs."""

    def __init__(self, session_id: str, question: str, mode: str, model: str) -> None:
        self.session_id = session_id
        self.question = question
        self.mode = mode
        self.model = model
        self.asked_at = datetime.now(UTC)
        self._started = time.monotonic()
        self.tool_calls: list[dict[str, Any]] = []
        self._answer_parts: list[str] = []
        self._reasoning_parts: list[str] = []
        self.error: str | None = None
        self.sources: list[dict[str, Any]] = []
        self.visualization = {"map": 0, "timeline": 0, "profile": 0}

    def record_tool(self, name: str, raw_arguments: str, status: str, result: str, tool_call_id: str | None = None) -> None:
        """result is the tool answer as the LLM got it."""
        self.tool_calls.append({
            "name": name, "arguments": _json_or_text(raw_arguments), "status": status,
            "result": _json_or_text(result),
            **({"id": tool_call_id} if tool_call_id is not None else {}),
        })

    def record_reasoning(self, text: str) -> None:
        self._reasoning_parts.append(text)

    def record_response(self, response: ChatResponse) -> None:
        self._answer_parts = [response.answer]
        self.sources = [_source(source) for source in response.sources]
        self.visualization = {
            "map": len(response.visualization.map),
            "timeline": len(response.visualization.timeline),
            "profile": len(response.visualization.profile),
        }

    def observe_event(self, event: str) -> None:
        """Read the answer from the backend's own SSE events (event: …, data: …)."""
        name, _, data = event.strip().partition("\n")
        name = name.removeprefix("event: ")
        if name not in ("answer_delta", "reasoning_delta", "sources", "visualization", "error"):
            return
        try:
            self._observe(name, json.loads(data.removeprefix("data: ")))
        except (ValueError, KeyError, TypeError) as error:
            # Logging must never break the stream.
            logger.warning("session_log could not read event %s (%s)", name, type(error).__name__)

    def _observe(self, name: str, payload: dict[str, Any]) -> None:
        if name == "answer_delta":
            self._answer_parts.append(payload["text"])
        elif name == "reasoning_delta":
            self.record_reasoning(payload["text"])
        elif name == "sources":
            self.sources = [_source(Source.model_validate(s)) for s in payload["sources"]]
        elif name == "visualization":
            shown = payload["visualization"]
            self.visualization = {name: len(shown[name]) for name in ("map", "timeline", "profile")}
        else:
            self.error = payload["message"]

    def to_dict(self, outcome: str, usage: ChatTokenUsage) -> dict[str, Any]:
        return {
            "asked_at": self.asked_at.isoformat(timespec="seconds"),
            "duration_s": round(time.monotonic() - self._started, 1),
            "mode": self.mode,
            "model": self.model,
            "question": self.question,
            "answer": "".join(self._answer_parts) if self._answer_parts else None,
            "reasoning": "".join(self._reasoning_parts) or None,
            "error": self.error,
            "outcome": outcome,
            "tool_calls": self.tool_calls,
            "sources": self.sources,
            "visualization": self.visualization,
            "usage": usage.model_dump(),
        }


def append_entry(directory: Path, session_id: str, entry: dict[str, Any], *, today: date | None = None) -> Path:
    """Append one question to the session file and replace the file atomically."""
    with _lock:
        existing = sorted(directory.glob(f"*/{session_id}.json"))
        path = existing[0] if existing else directory / (today or date.today()).isoformat() / f"{session_id}.json"
        if path.exists():
            data = json.loads(path.read_text(encoding="utf-8"))
        else:
            data = {"session_id": session_id, "questions": []}
        data["questions"].append(entry)
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(data, handle, ensure_ascii=False, indent=2)
            os.replace(tmp, path)
        except BaseException:
            Path(tmp).unlink(missing_ok=True)
            raise
        return path


def write_session_entry(entry: SessionEntry, outcome: str, usage: ChatTokenUsage) -> None:
    if not settings.session_log:
        return
    try:
        append_entry(Path(settings.session_log_dir), entry.session_id, entry.to_dict(outcome, usage))
    except Exception as error:
        logger.warning("session_log write failed (%s)", type(error).__name__)
