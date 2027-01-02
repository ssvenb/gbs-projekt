"""Wikidata in the chat (#45): marked as external, never a source for Regesta."""

import copy
import unittest
from unittest.mock import AsyncMock, patch

from mcp.types import CallToolResult, Tool

import test_agent
from test_agent import REJECTED_ANSWER, UNVERIFIED_ANSWER, MCPClient, agent, tool_call, tool_turn

from backend.external import EXTERNAL_ONLY_NOTE, collect_profile

LINK = {"qid": "Q12", "label": "Heinrich Schlick", "url": "https://www.wikidata.org/wiki/Q12"}
PROFILE = {
    "query": {"qid": "Q1735093"},
    "source": {
        "name": "Wikidata", "external": True, "url": "https://www.wikidata.org/",
        "license": "CC0 1.0", "note": "Externe Quelle",
    },
    "profile": {
        "qid": "Q1735093", "kind": "person", "label": "Kaspar Schlick", "description": "Kanzler",
        "url": "https://www.wikidata.org/wiki/Q1735093",
        "wikipedia": "https://de.wikipedia.org/wiki/Kaspar_Schlick",
        "image": "https://commons.wikimedia.org/wiki/File:Kaspar.jpg", "gnd": "118795139",
        "birth": "1396", "death": "1449-07-19", "birth_place": [], "death_place": [],
        "positions": [{**LINK, "start": "1433", "end": None}], "occupations": [], "father": [LINK],
        "mother": [], "spouses": [], "children": [], "country": [], "located_in": [],
        "latitude": None, "longitude": None,
    },
}
EXPECTED = {key: PROFILE[key] for key in ("source", "profile")}
REGEST = {"items": [{"identifier": "[RI XIII] H. 4 n. 41"}]}


