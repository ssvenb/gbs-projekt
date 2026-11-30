from collections.abc import AsyncIterator

from openai import AsyncOpenAI, NOT_GIVEN
from openai.types.chat import (
    ChatCompletionChunk,
    ChatCompletionMessage,
    ChatCompletionMessageParam,
    ChatCompletionToolParam,
)

from backend.config import settings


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
    ) -> ChatCompletionMessage:
        response = await self.client.chat.completions.create(
            model=self.model,
            messages=messages,
            tools=tools if tools else NOT_GIVEN,
        )

        return response.choices[0].message

    async def generate(
        self,
        messages: list[ChatCompletionMessageParam],
    ) -> str:
        message = await self.complete(messages)
        return message.content or ""

    async def stream(
            self,
            messages: list[ChatCompletionMessageParam],
            tools: list[ChatCompletionToolParam] | None = None,
    ) -> AsyncIterator[ChatCompletionChunk]:
        response = await self.client.chat.completions.create(
            model=self.model,
            messages=messages,
            tools=tools if tools else NOT_GIVEN,
            stream=True,
        )

        async for chunk in response:
            yield chunk

       
