"""Wikidata-MCP-Server (#44): Tools, Kennzeichnung als extern, Fehler. Ohne Netz bis auf den Live-Test."""

from __future__ import annotations

import io
import json
import urllib.error
from typing import Any

import pytest
from mcp import Client

from ri_mcp.wikidata import client as wd
from ri_mcp.wikidata.server import create_server
from ri_mcp.wikidata.tools import is_contemporary

pytestmark = pytest.mark.anyio


def time_value(time: str, precision: int, **extra: Any) -> dict[str, Any]:
    return {"rank": "normal", "mainsnak": {"snaktype": "value", "datavalue": {
        "type": "time", "value": {"time": time, "precision": precision}}}, **extra}


def item(qid: str, **extra: Any) -> dict[str, Any]:
    return {"rank": "normal", "mainsnak": {"snaktype": "value", "datavalue": {
        "type": "wikibase-entityid", "value": {"id": qid}}}, **extra}


def text(value: str) -> dict[str, Any]:
    return {"rank": "normal", "mainsnak": {"snaktype": "value", "datavalue": {"type": "string", "value": value}}}


def entity(qid: str, label: str | None, description: str | None = None, **claims: Any) -> dict[str, Any]:
    return {
        "id": qid,
        "labels": {"de": {"value": label}} if label else {},
        "descriptions": {"de": {"value": description}} if description else {},
        "claims": claims,
    }


ENTITIES = {
    "Q1": entity("Q1", "Dietrich der Maler", "Maler", P31=[item("Q5")], P569=[time_value("+1615-00-00T00:00:00Z", 9)]),
    "Q2": entity("Q2", "Dietrich ohne Daten", P31=[item("Q5")]),
    "Q3": {
        **entity(
            "Q3", "Dietrich Schenk von Erbach", "Erzbischof von Mainz",
            P31=[item("Q5")],
            P569=[time_value("+1390-00-00T00:00:00Z", 9, qualifiers={
                "P1480": [{"snaktype": "value", "datavalue": {"value": {"id": "Q5727902"}}}]})],
            P570=[time_value("+1459-05-06T00:00:00Z", 11)],
            P39=[item("Q10", qualifiers={"P580": [time_value("+1434-00-00T00:00:00Z", 9)["mainsnak"]]}),
                 {**item("Q11"), "rank": "deprecated"}],
            P22=[item("Q12")],
            P227=[text("118525433")],
            P18=[text("Dietrich von Erbach.jpg")],
        ),
        "sitelinks": {"dewiki": {"title": "Dietrich Schenk von Erbach"}},
    },
    "Q4": entity("Q4", "Wiener Neustadt", "Stadt in Österreich", P17=[
        item("Q41", qualifiers={"P582": [time_value("+1918-00-00T00:00:00Z", 9)["mainsnak"]]}), item("Q40"), item("Q40")], P625=[
        {"rank": "normal", "mainsnak": {"snaktype": "value", "datavalue": {
            "type": "globecoordinate", "value": {"latitude": 47.816, "longitude": 16.25}}}}]),
    "Q10": entity("Q10", "Kurfürst-Erzbischof von Mainz"),
    "Q11": entity("Q11", "falsches Amt"),
    "Q12": entity("Q12", "Eberhard"),
    "Q40": entity("Q40", "Österreich"),
}


@pytest.fixture
def fake_api(monkeypatch):
    """Ersetzt die Wikidata-API; `hits` sind die Treffer der Suche."""
    calls: list[dict[str, Any]] = []
    hits: list[str] = []

    def get(params: dict[str, Any]) -> dict[str, Any]:
        calls.append(params)
        if params["action"] == "query":
            return {"query": {"search": [{"title": q} for q in hits]}}
        ids = params["ids"].split("|")
        return {"entities": {q: ENTITIES.get(q, {"id": q, "missing": ""}) for q in ids}}

    monkeypatch.setattr(wd, "get", get)
    return hits, calls


async def call(name: str, args: dict[str, Any]):
    async with Client(create_server()) as client:
        return await client.call_tool(name, args)


