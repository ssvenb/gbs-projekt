import json
import os
import unittest
from unittest.mock import AsyncMock, call, patch

import httpx
from mcp.types import CallToolResult, TextContent

with patch.dict(os.environ, {
    "LLM_BASE_URL": "http://llm.test/v1",
    "LLM_MODEL": "test-model",
    "MCP_NEO4J_URL": "http://mcp.test/mcp/",
}):
    from backend.main import agent, app
    from backend.mcp_client import MCPClient
    from backend.timeline_lookup import MAX_CANDIDATES, SEARCH_PAGE_SIZE


YEAR_QUERY = {
    "heft": "4", "date_from": None, "date_to": None, "place": None,
    "entity_uuid": None, "role": None, "include_subentries": True, "group_by": "year",
    "limit": 25, "offset": 0,
}
YEAR_BUCKET = {"group": "1442", "start_year": 1442, "end_year": 1442, "uncertain": False, "regesta": 1, "source": None}
REGEST_URL = "https://www.regesta-imperii.de/id/1442-05-30_1_0_13_0_0_558_558"


def regest(number, start="1442-05-30", end="1442-05-30", **metadata):
    return {
        "identifier": f"[RI XIII] H. 4 n. {number}",
        "exchangeIdentifier": str(number), "urn": f"urn:test:{number}", "url": None,
        "start_date": start, "end_date": end, "date": start, "date_uncertain": start != end,
        "place": "Frankfurt am Main", "place_inferred": False,
        "summary": "Auszug aus dem Regest.", "summary_truncated": True, **metadata,
    }


def search_payload(arguments, candidates):
    offset, limit = arguments["offset"], arguments["limit"]
    return {
        "query": arguments, "total": len(candidates), "offset": offset, "limit": limit,
        "truncated": len(candidates) > offset + limit, "items": list(candidates[offset : offset + limit]),
    }


class TimelineLookupTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.mcp = AsyncMock(spec=MCPClient)
        self.enterContext(patch("backend.main.timeline_mcp", self.mcp))
        self.http = await self.enterAsyncContext(httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://backend.test",
        ))

    def candidates(self, *records):
        async def search(name, arguments):
            self.assertEqual(name, "search_regesta")
            return CallToolResult(content=[], structured_content=search_payload(arguments, records))

        self.mcp.call_tool.side_effect = search

    async def lookup(self, *, query=None, bucket=None, **pagination):
        return await self.http.post("/api/timeline/regesta", json={
            "query": {**YEAR_QUERY, **(query or {})},
            "bucket": {**YEAR_BUCKET, **(bucket or {})},
            **pagination,
        })

    async def test_exact_membership_for_ordinary_and_uncertain_years_and_decades(self):
        self.candidates(
            regest(1, "1439-05-30", "1450-01-01"),  # Overlaps all selections, belongs to none.
            regest(2, "1441-01-01", "1443-12-31"),
            regest(3, "1442-01-01", "1442-12-31"),
            regest(4, "1442-05-30", "1442-05-30", date_uncertain=True),
            regest(5, "1448-01-01", "1452-01-01"),
            regest(6, "1449-12-31", "1450-01-01"),
            regest(7, "1449-12-31", "1460-01-01"),
            regest(8, "1450-01-01", "1450-01-01"),
            regest(9, "1442-01-01", None),
            regest(10, None, "1442-01-01"),
            regest(11, "unbekannt", "1442-01-01"),
        )
        for aggregation, group, start, end, uncertain, numbers in [
            ("year", "1442", 1442, 1442, False, [3, 4]),
            ("year", "unsicher 1449–1450", 1449, 1450, True, [6]),
            ("decade", "1440er", 1440, 1449, False, [2, 3, 4]),
            ("decade", "unsicher 1440er–1450er", 1440, 1459, True, [5, 6]),
        ]:
            with self.subTest(group=group):
                bucket = {
                    "group": group, "start_year": start, "end_year": end,
                    "uncertain": uncertain, "regesta": len(numbers), "source": None,
                }
                response = await self.lookup(query={"group_by": aggregation}, bucket=bucket)
                self.assertEqual(response.status_code, 200, response.text)
                payload = response.json()
                self.assertEqual(payload["bucket"], bucket)
                self.assertEqual(payload["total"], len(numbers))
                self.assertEqual([item["exchange_identifier"] for item in payload["items"]], list(map(str, numbers)))

    async def test_query_scope_preserves_null_and_normalized_bounds(self):
        self.candidates(regest(41))
        for (start, end), subentries in [
            ((None, None), True),
            (("1440-01-01", None), True),
            ((None, "1450-12-31"), False),
            (("1440-01-01", "1450-12-31"), False),
        ]:
            with self.subTest(start=start, end=end, include_subentries=subentries):
                scope = {"heft": "4", "place": "frankfurt am main", "date_from": start, "date_to": end}
                query = dict(scope, include_subentries=subentries, offset=10, limit=15)
                response = await self.lookup(query=query, limit=1)
                self.assertEqual(response.status_code, 200, response.text)
                self.assertEqual(response.json()["query"], {**YEAR_QUERY, **query})
                self.assertEqual(self.mcp.call_tool.await_args, call(
                    "search_regesta", dict(scope, text=None, limit=SEARCH_PAGE_SIZE, offset=0),
                ))

    async def test_scans_every_candidate_page_before_paginating_matches_in_mcp_order(self):
        self.candidates(
            regest(2), regest(10),
            *(regest(n, end="1443-01-01") for n in range(11, 11 + SEARCH_PAGE_SIZE)),
            regest(151, "1442-06-01", "1442-06-01"),
        )
        for offset, expected_items, truncated in [(0, ["2", "10"], True), (2, ["151"], False), (10, [], False)]:
            with self.subTest(offset=offset):
                self.mcp.call_tool.reset_mock()
                response = await self.lookup(bucket={"regesta": 3}, offset=offset, limit=2)
                self.assertEqual(response.status_code, 200, response.text)
                result = response.json()
                self.assertEqual((result["total"], result["offset"], result["limit"], result["truncated"]), (3, offset, 2, truncated))
                self.assertEqual([item["exchange_identifier"] for item in result["items"]], expected_items)
                self.assertEqual([args[1]["offset"] for args, _ in self.mcp.call_tool.await_args_list], [0, SEARCH_PAGE_SIZE])

    async def test_returns_preview_dates_and_original_link_without_using_the_llm(self):
        self.candidates(regest(41, url=REGEST_URL, date="1442 Mai 30", place_inferred=True))
        with patch.object(agent, "llm") as llm:
            response = await self.lookup()
            self.assertEqual(llm.mock_calls, [])
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["items"], [{
            "identifier": "[RI XIII] H. 4 n. 41", "exchange_identifier": "41", "urn": "urn:test:41",
            "url": REGEST_URL, "date": "1442 Mai 30", "date_uncertain": False,
            "start_date": "1442-05-30", "end_date": "1442-05-30",
            "place": "Frankfurt am Main", "place_inferred": True,
            "summary": "Auszug aus dem Regest.", "summary_truncated": True,
        }])
        self.mcp.list_tools.assert_not_called()

    async def test_no_candidates_returns_an_empty_result(self):
        self.candidates()
        response = await self.lookup(bucket={"regesta": 0})
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["total"], 0)
        self.assertEqual(response.json()["items"], [])
        self.assertFalse(response.json()["truncated"])
        self.mcp.call_tool.assert_awaited_once()

    async def test_invalid_queries_buckets_and_lookup_pagination_fail_before_mcp(self):
        for overrides in [
            {"query": {"group_by": "place"}},
            {"query": {"heft": "Heft 4"}},
            {"query": {"date_from": "1442-02-31"}},
            {"query": {"date_from": "1443-01-01", "date_to": "1442-01-01"}},
            {"query": {"limit": 0}},
            {"query": {"place": " "}},
            {"bucket": {"start_year": None}},
            {"bucket": {"regesta": -1}},
            {"bucket": {"group": "unsicher 1442–1442", "uncertain": True}},
            {"bucket": {"group": "1443"}},
            {"query": {"group_by": "decade"}, "bucket": {"group": "1440er", "start_year": 1440, "end_year": 1440}},
            {"offset": -1},
            {"limit": 101},
        ]:
            with self.subTest(overrides=overrides):
                response = await self.lookup(**overrides)
                self.assertEqual(response.status_code, 422, response.text)
        self.mcp.call_tool.assert_not_called()

    async def test_rejects_entity_queries_even_without_subentries(self):
        for include_subentries in (True, False):
            with self.subTest(include_subentries=include_subentries):
                response = await self.lookup(query={
                    "entity_uuid": "test-entity", "include_subentries": include_subentries,
                })
                self.assertEqual(response.status_code, 422, response.text)
                self.assertEqual(response.json()["detail"]["code"], "unsupported_entity_scope")
        self.mcp.call_tool.assert_not_called()

    async def test_scope_above_candidate_limit_is_rejected_after_first_page(self):
        async def search(name, arguments):
            return CallToolResult(content=[], structured_content={
                **search_payload(arguments, [regest(n) for n in range(SEARCH_PAGE_SIZE)]),
                "total": MAX_CANDIDATES + 1, "truncated": True,
            })

        self.mcp.call_tool.side_effect = search
        response = await self.lookup()
        self.assertEqual(response.status_code, 422, response.text)
        self.assertEqual(response.json()["detail"]["code"], "candidate_limit_exceeded")
        self.mcp.call_tool.assert_awaited_once()

    async def test_rejects_incomplete_or_inconsistent_candidate_pages(self):
        records = [regest(n) for n in range(SEARCH_PAGE_SIZE + 1)]
        for failure in ("empty", "wrong_offset", "changed_total", "changed_scope", "duplicate"):
            with self.subTest(failure=failure):
                async def search(name, arguments):
                    page = search_payload(arguments, records)
                    if arguments["offset"] > 0:
                        match failure:
                            case "empty":
                                page["items"] = []
                            case "wrong_offset":
                                page["offset"] = 0
                            case "changed_total":
                                page["total"] += 1
                            case "changed_scope":
                                page["query"] = dict(arguments, date_from="1442-01-01")
                            case "duplicate":
                                page["items"] = [records[0]]
                    return CallToolResult(content=[], structured_content=page)

                self.mcp.call_tool.reset_mock()
                self.mcp.call_tool.side_effect = search
                response = await self.lookup(bucket={"regesta": len(records)})
                self.assertEqual(response.status_code, 502, response.text)
                self.assertEqual(response.json()["detail"]["code"], "inconsistent_candidate_pages")
                self.assertEqual(self.mcp.call_tool.await_count, 2)

    async def test_count_mismatch_reports_expected_and_actual_without_records(self):
        self.candidates(regest(41))
        response = await self.lookup(bucket={"regesta": 2})
        self.assertEqual(response.status_code, 409, response.text)
        self.assertEqual(set(response.json()), {"detail"})
        detail = response.json()["detail"]
        self.assertEqual((detail["code"], detail["expected"], detail["actual"]), ("count_mismatch", 2, 1))

    async def test_mcp_failure_and_invalid_results_are_reported(self):
        for result in [
            CallToolResult(is_error=True, content=[TextContent(type="text", text="MCP error")]),
            CallToolResult(structured_content={"items": []}, content=[]),
            OSError("MCP offline"),
        ]:
            with self.subTest(result=result):
                self.mcp.call_tool.side_effect = [result]
                response = await self.lookup()
                self.assertEqual(response.status_code, 502, response.text)
                self.assertEqual(response.json()["detail"]["code"], "mcp_search_failed")

    async def test_mcp_timeout_is_reported(self):
        self.mcp.call_tool.side_effect = TimeoutError
        response = await self.lookup()
        self.assertEqual(response.status_code, 504, response.text)
        self.assertEqual(response.json()["detail"]["code"], "lookup_timeout")

    async def test_reads_mcp_json_text_when_structured_content_is_absent(self):
        async def search(name, arguments):
            payload = search_payload(arguments, [regest(41)])
            return CallToolResult(content=[TextContent(type="text", text=json.dumps(payload))])

        self.mcp.call_tool.side_effect = search
        response = await self.lookup()
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["items"][0]["identifier"], "[RI XIII] H. 4 n. 41")
