import asyncio
import json
import os
import shlex
import unittest
from unittest.mock import AsyncMock, call, patch

import httpx
from mcp.types import CallToolResult, TextContent, Tool
from openai import AsyncOpenAI, BadRequestError
from starlette.requests import ClientDisconnect

with patch.dict(os.environ, {
    "LLM_BASE_URL": "http://llm.test/v1",
    "LLM_API_KEY": "test-key",
    "LLM_MODEL": "test-model",
    "MCP_NEO4J_URL": "http://mcp.test/mcp/",
}):
    from backend.agent import MAX_TOOL_ROUNDS, UNVERIFIED_ANSWER
    from backend.main import agent, app, chat_stream
    from backend.mcp_client import MCPClient
    from backend.models import ChatRequest, Source
    from backend.sources import REJECTED_ANSWER


QUESTION = "Welche Regesten erwähnen Frankfurt am Main?"
USAGE_LOGGER = "uvicorn.error.chat_usage"
UNSUPPORTED_TEXT = "Die Frage sei durch eine erfundene Urkunde belegt."
DATE_QUERY = {"heft": "4", "date_from": "1440-01-01", "date_to": "1459-12-31", "limit": 25, "offset": 0}
PAGE = {"total": 1, "offset": 0, "limit": 25, "truncated": False}
ITINERARY = {
    **PAGE, "total": 2, "query": DATE_QUERY, "without_place": 3,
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
              "entity_uuid": None, "include_subentries": True},
    "total_regesta": 22,
    "items": [
        {"group": "1442", "regesta": 19, "source": None},
        {"group": "unsicher 1449–1450", "regesta": 1, "source": None},
    ],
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
    if "reasoning_content" in message:
        deltas[0]["reasoning_content"] = message["reasoning_content"]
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

    async def request_chat(self, streaming, reply, *, usage_by_round=(), fallback_first_round=False):
        requests = []

        def respond(request):
            body = json.loads(request.content)
            self.assertEqual(body.get("stream", False), streaming)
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
                    response = await client.post(path, json={"message": QUESTION})

        self.assertEqual(response.status_code, 200)
        self.mcp.list_tools.assert_awaited_once()
        if not streaming:
            return response.json(), requests

        self.assertIn("text/event-stream", response.headers["content-type"])
        events = []
        for block in response.text.strip().split("\n\n"):
            event, data = block.splitlines()
            events.append((event.removeprefix("event: "), json.loads(data.removeprefix("data: "))))
        self.assertEqual(events[-1], ("done", {}))
        return events, requests

    def assert_answer(self, streaming, response, answer, sources=None, visualization=None):
        expected_sources = [source.model_dump() for source in sources or []]
        expected_visualization = visualization or {"map": [], "timeline": []}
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
            self.assertEqual(response, {
                "answer": answer, "sources": expected_sources, "visualization": expected_visualization,
            })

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
                        "tool_start", "tool_end", "tool_start", "tool_end", "answer_delta", "sources",
                        "visualization", "done",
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

    async def test_no_discovered_tools_produces_unverified_answer(self):
        self.mcp.list_tools.return_value = []
        for streaming in (False, True):
            with self.subTest(streaming=streaming):
                with self.assertLogs(USAGE_LOGGER, level="INFO") as logs:
                    response, requests = await self.request_chat(
                        streaming, lambda _: {"content": UNSUPPORTED_TEXT},
                    )
                self.assert_usage(logs.records, streaming, [], (0, 0, 0))
                self.assert_answer(streaming, response, UNVERIFIED_ANSWER)
                self.assertEqual(requests, [])
                self.mcp.call_tool.assert_not_awaited()

    async def test_single_completion_logs_reported_zeroes(self):
        with self.assertLogs(USAGE_LOGGER, level="INFO") as logs:
            await self.request_chat(False, lambda _: {"content": "Unverified draft"}, usage_by_round=(
                ({"prompt_tokens": 0, "completion_tokens": 0},),
            ))

        self.assert_usage(logs.records, False, [(0, 0, 0, "unknown")], (0, 0, 0))

    async def test_partial_usage_preserves_complete_input_and_known_output_subtotal(self):
        def reply(messages):
            if len(messages) == 2:
                return tool_turn(tool_call("call-record", "load_records", {}))
            return {"content": UNSUPPORTED_TEXT}

        self.mcp.call_tool.return_value = CallToolResult(content=[])
        for streaming in (False, True):
            with self.subTest(streaming=streaming), self.assertLogs(USAGE_LOGGER, level="INFO") as logs:
                await self.request_chat(streaming, reply, usage_by_round=(
                    ({"prompt_tokens": 100, "completion_tokens": 20},),
                    ({"prompt_tokens": 150},),
                ))
                attempts = 1 if streaming else "unknown"
                self.assert_usage(logs.records, streaming, [
                    (100, 20, 120, attempts), (150, "unknown", "unknown", attempts),
                ], (250, "unknown", "unknown"), subtotals=(250, 20))

    async def test_stream_fallback_and_missing_usage_count_as_one_logical_round(self):
        def reply(messages):
            if len(messages) == 2:
                return tool_turn(tool_call("call-record", "load_records", {}))
            return {"content": UNSUPPORTED_TEXT}

        self.mcp.call_tool.return_value = CallToolResult(content=[])
        with self.assertLogs(USAGE_LOGGER, level="INFO") as logs:
            _, requests = await self.request_chat(True, reply, fallback_first_round=True, usage_by_round=(
                (), ({"prompt_tokens": 30, "completion_tokens": 5},),
            ))

        self.assertEqual(len(requests), 2)
        self.assertNotIn("stream_options", requests[0])
        self.assertEqual(requests[1]["stream_options"], {"include_usage": True})
        self.assert_usage(logs.records, True, [
            ("unknown", "unknown", "unknown", 2), (30, 5, 35, 1),
        ], ("unknown", "unknown", "unknown"), subtotals=(30, 5))

    async def test_failed_completion_logs_attempt_and_preserves_known_subtotals(self):
        def reply(messages):
            if len(messages) == 2:
                return tool_turn(tool_call("call-record", "load_records", {}))
            return httpx.Response(400, json={"error": {"message": "Provider error"}})

        self.mcp.call_tool.return_value = CallToolResult(content=[])
        with self.assertLogs(USAGE_LOGGER, level="INFO") as logs, self.assertRaises(BadRequestError):
            await self.request_chat(False, reply, usage_by_round=(
                ({"prompt_tokens": 100, "completion_tokens": 20},),
            ))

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

        self.assertEqual(events[0], ("error", {"message": "Die LLM-Anfrage ist fehlgeschlagen."}))
        self.assertEqual([event for event, _ in events], ["error", "visualization", "done"])
        self.assert_usage(logs.records, True, [(13, "unknown", "unknown", 1)],
                          (13, "unknown", "unknown"), outcome="failed")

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
                for spec_version, disconnect_before_body in (("2.4", True), ("2.4", False), ("2.3", False)):
                    with self.subTest(spec_version=spec_version, disconnect_before_body=disconnect_before_body):
                        disconnect = asyncio.Event()

                        async def send(message):
                            if disconnect_before_body or message["type"] == "http.response.body":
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

                        if disconnect_before_body:
                            self.assert_usage(logs.records, True, [], (0, 0, 0), outcome="cancelled")
                        else:
                            self.assert_usage(logs.records, True, [(20, "unknown", "unknown", 1)],
                                              (20, "unknown", "unknown"), outcome="cancelled")

    async def test_concurrent_requests_on_shared_agent_keep_separate_usage(self):
        both_started = asyncio.Event()
        reported = {"first": (11, 3), "second": (47, 8)}
        seen = set()

        async def respond(request):
            body = json.loads(request.content)
            question = body["messages"][-1]["content"]
            seen.add(question)
            if len(seen) == 2:
                both_started.set()
            await asyncio.wait_for(both_started.wait(), timeout=2)
            input_tokens, output_tokens = reported[question]
            return completion_response({"content": UNSUPPORTED_TEXT}, False, (
                {"prompt_tokens": input_tokens, "completion_tokens": output_tokens},
            ))

        llm_http = httpx.AsyncClient(transport=httpx.MockTransport(respond))
        async with AsyncOpenAI(base_url="http://llm.test/v1", api_key="test-key", http_client=llm_http) as llm:
            with patch.object(agent.llm, "client", llm), patch.object(agent, "mcp", self.mcp):
                with self.assertLogs(USAGE_LOGGER, level="INFO") as logs:
                    await asyncio.gather(agent.chat_response("first"), agent.chat_response("second"))

        by_request = {}
        for record in logs.records:
            _, fields = usage_log(record)
            by_request.setdefault(fields["request_id"], []).append(record)
        self.assertEqual(len(by_request), 2)
        self.assertEqual(len(logs.records), 4)
        by_prompt_tokens = {int(usage_log(records[0])[1]["input_tokens"]): records for records in by_request.values()}
        self.assertEqual(set(by_prompt_tokens), {11, 47})
        for input_tokens, output_tokens in reported.values():
            total = input_tokens + output_tokens
            self.assert_usage(by_prompt_tokens[input_tokens], False, [(input_tokens, output_tokens, total, "unknown")],
                              (input_tokens, output_tokens, total))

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
                    self.assertEqual(len(requests), 2)
                    if streaming:
                        self.assertEqual([event for event, _ in response[-4:]], [
                            "answer_delta", "sources", "visualization", "done",
                        ])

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

    async def test_error_result_and_exception_are_not_evidence(self):
        def reply(messages):
            if len(messages) == 2:
                return tool_turn(tool_call("call-error", "load_records", {}))
            return {"content": UNSUPPORTED_TEXT}

        failures = [
            CallToolResult(content=[], structured_content={"items": [UNSUPPORTED_TEXT]}, is_error=True),
            ConnectionError("test transport failure"),
        ]
        for streaming in (False, True):
            for failure in failures:
                with self.subTest(streaming=streaming, failure=type(failure).__name__):
                    self.mcp.call_tool.side_effect = [failure]
                    with self.assertLogs("backend.agent", level="ERROR"):
                        response, requests = await self.request_chat(streaming, reply)
                    self.assert_answer(streaming, response, UNVERIFIED_ANSWER)
                    message = requests[-1]["messages"][-1]
                    self.assertEqual(message["role"], "tool")
                    self.assertEqual(message["tool_call_id"], "call-error")
                    self.assertIn("fehlgeschlagen", message["content"])
                    self.assertNotIn(UNSUPPORTED_TEXT, message["content"])
                    if streaming:
                        self.assertIn(("tool_end", {"id": "call-error", "status": "error"}), response)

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
                with self.assertLogs("backend.agent", level="ERROR"):
                    response, requests = await self.request_chat(streaming, reply)
                self.assert_answer(streaming, response, answer)
                tool_messages = requests[-1]["messages"][-2:]
                self.assertEqual([message["tool_call_id"] for message in tool_messages], [
                    "call-error", "call-count",
                ])
                self.assertEqual(json.loads(tool_messages[-1]["content"]), count)

    async def test_round_limit_terminates_without_a_partial_answer(self):
        def reply(messages):
            round_number = (len(messages) - 2) // 2
            return tool_turn(tool_call(f"call-{round_number}", "load_records", {}))

        for streaming in (False, True):
            with self.subTest(streaming=streaming):
                self.mcp.call_tool.return_value = CallToolResult(
                    content=[], structured_content={"items": [{"summary": "Some evidence"}]},
                )
                with self.assertLogs(USAGE_LOGGER, level="INFO") as logs:
                    response, requests = await self.request_chat(streaming, reply, usage_by_round=(
                        ({"prompt_tokens": 5, "completion_tokens": 1},),
                    ) * MAX_TOOL_ROUNDS)
                attempts = 1 if streaming else "unknown"
                self.assert_usage(logs.records, streaming, [(5, 1, 6, attempts)] * MAX_TOOL_ROUNDS,
                                  (5 * MAX_TOOL_ROUNDS, MAX_TOOL_ROUNDS, 6 * MAX_TOOL_ROUNDS), outcome="round_limit")
                self.assertEqual(len(requests), MAX_TOOL_ROUNDS)
                self.assertEqual(self.mcp.call_tool.await_count, MAX_TOOL_ROUNDS)
                if streaming:
                    self.assertNotIn("answer_delta", [event for event, _ in response])
                    event, data = response[-3]
                    self.assertEqual(event, "error")
                    answer = data["message"]
                    self.assertEqual(response[-2], ("visualization", {"visualization": {"map": [], "timeline": []}}))
                else:
                    answer = response["answer"]
                    self.assertEqual(response["sources"], [])
                    self.assertEqual(response["visualization"], {"map": [], "timeline": []})
                self.assertIn("erlaubten Tool-Runden", answer)
                self.assertIn(UNVERIFIED_ANSWER, answer)

    def register_visualization_tools(self):
        self.tools.extend(Tool(name=name, input_schema={"type": "object"}) for name in ("itinerary", "count_regesta"))

    async def test_collects_map_and_temporal_pages_across_tool_rounds(self):
        self.register_visualization_tools()
        map_without_places = {
            **ITINERARY, "total": 0, "items": [], "without_place": 4,
            "query": {**DATE_QUERY, "heft": "5"},
        }
        decade_counts = {
            **YEAR_COUNTS, "total": 1,
            "query": {**YEAR_COUNTS["query"], "group_by": "decade"},
            "items": [{"group": "1440er", "regesta": 19, "source": None}],
        }
        source = {"identifier": "[RI XIII] H. 4 n. 41", "url": "https://www.regesta-imperii.de/id/1442-08-14_41"}
        answer = "Siehe [RI XIII] H. 4 n. 41."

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
        }
        for streaming in (False, True):
            with self.subTest(streaming=streaming):
                self.mcp.call_tool.side_effect = [
                    CallToolResult(content=[], structured_content=ITINERARY),
                    CallToolResult(content=[], structured_content=YEAR_COUNTS),
                    CallToolResult(content=[], structured_content=map_without_places),
                    CallToolResult(content=[TextContent(type="text", text=json.dumps(decade_counts))]),
                    CallToolResult(content=[], structured_content={"items": [source]}),
                ]
                response, _ = await self.request_chat(streaming, reply)
                self.assert_answer(streaming, response, answer, [Source(**source, cited=True)], expected)
                self.assertEqual(self.mcp.call_tool.await_count, 5)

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
                    ))
                attempts = 1 if streaming else "unknown"
                self.assert_usage(logs.records, streaming, [(20, 5, 25, attempts), (10, 1, 11, attempts)],
                                  (30, 6, 36), outcome="rejected")
                self.assert_answer(streaming, response, REJECTED_ANSWER, [Source(**source)])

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