def data(result) -> dict[str, Any]:
    assert not result.is_error, result.content
    assert result.structured_content == json.loads(result.content[0].text)
    return result.structured_content


def assert_external(result: dict[str, Any]) -> None:
    assert result["source"]["name"] == "Wikidata" and result["source"]["external"] is True
    assert "extern" in result["source"]["note"].lower()


async def test_tools():  # MCP-068
    async with Client(create_server()) as client:
        tools = (await client.list_tools()).tools
    assert {t.name for t in tools} == {"search_wikidata", "wikidata_profile"}
    for tool in tools:
        assert "Externe Quelle" in tool.description and "Beispiel:" in tool.description
        assert len(tool.description) <= 600 and tool.output_schema is not None


async def test_search_person_contemporaries_first(fake_api):  # MCP-069
    hits, calls = fake_api
    hits += ["Q1", "Q2", "Q3"]
    result = data(await call("search_wikidata", {"name": "Dietrich", "kind": "person"}))
    assert_external(result)
    assert [(i["qid"], i["contemporary"]) for i in result["items"]] == [("Q3", True), ("Q2", None), ("Q1", False)]
    first = result["items"][0]
    assert (first["label"], first["birth"], first["death"]) == ("Dietrich Schenk von Erbach", "um 1390", "1459-05-06")
    assert first["url"] == "https://www.wikidata.org/wiki/Q3"
    assert calls[0]["srsearch"] == "Dietrich haswbstatement:P31=Q5"
    assert result["query"] == {"name": "Dietrich", "kind": "person", "max_results": 5}


async def test_search_place_keeps_order_and_limit(fake_api):  # MCP-069
    hits, calls = fake_api
    hits += ["Q4", "Q40"]
    result = data(await call("search_wikidata", {"name": "Wiener Neustadt", "kind": "place", "max_results": 1}))
    assert [i["qid"] for i in result["items"]] == ["Q4"]
    assert result["items"][0]["contemporary"] is None
    assert calls[0]["srsearch"] == "Wiener Neustadt haswbstatement:P625"


async def test_search_syntax_is_neutralized(fake_api):
    hits, calls = fake_api
    result = data(await call("search_wikidata", {"name": 'Mainz, Dietrich (Schenk) -x haswbstatement:P31=Q6 "a', "kind": "person"}))
    assert result["items"] == []
    assert calls[0]["srsearch"] == "Mainz Dietrich Schenk x haswbstatement P31 Q6 a haswbstatement:P31=Q5"


async def test_profile_person(fake_api):  # MCP-070
    result = data(await call("wikidata_profile", {"qid": "Q3"}))
    assert_external(result)
    profile = result["profile"]
    assert profile["kind"] == "person"
    assert profile["birth"] == "um 1390" and profile["death"] == "1459-05-06"
    assert [(p["label"], p["start"], p["end"]) for p in profile["positions"]] == [
        ("Kurfürst-Erzbischof von Mainz", "1434", None)]
    assert profile["father"][0]["label"] == "Eberhard" and profile["father"][0]["qid"] == "Q12"
    assert profile["gnd"] == "118525433"
    assert profile["wikipedia"] == "https://de.wikipedia.org/wiki/Dietrich_Schenk_von_Erbach"
    assert profile["image"] == "https://commons.wikimedia.org/wiki/File:Dietrich_von_Erbach.jpg"


async def test_profile_place(fake_api):  # MCP-070
    profile = data(await call("wikidata_profile", {"qid": "Q4"}))["profile"]
    assert profile["kind"] == "place" and [c["label"] for c in profile["country"]] == ["Österreich"]
    assert (profile["latitude"], profile["longitude"]) == (47.816, 16.25)


async def test_unknown_qid_is_no_error(fake_api):
    result = data(await call("wikidata_profile", {"qid": "Q999"}))
    assert result["profile"] is None
    assert_external(result)


