import re
from collections.abc import AsyncGenerator
from dataclasses import dataclass
from typing import Self

from openai import AsyncOpenAI, BadRequestError, NOT_GIVEN, UnprocessableEntityError
from openai.types import CompletionUsage
from openai.types.chat import (
    ChatCompletionChunk,
    ChatCompletionMessage,
    ChatCompletionMessageParam,
    ChatCompletionToolParam,
)

from backend.config import settings
from backend.token_usage import LLMTokenUsage


_STREAM_USAGE_PARAMETERS = ("stream_options", "stream_options.include_usage", "include_usage")
_STREAM_USAGE_PARAMETER_NAME = r"""["'`]?(?:stream_options(?:\.include_usage)?|include_usage)["'`]?"""
_UNSUPPORTED_PARAMETER_MESSAGE = re.compile(
    rf"^(?:(?:unsupported|unknown|unrecognized|unexpected) (?:parameter|argument|field):?\s+"
    rf"{_STREAM_USAGE_PARAMETER_NAME}|{_STREAM_USAGE_PARAMETER_NAME}\s+"
    r"is (?:unsupported|not supported|not recognized|not allowed))(?:[.!]?$|[ ,:])",
    re.IGNORECASE,
)


def _reported_token_count(value: object) -> int | None:
    if type(value) is int and value >= 0:
        return value
    return None


def _read_usage(usage: CompletionUsage | None) -> LLMTokenUsage:
    # The SDK can pass through missing or malformed usage fields.
    return LLMTokenUsage(
        prompt_tokens=_reported_token_count(getattr(usage, "prompt_tokens", None)),
        completion_tokens=_reported_token_count(getattr(usage, "completion_tokens", None)),
    )


def _rejects_stream_usage(error: BadRequestError | UnprocessableEntityError) -> bool:
    if error.param in _STREAM_USAGE_PARAMETERS and error.code in (
        "unsupported_parameter", "unknown_parameter", "unrecognized_parameter",
    ):
        return True

    body = error.body
    if isinstance(body, dict):
        detail = body.get("detail")
        if isinstance(detail, list):
            # Retry a validation error only if every issue concerns the rejected option.
            return bool(detail) and all(
                isinstance(item, dict)
                and item.get("type") in ("extra_forbidden", "value_error.extra")
                and item.get("loc") in (
                    ["body", "stream_options"], ["body", "stream_options", "include_usage"],
                )
                for item in detail
            )
        message = body.get("message", detail)
    else:
        message = body if isinstance(body, str) else error.message
    return isinstance(message, str) and bool(_UNSUPPORTED_PARAMETER_MESSAGE.match(message.strip()))


@dataclass(frozen=True)
class LLMCompletionResult:
    message: ChatCompletionMessage
    usage: LLMTokenUsage


class LLMCompletionStream:
    """One streamed invocation with its original chunks and latest reported counts."""

    def __init__(
        self,
        client: AsyncOpenAI,
        model: str,
        messages: list[ChatCompletionMessageParam],
        tools: list[ChatCompletionToolParam] | None,
    ) -> None:
        self._prompt_tokens: int | None = None
        self._completion_tokens: int | None = None
        self._request_attempts = 0
        self._chunks = self._stream_chunks(client, model, messages, tools)

    @property
    def usage(self) -> LLMTokenUsage:
        """Return the reported counts observed so far, including after an interruption."""
        return LLMTokenUsage(self._prompt_tokens, self._completion_tokens)

    @property
    def request_attempts(self) -> int:
        """Count the initial request and any fallback for a rejected usage option."""
        return self._request_attempts

    def __aiter__(self) -> Self:
        return self

    async def __anext__(self) -> ChatCompletionChunk:
        return await anext(self._chunks)

    async def aclose(self) -> None:
        await self._chunks.aclose()

    async def _stream_chunks(
        self,
        client: AsyncOpenAI,
        model: str,
        messages: list[ChatCompletionMessageParam],
        tools: list[ChatCompletionToolParam] | None,
    ) -> AsyncGenerator[ChatCompletionChunk]:
        self._request_attempts += 1
        try:
            response = await client.chat.completions.create(
                model=model,
                messages=messages,
                tools=tools if tools else NOT_GIVEN,
                stream=True,
                stream_options={"include_usage": True},
            )
        except (BadRequestError, UnprocessableEntityError) as error:
            if not _rejects_stream_usage(error):
                raise
            self._request_attempts += 1
            response = await client.chat.completions.create(
                model=model,
                messages=messages,
                tools=tools if tools else NOT_GIVEN,
                stream=True,
            )

        async with response:
            async for chunk in response:
                if chunk.usage is not None:
                    usage = _read_usage(chunk.usage)
                    if usage.prompt_tokens is not None:
                        self._prompt_tokens = usage.prompt_tokens
                    if usage.completion_tokens is not None:
                        self._completion_tokens = usage.completion_tokens
                yield chunk


class LLMClient:
    def __init__(self):
        self.client = AsyncOpenAI(
            base_url=settings.llm_base_url,
            api_key=settings.llm_api_key,
        )
        self.model = settings.llm_model

    async def complete(
        self,
        messages: list[ChatCompletionMessageParam],
        tools: list[ChatCompletionToolParam] | None = None,
    ) -> LLMCompletionResult:
        response = await self.client.chat.completions.create(
            model=self.model,
            messages=messages,
            tools=tools if tools else NOT_GIVEN,
        )

        return LLMCompletionResult(
            message=response.choices[0].message,
            usage=_read_usage(response.usage),
        )

    async def generate(
        self,
        messages: list[ChatCompletionMessageParam],
    ) -> str:
        result = await self.complete(messages)
        return result.message.content or ""

    def stream(
        self,
        messages: list[ChatCompletionMessageParam],
        tools: list[ChatCompletionToolParam] | None = None,
    ) -> LLMCompletionStream:
        return LLMCompletionStream(
            self.client.with_options(max_retries=0), self.model, messages, tools,
        )
