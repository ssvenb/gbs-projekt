import json
import unittest
from unittest.mock import AsyncMock, call

from mcp.types import CallToolResult, TextContent

from backend.models import Source
from backend.visualization import Visualization
from backend.visualization_sources import (
    MAX_VISUALIZATION_SOURCES,
    load_visualization_sources,
    merge_sources,
)

PAGE = {"total": 1, "offset": 0, "limit": 25, "truncated": False}
SCOPE = {"heft": "4", "date_from": "1440-01-01", "date_to": "1459-12-31"}
MAP = {**PAGE, "query": {**SCOPE, "limit": 25, "offset": 0}, "without_place": 0, "items": []}
TIMELINE_QUERY = {**SCOPE, "limit": 25, "offset": 0, "group_by": "decade", "place": None,
                  "entity_uuid": None, "role": None, "include_subentries": True}


def timeline(**query):
    return {**PAGE, "query": {**TIMELINE_QUERY, **query}, "total_regesta": 1, "items": []}


def visualization(maps=(), timelines=()):
    return Visualization.model_validate({"map": list(maps), "timeline": list(timelines)})


def records(*numbers):
    return {"items": [
        {"identifier": f"[RI XIII] H. 4 n. {n}", "url": f"https://www.regesta-imperii.de/id/{n}"}
        for n in numbers
    ]}


def result(data, *, text=False, error=False):
    if text:
        return CallToolResult(content=[TextContent(type="text", text=json.dumps(data))], is_error=error)
    return CallToolResult(content=[], structured_content=data, is_error=error)


class LoadVisualizationSourcesTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.mcp = AsyncMock()

    async def test_map_loads_regesta_of_the_same_scope_as_uncited_sources(self):
        self.mcp.call_tool.return_value = result(records(41))

        sources = await load_visualization_sources(self.mcp, visualization(maps=[MAP]))

        self.mcp.call_tool.assert_awaited_once_with(
            "search_regesta", {**SCOPE, "limit": MAX_VISUALIZATION_SOURCES, "offset": 0},
        )
        self.assertEqual(sources, [Source(identifier="[RI XIII] H. 4 n. 41",
                                          url="https://www.regesta-imperii.de/id/41")])

    async def test_map_filtered_by_entity_loads_regesta_of_that_entity(self):  # #108
        self.mcp.call_tool.return_value = result(records(7))
        query = {**MAP["query"], "entity_uuid": "uuid-frankfurt", "role": "empfaenger", "include_subentries": False}

        sources = await load_visualization_sources(self.mcp, visualization(maps=[{**MAP, "query": query}]))

        self.mcp.call_tool.assert_awaited_once_with("regesta_by_entity", {
            **SCOPE, "entity_uuid": "uuid-frankfurt", "role": "empfaenger", "include_subentries": False,
            "limit": MAX_VISUALIZATION_SOURCES, "offset": 0,
        })
        self.assertEqual([s.identifier for s in sources], ["[RI XIII] H. 4 n. 7"])

    async def test_timeline_keeps_place_filter_and_uses_entity_tool_for_entities(self):
        self.mcp.call_tool.side_effect = [result(records(1)), result(records(2), text=True)]

        sources = await load_visualization_sources(self.mcp, visualization(timelines=[
            timeline(place="Frankfurt am Main"),
            timeline(entity_uuid="uuid-frankfurt", role="empfaenger", include_subentries=False),
        ]))

        self.assertEqual(self.mcp.call_tool.await_args_list, [
            call("search_regesta", {**SCOPE, "place": "Frankfurt am Main", "limit": 100, "offset": 0}),
            call("regesta_by_entity", {**SCOPE, "entity_uuid": "uuid-frankfurt", "role": "empfaenger",
                                       "include_subentries": False, "limit": 99, "offset": 0}),
        ])
        self.assertEqual([s.identifier for s in sources], ["[RI XIII] H. 4 n. 1", "[RI XIII] H. 4 n. 2"])

    async def test_skips_counts_that_no_listing_tool_can_reproduce(self):
        sources = await load_visualization_sources(self.mcp, visualization(timelines=[
            timeline(entity_uuid="uuid-frankfurt", place="Graz"),
        ]))

        self.mcp.call_tool.assert_not_awaited()
        self.assertEqual(sources, [])

    async def test_loads_each_scope_once_and_stops_at_the_limit(self):
        self.mcp.call_tool.side_effect = [result(records(*range(1, 61))), result(records(*range(61, 101)))]

        sources = await load_visualization_sources(self.mcp, visualization(
            maps=[MAP, {**MAP, "query": {**MAP["query"], "heft": "5"}}, {**MAP, "query": {**SCOPE, "heft": "6",
                                                                                         "limit": 1, "offset": 0}}],
            timelines=[timeline(), timeline(group_by="year")],
        ))

        self.assertEqual(self.mcp.call_tool.await_args_list, [
            call("search_regesta", {**SCOPE, "limit": 100, "offset": 0}),
            call("search_regesta", {**SCOPE, "heft": "5", "limit": 40, "offset": 0}),
        ])
        self.assertEqual(len(sources), MAX_VISUALIZATION_SOURCES)

    async def test_failed_lookup_is_logged_and_does_not_stop_the_others(self):
        self.mcp.call_tool.side_effect = [
            RuntimeError("MCP down"), result(records(3), error=True), result(records(4)),
        ]

        with self.assertLogs("backend.visualization_sources", level="WARNING") as logs:
            sources = await load_visualization_sources(self.mcp, visualization(
                maps=[MAP], timelines=[timeline(place="Graz"), timeline(place="Wien")],
            ))

        self.assertEqual(len(logs.records), 2)
        self.assertEqual([s.identifier for s in sources], ["[RI XIII] H. 4 n. 4"])


class MergeSourcesTest(unittest.TestCase):
    def test_appends_only_regesta_that_were_not_retrieved_before(self):
        cited = Source(identifier="[RI XIII] H. 4 n. 41", text="Volltext", cited=True)
        extra = [Source(identifier="[RI XIII]  H. 4  n. 41"), Source(identifier="[RI XIII] H. 4 n. 42")]

        self.assertEqual(merge_sources([cited], extra), [cited, extra[1]])
