"""Tool-Liste, Schemas, Ergebnisformat und Fehler über das MCP-Protokoll, ohne Datenbank.

Die Datenbank ist hier durch eine Attrappe ersetzt (`fake_db`) bzw. absichtlich nicht erreichbar.
"""

from __future__ import annotations

import json
from typing import Any

import pytest
from mcp import Client

from ri_mcp import db
from ri_mcp.config import Settings
from ri_mcp.server import create_server

pytestmark = pytest.mark.anyio

TOOLS = {
    "search_regesta", "get_regest", "find_entity", "regesta_by_entity", "itinerary", "count_regesta",
    "co_recipients",
}
ENUM_PARAMS = {"heft", "type", "role", "source", "group_by"}


@pytest.fixture
def server():
    return create_server()


@pytest.fixture
def fake_db(monkeypatch):
    """Ersetzt Neo4j: Chmel-Abfragen leer, sonst die Zeilen aus `answers` nach Stichwort."""
    answers: dict[str, list[dict[str, Any]]] = {}
    calls: list[tuple[str, dict[str, Any]]] = []

    def read(query: str, **params: Any) -> list[dict[str, Any]]:
        calls.append((query, params))
        for key, rows in answers.items():
            if key in query:
                return rows
        return []

    monkeypatch.setattr(db, "read", read)
    return answers, calls


def payload(result) -> dict[str, Any]:
    """structuredContent, geprüft gegen den JSON-Text in content (MCP-005, MCP-006)."""
    text = json.loads(result.content[0].text)
    assert result.structured_content == text
    assert json.loads(json.dumps(result.structured_content)) == result.structured_content
    return result.structured_content


def schema_properties(schema: dict[str, Any]) -> dict[str, Any]:
    return schema.get("properties", {})


def enum_values(prop: dict[str, Any]) -> list[str] | None:
    """enum eines Parameters, auch in anyOf (optional) oder items (Liste)."""
    for part in [prop, *prop.get("anyOf", []), prop.get("items", {})]:
        if "enum" in part:
            return part["enum"]
        if "items" in part and "enum" in part["items"]:
            return part["items"]["enum"]
    return None


async def test_lists_the_seven_tools(server):  # MCP-002, MCP-054
    async with Client(server) as client:
        tools = (await client.list_tools()).tools
    assert {t.name for t in tools} == TOOLS
    for tool in tools:
        assert tool.input_schema["type"] == "object"
        assert tool.output_schema is not None
        assert "cypher" not in json.dumps(tool.input_schema).lower()


async def test_descriptions_and_schemas(server):  # MCP-052, MCP-053
    async with Client(server) as client:
        tools = (await client.list_tools()).tools
    for tool in tools:
        assert len(tool.description) <= 600, tool.name
        assert "Beispiel:" in tool.description and f"{tool.name}(" in tool.description
        for name, prop in schema_properties(tool.input_schema).items():
            assert prop.get("description"), f"{tool.name}.{name} ohne Beschreibung"
            if name in ENUM_PARAMS:
                assert enum_values(prop), f"{tool.name}.{name} ohne enum"


async def test_enum_values(server):  # MCP-024, MCP-041, MCP-043, MCP-044, MCP-050
    async with Client(server) as client:
        tools = {t.name: t.input_schema for t in (await client.list_tools()).tools}
    heft = enum_values(tools["search_regesta"]["properties"]["heft"])
    assert heft[0] == "Chmel" and heft[-1] == "Suppl. 1" and len(heft) == 40 and "38" in heft
    assert enum_values(tools["find_entity"]["properties"]["type"]) == ["Person", "Place", "Thing", "Event"]
    assert len(enum_values(tools["regesta_by_entity"]["properties"]["role"])) == 17
    assert enum_values(tools["regesta_by_entity"]["properties"]["source"]) == ["register", "llm", "manual"]
    assert enum_values(tools["count_regesta"]["properties"]["group_by"]) == ["year", "decade", "place", "role"]


@pytest.mark.parametrize(
    ("tool", "args", "parameter"),
    [
        ("search_regesta", {"limit": 0}, "limit"),
        ("search_regesta", {"limit": 101}, "limit"),
        ("search_regesta", {"offset": -1}, "offset"),
        ("search_regesta", {"heft": "RI XIII H. 4"}, "heft"),
        ("search_regesta", {"heft": "39"}, "heft"),
        ("search_regesta", {"date_from": "Mai 1442"}, "date_from"),
        ("search_regesta", {"date_to": "1442-02-30"}, "date_to"),
        ("search_regesta", {"date_from": "1443", "date_to": "1442"}, "date_from"),
        ("itinerary", {"date_from": "1450", "date_to": "1449-12-31"}, "date_from"),
        ("get_regest", {}, "identifier"),
        ("get_regest", {"identifier": "  "}, "identifier"),
        ("find_entity", {"name": "Frankfurt", "type": "Stadt"}, "type"),
        ("find_entity", {"type": "Place"}, "name"),
        ("regesta_by_entity", {"entity_uuid": "x", "role": "kaeufer"}, "role"),
        ("regesta_by_entity", {"entity_uuid": "x", "source": ["wikipedia"]}, "source"),
        ("regesta_by_entity", {"entity_uuid": "x", "source": []}, "source"),
        ("count_regesta", {"group_by": "month"}, "group_by"),
        ("count_regesta", {"group_by": "role"}, "group_by"),
        ("co_recipients", {"heft": "4"}, "entity_uuid"),
    ],
)
async def test_invalid_parameters(server, fake_db, tool, args, parameter):  # MCP-016, MCP-019, MCP-021
    async with Client(server) as client:
        result = await client.call_tool(tool, args)
    assert result.is_error
    error = payload(result)["error"]
    assert error["code"] == "invalid_parameter"
    assert error["parameter"] == parameter
    assert parameter in error["message"] or "Erlaubt:" in error["message"]
    assert "Erlaubt:" in error["message"]


