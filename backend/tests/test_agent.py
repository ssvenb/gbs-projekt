import asyncio
import json
import os
import shlex
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, call, patch

import httpx
import httpx2
from mcp.types import CallToolResult, TextContent, Tool
from openai import AsyncOpenAI, BadRequestError
from starlette.requests import ClientDisconnect

with patch.dict(os.environ, {
    "LLM_BASE_URL": "http://llm.test/v1",
    "LLM_API_KEY": "test-key",
    "LLM_MODEL": "test-model",
    "MCP_NEO4J_URL": "http://mcp.test/mcp/",
}):
    from backend.agent import INVALID_TOOL_CALL_MESSAGE, MAX_TOOL_ROUNDS, UNVERIFIED_ANSWER
    from backend.config import settings
    from backend.main import agent, app, chat_stream
    from backend.mcp_client import MCPClient
    from backend.models import ChatRequest, Source
    from backend.sources import REJECTED_ANSWER


QUESTION = "Welche Regesten erwähnen Frankfurt am Main?"
USAGE_LOGGER = "uvicorn.error.chat_usage"
UNSUPPORTED_TEXT = "Die Frage sei durch eine erfundene Urkunde belegt."
DATE_QUERY = {"heft": "4", "date_from": "1440-01-01", "date_to": "1459-12-31", "limit": 25, "offset": 0}
MAP_QUERY = {**DATE_QUERY, "entity_uuid": None, "role": None, "include_subentries": True}
PAGE = {"total": 1, "offset": 0, "limit": 25, "truncated": False}
ITINERARY = {
    **PAGE, "total": 2, "query": MAP_QUERY, "without_place": 3,
    "items": [
        {"place": "Frankfurt am Main", "regesta": 19, "inferred": 2,
         "first_date": "1442-05-30", "last_date": "1442-10-12", "latitude": 50.11, "longitude": 8.68},
        {"place": "Unbestimmter Ausstellungsort", "regesta": 1, "inferred": 0,
         "first_date": None, "last_date": None, "latitude": None, "longitude": None},
    ],
}
YEAR_COUNTS = {
    **PAGE, "total": 2,
    "query": {**DATE_QUERY, "group_by": "year", "place": "Frankfurt am Main",
              "entity_uuid": None, "role": None, "include_subentries": True},
    "total_regesta": 22,
    "items": [
        {"group": "1442", "regesta": 19, "source": None},
        {"group": "unsicher 1449–1450", "regesta": 1, "source": None},
    ],
}
NETWORK = {
    "query": {"heft": "4", "date_from": None, "date_to": None, "entity_uuid": None,
              "include_subentries": True, "roles": None, "min_weight": 1, "limit": 30},
    "nodes": [{"uuid": "person-1", "label": "Person A", "pagerank": 1.5, "degree": 2, "community": 7}],
    "edges": [], "communities": [{"id": 7, "size": 1, "top_members": ["Person A"]}],
    "stats": {"persons": 1, "pairs": 0, "communities": 1},
}


def tool_call(call_id, name, arguments):
    return {
        "id": call_id,
        "type": "function",
        "function": {"name": name, "arguments": json.dumps(arguments)},
    }


def tool_turn(*calls):
    return {"content": UNSUPPORTED_TEXT, "tool_calls": list(calls)}


def usage_log(record):
    event, *pairs = shlex.split(record.getMessage())
    return event, dict(pair.split("=", 1) for pair in pairs)


def completion_response(message, streaming, usage_reports=()):
    completion = {"id": "test-completion", "created": 0, "model": "test-model"}
    calls = message.get("tool_calls", [])
    finish_reason = "tool_calls" if calls else "stop"
    if not streaming:
        response = {
            **completion,
            "object": "chat.completion",
            "choices": [{
                "index": 0,
                "finish_reason": finish_reason,
                "message": {"role": "assistant", **message},
            }],
        }
        if usage_reports:
            response["usage"] = usage_reports[-1]
        return httpx.Response(200, json=response)

    content = message["content"]
    midpoint = len(content) // 2
    deltas = [{"role": "assistant", "content": content[:midpoint]}, {"content": content[midpoint:]}]
    for key in ("reasoning_content", "reasoning"):
        if key in message:
            deltas[0][key] = message[key]
    for index, tool in enumerate(calls):
        name = tool["function"]["name"]
        arguments = tool["function"]["arguments"]
        deltas.extend([
            {"tool_calls": [{
                "index": index,
                "id": tool["id"],
                "type": "function",
                "function": {"name": name[:5], "arguments": arguments[:4]},
            }]},
            {"tool_calls": [{
                "index": index,
                "function": {"name": name[5:], "arguments": arguments[4:]},
            }]},
        ])

    chunks = []
    for index, (delta, reason) in enumerate([(delta, None) for delta in deltas] + [({}, finish_reason)]):
        chunk = {
            **completion,
            "object": "chat.completion.chunk",
            "choices": [{"index": 0, "delta": delta, "finish_reason": reason}],
        }
        if index < len(usage_reports) - 1:
            chunk["usage"] = usage_reports[index]
        chunks.append(f"data: {json.dumps(chunk)}\n\n")
    if usage_reports:
        final_chunk = {**completion, "object": "chat.completion.chunk", "choices": [], "usage": usage_reports[-1]}
        chunks.append(f"data: {json.dumps(final_chunk)}\n\n")
    return httpx.Response(
        200,
        headers={"Content-Type": "text/event-stream"},
        text="".join(chunks) + "data: [DONE]\n\n",
    )


class AgentTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        schema = {"type": "object", "properties": {"name": {"type": "string"}}}
        self.tools = [
            Tool(name="resolve_place", description="Find a place", input_schema=schema),
            Tool(name="load_records", input_schema={"type": "object"}),
        ]
        self.mcp = AsyncMock(spec=MCPClient)
        self.mcp.list_tools.return_value = self.tools
        model = patch.object(agent.llm, "model", "test-model")
        model.start()
        self.addCleanup(model.stop)

    async def test_tool_activity_sse_contains_arguments_and_bounded_result(self):
        from backend.tool_activity import MAX_ARGUMENT_BYTES, MAX_SUMMARY_BYTES, public_arguments, public_summary
        record = {"identifier": "[RI XIII] H. 4 n. 41"}
        large = {"total": 9999, "offset": 0, "limit": 25, "truncated": True,
                 "items": [record] * 500, "private_payload": "secret" * 10000}
        self.assertEqual(public_summary(json.dumps(large), "success"), {
            "total": 9999, "offset": 0, "limit": 25, "truncated": True,
            "items_returned": 500, "signatures": [record["identifier"]] * 3,
        })
        summary_json = json.dumps(public_summary(json.dumps(large), "success"))
        self.assertLessEqual(len(summary_json.encode()), MAX_SUMMARY_BYTES)
        self.assertNotIn("secret", summary_json)
        self.assertLessEqual(len(json.dumps(public_arguments(json.dumps({"date_from": "1442", "api_key": "secret"}))).encode()), MAX_ARGUMENT_BYTES)
        self.assertEqual(public_arguments(json.dumps({"date_from": "1442", "api_key": "secret"})), {"date_from": "1442"})

        def reply(messages):
            if len(messages) == 2:
                return tool_turn(tool_call("call-search", "load_records", {"date_from": "1442"}))
            return {"content": "Siehe [RI XIII] H. 4 n. 41."}
        self.mcp.call_tool.return_value = CallToolResult(content=[], structured_content=large)
        response, _ = await self.request_chat(True, reply)
        starts = [data for event, data in response if event == "tool_start"]
        ends = [data for event, data in response if event == "tool_end"]
        self.assertEqual(starts, [{"id": "call-search", "name": "load_records", "arguments": {"date_from": "1442"}}])
        self.assertEqual(len(ends), 1)
        self.assertEqual(ends[0]["id"], starts[0]["id"])
        self.assertEqual(ends[0]["summary"]["items_returned"], 500)
        self.assertLessEqual(len(json.dumps(ends[0]["summary"]).encode()), MAX_SUMMARY_BYTES)
        self.assertLess(response.index(("tool_start", starts[0])), response.index(("tool_end", ends[0])))

    async def test_recoverable_tool_error_sse_has_public_details(self):
        error = {"error": {"code": "invalid_parameter", "message": "Ungültiges Datum.", "parameter": "date_from"}}
        def reply(messages):
            if len(messages) == 2:
                return tool_turn(tool_call("bad", "load_records", {"date_from": "wrong"}))
            return {"content": "Keine Treffer."}
        self.mcp.call_tool.return_value = CallToolResult(content=[], structured_content=error, is_error=True)
        response, _ = await self.request_chat(True, reply)
        end = next(data for event, data in response if event == "tool_end")
        self.assertEqual(end, {"id": "bad", "status": "error", "summary": error})
        self.assertEqual(response[-1], ("done", {}))

    async def test_active_model_endpoint_exposes_only_configured_model(self):
        with patch.object(agent.llm, "model", "configured-model"):
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://backend.test") as client:
                response = await client.get("/api/model")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"model": "configured-model"})
        self.assertNotIn("test-key", response.text)
        self.mcp.list_tools.assert_not_awaited()

    async def test_llm_transport_failures_are_safe(self):
        from backend.llm_errors import LLM_FAILURE_MESSAGE

        class BrokenStream(httpx.AsyncByteStream):
            async def __aiter__(self):
                yield b'data: {"id":"x","object":"chat.completion.chunk","created":0,"model":"test","choices":[{"index":0,"delta":{"content":"partial"}}]}\n\n'
                raise httpx.ReadError("secret-provider-detail")

        for failure in (httpx.ConnectError, httpx.ReadError, httpx.ReadTimeout):
            for streaming in (False, True):
                for during in ((False, True) if streaming else (False,)):
                    with self.subTest(failure=failure, streaming=streaming, during=during):
                        def respond(request):
                            if during:
                                return httpx.Response(200, stream=BrokenStream(), headers={"Content-Type": "text/event-stream"})
                            raise failure("secret-provider-detail", request=request)

                        async with AsyncOpenAI(base_url="http://llm.test/v1", api_key="test-key", max_retries=0,
                                               http_client=httpx.AsyncClient(transport=httpx.MockTransport(respond))) as llm:
                            with patch.object(agent.llm, "client", llm), patch.object(agent, "mcp", self.mcp):
                                with self.assertLogs("backend.agent", level="ERROR"):
                                    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://backend.test") as client:
                                        response = await client.post("/api/chat/stream" if streaming else "/api/chat", json={"message": QUESTION})
                        self.assertNotIn("secret-provider-detail", response.text)
                        self.assertNotIn("partial", response.text)
                        if streaming:
                            events = self.parse_stream(response)
                            self.assertIn(("error", {"message": LLM_FAILURE_MESSAGE}), events)
                            self.assertNotIn("answer_delta", [name for name, _ in events])
                            self.assertEqual(events[-2][0], "metadata")
                        else:
                            self.assertEqual(response.status_code, 503)
                            self.assertEqual(response.json(), {"detail": LLM_FAILURE_MESSAGE})

    async def test_request_metadata_uses_configured_model_and_monotonic_elapsed_time(self):
        from backend.chat_usage import ChatUsage
        with patch("backend.chat_usage.time.monotonic", side_effect=[100.0, 112.4]):
            usage = ChatUsage("streaming", "configured-model")
            metadata = usage.metadata()
        self.assertEqual(metadata.model, "configured-model")
        self.assertAlmostEqual(metadata.duration_seconds, 12.4)

    async def test_success_metadata_matches_model_for_both_endpoints(self):
        with patch.object(agent.llm, "model", "configured-model"):
            for streaming in (False, True):
                self.mcp.call_tool.return_value = CallToolResult(content=[], structured_content={"total": 0})
                def reply(messages):
                    if len(messages) == 2:
                        return tool_turn(tool_call("lookup", "load_records", {}))
                    return {"content": "Keine Treffer."}
                response, _ = await self.request_chat(streaming, reply, expected_model="configured-model")
                metadata = response[-2][1] if streaming else response
                self.assertEqual(metadata["model"], "configured-model")
                self.assertGreaterEqual(metadata["duration_seconds"], 0)
                if streaming:
                    self.assertEqual([name for name, _ in response].count("metadata"), 1)
                    self.assertEqual([name for name, _ in response].count("usage"), 1)
                    self.assertEqual(response[-1], ("done", {}))

    async def request_chat(self, streaming, reply, *, usage_by_round=(), fallback_first_round=False, session_id=None, expected_status=200, expected_model="test-model"):
        requests = []

        def respond(request):
            body = json.loads(request.content)
            self.assertEqual(body.get("stream", False), streaming)
            self.assertEqual(request.headers.get("authorization"), "Bearer test-key")
            if fallback_first_round and not requests and "stream_options" in body:
                return httpx.Response(400, json={"error": {"message": "Unsupported parameter: stream_options"}})
            round_index = len(requests)
            requests.append(body)
            result = reply(body["messages"])
            if isinstance(result, httpx.Response):
                return result
            reports = usage_by_round[round_index] if round_index < len(usage_by_round) else ()
            return completion_response(result, streaming, reports)

        self.mcp.reset_mock()
        llm_http = httpx.AsyncClient(transport=httpx.MockTransport(respond))
        async with AsyncOpenAI(
            base_url="http://llm.test/v1", api_key="test-key", http_client=llm_http,
        ) as llm:
            with patch.object(agent.llm, "client", llm), patch.object(agent, "mcp", self.mcp):
                async with httpx.AsyncClient(
                    transport=httpx.ASGITransport(app=app), base_url="http://backend.test",
                ) as client:
                    path = "/api/chat/stream" if streaming else "/api/chat"
                    payload = {"message": QUESTION} | ({"session_id": session_id} if session_id else {})
                    response = await client.post(path, json=payload)

        self.assertEqual(response.status_code, expected_status)
        self.mcp.list_tools.assert_awaited_once()
        if not streaming:
            return response.json(), requests
        return self.parse_stream(response, expected_model=expected_model), requests

    def parse_stream(self, response, *, expected_model="test-model"):
        self.assertIn("text/event-stream", response.headers["content-type"])
        events = []
        for block in response.text.strip().split("\n\n"):
            event, data = block.splitlines()
            events.append((event.removeprefix("event: "), json.loads(data.removeprefix("data: "))))
        self.assertEqual(events[-1], ("done", {}))
        metadata = [data for event, data in events if event == "metadata"]
        self.assertEqual(len(metadata), 1)
        self.assertEqual(events[-2], ("metadata", metadata[0]))
        self.assertEqual(metadata[0]["model"], expected_model)
        self.assertGreaterEqual(metadata[0]["duration_seconds"], 0)
        return events

    def assert_answer(self, streaming, response, answer, sources=None, visualization=None):
        expected_sources = [source.model_dump() for source in sources or []]
        expected_visualization = {"map": [], "timeline": [], "network": [], "profile": [], **(visualization or {})}
        if streaming:
            self.assertEqual(
                "".join(data["text"] for event, data in response if event == "answer_delta"),
                answer,
            )
            self.assertEqual(
                [data["sources"] for event, data in response if event == "sources"],
                [expected_sources],
            )
            self.assertEqual(
                [data["visualization"] for event, data in response if event == "visualization"],
                [expected_visualization],
            )
        else:
            self.assertEqual(set(response), {"answer", "sources", "visualization", "usage", "model", "duration_seconds"})
            self.assertEqual(response["model"], "test-model")
            self.assertGreaterEqual(response["duration_seconds"], 0)
            self.assertEqual({key: value for key, value in response.items() if key not in ("usage", "model", "duration_seconds")}, {
                "answer": answer, "sources": expected_sources, "visualization": expected_visualization,
            })

    def assert_public_usage(self, streaming, response, input_tokens, output_tokens, llm_calls):
        expected = {"input_tokens": input_tokens, "output_tokens": output_tokens, "llm_calls": llm_calls}
        if streaming:
            self.assertEqual([data for event, data in response if event == "usage"], [expected])
            self.assertEqual(response[-3], ("usage", expected))
            self.assertEqual(response[-2][0], "metadata")
            self.assertEqual(response[-1], ("done", {}))
        else:
            self.assertEqual(response["usage"], expected)

    def assert_usage(self, records, streaming, rounds, totals, *, subtotals=None, outcome="completed"):
        mode = "streaming" if streaming else "non_streaming"
        self.assertEqual(len(records), len(rounds) + 1)
        request_id = None
        for index, record in enumerate(records):
            self.assertEqual(record.levelname, "INFO")
            event, fields = usage_log(record)
            if request_id is None:
                request_id = fields["request_id"]
                self.assertRegex(request_id, r"^[0-9a-f]{32}$")
            expected = {"request_id": request_id, "mode": mode}
            if index < len(rounds):
                self.assertEqual(event, "llm_usage")
                input_tokens, output_tokens, total_tokens, http_attempts = rounds[index]
                expected.update(round=index + 1, model="test-model", http_attempts=http_attempts)
            else:
                self.assertEqual(event, "chat_usage")
                input_tokens, output_tokens, total_tokens = totals
                subtotal_in, subtotal_out = subtotals if subtotals is not None else totals[:2]
                expected.update(
                    llm_calls=len(rounds), input_tokens_subtotal=subtotal_in,
                    output_tokens_subtotal=subtotal_out, outcome=outcome,
                )
            expected.update(input_tokens=input_tokens, output_tokens=output_tokens, total_tokens=total_tokens)
            self.assertEqual(fields, {key: str(value) for key, value in expected.items()})

    async def test_sequential_calls_use_prior_results_and_keep_history(self):
        place = {"items": [{"uuid": "place-from-first-result", "name": "Frankfurt am Main"}]}
        regest_id = "a1234567-89ab-cdef-0123-456789abcdef"
        url = f"https://www.regesta-imperii.de/id/{regest_id}"
        records = {"items": [{"identifier": "[RI XIII] H. 4 n. 41", "urn": regest_id, "url": url}]}
        expected_answer = "Ein Treffer ist [RI XIII] H. 4 n. 41."
        first_args = {"name": "Frankfurt am Main"}
        first_call = tool_call("call-place", "resolve_place", first_args)

        def reply(messages):
            if len(messages) == 2:
                return tool_turn(first_call)
            if len(messages) == 4:
                place_uuid = json.loads(messages[-1]["content"])["items"][0]["uuid"]
                return tool_turn(tool_call("call-records", "load_records", {"entity_uuid": place_uuid}))
            return {"content": expected_answer}

        for streaming in (False, True):
            with self.subTest(streaming=streaming):
                self.mcp.call_tool.side_effect = [
                    CallToolResult(content=[], structured_content=place),
                    CallToolResult(content=[TextContent(type="text", text=json.dumps(records))]),
                ]
                with self.assertLogs(USAGE_LOGGER, level="INFO") as logs:
                    response, requests = await self.request_chat(streaming, reply, usage_by_round=(
                        ({"prompt_tokens": 100, "completion_tokens": 20},),
                        ({"prompt_tokens": 150, "completion_tokens": 30},) * 2,
                        ({"prompt_tokens": 200, "completion_tokens": 50},),
                    ))
                attempts = 1 if streaming else "unknown"
                self.assert_usage(logs.records, streaming, [
                    (100, 20, 120, attempts), (150, 30, 180, attempts), (200, 50, 250, attempts),
                ], (450, 100, 550))
                self.assert_public_usage(streaming, response, 450, 100, 3)
                usage_output = "\n".join(logs.output)
                for content in (
                    "Du bist ein historischer Assistent", QUESTION, "test-key",
                    place["items"][0]["uuid"], UNSUPPORTED_TEXT, expected_answer,
                ):
                    self.assertNotIn(content, usage_output)
                self.assert_answer(streaming, response, expected_answer, [
                    Source(identifier="[RI XIII] H. 4 n. 41", urn=regest_id, url=url, cited=True),
                ])
                second_args = {"entity_uuid": place["items"][0]["uuid"]}
                self.assertEqual(self.mcp.call_tool.await_args_list, [
                    call("resolve_place", first_args), call("load_records", second_args),
                ])
                self.assertEqual(len(requests), 3)
                for request in requests:
                    self.assertEqual(request["tools"][0], {
                        "type": "function",
                        "function": {
                            "name": self.tools[0].name,
                            "description": self.tools[0].description,
                            "parameters": self.tools[0].input_schema,
                        },
                    })
                self.assertIn("ausschließlich", requests[0]["messages"][0]["content"])
                self.assertEqual(requests[0]["messages"][1], {"role": "user", "content": QUESTION})
                self.assertEqual(requests[1]["messages"], requests[0]["messages"] + [
                    {"role": "assistant", **tool_turn(first_call)},
                    {"role": "tool", "tool_call_id": "call-place", "content": json.dumps(place)},
                ])
                second_call = tool_call("call-records", "load_records", second_args)
                self.assertEqual(requests[2]["messages"], requests[1]["messages"] + [
                    {"role": "assistant", **tool_turn(second_call)},
                    {"role": "tool", "tool_call_id": "call-records", "content": json.dumps(records)},
                ])
                if streaming:
                    self.assertEqual([event for event, _ in response], [
                        "round_start", "tool_start", "tool_end", "round_start", "tool_start", "tool_end", "round_start", "answer_delta", "sources",
                        "visualization", "usage", "metadata", "done",
                    ])

    async def test_missing_and_empty_evidence_produces_unverified_answer(self):
        results = {
            "no call": None,
            "no content": CallToolResult(content=[]),
            "empty list with metadata": CallToolResult(content=[], structured_content={
                "query": {"name": "Frankfurt am Main"}, "total": 0, "items": [],
            }),
            "missing regest": CallToolResult(content=[], structured_content={
                "query": {"identifier": "[RI XIII] H. 4 n. 41"}, "regest": None,
            }),
            "empty text JSON": CallToolResult(content=[TextContent(type="text", text="[]")]),
        }
        for streaming in (False, True):
            for label, result in results.items():
                with self.subTest(streaming=streaming, result=label):
                    def reply(messages):
                        if result is not None and len(messages) == 2:
                            return tool_turn(tool_call("call-empty", "load_records", {}))
                        return {"content": UNSUPPORTED_TEXT}

                    self.mcp.call_tool.return_value = result
                    response, requests = await self.request_chat(streaming, reply)
                    self.assert_answer(streaming, response, UNVERIFIED_ANSWER)
                    if result is None:
                        self.mcp.call_tool.assert_not_awaited()
                    else:
                        message = requests[-1]["messages"][-1]
                        self.assertEqual(message["role"], "tool")
                        self.assertEqual(message["tool_call_id"], "call-empty")
                        self.assertIn("keine verwertbaren Treffer", message["content"])

    async def test_invalid_tool_call_preserves_error_and_logs_without_stream_usage(self):
        def reply(_):
            return tool_turn(tool_call("", "load_records", {}))

        for streaming in (False, True):
            with self.subTest(streaming=streaming):
                with (
                    self.assertLogs("backend.agent", level="WARNING"),
                    self.assertLogs(USAGE_LOGGER, level="INFO") as logs,
                ):
                    response, requests = await self.request_chat(
                        streaming, reply, usage_by_round=(({"prompt_tokens": 30, "completion_tokens": 5},),),
                    )

                self.assertEqual(len(requests), 1)
                self.mcp.call_tool.assert_not_awaited()
                attempts = 1 if streaming else "unknown"
                self.assert_usage(logs.records, streaming, [(30, 5, 35, attempts)], (30, 5, 35), outcome="failed")
                if streaming:
                    self.assertEqual(response, [
                        ("round_start", {"round": 1}),
                        ("error", {"message": INVALID_TOOL_CALL_MESSAGE}),
                        ("visualization", {"visualization": {"map": [], "timeline": [], "network": [], "profile": []}}),
                        ("metadata", response[-2][1]),
                        ("done", {}),
                    ])
                else:
                    self.assert_answer(False, response, INVALID_TOOL_CALL_MESSAGE)
                    self.assert_public_usage(False, response, 30, 5, 1)

    async def test_single_invocation_logs_reported_zeroes(self):
        for streaming in (False, True):
            with self.subTest(streaming=streaming):
                with self.assertLogs(USAGE_LOGGER, level="INFO") as logs:
                    response, _ = await self.request_chat(
                        streaming, lambda _: {"content": UNSUPPORTED_TEXT},
                        usage_by_round=(({"prompt_tokens": 0, "completion_tokens": 0},),),
                    )

                attempts = 1 if streaming else "unknown"
                self.assert_usage(logs.records, streaming, [(0, 0, 0, attempts)], (0, 0, 0))
                self.assert_public_usage(streaming, response, 0, 0, 1)

    async def test_malformed_provider_usage_preserves_chat_and_the_valid_count(self):
        invalid_counts = ("invalid usage fixture", True, -4)
        for streaming in (False, True):
            for invalid_count in invalid_counts:
                with self.subTest(streaming=streaming, invalid_count=invalid_count):
                    with self.assertLogs(USAGE_LOGGER, level="INFO") as logs:
                        response, _ = await self.request_chat(
                            streaming, lambda _: {"content": UNSUPPORTED_TEXT},
                            usage_by_round=(({"prompt_tokens": invalid_count, "completion_tokens": 4},),),
                        )
                    self.assert_answer(streaming, response, UNVERIFIED_ANSWER)
                    attempts = 1 if streaming else "unknown"
                    self.assert_usage(logs.records, streaming, [("unknown", 4, "unknown", attempts)],
                                      ("unknown", 4, "unknown"))
                    self.assert_public_usage(streaming, response, None, 4, 1)

    async def test_incomplete_intermediate_usage_preserves_available_totals_and_subtotals(self):
        def reply(messages):
            if len(messages) < 6:
                return tool_turn(tool_call(f"call-record-{len(messages)}", "load_records", {}))
            return {"content": UNSUPPORTED_TEXT}

        unknown = "unknown"
        cases = (
            ("missing usage", (), (unknown, unknown, unknown), (unknown, unknown, unknown), (300, 70)),
            ("missing input", ({"completion_tokens": 30},), (unknown, 30, unknown), (unknown, 100, unknown), (300, 100)),
            ("missing output", ({"prompt_tokens": 150},), (150, unknown, unknown), (450, unknown, unknown), (450, 70)),
        )
        self.mcp.call_tool.return_value = CallToolResult(content=[])
        for streaming in (False, True):
            for label, intermediate_usage, intermediate_counts, totals, subtotals in cases:
                with self.subTest(streaming=streaming, missing=label):
                    with self.assertLogs(USAGE_LOGGER, level="INFO") as logs:
                        response, requests = await self.request_chat(streaming, reply, usage_by_round=(
                            ({"prompt_tokens": 100, "completion_tokens": 20},),
                            intermediate_usage,
                            ({"prompt_tokens": 200, "completion_tokens": 50},),
                        ))
                    self.assert_answer(streaming, response, UNVERIFIED_ANSWER)
                    self.assertEqual(len(requests), 3)
                    attempts = 1 if streaming else unknown
                    self.assert_usage(logs.records, streaming, [
                        (100, 20, 120, attempts), (*intermediate_counts, attempts), (200, 50, 250, attempts),
                    ], totals, subtotals=subtotals)
                    input_tokens, output_tokens, _ = totals
                    self.assert_public_usage(
                        streaming, response,
                        None if input_tokens == unknown else input_tokens,
                        None if output_tokens == unknown else output_tokens,
                        3,
                    )

    async def test_stream_fallback_and_missing_usage_count_as_one_logical_round(self):
        def reply(messages):
            if len(messages) == 2:
                return tool_turn(tool_call("call-record", "load_records", {}))
            return {"content": UNSUPPORTED_TEXT}

        self.mcp.call_tool.return_value = CallToolResult(content=[])
        with self.assertLogs(USAGE_LOGGER, level="INFO") as logs:
            response, requests = await self.request_chat(True, reply, fallback_first_round=True, usage_by_round=(
                (), ({"prompt_tokens": 30, "completion_tokens": 5},),
            ))

        self.assertEqual(len(requests), 2)
        self.assertNotIn("stream_options", requests[0])
        self.assertEqual(requests[1]["stream_options"], {"include_usage": True})
        self.assert_usage(logs.records, True, [
            ("unknown", "unknown", "unknown", 2), (30, 5, 35, 1),
        ], ("unknown", "unknown", "unknown"), subtotals=(30, 5))
        self.assert_public_usage(True, response, None, None, 2)

    async def test_failed_completion_keeps_known_subtotals_and_does_not_count_sdk_retry_as_round(self):
        final_http_attempts = 0

        def reply(messages):
            nonlocal final_http_attempts
            if len(messages) == 2:
                return tool_turn(tool_call("call-record", "load_records", {}))
            final_http_attempts += 1
            if final_http_attempts == 1:
                return httpx.Response(503, headers={"retry-after-ms": "1"})
            return httpx.Response(400, json={"error": {"message": "Provider error"}})

        self.mcp.call_tool.return_value = CallToolResult(content=[])
        with (
            self.assertLogs(USAGE_LOGGER, level="INFO") as logs,
            self.assertRaisesRegex(BadRequestError, "Provider error"),
        ):
            await self.request_chat(False, reply, usage_by_round=(
                ({"prompt_tokens": 100, "completion_tokens": 20},),
            ))

        self.assertEqual(final_http_attempts, 2)
        self.assert_usage(logs.records, False, [
            (100, 20, 120, "unknown"), ("unknown", "unknown", "unknown", "unknown"),
        ], ("unknown", "unknown", "unknown"), subtotals=(100, 20), outcome="failed")

    async def test_interrupted_stream_logs_reported_counts_and_keeps_sse_error(self):
        usage = {"prompt_tokens": 13}
        partial_response = completion_response({"content": UNSUPPORTED_TEXT}, True, (usage,))
        body = partial_response.text.removesuffix("data: [DONE]\n\n")
        body += 'data: {"error": {"message": "Connection interrupted"}}\n\n'

        def reply(_):
            return httpx.Response(200, headers={"Content-Type": "text/event-stream"}, text=body)

        with self.assertLogs(USAGE_LOGGER, level="INFO") as logs, self.assertLogs("backend.agent", level="ERROR"):
            events, _ = await self.request_chat(True, reply)

        self.assertEqual(events[0], ("round_start", {"round": 1}))
        self.assertEqual(events[1], ("error", {"message": "Der KI-Dienst ist derzeit nicht verfügbar. Bitte versuche es später erneut."}))
        self.assertEqual([event for event, _ in events], ["round_start", "error", "visualization", "metadata", "done"])
        self.assert_usage(logs.records, True, [(13, "unknown", "unknown", 1)],
                          (13, "unknown", "unknown"), outcome="failed")

    async def test_cancelled_completion_keeps_usage_from_finished_rounds(self):
        blocked = asyncio.Event()

        class PausedCompletion(httpx.AsyncByteStream):
            async def __aiter__(self):
                yield b'{"object":"chat.completion"'
                blocked.set()
                await asyncio.Future()

        def reply(messages):
            if len(messages) == 2:
                return tool_turn(tool_call("call-record", "load_records", {}))
            return httpx.Response(200, headers={"Content-Type": "application/json"}, stream=PausedCompletion())

        self.mcp.call_tool.return_value = CallToolResult(content=[])
        with self.assertLogs(USAGE_LOGGER, level="INFO") as logs:
            task = asyncio.create_task(self.request_chat(False, reply, usage_by_round=(
                ({"prompt_tokens": 25, "completion_tokens": 4},),
            )))
            try:
                await asyncio.wait_for(blocked.wait(), timeout=2)
            finally:
                task.cancel()
                with self.assertRaises(asyncio.CancelledError):
                    await task

        self.assert_usage(logs.records, False, [
            (25, 4, 29, "unknown"), ("unknown", "unknown", "unknown", "unknown"),
        ], ("unknown", "unknown", "unknown"), subtotals=(25, 4), outcome="cancelled")

    async def test_cancelled_stream_logs_usage_and_propagates_task_cancellation(self):
        blocked = asyncio.Event()
        partial_response = completion_response(
            {"content": UNSUPPORTED_TEXT}, True, ({"prompt_tokens": 17},),
        )

        class PausedBody(httpx.AsyncByteStream):
            async def __aiter__(self):
                yield partial_response.content.removesuffix(b"data: [DONE]\n\n")
                blocked.set()
                await asyncio.Future()

        def reply(_):
            return httpx.Response(200, headers={"Content-Type": "text/event-stream"}, stream=PausedBody())

        with self.assertLogs(USAGE_LOGGER, level="INFO") as logs:
            task = asyncio.create_task(self.request_chat(True, reply))
            try:
                await asyncio.wait_for(blocked.wait(), timeout=2)
            finally:
                task.cancel()
                with self.assertRaises(asyncio.CancelledError):
                    await task

        self.assert_usage(logs.records, True, [(17, "unknown", "unknown", 1)],
                          (17, "unknown", "unknown"), outcome="cancelled")

    async def test_asgi_disconnect_closes_suspended_stream_and_logs_summary(self):
        def respond(_):
            return completion_response(
                {"content": UNSUPPORTED_TEXT, "reasoning_content": "Analysis"}, True,
                ({"prompt_tokens": 20}, {"prompt_tokens": 20, "completion_tokens": 5}),
            )

        llm_http = httpx.AsyncClient(transport=httpx.MockTransport(respond))
        async with AsyncOpenAI(base_url="http://llm.test/v1", api_key="test-key", http_client=llm_http) as llm:
            with patch.object(agent.llm, "client", llm), patch.object(agent, "mcp", self.mcp):
                for spec_version, disconnect_on in (
                    ("2.4", "headers"), ("2.4", "reasoning_delta"), ("2.3", "reasoning_delta"), ("2.4", "visualization"),
                ):
                    with self.subTest(spec_version=spec_version, disconnect_on=disconnect_on):
                        disconnect = asyncio.Event()
                        attempted_frames = []

                        async def send(message):
                            event = "headers"
                            if message["type"] == "http.response.body":
                                event = message["body"].split(b"\n", 1)[0].removeprefix(b"event: ").decode()
                                attempted_frames.append(event)
                            if event != disconnect_on:
                                return
                            if spec_version == "2.4":
                                raise OSError("Client disconnected")
                            disconnect.set()
                            await asyncio.Future()

                        async def receive():
                            await disconnect.wait()
                            return {"type": "http.disconnect"}

                        response = await chat_stream(ChatRequest(message=QUESTION))
                        scope = {"type": "http", "asgi": {"spec_version": spec_version}}
                        with self.assertLogs(USAGE_LOGGER, level="INFO") as logs:
                            if spec_version == "2.4":
                                with self.assertRaises(ClientDisconnect):
                                    await response(scope, receive, send)
                            else:
                                await asyncio.wait_for(response(scope, receive, send), timeout=2)

                        self.assertNotIn("usage", attempted_frames)
                        if disconnect_on == "headers":
                            self.assert_usage(logs.records, True, [], (0, 0, 0), outcome="cancelled")
                        elif disconnect_on == "visualization":
                            self.assert_usage(logs.records, True, [(20, 5, 25, 1)], (20, 5, 25), outcome="cancelled")
                        else:
                            self.assert_usage(logs.records, True, [(20, "unknown", "unknown", 1)],
                                              (20, "unknown", "unknown"), outcome="cancelled")

    async def test_concurrent_chat_endpoints_on_shared_agent_keep_separate_usage(self):
        fixtures = {
            "first question": (False, "[RI XIII] H. 4 n. 41", ((11, 3), (16, 5))),
            "second question": (True, "[RI XIII] H. 4 n. 42", ((47, 8), (54, 9))),
        }
        overlap_by_round = (asyncio.Barrier(2), asyncio.Barrier(2))

        async def respond(request):
            body = json.loads(request.content)
            messages = body["messages"]
            question = messages[1]["content"]
            round_index = (len(messages) - 2) // 2
            streaming, signature, reports = fixtures[question]
            self.assertEqual(body.get("stream", False), streaming)
            await asyncio.wait_for(overlap_by_round[round_index].wait(), timeout=2)

            if round_index == 0:
                message = tool_turn(tool_call("call-record", "load_records", {"identifier": signature}))
            else:
                message = {"content": f"Siehe {signature}."}
            input_tokens, output_tokens = reports[round_index]
            return completion_response(message, streaming, (
                {"prompt_tokens": input_tokens, "completion_tokens": output_tokens},
            ))

        def load_record(name, arguments):
            self.assertEqual(name, "load_records")
            return CallToolResult(content=[], structured_content={"items": [{"identifier": arguments["identifier"]}]})

        self.mcp.call_tool.side_effect = load_record
        llm_http = httpx.AsyncClient(transport=httpx.MockTransport(respond))
        async with AsyncOpenAI(base_url="http://llm.test/v1", api_key="test-key", http_client=llm_http) as llm:
            with patch.object(agent.llm, "client", llm), patch.object(agent, "mcp", self.mcp):
                async with httpx.AsyncClient(
                    transport=httpx.ASGITransport(app=app), base_url="http://backend.test",
                ) as client:
                    with self.assertLogs(USAGE_LOGGER, level="INFO") as logs:
                        responses = await asyncio.gather(
                            client.post("/api/chat", json={"message": "first question"}),
                            client.post("/api/chat/stream", json={"message": "second question"}),
                        )

        by_request = {}
        for record in logs.records:
            _, fields = usage_log(record)
            by_request.setdefault(fields["request_id"], []).append(record)
        self.assertEqual(len(by_request), 2)
        by_mode = {usage_log(records[0])[1]["mode"]: records for records in by_request.values()}
        self.assertEqual(set(by_mode), {"non_streaming", "streaming"})
        self.assertEqual(self.mcp.list_tools.await_count, 2)
        self.assertCountEqual(self.mcp.call_tool.await_args_list, [
            call("load_records", {"identifier": signature}) for _, signature, _ in fixtures.values()
        ])

        for response, (streaming, signature, reports) in zip(responses, fixtures.values(), strict=True):
            self.assertEqual(response.status_code, 200)
            public_response = self.parse_stream(response) if streaming else response.json()
            self.assert_answer(streaming, public_response, f"Siehe {signature}.", [
                Source(identifier=signature, cited=True),
            ])
            attempts = 1 if streaming else "unknown"
            rounds = [
                (input_tokens, output_tokens, input_tokens + output_tokens, attempts)
                for input_tokens, output_tokens in reports
            ]
            total_input = sum(input_tokens for input_tokens, _ in reports)
            total_output = sum(output_tokens for _, output_tokens in reports)
            self.assert_public_usage(streaming, public_response, total_input, total_output, len(reports))
            mode = "streaming" if streaming else "non_streaming"
            self.assert_usage(by_mode[mode], streaming, rounds, (total_input, total_output, total_input + total_output))

    async def test_validates_complete_scripted_answer_before_publishing(self):
        record = {"identifier": "[RI XIII] H. 4 n. 41", "date": "1442 Mai 30"}
        scenarios = [
            ("In **RI XIII, Heft 4, Nr. 41** steht …", True, True, True),
            ("Erfunden: [RI XIII] H. 4 n. 99999.", True, False, False),
            ("[RI XIII] H. 4 n. 41 und 99999.", True, False, False),
            ("[RI XIII] H. 4 n. 41; n. 99999.", True, False, False),
            ("[RI XIII] H. 4 n. 41 und 99999 (vgl. dort).", True, False, False),
            ("[RI XIII] H. 4 n. 41, 14. August 1442 sowie 2,5 Mark.", True, True, True),
            ("Siehe Regest Nr. 41.", True, False, False),
            ("[RI XIII] H. 4 n. 41", False, False, False),
            ("Das Regest ist vom 30. Mai 1442.", True, True, False),
        ]
        for streaming in (False, True):
            for draft, retrieved, accepted, cited in scenarios:
                with self.subTest(streaming=streaming, draft=draft, retrieved=retrieved):
                    def reply(messages):
                        if len(messages) == 2:
                            return tool_turn(tool_call("call-record", "load_records", record))
                        return {"content": draft}

                    self.mcp.call_tool.return_value = CallToolResult(content=[], structured_content={
                        "query": record,
                        "items": [record] if retrieved else [],
                    })
                    response, requests = await self.request_chat(streaming, reply)
                    sources = [Source(**record, cited=cited)] if retrieved else []
                    self.assert_answer(
                        streaming, response, draft if accepted else REJECTED_ANSWER, sources,
                    )
                    # A rejected draft gets one correction attempt.
                    self.assertEqual(len(requests), 2 if accepted else 3)
                    if streaming:
                        self.assertEqual([event for event, _ in response[-6:]], [
                            "answer_delta", "sources", "visualization", "usage", "metadata", "done",
                        ])

    async def test_unsupported_citation_is_corrected_before_publishing(self):
        record = {"identifier": "[RI XIII] H. 4 n. 41"}
        draft = "Belegt: [RI XIII] H. 4 n. 41, erfunden: [RI XIII] H. 4 n. 99999."
        corrected = "Belegt: [RI XIII] H. 4 n. 41."

        def reply(messages):
            if len(messages) == 2:
                return tool_turn(tool_call("call-record", "load_records", {}))
            return {"content": draft if len(messages) == 4 else corrected}

        self.mcp.call_tool.return_value = CallToolResult(content=[], structured_content={"items": [record]})
        for streaming in (False, True):
            with self.subTest(streaming=streaming):
                response, requests = await self.request_chat(streaming, reply)
                self.assert_answer(streaming, response, corrected, [Source(**record, cited=True)])
                self.assertEqual(len(requests), 3)
                assistant, instruction = requests[-1]["messages"][-2:]
                self.assertEqual(assistant, {"role": "assistant", "content": draft})
                self.assertEqual(instruction["role"], "user")
                self.assertIn("[RI XIII] H. 4 n. 99999", instruction["content"])
                self.assertNotIn("n. 41", instruction["content"])

    async def test_correction_may_load_the_missing_record(self):
        identifiers = {"first": "[RI XIII] H. 4 n. 41", "second": "Chmel n. 676"}
        answer = "[RI XIII] H. 4 n. 41 und Chmel n. 676."

        def reply(messages):
            if len(messages) == 2:
                return tool_turn(tool_call("first", "load_records", {"key": "first"}))
            if len(messages) == 6:
                return tool_turn(tool_call("second", "load_records", {"key": "second"}))
            return {"content": answer}

        async def load(name, arguments):
            record = {"identifier": identifiers[arguments["key"]]}
            return CallToolResult(content=[], structured_content={"items": [record]})

        self.mcp.call_tool.side_effect = load
        for streaming in (False, True):
            with self.subTest(streaming=streaming):
                response, _ = await self.request_chat(streaming, reply)
                self.assert_answer(streaming, response, answer, [
                    Source(identifier=identifier, cited=True) for identifier in identifiers.values()
                ])

    async def test_answers_without_tools_after_the_last_tool_round(self):
        record = {"identifier": "[RI XIII] H. 4 n. 41"}
        supported = "[RI XIII] H. 4 n. 41."
        unsupported = "[RI XIII] H. 4 n. 99999."

        self.mcp.call_tool.return_value = CallToolResult(content=[], structured_content={"items": [record]})
        for final_answer, expected, cited, request_count in (
            (supported, supported, True, MAX_TOOL_ROUNDS + 1),
            (unsupported, REJECTED_ANSWER, False, MAX_TOOL_ROUNDS + 2),
        ):
            def reply(messages):
                round_number = sum(message["role"] == "tool" for message in messages)
                if round_number < MAX_TOOL_ROUNDS:
                    return tool_turn(tool_call(f"call-{round_number}", "load_records", {}))
                return {"content": final_answer}

            for streaming in (False, True):
                with self.subTest(streaming=streaming, final_answer=final_answer):
                    response, requests = await self.request_chat(streaming, reply)
                    self.assert_answer(streaming, response, expected, [Source(**record, cited=cited)])
                    self.assertEqual(len(requests), request_count)
                    self.assertIn("tools", requests[MAX_TOOL_ROUNDS - 1])
                    for request in requests[MAX_TOOL_ROUNDS:]:
                        self.assertNotIn("tools", request)

    async def test_collects_and_merges_records_across_rounds(self):
        signature = "[RI XIII] H. 4 n. 21"
        appendix = "Chmel, Anh. n. CA-3"
        other = "[RI XIII] Suppl. 1 n. 147a"
        text = "Das ausführliche Regest."
        date = "1442 Mai 30"
        url = "https://www.regesta-imperii.de/id/1442-05-30_1_0_13_0_0_558_558"
        record = {"identifier": signature, "summary": "Auszug", "date": date, "url": url}
        detail = {
            "identifier": "RI XIII, Heft 4, Nr. 21",
            "summary": text,
            "summary_truncated": False,
            "archival_history": {"text": "Überlieferung", "truncated": False},
            "duplicates": [{"identifier": appendix}],
        }
        answer = f"Siehe {signature} und {appendix}."

        def reply(messages):
            if len(messages) == 2:
                return tool_turn(tool_call("call-search", "load_records", {}))
            if len(messages) == 4:
                return tool_turn(tool_call("call-detail", "load_records", {"identifier": signature}))
            return {"content": answer}

        for streaming in (False, True):
            with self.subTest(streaming=streaming):
                self.mcp.call_tool.side_effect = [
                    CallToolResult(content=[], structured_content={
                        "items": [record, {"identifier": other}, {"url": url}],
                    }),
                    CallToolResult(content=[TextContent(type="text", text=json.dumps({"regest": detail}))]),
                ]
                response, requests = await self.request_chat(streaming, reply)
                self.assertEqual(len(requests), 3)
                self.assert_answer(streaming, response, answer, [
                    Source(**record, text=text, text_truncated=False, cited=True,
                           archival_history=detail["archival_history"], duplicates=[appendix]),
                    Source(identifier=other),
                    Source(identifier=appendix, cited=True),
                ])

    async def test_failed_mcp_result_cannot_support_its_signature(self):
        signature = "[RI XIII] H. 4 n. 41"

        def reply(messages):
            if len(messages) == 2:
                return tool_turn(tool_call("call-error", "load_records", {}))
            return {"content": signature}

        self.mcp.call_tool.return_value = CallToolResult(
            content=[], structured_content={"regest": {"identifier": signature}}, is_error=True,
        )
        for streaming in (False, True):
            with self.subTest(streaming=streaming), self.assertLogs("backend.agent", level="ERROR"):
                response, _ = await self.request_chat(streaming, reply)
                self.assert_answer(streaming, response, REJECTED_ANSWER)

    async def test_recoverable_error_is_corrected_and_traced(self):
        for streaming in (False, True):
            for parameter in ("date_from", "heft"):
                error = {"error": {"code": "invalid_parameter", "message": "Ungültiger Wert", "parameter": parameter}}
                def reply(messages):
                    if len(messages) == 2:
                        return tool_turn(tool_call("bad", "load_records", {parameter: "bad"}))
                    if len(messages) == 4:
                        self.assertEqual(messages[-1]["tool_call_id"], "bad")
                        self.assertEqual(json.loads(messages[-1]["content"]), error)
                        return tool_turn(tool_call("fixed", "load_records", {}))
                    return {"content": "Die Abfrage ergab null Regesten."}
                self.mcp.call_tool.side_effect = [
                    CallToolResult(content=[TextContent(type="text", text=json.dumps(error))],
                                   structured_content=error if parameter == "heft" else None, is_error=True),
                    CallToolResult(content=[], structured_content={"total": 0}),
                ]
                with tempfile.TemporaryDirectory() as tmp, patch.object(settings, "session_log", True), patch.object(settings, "session_log_dir", tmp):
                    response, requests = await self.request_chat(streaming, reply, session_id="error-test")
                    entry = json.loads(next(Path(tmp).rglob("*.json")).read_text())["questions"][0]
                self.assertEqual(len(requests), 3)
                self.assertEqual([c["id"] for c in entry["tool_calls"]], ["bad", "fixed"])
                self.assertEqual(entry["tool_calls"][0]["result"], error)
                self.assertEqual(entry["tool_calls"][0]["status"], "error")
                self.assert_answer(streaming, response, "Die Abfrage ergab null Regesten.")

    async def test_mcp_discovery_failures_and_empty_registry(self):
        from backend.agent import MCP_FAILURE_MESSAGE
        failures = (
            httpx2.ConnectError("[Errno -2] Name or service not known: private-secret"),
            ExceptionGroup("transport", [httpx2.ConnectError("private-secret")]),
            None,  # Successful discovery of an empty registry is a distinct service failure.
        )
        for failure in failures:
            for streaming in (False, True):
                with self.subTest(failure=type(failure).__name__, streaming=streaming):
                    self.mcp.list_tools.side_effect = failure
                    self.mcp.list_tools.return_value = []
                    with tempfile.TemporaryDirectory() as tmp, patch.object(settings, "session_log", True), \
                            patch.object(settings, "session_log_dir", tmp), \
                            patch.object(agent.llm, "complete", new_callable=AsyncMock) as complete, \
                            patch.object(agent.llm, "stream") as stream, \
                            self.assertLogs(USAGE_LOGGER, level="INFO") as logs, \
                            self.assertLogs("backend.agent", level="ERROR") as diagnostics:
                        response, requests = await self.request_chat(
                            streaming, lambda _: self.fail("LLM must not be invoked"),
                            session_id="discovery-test", expected_status=200 if streaming else 503,
                        )
                        entry = json.loads(next(Path(tmp).rglob("*.json")).read_text())["questions"][0]
                    complete.assert_not_awaited()
                    stream.assert_not_called()
                    self.assertEqual(requests, [])
                    self.mcp.call_tool.assert_not_awaited()
                    self.assert_usage(logs.records, streaming, [], (0, 0, 0), outcome="failed")
                    self.assertEqual(entry["outcome"], "failed")
                    self.assertEqual(entry["error"], MCP_FAILURE_MESSAGE)
                    self.assertIsNone(entry["answer"])
                    self.assertEqual(entry["usage"]["llm_calls"], 0)
                    self.assertNotIn("private-secret", json.dumps(response))
                    self.assertIn("returned no tools" if failure is None else "discovery failed", diagnostics.output[0])
                    if streaming:
                        self.assertEqual([event for event, _ in response], ["error", "visualization", "metadata", "done"])
                        self.assertEqual(response[0], ("error", {"message": MCP_FAILURE_MESSAGE}))
                    else:
                        self.assertEqual(response, {"detail": MCP_FAILURE_MESSAGE})

    async def test_mcp_infrastructure_failure_stops_and_is_traced(self):
        from backend.agent import MCP_FAILURE_MESSAGE
        for streaming in (False, True):
            for failure in (ConnectionError("private-url-secret"), CallToolResult(content=[], is_error=True,
                    structured_content={"error": {"code": "db_unavailable", "message": "Datenbank nicht verfügbar", "parameter": None}})):
                self.mcp.call_tool.side_effect = [failure]
                def reply(messages):
                    self.assertEqual(len(messages), 2)
                    return tool_turn(tool_call("failed", "load_records", {}))
                with tempfile.TemporaryDirectory() as tmp, patch.object(settings, "session_log", True), patch.object(settings, "session_log_dir", tmp):
                    response, requests = await self.request_chat(streaming, reply, session_id="infra-test", expected_status=200 if streaming else 503)
                    entry = json.loads(next(Path(tmp).rglob("*.json")).read_text())["questions"][0]
                self.assertEqual(len(requests), 1)
                self.assertEqual(entry["outcome"], "failed")
                self.assertEqual(entry["tool_calls"][0]["id"], "failed")
                self.assertEqual(entry["tool_calls"][0]["status"], "error")
                self.assertNotIn("private-url-secret", json.dumps(entry))
                if streaming:
                    tool_end = next(data for event, data in response if event == "tool_end")
                    self.assertEqual(tool_end["id"], "failed")
                    self.assertEqual(tool_end["status"], "error")
                    self.assertEqual(tool_end["summary"], {"error": {"message": MCP_FAILURE_MESSAGE}})
                    self.assertNotIn("private-url-secret", json.dumps(response))
                    self.assertIn(("error", {"message": MCP_FAILURE_MESSAGE}), response)
                    self.assertEqual(response[-2][0], "metadata")
                    self.assertNotIn("answer_delta", [name for name, _ in response])
                else:
                    self.assertEqual(response, {"detail": MCP_FAILURE_MESSAGE})

    async def test_error_does_not_skip_other_calls_in_the_round(self):
        answer = "Die Abfrage ergab null Regesten."
        count = {"items": [], "total_regesta": 0}

        def reply(messages):
            if len(messages) == 2:
                return tool_turn(
                    tool_call("call-error", "resolve_place", {}),
                    tool_call("call-count", "load_records", {}),
                )
            return {"content": answer}

        for streaming in (False, True):
            with self.subTest(streaming=streaming):
                self.mcp.call_tool.side_effect = [
                    CallToolResult(content=[], is_error=True),
                    CallToolResult(content=[], structured_content=count),
                ]
                with self.assertLogs("backend.agent", level="ERROR"), self.assertLogs(USAGE_LOGGER, level="INFO") as logs:
                    response, requests = await self.request_chat(streaming, reply, usage_by_round=(
                        ({"prompt_tokens": 34, "completion_tokens": 6},),
                        ({"prompt_tokens": 41, "completion_tokens": 5},),
                    ))
                self.assertEqual(len(requests), 2)
                attempts = 1 if streaming else "unknown"
                self.assert_usage(logs.records, streaming, [(34, 6, 40, attempts), (41, 5, 46, attempts)], (75, 11, 86))
                self.assert_answer(streaming, response, answer)
                tool_messages = requests[-1]["messages"][-2:]
                self.assertEqual([message["tool_call_id"] for message in tool_messages], [
                    "call-error", "call-count",
                ])
                self.assertEqual(json.loads(tool_messages[-1]["content"]), count)
                if streaming:
                    self.assertEqual([(event, data) for event, data in response if event == "round_start"], [
                        ("round_start", {"round": 1}), ("round_start", {"round": 2}),
                    ])
                    first_round = response.index(("round_start", {"round": 1}))
                    second_round = response.index(("round_start", {"round": 2}))
                    self.assertEqual([data["id"] for event, data in response[first_round:second_round] if event == "tool_start"],
                                     ["call-error", "call-count"])

    async def test_round_limit_terminates_without_a_partial_answer(self):
        def reply(messages):
            round_number = (len(messages) - 2) // 2
            return tool_turn(tool_call(f"call-{round_number}", "load_records", {}))

        for streaming in (False, True):
            with self.subTest(streaming=streaming):
                self.mcp.call_tool.return_value = CallToolResult(
                    content=[], structured_content={"items": [{"summary": "Some evidence"}]},
                )
                # The tool rounds are followed by one request for an answer without tools.
                calls = MAX_TOOL_ROUNDS + 1
                with self.assertLogs(USAGE_LOGGER, level="INFO") as logs:
                    response, requests = await self.request_chat(streaming, reply, usage_by_round=(
                        ({"prompt_tokens": 5, "completion_tokens": 1},),
                    ) * calls)
                attempts = 1 if streaming else "unknown"
                self.assert_usage(logs.records, streaming, [(5, 1, 6, attempts)] * calls,
                                  (5 * calls, calls, 6 * calls), outcome="round_limit")
                self.assertEqual(len(requests), calls)
                self.assertEqual(self.mcp.call_tool.await_count, MAX_TOOL_ROUNDS)
                if streaming:
                    self.assertNotIn("answer_delta", [event for event, _ in response])
                    self.assertNotIn("usage", [event for event, _ in response])
                    event, data = response[-4]
                    self.assertEqual(event, "error")
                    answer = data["message"]
                    self.assertEqual(response[-3], ("visualization", {"visualization": {"map": [], "timeline": [], "network": [], "profile": []}}))
                else:
                    answer = response["answer"]
                    self.assertEqual(response["sources"], [])
                    self.assertEqual(response["visualization"], {"map": [], "timeline": [], "network": [], "profile": []})
                    self.assert_public_usage(False, response, 5 * calls, calls, calls)
                self.assertIn("erlaubten Tool-Runden", answer)
                self.assertIn(UNVERIFIED_ANSWER, answer)

    def register_visualization_tools(self):
        self.tools.extend(Tool(name=name, input_schema={"type": "object"}) for name in ("itinerary", "count_regesta"))

    async def test_collects_map_and_temporal_pages_across_tool_rounds(self):
        self.register_visualization_tools()
        map_without_places = {
            **ITINERARY, "total": 0, "items": [], "without_place": 4,
            "query": {**MAP_QUERY, "heft": "5"},
        }
        decade_counts = {
            **YEAR_COUNTS, "total": 1,
            "query": {**YEAR_COUNTS["query"], "group_by": "decade"},
            "items": [{"group": "1440er", "regesta": 19, "source": None}],
        }
        source = {"identifier": "[RI XIII] H. 4 n. 41", "url": "https://www.regesta-imperii.de/id/1442-08-14_41"}
        answer = "Siehe [RI XIII] H. 4 n. 41."
        listed = [{"identifier": f"[RI XIII] H. 4 n. {n}", "url": f"https://www.regesta-imperii.de/id/{n}"}
                  for n in (50, 51)]

        def reply(messages):
            if len(messages) == 2:
                return tool_turn(tool_call("map-first", "itinerary", {"heft": "4"}),
                                 tool_call("year", "count_regesta", {"group_by": "year"}))
            if len(messages) == 5:
                return tool_turn(tool_call("map-second", "itinerary", {"heft": "5"}),
                                 tool_call("decade", "count_regesta", {"group_by": "decade"}),
                                 tool_call("source", "load_records", {}))
            return {"content": answer}

        expected = {
            "map": [ITINERARY, map_without_places],
            "timeline": [
                {**YEAR_COUNTS, "items": [
                    {**YEAR_COUNTS["items"][0], "start_year": 1442, "end_year": 1442, "uncertain": False},
                    {**YEAR_COUNTS["items"][1], "start_year": 1449, "end_year": 1450, "uncertain": True},
                ]},
                {**decade_counts, "items": [
                    {**decade_counts["items"][0], "start_year": 1440, "end_year": 1449, "uncertain": False},
                ]},
            ],
            "profile": [],
        }
        for streaming in (False, True):
            with self.subTest(streaming=streaming):
                self.mcp.call_tool.side_effect = [
                    CallToolResult(content=[], structured_content=ITINERARY),
                    CallToolResult(content=[], structured_content=YEAR_COUNTS),
                    CallToolResult(content=[], structured_content=map_without_places),
                    CallToolResult(content=[TextContent(type="text", text=json.dumps(decade_counts))]),
                    CallToolResult(content=[], structured_content={"items": [source]}),
                    # Regesta behind the map and timeline counts, loaded after the answer (#110).
                    CallToolResult(content=[], structured_content={"items": [source]}),
                    CallToolResult(content=[], structured_content={"items": [listed[0]]}),
                    CallToolResult(content=[TextContent(type="text", text=json.dumps({"items": [listed[1]]}))]),
                ]
                with self.assertLogs(USAGE_LOGGER, level="INFO") as logs:
                    response, requests = await self.request_chat(streaming, reply)
                self.assert_answer(streaming, response, answer, [
                    Source(**source, cited=True), *(Source(**record) for record in listed),
                ], expected)
                scope = {key: DATE_QUERY[key] for key in ("heft", "date_from", "date_to")}
                self.assertEqual(self.mcp.call_tool.await_args_list[5:], [
                    call("search_regesta", {**scope, "limit": 100, "offset": 0}),
                    call("search_regesta", {**scope, "heft": "5", "limit": 99, "offset": 0}),
                    call("search_regesta", {**scope, "place": "Frankfurt am Main", "limit": 98, "offset": 0}),
                ])
                self.assertEqual(len(requests), 3)
                unknown = "unknown"
                attempts = 1 if streaming else unknown
                self.assert_usage(logs.records, streaming, [(unknown, unknown, unknown, attempts)] * 3,
                                  (unknown, unknown, unknown))
                self.assert_public_usage(streaming, response, None, None, 3)

    async def test_excludes_empty_failed_non_temporal_and_unrelated_results(self):
        self.register_visualization_tools()
        calls = [
            tool_call("empty-map", "itinerary", {}),
            tool_call("empty-year", "count_regesta", {"group_by": "year"}),
            tool_call("failed-map", "itinerary", {}),
            tool_call("failed-timeline", "count_regesta", {"group_by": "year"}),
            tool_call("place-count", "count_regesta", {"group_by": "place"}),
            tool_call("other", "load_records", {}),
        ]
        answer = "Keine Darstellung verfügbar."
        reasoning = json.dumps({"map": [ITINERARY], "timeline": [YEAR_COUNTS]})

        def reply(messages):
            if len(messages) == 2:
                return tool_turn(*calls)
            return {"content": answer, "reasoning_content": reasoning}

        for streaming in (False, True):
            with self.subTest(streaming=streaming):
                self.mcp.call_tool.side_effect = [
                    CallToolResult(content=[], structured_content={**ITINERARY, "items": [], "total": 0,
                                                                   "without_place": 0}),
                    CallToolResult(content=[], structured_content={**YEAR_COUNTS, "items": [], "total": 0,
                                                                   "total_regesta": 0}),
                    CallToolResult(content=[], structured_content=ITINERARY, is_error=True),
                    CallToolResult(content=[], structured_content=YEAR_COUNTS, is_error=True),
                    CallToolResult(content=[], structured_content={**YEAR_COUNTS, "query": {
                        **YEAR_COUNTS["query"], "group_by": "place",
                    }}),
                    CallToolResult(content=[], structured_content=ITINERARY),
                ]
                with self.assertLogs("backend.agent", level="ERROR"):
                    response, _ = await self.request_chat(streaming, reply)
                self.assert_answer(streaming, response, answer)
                if streaming:
                    self.assertIn(("reasoning_delta", {"text": reasoning}), response)

    async def test_citation_rejection_discards_visualization_but_keeps_retrieved_sources(self):
        self.register_visualization_tools()
        source = {"identifier": "[RI XIII] H. 4 n. 41", "url": "https://www.regesta-imperii.de/id/1442-08-14_41"}

        def reply(messages):
            if len(messages) == 2:
                return tool_turn(tool_call("map", "itinerary", {}),
                                 tool_call("count", "count_regesta", {"group_by": "year"}),
                                 tool_call("source", "load_records", {}))
            return {"content": "[RI XIII] H. 4 n. 41; n. 99999."}

        for streaming in (False, True):
            with self.subTest(streaming=streaming):
                self.mcp.call_tool.side_effect = [
                    CallToolResult(content=[], structured_content=ITINERARY),
                    CallToolResult(content=[], structured_content=YEAR_COUNTS),
                    CallToolResult(content=[], structured_content={"items": [source]}),
                ]
                with self.assertLogs(USAGE_LOGGER, level="INFO") as logs:
                    response, _ = await self.request_chat(streaming, reply, usage_by_round=(
                        ({"prompt_tokens": 20, "completion_tokens": 5},),
                        ({"prompt_tokens": 10, "completion_tokens": 1},),
                        ({"prompt_tokens": 12, "completion_tokens": 2},),
                    ))
                attempts = 1 if streaming else "unknown"
                self.assert_usage(logs.records, streaming, [
                    (20, 5, 25, attempts), (10, 1, 11, attempts), (12, 2, 14, attempts),
                ], (42, 8, 50), outcome="rejected")
                self.assert_answer(streaming, response, REJECTED_ANSWER, [Source(**source)])
                self.assert_public_usage(streaming, response, 42, 8, 3)

    async def test_preserves_positive_timeline_total_without_dated_groups(self):
        self.register_visualization_tools()
        result = {**YEAR_COUNTS, "total": 0, "items": [], "total_regesta": 2}
        answer = "Zwei Treffer ohne zeitliche Gruppierung."

        def reply(messages):
            if len(messages) == 2:
                return tool_turn(tool_call("counts", "count_regesta", {"group_by": "year"}))
            return {"content": answer}

        for streaming in (False, True):
            with self.subTest(streaming=streaming):
                self.mcp.call_tool.return_value = CallToolResult(content=[], structured_content=result)
                response, _ = await self.request_chat(streaming, reply)
                self.assert_answer(streaming, response, answer, visualization={"map": [], "timeline": [result]})

    async def test_person_network_reaches_json_and_streaming_visualization(self):
        self.tools.append(Tool(name="person_network", input_schema={"type": "object"}))
        answer = "Das Netzwerk enthält eine Person."

        def reply(messages):
            if len(messages) == 2:
                return tool_turn(tool_call("network", "person_network", {"heft": "4"}))
            return {"content": answer}

        for streaming in (False, True):
            with self.subTest(streaming=streaming):
                # The live MCP response includes both a text block and structured content.
                self.mcp.call_tool.return_value = CallToolResult(
                    content=[TextContent(type="text", text=json.dumps(NETWORK))], structured_content=NETWORK,
                )
                response, _ = await self.request_chat(streaming, reply)
                self.assert_answer(streaming, response, answer, visualization={"network": [NETWORK]})

    async def test_session_log_records_both_endpoints_in_one_file(self):
        session = "3f2b8c1e-5d6a-4e7f-9a0b-1c2d3e4f5a6b"
        source = {"identifier": "[RI XIII] H. 4 n. 41", "url": "https://www.regesta-imperii.de/id/41"}
        answer = "Siehe [RI XIII] H. 4 n. 41."

        def reply(messages):
            if len(messages) == 2:
                return tool_turn(tool_call("records", "load_records", {"heft": "4"}))
            # GWDG sends the reasoning as `reasoning`, not `reasoning_content`.
            return {"content": answer, "reasoning": "Quelle zitieren."}

        with tempfile.TemporaryDirectory() as tmp, patch.object(settings, "session_log", True), \
                patch.object(settings, "session_log_dir", tmp):
            for streaming in (False, True):
                self.mcp.call_tool.return_value = CallToolResult(content=[], structured_content={"items": [source]})
                await self.request_chat(streaming, reply, session_id=session)
            files = list(Path(tmp).rglob("*.json"))
            self.assertEqual([f.name for f in files], [f"{session}.json"])
            data = json.loads(files[0].read_text(encoding="utf-8"))

        self.assertEqual(data["session_id"], session)
        self.assertEqual([q["mode"] for q in data["questions"]], ["non_streaming", "streaming"])
        for question in data["questions"]:
            self.assertEqual(question["question"], QUESTION)
            self.assertEqual(question["answer"], answer)
            self.assertEqual(question["reasoning"], "Quelle zitieren.")
            self.assertEqual(question["model"], "test-model")
            self.assertGreaterEqual(question["duration_s"], 0)
            self.assertEqual(question["outcome"], "completed")
            self.assertEqual(question["tool_calls"], [
                {"name": "load_records", "arguments": {"heft": "4"}, "status": "success",
                 "result": {"items": [source]}, "id": "records"},
            ])
            self.assertEqual(question["sources"], [{**source, "cited": True}])
            self.assertEqual(question["usage"]["llm_calls"], 2)
            self.assertNotIn("test-key", json.dumps(question))

    async def test_session_log_needs_a_session_id(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(settings, "session_log", True), \
                patch.object(settings, "session_log_dir", tmp):
            await self.request_chat(False, lambda messages: {"content": "Keine Quelle."})
            self.assertEqual(list(Path(tmp).rglob("*.json")), [])

    async def test_invalid_session_id_is_rejected(self):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://backend.test") as client:
            for path in ("/api/chat", "/api/chat/stream"):
                response = await client.post(path, json={"message": QUESTION, "session_id": "../../etc"})
                self.assertEqual(response.status_code, 422, path)
