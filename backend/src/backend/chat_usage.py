import logging
import time
from asyncio import CancelledError
from types import TracebackType
from typing import Literal, Self
from uuid import uuid4

from backend.models import ChatTokenUsage
from backend.stream_events import RequestMetadata
from backend.session_log import SessionEntry, write_session_entry
from backend.token_usage import LLMTokenUsage, RequestTokenUsage


# Uvicorn's application handler sends INFO records to the container's stderr.
logger = logging.getLogger("uvicorn.error.chat_usage")

ChatOutcome = Literal["completed", "failed", "cancelled", "rejected", "round_limit"]


def _known_or_unknown(value: int | None) -> int | str:
    return value if value is not None else "unknown"


class ChatUsage:
    """Record logical LLM calls and emit one summary for a chat request."""

    def __init__(
        self,
        mode: Literal["streaming", "non_streaming"],
        model: str | None,
        *,
        session_id: str | None = None,
        question: str = "",
    ) -> None:
        self._started = time.monotonic()
        self._request_id = uuid4().hex
        self._mode = mode
        self._model = model or "unknown"
        self._tokens = RequestTokenUsage()
        self.outcome: ChatOutcome = "completed"
        self._finished = False
        # Filled while the request runs and written when it finishes (#116).
        self.session: SessionEntry | None = (
            SessionEntry(session_id, question, mode, self._model) if session_id else None
        )

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_value: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        if exc_type is None:
            self.finish()
        elif issubclass(exc_type, (CancelledError, GeneratorExit)):
            self.finish("cancelled")
        else:
            self.finish("failed")

    def metadata(self) -> RequestMetadata:
        return RequestMetadata(model=self._model, duration_seconds=max(0.0, time.monotonic() - self._started))

    def public_usage(self) -> ChatTokenUsage:
        return ChatTokenUsage(
            input_tokens=self._tokens.input_tokens,
            output_tokens=self._tokens.output_tokens,
            llm_calls=self._tokens.llm_calls,
        )

    def record_call(self, usage: LLMTokenUsage | None = None, *, http_attempts: int | None = None) -> None:
        counts = usage if usage is not None else LLMTokenUsage()
        self._tokens.register(counts)
        # A fallback is another HTTP attempt for the same logical round.
        logger.info(
            "llm_usage request_id=%s round=%d mode=%s model=%r "
            "input_tokens=%s output_tokens=%s total_tokens=%s http_attempts=%s",
            self._request_id,
            self._tokens.llm_calls,
            self._mode,
            self._model,
            _known_or_unknown(counts.prompt_tokens),
            _known_or_unknown(counts.completion_tokens),
            _known_or_unknown(counts.total_tokens),
            _known_or_unknown(http_attempts),
        )

    def finish(self, outcome: ChatOutcome | None = None) -> None:
        if self._finished:
            return
        self._finished = True
        logger.info(
            "chat_usage request_id=%s mode=%s input_tokens=%s output_tokens=%s total_tokens=%s "
            "llm_calls=%d input_tokens_subtotal=%s output_tokens_subtotal=%s outcome=%s",
            self._request_id,
            self._mode,
            _known_or_unknown(self._tokens.input_tokens),
            _known_or_unknown(self._tokens.output_tokens),
            _known_or_unknown(self._tokens.total_tokens),
            self._tokens.llm_calls,
            _known_or_unknown(self._tokens.input_tokens_subtotal),
            _known_or_unknown(self._tokens.output_tokens_subtotal),
            outcome if outcome is not None else self.outcome,
        )
        if self.session is not None:
            write_session_entry(
                self.session, outcome if outcome is not None else self.outcome, self.public_usage()
            )