class ExternalTests(unittest.IsolatedAsyncioTestCase):
    request_chat = test_agent.AgentTests.request_chat
    parse_stream = test_agent.AgentTests.parse_stream

    def setUp(self):
        test_agent.AgentTests.setUp(self)
        schema = {"type": "object"}
        self.wikidata = AsyncMock(spec=MCPClient)
        self.wikidata.list_tools.return_value = [
            Tool(name=name, input_schema=schema) for name in ("search_wikidata", "wikidata_profile", "execute_sparql")
        ]
        self.wikidata.call_tool.return_value = CallToolResult(content=[], structured_content=PROFILE)
        self.enterContext(patch.object(agent, "wikidata", self.wikidata))

    async def ask(self, streaming, answer, *tools):
        def reply(messages):
            if len(messages) == 2 and tools:
                return tool_turn(*(tool_call(f"call-{name}", name, {}) for name in tools))
            return {"content": answer}

        response, requests = await self.request_chat(streaming, reply)
        if not streaming:
            return response, requests
        events = dict(response)
        return {
            "answer": events["answer_delta"]["text"], "sources": events["sources"]["sources"],
            "visualization": events["visualization"]["visualization"],
        }, requests

    async def test_profile_reaches_the_frontend_marked_as_external(self):
        for streaming in (False, True):
            with self.subTest(streaming=streaming):
                self.mcp.call_tool.return_value = CallToolResult(content=[], structured_content=REGEST)
                answer = "[RI XIII] H. 4 n. 41 nennt ihn. Externe Quelle: Wikidata: Kanzler."
                response, requests = await self.ask(streaming, answer, "load_records", "wikidata_profile")
                self.assertEqual(response["answer"], answer)
                self.assertEqual(response["visualization"], {"map": [], "timeline": [], "network": [], "profile": [EXPECTED]})
                self.assertIs(response["visualization"]["profile"][0]["source"]["external"], True)
                self.assertEqual([s["identifier"] for s in response["sources"]], ["[RI XIII] H. 4 n. 41"])
                self.assertEqual(
                    [tool["function"]["name"] for tool in requests[0]["tools"]],
                    ["resolve_place", "load_records", "search_wikidata", "wikidata_profile"],
                )
                self.assertIn("Externe Quelle: Wikidata", requests[0]["messages"][0]["content"])

    async def test_answer_from_wikidata_alone_is_labelled(self):
        for streaming in (False, True):
            with self.subTest(streaming=streaming):
                response, _ = await self.ask(streaming, "Er war Kanzler.", "wikidata_profile")
                self.assertEqual(response["answer"], EXTERNAL_ONLY_NOTE + "Er war Kanzler.")
                self.assertEqual(response["sources"], [])
                self.mcp.call_tool.assert_not_awaited()

    async def test_wikidata_does_not_support_a_signature(self):
        result = copy.deepcopy(PROFILE)
        result["items"] = [{"identifier": "[RI XIII] H. 4 n. 41"}]
        self.wikidata.call_tool.return_value = CallToolResult(content=[], structured_content=result)
        for streaming in (False, True):
            with self.subTest(streaming=streaming):
                with self.assertLogs("backend.agent", level="WARNING"):
                    response, _ = await self.ask(streaming, "Siehe [RI XIII] H. 4 n. 41.", "wikidata_profile")
                self.assertEqual(response["answer"], REJECTED_ANSWER)
                self.assertEqual(response["sources"], [])
                self.assertEqual(response["visualization"]["profile"], [])

    async def test_missing_profile_is_no_evidence(self):
        self.wikidata.call_tool.return_value = CallToolResult(
            content=[], structured_content={**PROFILE, "profile": None},
        )
        for streaming in (False, True):
            with self.subTest(streaming=streaming):
                response, _ = await self.ask(streaming, "Er war Kanzler.", "wikidata_profile")
                self.assertEqual(response["answer"], UNVERIFIED_ANSWER)

    async def test_chat_works_without_the_wikidata_server(self):
        self.mcp.call_tool.return_value = CallToolResult(content=[], structured_content=REGEST)
        broken = AsyncMock(spec=MCPClient)
        broken.list_tools.side_effect = ConnectionError
        for server in (None, broken):
            for streaming in (False, True):
                with self.subTest(server=server, streaming=streaming), patch.object(agent, "wikidata", server):
                    response, requests = await self.ask(streaming, "Ein Treffer.", "load_records")
                    self.assertEqual(response["answer"], "Ein Treffer.")
                    self.assertEqual(len(requests[0]["tools"]), 2)
                    self.assertNotIn("search_wikidata", requests[0]["messages"][0]["content"])

    async def test_wikidata_failure_does_not_stop_the_answer(self):
        limited = CallToolResult(content=[], is_error=True, structured_content={"error": {
            "code": "wikidata_unavailable", "message": "Erneut möglich in 46 s.", "parameter": None,
        }})
        for failure, text in ((limited, "46 s"), (ConnectionError("private-url"), "nicht erreichbar")):
            for streaming in (False, True):
                with self.subTest(failure=text, streaming=streaming):
                    self.mcp.call_tool.return_value = CallToolResult(content=[], structured_content=REGEST)
                    self.wikidata.call_tool.side_effect = [failure]
                    with self.assertLogs("backend.agent", level="ERROR"):
                        response, requests = await self.ask(
                            streaming, "Ein Treffer.", "wikidata_profile", "load_records",
                        )
                    self.assertEqual(response["answer"], "Ein Treffer.")
                    self.assertEqual(len(response["sources"]), 1)
                    self.assertEqual(response["visualization"]["profile"], [])
                    result = requests[1]["messages"][3]["content"]
                    self.assertIn("wikidata_unavailable", result)
                    self.assertIn(text, result)
                    self.assertNotIn("private-url", result)

    async def test_zero_count_does_not_hide_the_external_note(self):
        self.mcp.call_tool.return_value = CallToolResult(
            content=[], structured_content={"total": 0, "total_regesta": 0, "items": []},
        )
        response, _ = await self.ask(False, "Er war Kanzler.", "load_records", "wikidata_profile")
        self.assertEqual(response["answer"], EXTERNAL_ONLY_NOTE + "Er war Kanzler.")
        response, _ = await self.ask(False, "Es sind 0 Regesten.", "load_records")
        self.assertEqual(response["answer"], "Es sind 0 Regesten.")

    async def test_wikidata_alone_does_not_replace_the_regesta_service(self):
        self.mcp.list_tools.return_value = []
        with self.assertLogs("backend.agent", level="ERROR"):
            _, requests = await self.request_chat(False, lambda _: {"content": "x"}, expected_status=503)
        self.assertEqual(requests, [])
        self.wikidata.list_tools.assert_not_awaited()


class CollectProfileTests(unittest.TestCase):
    def test_keeps_each_entry_once(self):
        profiles = []
        collect_profile(profiles, PROFILE)
        collect_profile(profiles, [PROFILE])
        self.assertEqual([entry.model_dump() for entry in profiles], [EXPECTED])

    def test_drops_unmarked_results_and_foreign_links(self):
        for path, value in (
            (("source", "external"), False),
            (("source", "name"), "Regesta Imperii"),
            (("profile", "url"), "javascript:alert(1)"),
            (("profile", "image"), "https://example.org/File:x.jpg"),
        ):
            with self.subTest(path=path):
                payload = copy.deepcopy(PROFILE)
                payload[path[0]][path[1]] = value
                profiles = []
                with self.assertLogs("backend.external", level="WARNING"):
                    collect_profile(profiles, payload)
                self.assertEqual(profiles, [])
