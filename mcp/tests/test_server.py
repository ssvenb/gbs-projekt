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
    "co_recipients", "legal_acts", "person_network",
}
ENUM_PARAMS = {"heft", "type", "role", "source", "group_by", "act", "roles"}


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


async def test_kein_schwerpunkt_auf_frankfurt(server):  # #137: Tools gelten für ganz RI XIII
    from ri_mcp.errors import ALLOWED
    from ri_mcp.tools.params import HEFT_REGIONEN

    async with Client(server) as client:
        tools = (await client.list_tools()).tools
    texts = {t.name: t.description + json.dumps(t.input_schema, ensure_ascii=False) for t in tools}
    texts["errors.ALLOWED"] = json.dumps(ALLOWED, ensure_ascii=False)
    for name, text in texts.items():
        text = text.replace(HEFT_REGIONEN, "")  # die neutrale Liste aller Hefte bleibt
        assert "frankfurt" not in text.lower(), name
        assert 'heft=\\"4\\"' not in text and 'heft=\"4\"' not in text and "H. 4 " not in text, name


async def test_enum_values(server):  # MCP-024, MCP-041, MCP-043, MCP-044, MCP-050
    async with Client(server) as client:
        tools = {t.name: t.input_schema for t in (await client.list_tools()).tools}
    heft = enum_values(tools["search_regesta"]["properties"]["heft"])
    assert heft[0] == "Chmel" and heft[-1] == "Suppl. 1" and len(heft) == 42 and "40" in heft
    assert enum_values(tools["find_entity"]["properties"]["type"]) == ["Person", "Place", "Thing", "Event"]
    assert len(enum_values(tools["regesta_by_entity"]["properties"]["role"])) == 17
    assert enum_values(tools["regesta_by_entity"]["properties"]["source"]) == ["register", "llm", "manual"]
    assert enum_values(tools["count_regesta"]["properties"]["group_by"]) == ["year", "decade", "place", "role"]
    assert len(enum_values(tools["count_regesta"]["properties"]["role"])) == 17