@pytest.mark.parametrize(("tool", "args", "parameter"), [
    ("search_wikidata", {"name": " ", "kind": "person"}, "name"),
    ("search_wikidata", {"name": "?!", "kind": "person"}, "name"),
    ("search_wikidata", {"name": "x", "kind": "sache"}, "kind"),
    ("search_wikidata", {"name": "x", "kind": "place", "max_results": 11}, "max_results"),
    ("wikidata_profile", {"qid": "P31"}, "qid"),
    ("get_regest", {}, "name"),
])
async def test_invalid_parameters(fake_api, tool, args, parameter):
    result = await call(tool, args)
    assert result.is_error
    error = json.loads(result.content[0].text)["error"]
    assert error["code"] == "invalid_parameter" and error["parameter"] == parameter
    assert "Erlaubt:" in error["message"]


@pytest.mark.parametrize(("birth", "death", "expected"), [
    (1396, 1449, True), (1390, 1439, False), (1493, None, True), (1494, None, False),
    (None, 1575, False), (None, 1500, True), (1300, None, False), (None, None, None),
])
def test_contemporary(birth, death, expected):  # MCP-069
    assert is_contemporary(birth, death) is expected


@pytest.fixture
def no_block(monkeypatch):
    wd.get.cache_clear()
    monkeypatch.setattr(wd, "_blocked_until", 0.0)


@pytest.mark.parametrize("problem", [
    urllib.error.URLError("kein Netz"), TimeoutError(),
    urllib.error.HTTPError("u", 500, "Server Error", {}, None),
])
async def test_wikidata_unavailable(monkeypatch, no_block, problem):  # MCP-071
    def broken(*_: Any, **__: Any):
        raise problem

    monkeypatch.setattr(wd.urllib.request, "urlopen", broken)
    result = await call("wikidata_profile", {"qid": "Q3"})
    assert result.is_error
    assert json.loads(result.content[0].text)["error"]["code"] == "wikidata_unavailable"


async def test_number_out_of_range_is_no_error(monkeypatch, no_block):  # MCP-070
    answer = json.dumps({"error": {"code": "no-such-entity"}}).encode()
    monkeypatch.setattr(wd.urllib.request, "urlopen", lambda *_, **__: io.BytesIO(answer))
    assert data(await call("wikidata_profile", {"qid": "Q999999999999"}))["profile"] is None


async def test_rate_limit_stops_further_requests(monkeypatch, no_block):  # MCP-071
    calls = []

    def limited(*_: Any, **__: Any):
        calls.append(1)
        raise urllib.error.HTTPError("u", 429, "Too Many Requests", {"Retry-After": "60"}, None)

    monkeypatch.setattr(wd.urllib.request, "urlopen", limited)
    for _ in range(2):
        result = await call("wikidata_profile", {"qid": "Q3"})
        error = json.loads(result.content[0].text)["error"]
        assert error["code"] == "wikidata_unavailable" and "Erneut möglich in" in error["message"]
    assert len(calls) == 1


async def test_short_rate_limit_is_waited_out(monkeypatch, no_block):
    answers = [urllib.error.HTTPError("u", 429, "Too Many Requests", {"Retry-After": "2"}, None),
               io.BytesIO(json.dumps({"entities": {"Q3": {"id": "Q3", "missing": ""}}}).encode())]
    waits = []

    def urlopen(*_: Any, **__: Any):
        answer = answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer

    monkeypatch.setattr(wd.urllib.request, "urlopen", urlopen)
    monkeypatch.setattr(wd.time, "sleep", waits.append)
    assert data(await call("wikidata_profile", {"qid": "Q3"}))["profile"] is None
    assert len(waits) == 1 and 0 < waits[0] <= 2


async def test_live(no_block):
    """Echte API: Kaspar Schlick und Wiener Neustadt. Ohne Netz oder bei 429 übersprungen."""
    result = await call("search_wikidata", {"name": "Kaspar Schlick", "kind": "person"})
    if result.is_error:
        pytest.skip("Wikidata nicht erreichbar")
    assert data(result)["items"][0]["qid"] == "Q1735093"
    result = await call("wikidata_profile", {"qid": "Q131612"})
    if result.is_error:
        pytest.skip("Wikidata nicht erreichbar")
    place = data(result)["profile"]
    assert place["label"] == "Wiener Neustadt" and round(place["latitude"], 1) == 47.8
