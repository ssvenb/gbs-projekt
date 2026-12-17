import asyncio
import json
import os
import unittest
from unittest.mock import patch

import httpx
from openai import APIConnectionError, APIError, APIStatusError, AsyncOpenAI, BadRequestError

with patch.dict(os.environ, {
    "LLM_BASE_URL": "http://llm.test/v1",
    "LLM_API_KEY": "test-key",
    "LLM_MODEL": "test-model",
    "MCP_NEO4J_URL": "http://mcp.test/mcp/",
}):
    from backend.llm_client import LLMClient

from backend.token_usage import LLMTokenUsage


MESSAGES = [{"role": "user", "content": "Find a regest."}]
COMPLETION = {"id": "test-completion", "created": 0, "model": "test-model"}


def completion_response(message, **metadata):
    return httpx.Response(200, json={
        **COMPLETION,
        "object": "chat.completion",
        "choices": [{
            "index": 0,
            "finish_reason": "tool_calls" if message.get("tool_calls") else "stop",
            "message": {"role": "assistant", **message},
        }],
        **metadata,
    })


def chunk(delta=None, **metadata):
    return {
        **COMPLETION,
        "object": "chat.completion.chunk",
        "choices": [] if delta is None else [{"index": 0, "delta": delta, "finish_reason": None}],
        **metadata,
    }


def event(payload):
    return f"data: {json.dumps(payload)}\n\n"


def streaming_response(*chunks):
    return httpx.Response(
        200,
        headers={"Content-Type": "text/event-stream"},
        text="".join(event(item) for item in chunks) + "data: [DONE]\n\n",
    )


class InterruptedBody(httpx.AsyncByteStream):
    async def __aiter__(self):
        yield event(chunk({"content": "First part"})).encode()
        raise httpx.ReadError("Connection lost during stream")


class LLMClientTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.requests = []

    async def make_client(self, respond):
        def handle_request(request):
            body = json.loads(request.content)
            self.requests.append(body)
            return respond(body)

        client = LLMClient()
        await client.client.close()
        client.client = AsyncOpenAI(
            base_url="http://llm.test/v1",
            api_key="test-key",
            http_client=httpx.AsyncClient(transport=httpx.MockTransport(handle_request)),
        )
        self.addAsyncCleanup(client.client.close)
        return client

    async def test_complete_preserves_message_and_reported_usage(self):
        message = {
            "content": "I will look up the record.",
            "reasoning_content": "A source is needed.",
            "tool_calls": [{
                "id": "tool-1",
                "type": "function",
                "function": {"name": "search_regesta", "arguments": '{"place":"Frankfurt"}'},
            }],
        }
        client = await self.make_client(lambda _: completion_response(
            message, usage={"prompt_tokens": 30, "completion_tokens": 8, "total_tokens": 38},
        ))

        result = await client.complete(MESSAGES)

        self.assertEqual(result.message.model_dump(exclude_none=True), {"role": "assistant", **message})
        self.assertEqual(result.usage, LLMTokenUsage(prompt_tokens=30, completion_tokens=8))

    async def test_complete_without_usage(self):
        for metadata in ({}, {"usage": None}):
            with self.subTest(metadata=metadata):
                client = await self.make_client(lambda _: completion_response(
                    {"content": "Answer"}, **metadata,
                ))

                result = await client.complete(MESSAGES)

                self.assertEqual(result.message.content, "Answer")
                self.assertEqual(result.usage, LLMTokenUsage())

    async def test_complete_with_partial_or_zero_counts(self):
        for usage, expected in (
            ({"prompt_tokens": 14}, LLMTokenUsage(prompt_tokens=14)),
            ({"prompt_tokens": None, "completion_tokens": 6}, LLMTokenUsage(completion_tokens=6)),
            ({"prompt_tokens": 0, "completion_tokens": 0}, LLMTokenUsage(0, 0)),
        ):
            with self.subTest(usage=usage):
                client = await self.make_client(lambda _: completion_response({"content": "Answer"}, usage=usage))

                result = await client.complete(MESSAGES)

                self.assertEqual(result.usage, expected)

    async def test_generate_still_returns_text_or_empty_string(self):
        for content, expected in (("Answer", "Answer"), (None, "")):
            with self.subTest(content=content):
                client = await self.make_client(lambda _: completion_response(
                    {"content": content}, usage={"prompt_tokens": 10, "completion_tokens": 4},
                ))

                self.assertEqual(await client.generate(MESSAGES), expected)

    async def test_stream_requests_usage_and_preserves_every_chunk(self):
        client = await self.make_client(lambda _: streaming_response(
            chunk({"content": "Searching", "reasoning_content": "A source is needed."}),
            chunk({"tool_calls": [{
                "index": 0, "id": "tool-1", "type": "function",
                "function": {"name": "search_regesta", "arguments": '{"place":'},
            }]}),
            chunk({"tool_calls": [{"index": 0, "function": {"arguments": '"Frankfurt"}'}}]}),
            chunk(usage={"prompt_tokens": 20, "completion_tokens": 12, "total_tokens": 32}),
        ))
        stream = client.stream(MESSAGES)

        chunks = [item async for item in stream]

        self.assertEqual(len(self.requests), 1)
        self.assertEqual(self.requests[0]["stream_options"], {"include_usage": True})
        self.assertTrue(self.requests[0]["stream"])
        self.assertEqual(stream.request_attempts, 1)
        self.assertEqual(len(chunks), 4)
        self.assertEqual(chunks[0].choices[0].delta.content, "Searching")
        self.assertEqual(chunks[0].choices[0].delta.model_extra["reasoning_content"], "A source is needed.")
        tool_start = chunks[1].choices[0].delta.tool_calls[0]
        self.assertEqual(tool_start.id, "tool-1")
        self.assertEqual(tool_start.function.name, "search_regesta")
        tool_end = chunks[2].choices[0].delta.tool_calls[0]
        self.assertEqual(tool_start.function.arguments + tool_end.function.arguments, '{"place":"Frankfurt"}')
        self.assertEqual(chunks[3].choices, [])
        self.assertEqual(chunks[3].usage.completion_tokens, 12)
        self.assertEqual(stream.usage, LLMTokenUsage(20, 12))

    async def test_stream_without_usage_does_not_retry(self):
        client = await self.make_client(lambda _: streaming_response(chunk({"content": "Answer"}, usage=None)))
        stream = client.stream(MESSAGES)
        self.assertEqual(stream.request_attempts, 0)
        self.assertEqual(stream.usage, LLMTokenUsage())

        chunks = [item async for item in stream]

        self.assertEqual(chunks[0].choices[0].delta.content, "Answer")
        self.assertEqual(stream.usage, LLMTokenUsage())
        self.assertEqual(stream.request_attempts, 1)
        self.assertEqual(len(self.requests), 1)

    async def test_stream_uses_latest_counts_without_summing_cumulative_usage(self):
        client = await self.make_client(lambda _: streaming_response(
            chunk({"content": "One "}, usage={"prompt_tokens": 22, "completion_tokens": 1}),
            chunk({"content": "two "}, usage={"prompt_tokens": 22, "completion_tokens": 2}),
            chunk({"content": "three"}, usage={"prompt_tokens": 22, "completion_tokens": 2}),
            chunk(usage={"completion_tokens": 3}),
        ))
        stream = client.stream(MESSAGES)

        chunks = [item async for item in stream]

        self.assertEqual(len(chunks), 4)
        self.assertEqual(stream.usage, LLMTokenUsage(22, 3))
        self.assertEqual(stream.request_attempts, 1)

    async def test_stream_preserves_partial_usage_and_zero(self):
        client = await self.make_client(lambda _: streaming_response(
            chunk({"content": "Answer"}, usage={"prompt_tokens": 5}),
            chunk(usage={"prompt_tokens": 0, "completion_tokens": None}),
        ))
        stream = client.stream(MESSAGES)

        await anext(stream)
        self.assertEqual(stream.usage, LLMTokenUsage(prompt_tokens=5))
        await anext(stream)
        self.assertEqual(stream.usage, LLMTokenUsage(prompt_tokens=0))
        with self.assertRaises(StopAsyncIteration):
            await anext(stream)

    async def test_interrupted_stream_does_not_fabricate_usage_or_restart(self):
        client = await self.make_client(lambda _: httpx.Response(
            200,
            headers={"Content-Type": "text/event-stream"},
            stream=InterruptedBody(),
        ))
        stream = client.stream(MESSAGES)

        first = await anext(stream)
        with self.assertRaises(APIConnectionError):
            await anext(stream)

        self.assertEqual(first.choices[0].delta.content, "First part")
        self.assertEqual(stream.usage, LLMTokenUsage())
        self.assertEqual(stream.request_attempts, 1)
        self.assertEqual(len(self.requests), 1)

    async def test_usage_error_inside_stream_does_not_restart_it(self):
        client = await self.make_client(lambda _: streaming_response(
            chunk({"content": "First part"}),
            {"error": {"message": "Unsupported parameter: stream_options", "param": "stream_options"}},
        ))
        stream = client.stream(MESSAGES)

        self.assertEqual((await anext(stream)).choices[0].delta.content, "First part")
        with self.assertRaisesRegex(APIError, "Unsupported parameter"):
            await anext(stream)

        self.assertEqual(stream.request_attempts, 1)
        self.assertEqual(len(self.requests), 1)

    async def test_concurrent_streams_on_one_client_keep_separate_usage(self):
        def respond(body):
            label = body["messages"][0]["content"]
            counts = {"first": (11, 3), "second": (47, 8)}
            prompt_tokens, completion_tokens = counts[label]
            return streaming_response(
                chunk({"content": label}, usage={"prompt_tokens": prompt_tokens}),
                chunk(usage={"completion_tokens": completion_tokens}),
            )

        client = await self.make_client(respond)
        first = client.stream([{"role": "user", "content": "first"}])
        second = client.stream([{"role": "user", "content": "second"}])

        first_chunk, second_chunk = await asyncio.gather(anext(first), anext(second))
        self.assertEqual(first_chunk.choices[0].delta.content, "first")
        self.assertEqual(second_chunk.choices[0].delta.content, "second")
        self.assertEqual(first.usage, LLMTokenUsage(prompt_tokens=11))
        self.assertEqual(second.usage, LLMTokenUsage(prompt_tokens=47))
        await asyncio.gather(anext(first), anext(second))
        self.assertEqual(first.usage, LLMTokenUsage(11, 3))
        self.assertEqual(second.usage, LLMTokenUsage(47, 8))
        self.assertEqual(first.request_attempts, 1)
        self.assertEqual(second.request_attempts, 1)
        await asyncio.gather(first.aclose(), second.aclose())

    async def test_stream_retries_once_without_explicitly_rejected_usage_option(self):
        for status, body in (
            (400, {"error": {"param": "stream_options", "code": "unsupported_parameter", "message": "Invalid request"}}),
            (400, {"error": {"message": "'include_usage' is not supported."}}),
            (422, {"detail": [{"type": "extra_forbidden", "loc": ["body", "stream_options", "include_usage"]}]}),
        ):
            with self.subTest(status=status, body=body):
                def respond(request):
                    if "stream_options" in request:
                        return httpx.Response(status, json=body)
                    return streaming_response(chunk({"content": "Fallback"}))

                self.requests.clear()
                client = await self.make_client(respond)
                stream = client.stream(MESSAGES)

                chunks = [item async for item in stream]

                self.assertEqual(stream.request_attempts, 2)
                initial, fallback = self.requests
                self.assertNotIn("stream_options", fallback)
                self.assertEqual(initial, {**fallback, "stream_options": {"include_usage": True}})
                self.assertEqual(chunks[0].choices[0].delta.content, "Fallback")
                self.assertEqual(stream.usage, LLMTokenUsage())

    async def test_stream_does_not_retry_a_second_rejection(self):
        client = await self.make_client(lambda _: httpx.Response(
            400, json={"error": {"message": "Unknown parameter: 'stream_options'."}},
        ))
        stream = client.stream(MESSAGES)

        with self.assertRaises(BadRequestError):
            await anext(stream)

        self.assertEqual(stream.request_attempts, 2)
        self.assertEqual(len(self.requests), 2)
        self.assertNotIn("stream_options", self.requests[-1])

    async def test_unrelated_http_errors_do_not_retry(self):
        for status, body in (
            (400, {"error": {"message": "Invalid model with stream_options enabled", "param": "model"}}),
            (422, {"detail": [
                {"type": "extra_forbidden", "loc": ["body", "stream_options"]},
                {"type": "missing", "loc": ["body", "messages"]},
            ]}),
            (401, {"error": {"message": "Unsupported parameter: stream_options"}}),
            (500, {"error": {"message": "Server error"}}),
        ):
            with self.subTest(status=status, body=body):
                self.requests.clear()
                client = await self.make_client(lambda _: httpx.Response(status, json=body))
                stream = client.stream(MESSAGES)

                with self.assertRaises(APIStatusError) as raised:
                    await anext(stream)

                self.assertEqual(raised.exception.status_code, status)
                self.assertEqual(stream.request_attempts, 1)
                self.assertEqual(len(self.requests), 1)

    async def test_connection_error_before_stream_does_not_retry(self):
        def respond(_):
            raise httpx.ConnectError("Connection refused")

        client = await self.make_client(respond)
        stream = client.stream(MESSAGES)

        with self.assertRaises(APIConnectionError):
            await anext(stream)

        self.assertEqual(stream.request_attempts, 1)
        self.assertEqual(len(self.requests), 1)