async def test_unreachable_database(server):  # MCP-004
    db.configure(Settings("neo4j://127.0.0.1:1", "neo4j", "x", "127.0.0.1", 8001))
    try:
        async with Client(server) as client:
            result = await client.call_tool("get_regest", {"identifier": "[RI XIII] H. 4 n. 41"})
    finally:
        db.configure(None)
    assert result.is_error
    error = payload(result)["error"]
    assert error["code"] == "db_unavailable" and error["message"]


async def test_empty_result_is_no_error(server, fake_db):  # MCP-017, MCP-039
    async with Client(server) as client:
        search = await client.call_tool("search_regesta", {"text": "gibt es nicht"})
        regest = await client.call_tool("get_regest", {"identifier": "[RI XIII] H. 99 n. 1"})
        by_entity = await client.call_tool("regesta_by_entity", {"entity_uuid": "unbekannt"})
        co = await client.call_tool("co_recipients", {"entity_uuid": "unbekannt"})
        count = await client.call_tool("count_regesta", {"group_by": "role", "entity_uuid": "unbekannt"})
    for result in (search, by_entity, co, count):
        assert not result.is_error
        data = payload(result)
        assert data["total"] == 0 and data["items"] == [] and data["truncated"] is False
    assert not regest.is_error and payload(regest)["regest"] is None


async def test_query_echo_with_defaults(server, fake_db):  # MCP-007
    async with Client(server) as client:
        search = payload(await client.call_tool("search_regesta", {"date_from": "1442"}))
        by_entity = payload(await client.call_tool("regesta_by_entity", {"entity_uuid": "u"}))
        count = payload(await client.call_tool("count_regesta", {"group_by": "decade", "heft": "4"}))
    assert search["query"] == {
        "text": None, "heft": None, "date_from": "1442-01-01", "date_to": None, "place": None,
        "limit": 25, "offset": 0,
    }
    assert by_entity["query"] == {
        "entity_uuid": "u", "role": None, "heft": None, "source": ["register", "llm", "manual"],
        "include_subentries": True, "limit": 25, "offset": 0,
    }
    assert count["query"]["include_subentries"] is True and count["query"]["heft"] == "4"


async def test_parameters_are_passed_as_query_parameters(server, fake_db):  # MCP-055
    _, calls = fake_db
    injection = "') RETURN 1 //"
    async with Client(server) as client:
        result = await client.call_tool("search_regesta", {"text": injection, "place": injection})
    assert not result.is_error
    query, params = calls[-1]
    assert injection not in query
    assert params["text"] == injection and params["place"] == injection


async def test_search_result_items(server, fake_db):  # MCP-008 bis MCP-011
    answers, _ = fake_db
    row = {
        "uuid": "u", "identifier": "[RI XIII] H. 4 n. 41", "exchangeIdentifier": "ex41", "urn": "urn:x",
        "date": "[1442 August 14]", "start_date": "1442-08-14", "end_date": "1442-08-14",
        "sorting": "s", "place_original": "[Frankfurt]", "place": "Frankfurt am Main",
        "summary": "Landfrieden " * 50,
    }
    answers["UNWIND range"] = [{"total": 30, "items": [{"pos": 0, "extra": None, "item": row}]}]
    async with Client(server) as client:
        data = payload(await client.call_tool("search_regesta", {"limit": 1, "offset": 3}))
    assert (data["total"], data["offset"], data["limit"], data["truncated"]) == (30, 3, 1, True)
    entry = data["items"][0]
    assert entry["url"] == "https://www.regesta-imperii.de/id/ex41"
    assert entry["date_uncertain"] and entry["place_inferred"]
    assert entry["summary_truncated"] and len(entry["summary"]) == 300


async def test_unknown_tool(server):  # MCP-016, MCP-021
    async with Client(server) as client:
        result = await client.call_tool("run_cypher", {"query": "MATCH (n) RETURN n"})
    assert result.is_error
    error = payload(result)["error"]
    assert error["code"] == "invalid_parameter" and error["parameter"] == "name"
    assert "run_cypher" in error["message"] and "Erlaubt: search_regesta" in error["message"]


async def test_count_by_role_reports_source(server, fake_db):  # MCP-033
    answers, _ = fake_db
    answers["ri:isSubOf"] = [{"root": "u", "subs": []}]
    answers["coalesce(a.source, 'register') AS source"] = [
        {"grp": "nennung", "source": "llm", "regesta": 3},
        {"grp": "empfaenger", "source": "register", "regesta": 5},
        {"grp": "nennung", "source": "register", "regesta": 5},
    ]
    async with Client(server) as client:
        data = payload(await client.call_tool("count_regesta", {"group_by": "role", "entity_uuid": "u"}))
    assert [(g["group"], g["source"], g["regesta"]) for g in data["items"]] == [
        ("empfaenger", "register", 5), ("nennung", "register", 5), ("nennung", "llm", 3),
    ]