@pytest.mark.parametrize(
    ("tool", "args", "parameter"),
    [
        ("search_regesta", {"limit": 0}, "limit"),
        ("search_regesta", {"limit": 101}, "limit"),
        ("search_regesta", {"offset": -1}, "offset"),
        ("search_regesta", {"heft": "RI XIII H. 4"}, "heft"),
        ("search_regesta", {"heft": "41"}, "heft"),
        ("search_regesta", {"date_from": "Mai 1442"}, "date_from"),
        ("search_regesta", {"date_to": "1442-02-30"}, "date_to"),
        ("search_regesta", {"date_from": "1443", "date_to": "1442"}, "date_from"),
        ("itinerary", {"date_from": "1450", "date_to": "1449-12-31"}, "date_from"),
        ("itinerary", {"role": "empfaenger"}, "role"),
        ("itinerary", {"entity_uuid": "x", "role": "kaeufer"}, "role"),
        ("get_regest", {}, "identifier"),
        ("get_regest", {"identifier": "  "}, "identifier"),
        ("find_entity", {"name": "Frankfurt", "type": "Stadt"}, "type"),
        ("find_entity", {"name": "", "type": "Place"}, "name"),
        ("regesta_by_entity", {"entity_uuid": "x", "role": "kaeufer"}, "role"),
        ("regesta_by_entity", {"entity_uuid": "x", "source": ["wikipedia"]}, "source"),
        ("regesta_by_entity", {"entity_uuid": "x", "source": []}, "source"),
        ("count_regesta", {"group_by": "month"}, "group_by"),
        ("count_regesta", {"group_by": "role"}, "group_by"),
        ("count_regesta", {"group_by": "place", "role": "empfaenger"}, "role"),
        ("count_regesta", {"group_by": "place", "entity_uuid": "x", "role": "kaeufer"}, "role"),
        ("co_recipients", {"heft": "4"}, "entity_uuid"),
        ("legal_acts", {"act": ["privileg"]}, "act"),
        ("legal_acts", {"act": []}, "act"),
        ("legal_acts", {"limit": 101}, "limit"),
        ("person_network", {"limit": 0}, "limit"),
        ("person_network", {"date_from": "1442-13"}, "date_from"),
        ("person_network", {"roles": ["kaeufer"]}, "roles"),
        ("person_network", {"roles": []}, "roles"),
        ("person_network", {"min_weight": 0}, "min_weight"),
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
        "text": None, "any_text": None, "fields": ["summary"], "heft": None, "date_from": "1442-01-01", "date_to": None, "place": None,
        "fuzzy": False, "limit": 25, "offset": 0,
    }
    assert by_entity["query"] == {
        "entity_uuid": "u", "role": None, "heft": None, "date_from": None, "date_to": None,
        "source": ["register", "llm", "manual"],
        "include_subentries": True, "limit": 25, "offset": 0,
    }
    assert count["query"]["include_subentries"] is True and count["query"]["heft"] == "4"


async def test_parameters_are_passed_as_query_parameters(server, fake_db):  # MCP-055
    _, calls = fake_db
    injection = "') RETURN 1 //"
    async with Client(server) as client:
        result = await client.call_tool("search_regesta", {"text": injection, "place": injection})
    assert not result.is_error
    query, params = next(c for c in calls if "UNWIND range" in c[0])
    assert injection not in query
    assert params["text"] == injection and params["place"] == injection


async def test_search_result_items(server, fake_db):  # MCP-008 bis MCP-011
    answers, _ = fake_db
    row = {
        "uuid": "u", "identifier": "[RI XIII] H. 4 n. 41", "exchangeIdentifier": "ex41", "urn": "urn:x",
        "url": "http://www.regesta-imperii.de/id/1442-08-14_1_0_13_4_0_9611_41",
        "date": "[1442 August 14]", "start_date": "1442-08-14", "end_date": "1442-08-14",
        "sorting": "s", "place_original": "[Frankfurt]", "place": "Frankfurt am Main",
        "summary": "Landfrieden " * 50,
    }
    answers["UNWIND range"] = [{"total": 30, "items": [{"pos": 0, "extra": None, "item": row}]}]
    async with Client(server) as client:
        data = payload(await client.call_tool("search_regesta", {"limit": 1, "offset": 3}))
    assert (data["total"], data["offset"], data["limit"], data["truncated"]) == (30, 3, 1, True)
    entry = data["items"][0]
    assert entry["url"] == "https://www.regesta-imperii.de/id/1442-08-14_1_0_13_4_0_9611_41"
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


async def test_heft_40_is_accepted(server, fake_db):  # MCP-024, Heftliste mit H. 39/40
    async with Client(server) as client:
        result = await client.call_tool("search_regesta", {"heft": "40"})
    assert not result.is_error and payload(result)["query"]["heft"] == "40"


async def test_heft_description_names_regions(server):  # Regionen statt nur Heftnummern
    async with Client(server) as client:
        tools = {t.name: t.input_schema for t in (await client.list_tools()).tools}
    description = json.dumps(tools["search_regesta"]["properties"]["heft"], ensure_ascii=False)
    for region in ("4 Frankfurt am Main", "7 Köln", "10 Thüringen", "11 Sachsen"):
        assert region in description


async def test_find_entity_without_name_counts_from_scope(server, fake_db):  # find_entity ohne name
    answers, calls = fake_db
    hit = {"uuid": "p", "label": "Weltzli // Ulrich", "labels": ["Entity", "Person"], "regesta": 7}
    answers["$offset"] = [{"total": 1, "items": [hit]}]
    async with Client(server) as client:
        data = payload(await client.call_tool("find_entity", {"type": "Person", "heft": "10", "role": "nennung"}))
    query, params = calls[-1]
    assert query.lstrip().startswith("MATCH (:Department")  # Einstieg über die Regesten im Umfang
    assert (params["name"], params["type"], params["heft"], params["role"]) == (None, "Person", "10", "nennung")
    assert data["query"] == {
        "name": None, "type": "Person", "heft": "10", "role": "nennung", "fuzzy": False, "limit": 25, "offset": 0,
    }
    assert data["items"] == [{"uuid": "p", "label": "Weltzli // Ulrich", "type": "Person", "regesta": 7}]


async def test_find_entity_with_name_filters_heft_and_role(server, fake_db):
    _, calls = fake_db
    async with Client(server) as client:
        data = payload(await client.call_tool("find_entity", {"name": " Kloster ", "heft": "7"}))
    query, params = next(c for c in calls if c[0].lstrip().startswith("MATCH (e:Entity)"))
    assert query.lstrip().startswith("MATCH (e:Entity)")
    assert "$role IS NULL OR a.role = $role" in query and "v.label = $heft" in query
    assert "regesta > 0 OR ($heft IS NULL AND $role IS NULL)" in query  # ohne Treffer im Heft weggelassen
    assert params["name"] == "Kloster" and params["heft"] == "7" and params["chmel_dups"] == []
    assert data["total"] == 0


async def test_search_any_text_and_fields(server, fake_db):
    answers, calls = fake_db
    row = {
        "uuid": "u", "identifier": "[RI XIII] H. 4 n. 23", "exchangeIdentifier": "ex", "urn": None,
        "date": "1442 Mai 31", "start_date": "1442-05-31", "end_date": "1442-05-31", "sorting": "s",
        "place_original": "Frankfurt", "place": "Frankfurt am Main", "summary": "Kg. F. quittiert",
    }
    answers["UNWIND range"] = [{"total": 1, "items": [{"pos": 0, "extra": None, "item": row}]}]
    answers["r.uuid IN $uuids"] = [
        {"uuid": "u", "label": "ChanceryNotation", "text": "KVr: A.m.d.r. d. Johanne Vngnad ref.[1]"},
    ]
    args = {"any_text": ["Steuer", " zins ", "steuer", ""], "fields": ["summary", "chancery_notation"]}
    async with Client(server) as client:
        data = payload(await client.call_tool("search_regesta", args))
    search_params = next(p for q, p in calls if "UNWIND range" in q)
    assert search_params["any_text"] == ["steuer", "zins"]
    assert search_params["fields"] == ["Summary", "ChanceryNotation"]
    assert data["query"]["any_text"] == ["steuer", "zins"]
    assert data["query"]["fields"] == ["summary", "chancery_notation"]
    assert data["items"][0]["matches"] == [
        {"field": "chancery_notation", "text": "KVr: A.m.d.r. d. Johanne Vngnad ref.", "truncated": False},
    ]
    assert data["place_suggestions"] is None


async def test_search_summary_only_has_no_matches(server, fake_db):
    answers, calls = fake_db
    row = {"uuid": "u", "identifier": "[RI XIII] H. 4 n. 1", "summary": "x"}
    answers["UNWIND range"] = [{"total": 1, "items": [{"pos": 0, "extra": None, "item": row}]}]
    async with Client(server) as client:
        data = payload(await client.call_tool("search_regesta", {"text": "x"}))
    assert data["items"][0]["matches"] is None
    assert not any("r.uuid IN $uuids" in q for q, _ in calls)
    assert calls[-1][1]["has_fields"] is None


async def test_search_fields_without_text_requires_field(server, fake_db):
    answers, calls = fake_db
    row = {"uuid": "u", "identifier": "[RI XIII] H. 7 n. 12", "summary": "x"}
    answers["UNWIND range"] = [{"total": 1, "items": [{"pos": 0, "extra": None, "item": row}]}]
    answers["r.uuid IN $uuids"] = [
        {"uuid": "u", "label": "Witnesses", "text": "Eb. Jakob von Trier"},
        {"uuid": "u", "label": "Witnesses", "text": "  "},
    ]
    async with Client(server) as client:
        data = payload(await client.call_tool("search_regesta", {"heft": "7", "fields": ["witnesses"]}))
    search_params = next(p for q, p in calls if "UNWIND range" in q)
    assert search_params["has_fields"] == ["Witnesses"]
    assert data["items"][0]["matches"] == [{"field": "witnesses", "text": "Eb. Jakob von Trier", "truncated": False}]


async def test_search_place_without_hits_suggests_places(server, fake_db):
    answers, calls = fake_db
    answers["$stem"] = [{"place": "Wiener Neustadt", "regesta": 900}, {"place": "Neustadt", "regesta": 800}]
    async with Client(server) as client:
        data = payload(await client.call_tool("search_regesta", {"place": "Neustadt (Wiener), Stadt"}))
    assert data["total"] == 0 and data["items"] == []
    assert data["place_suggestions"] == ["Wiener Neustadt", "Neustadt"]
    assert calls[-1][1]["stem"] == "Neustadt" and calls[-1][1]["place"] == "Neustadt (Wiener), Stadt"


async def test_regesta_by_entity_date_filter(server, fake_db):  # Zeitraum wie MCP-018, MCP-025
    answers, calls = fake_db
    answers["ri:isSubOf"] = [{"root": "u", "subs": []}]
    async with Client(server) as client:
        data = payload(
            await client.call_tool("regesta_by_entity", {"entity_uuid": "u", "date_from": "1441", "date_to": "1441"})
        )
        bad = await client.call_tool("regesta_by_entity", {"entity_uuid": "u", "date_from": "1442", "date_to": "1441"})
    assert data["query"]["date_from"] == "1441-01-01" and data["query"]["date_to"] == "1441-12-31"
    assert any(p.get("date_from") == "1441-01-01" and p.get("date_to") == "1441-12-31" for _, p in calls)
    assert bad.is_error and payload(bad)["error"]["parameter"] == "date_from"


async def test_get_regest_returns_chancery_and_witnesses(server, fake_db):
    answers, _ = fake_db
    answers["COLLECT {"] = [{
        "item": {"uuid": "u", "identifier": "[RI XIII] H. 4 n. 23", "summary": "Kg. F. quittiert"},
        "texts": [
            {"labels": ["Content", "Text", "ChanceryNotation"], "text": "KVr: A.m.d.r. ref.[1]"},
            {"labels": ["Content", "Text", "Witnesses"], "text": "Eb. Jakob von Trier"},
        ],
        "entities": [],
    }]
    async with Client(server) as client:
        data = payload(await client.call_tool("get_regest", {"identifier": "[RI XIII] H. 4 n. 23"}))
    regest = data["regest"]
    assert regest["chancery_notation"] == {"text": "KVr: A.m.d.r. ref.", "truncated": False}
    assert regest["witnesses"] == {"text": "Eb. Jakob von Trier", "truncated": False}
    assert regest["commentary"] is None and regest["recipient"] is None and regest["incipit"] is None


async def test_get_regest_full_text_is_opt_in(server, fake_db):
    answers, _ = fake_db
    original = "Anfang [1] " + "x" * 4100 + " Ende"
    answers["COLLECT {"] = [{
        "item": {"uuid": "u", "identifier": "[RI XIII] H. 4 n. 41", "summary": original},
        "texts": [], "entities": [],
    }]
    async with Client(server) as client:
        short = payload(await client.call_tool("get_regest", {"identifier": "[RI XIII] H. 4 n. 41"}))["regest"]
        full = payload(await client.call_tool("get_regest", {
            "identifier": "[RI XIII] H. 4 n. 41", "full_text": True,
        }))["regest"]
    assert len(short["summary"]) == 4000 and short["summary_truncated"]
    assert short["summary"].endswith("…")
    assert full["summary"] == original.replace(" [1]", "")
    assert full["summary_truncated"] is False


async def test_co_recipients_all_roles_and_type(server, fake_db):
    answers, calls = fake_db
    answers["ri:isSubOf"] = [{"root": "u", "subs": []}]
    answers["size(regesta) AS count"] = [
        {"uuid": "p", "label": "Pfalzgraf Friedrich", "labels": ["Entity", "Person"], "count": 2,
         "regesta": [{"identifier": "[RI XIII] H. 7 n. 1", "exchangeIdentifier": "ex", "urn": None}]},
    ]
    async with Client(server) as client:
        default = payload(await client.call_tool("co_recipients", {"entity_uuid": "u"}))
        data = payload(
            await client.call_tool("co_recipients", {"entity_uuid": "u", "all_roles": True, "type": "Person"})
        )
    params = [p for q, p in calls if "size(regesta) AS count" in q]
    assert (params[0]["all_roles"], params[0]["type"]) == (False, None)  # MCP-051: nur Mit-Empfänger
    assert (params[1]["all_roles"], params[1]["type"]) == (True, "Person")
    assert default["query"]["all_roles"] is False and data["query"]["type"] == "Person"
    assert data["items"][0]["type"] == "Person" and data["items"][0]["count"] == 2


async def test_legal_acts_echo_and_note(server, fake_db):  # MCP-064, MCP-065
    answers, calls = fake_db
    answers["a.act IN $acts"] = [{"total": 0, "items": []}]
    async with Client(server) as client:
        data = payload(await client.call_tool(
            "legal_acts", {"act": ["receipt", "receipt", "mandate"], "place": "Wien", "date_from": "1442"}
        ))
    query, params = next(c for c in calls if "a.act IN $acts" in c[0])
    assert params["acts"] == ["receipt", "mandate"] and params["place"] == "Wien"
    assert "rejected" in query and "toLower(p.label) = toLower($place)" in query
    assert data["query"] == {
        "act": ["receipt", "mandate"], "heft": None, "date_from": "1442-01-01", "date_to": None, "place": "Wien",
        "entity_uuid": None, "role": None, "include_subentries": True, "limit": 25, "offset": 0,
    }
    assert "Sprachmodell" in data["note"] and "ungeprüft" in data["note"]
    assert data["total"] == 0 and data["items"] == []


async def test_person_network_unknown_entity_is_empty(server, fake_db):  # MCP-066
    from ri_mcp.tools import person_network

    person_network.reset_cache()
    async with Client(server) as client:
        data = payload(await client.call_tool("person_network", {"entity_uuid": "unbekannt", "heft": "7"}))
    assert data["query"] == {
        "heft": "7", "date_from": None, "date_to": None, "entity_uuid": "unbekannt",
        "include_subentries": True, "roles": None, "min_weight": 1, "limit": 30,
    }
    assert data["nodes"] == [] and data["edges"] == [] and data["stats"]["persons"] == 0


async def test_person_network_roles_enum(server):  # MCP-053, MCP-073
    async with Client(server) as client:
        tools = {t.name: t.input_schema for t in (await client.list_tools()).tools}
    roles = enum_values(tools["person_network"]["properties"]["roles"])
    assert set(enum_values(tools["regesta_by_entity"]["properties"]["role"])) | {"chancery"} == set(roles)


async def test_person_network_filters_in_query_and_cache_key(server, monkeypatch):  # MCP-067, MCP-073
    from ri_mcp import gds
    from ri_mcp.tools import person_network

    calls: list[tuple[Any, int]] = []

    async def compute(**kwargs: Any) -> gds.PersonNetwork:
        calls.append((kwargs["roles"], kwargs["min_weight"]))
        return gds.EMPTY

    monkeypatch.setattr(gds, "person_network", compute)
    person_network.reset_cache()
    async with Client(server) as client:
        async def query(**args: Any) -> dict[str, Any]:
            return payload(await client.call_tool("person_network", {"heft": "7", **args}))["query"]

        first = await query(roles=["relator", "nennung", "relator"], min_weight=2)
        assert first["roles"] == ["relator", "nennung"] and first["min_weight"] == 2
        second = await query(roles=["nennung", "relator"], min_weight=2)
        assert second["roles"] == ["nennung", "relator"]
        assert len(calls) == 1  # Reihenfolge und Wiederholung ändern den Schlüssel nicht
        await query(roles=["nennung"], min_weight=2)
        await query(roles=["nennung", "relator"])
        await query()
        await query(min_weight=1)
    person_network.reset_cache()
    assert calls == [(["relator", "nennung"], 2), (["nennung"], 2), (["nennung", "relator"], 1), (None, 1)]
