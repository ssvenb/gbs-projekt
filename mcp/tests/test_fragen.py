"""Integration gegen die lokale Neo4j: geprüfte Zahlen aus Aufgabe 1 (MCP-059).

Ohne erreichbare Datenbank werden diese Tests übersprungen (MCP-060). Weicht eine Zahl ab, ist
die Ursache zu klären und zu melden, nicht der Prüfwert anzupassen.
"""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any

import pytest
from mcp import Client

from ri_mcp import chmel, db
from ri_mcp.scope import subtree
from ri_mcp.server import create_server

pytestmark = [pytest.mark.anyio, pytest.mark.usefixtures("live_db")]

FRANKFURT = "Frankfurt (Hessen), Stadt"
CHMEL_CSV = Path(__file__).resolve().parents[2] / "extraction" / "data" / "chmel_dubletten.csv"


async def call(tool: str, **args: Any) -> dict[str, Any]:
    async with Client(create_server()) as client:
        result = await client.call_tool(tool, args)
    assert result.structured_content == json.loads(result.content[0].text)
    assert not result.is_error, result.structured_content
    return result.structured_content


async def all_items(tool: str, **args: Any) -> list[dict[str, Any]]:
    """Alle Einträge einer Trefferliste, Seite für Seite (limit höchstens 100)."""
    items: list[dict[str, Any]] = []
    while True:
        data = await call(tool, **args, limit=100, offset=len(items))
        items += data["items"]
        if not data["truncated"]:
            assert len(items) == data["total"]
            return items


async def frankfurt_uuid() -> str:
    hits = (await call("find_entity", name="Frankfurt", type="Place", limit=100))["items"]
    return next(h["uuid"] for h in hits if h["label"] == FRANKFURT)


async def test_frage_1_urkunden_1442_in_frankfurt():  # MCP-036
    data = await call(
        "search_regesta", place="Frankfurt am Main", heft="4", date_from="1442", date_to="1442"
    )
    assert data["total"] == 19
    assert data["truncated"] is False and len(data["items"]) == 19
    items = data["items"]
    assert items[0]["start_date"] == "1442-05-30" and items[-1]["start_date"] == "1442-08-14"
    assert sum(i["place_inferred"] for i in items) == 2
    ids = {i["identifier"] for i in items}
    assert {f"[RI XIII] H. 4 n. {n}" for n in (21, 31, 32, 35, 41)} <= ids
    for i in items:
        assert i["place"] == "Frankfurt am Main"
        assert i["url"] == "https://www.regesta-imperii.de/id/" + i["urn"]
    assert [i["start_date"] for i in items] == sorted(i["start_date"] for i in items)  # MCP-012


async def test_frage_1_place_ignores_case():  # MCP-036
    data = await call("search_regesta", place="frankfurt am main", heft="4", date_from="1442", date_to="1442")
    assert data["total"] == 19


async def test_frage_2_itinerar_heft_4():  # MCP-045, MCP-046, MCP-029
    data = await call("itinerary", heft="4")
    top = [(p["place"], p["regesta"]) for p in data["items"][:5]]
    assert top == [
        ("Wiener Neustadt", 132), ("Graz", 110), ("Wien", 100), ("Linz an der Donau", 46),
        ("Frankfurt am Main", 41),
    ]
    assert data["without_place"] == 442
    assert all(p["place"] != "-" for p in data["items"])
    frankfurt = next(p for p in data["items"] if p["place"] == "Frankfurt am Main")
    assert frankfurt["latitude"] is not None and frankfurt["longitude"] is not None


async def test_itinerar_koordinaten():  # MCP-045, #25
    places = await all_items("itinerary", heft="4")
    assert [p["place"] for p in places if p["latitude"] is None or p["longitude"] is None] == []
    by_name = {p["place"]: p for p in places}
    for name, lat, lon in (("Graz", 47.07, 15.44), ("Venedig", 45.44, 12.33), ("Aachen", 50.78, 6.08)):
        assert abs(by_name[name]["latitude"] - lat) < 0.02 and abs(by_name[name]["longitude"] - lon) < 0.02, name
    everything = await all_items("itinerary")
    missing = [p for p in everything if p["latitude"] is None]
    assert sum(p["regesta"] for p in missing) < 50
    names = {p["place"]: p for p in everything}
    assert names["Neustadt"]["latitude"] == names["Wiener Neustadt"]["latitude"]
    assert names["Baden (Niederösterreich)"]["regesta"] > names["Baden im Aargau"]["regesta"]


async def test_itinerar_nach_empfaenger():  # MCP-061, #108: „Von wo aus schrieb Friedrich an Frankfurt?“
    uuid = await frankfurt_uuid()
    args = {"entity_uuid": uuid, "role": "empfaenger", "heft": "4", "include_subentries": False}
    data = await call("itinerary", **args, limit=100)
    counts = await call("count_regesta", group_by="place", **args, limit=100)
    expected = {g["group"]: g["regesta"] for g in counts["items"]}
    assert {p["place"]: p["regesta"] for p in data["items"]} == {k: v for k, v in expected.items() if k != "ohne Ort"}
    assert data["without_place"] == expected.get("ohne Ort", 0)
    assert sum(p["regesta"] for p in data["items"]) + data["without_place"] == counts["total_regesta"] == 389
    assert data["query"]["entity_uuid"] == uuid and data["query"]["role"] == "empfaenger"
    assert all(p["latitude"] is not None for p in data["items"][:5])


async def test_itinerar_unbekannte_entity_ist_leer():  # MCP-061
    data = await call("itinerary", entity_uuid="gibt-es-nicht")
    assert data["items"] == [] and data["without_place"] == 0 and data["total"] == 0


async def test_frage_5_landfrieden():  # MCP-037
    data = await call("get_regest", identifier="[RI XIII] H. 4 n. 41")
    regest = data["regest"]
    assert regest["summary"] and len(regest["summary"]) <= 4000
    assert regest["url"] == "https://www.regesta-imperii.de/id/1442-08-14_1_0_13_4_0_9611_41"
    assert regest["duplicates"] and all(d["url"] for d in regest["duplicates"])  # MCP-009
    assert regest["entities"] and all(e["source"] in ("register", "llm", "manual") for e in regest["entities"])
    assert "[1]" not in regest["summary"]  # MCP-030


async def test_url_wird_aus_der_datenbank_gelesen():  # MCP-009
    for identifier, record in {
        "Chmel n. 676": "1442-07-12_2_0_13_0_0_676_676",
        "[RI XIII] Suppl. 1 n. 188": "1484-08-19_1_0_13_0_2_189_188",
        "[RI XIII] H. 19 n. 61": "1450-10-14_15_0_13_19_0_61_62",  # weicht von urn ab
        "[RI XIII] H. 32 n. 1001": "b71affcd-2f60-4bec-8d81-bb12c42e5b7f",  # H. 31 bis 40: UUID
    }.items():
        regest = (await call("get_regest", identifier=identifier))["regest"]
        assert regest["url"] == "https://www.regesta-imperii.de/id/" + record


async def test_frage_8_jahrzehnte():  # MCP-047
    data = await call("count_regesta", group_by="decade", heft="4")
    groups = [(g["group"], g["regesta"]) for g in data["items"]]
    assert groups == [
        ("1440er", 171), ("1450er", 124), ("1460er", 198), ("1470er", 328), ("1480er", 189), ("1490er", 44),
    ]
    assert data["total_regesta"] == 1054


# Geprüfte Werte zu Frage 9 pro Registereintrag (Aufgabe 1, korrigiert am 10.12.2026, Juni-Fassung 182ce5fc)
FRAGE_9 = [
    ("Eppstein (nö. Wiesbaden, Hessen), Schloß // Herren von Eppstein-Königstein // Eberhard III.", 8),
    ("Worms (Rheinland-Pfalz), Stadt", 7),
    ("Eppstein (nö. Wiesbaden, Hessen), Schloß // Herren von Eppstein-Münzenberg // Gottfried VIII.", 6),
    ("Friedberg (Hessen), Stadt", 6),
    ("Gelnhausen (nö. Frankfurt, Hessen), Stadt", 6),
    ("Isenburg (nö. Neuwied, Rheinland-Pfalz), Herren bzw. Grafen von ~ // Herren bzw. Grafen von "
     "Isenburg-Büdingen // Diether I.", 6),
    ("Mainz (Rheinland-Pfalz), Stadt // Erzbischof und Kurfürst // Dietrich (Schenk von Erbach)", 6),
    ("Speyer (Rheinland-Pfalz), Stadt", 6),
    ("Wetzlar (Hessen), Stadt", 6),
    ("Köln (Nordrhein-Westfalen), Stadt", 5),
    ("Mainz (Rheinland-Pfalz), Stadt", 5),
]


async def test_frage_9_mit_empfaenger():  # MCP-040, MCP-051, geprüfte Werte aus Aufgabe 1
    uuid = await frankfurt_uuid()
    data = await call("co_recipients", entity_uuid=uuid, heft="4", include_subentries=False)
    top = [(c["label"], c["count"]) for c in data["items"][: len(FRAGE_9)]]
    assert [n for _, n in top] == [n for _, n in FRAGE_9], top
    for (label, _), (prefix, _) in zip(top, FRAGE_9):
        assert label.startswith(prefix), (label, prefix)
    assert data["items"][len(FRAGE_9)]["count"] < 5  # keine weiteren Einträge mit 5 oder mehr
    first = data["items"][0]
    assert len(first["regesta"]) == first["count"]
    assert all(set(r) == {"identifier", "exchangeIdentifier", "urn", "url"} for r in first["regesta"])
    assert all(r["url"] for r in first["regesta"])  # MCP-009


# Abfrage aus Aufgabe 1, Frage 9, unverändert
FRAGE_9_CYPHER = """
MATCH (f:Place {label:'Frankfurt (Hessen), Stadt'})-[:HAS_ANNOTATION]->(:Annotation {type:'ri:appearsIn', role:'empfaenger'})
      -[:REFERS_TO]->(r:Regesta)-[:PART_OF]->(:Volume {label:'4'})-[:PART_OF]->(:Department {label:'RI13'})
MATCH (r)<-[:REFERS_TO]-(:Annotation {type:'ri:appearsIn', role:'empfaenger'})<-[:HAS_ANNOTATION]-(o:Entity)
WHERE o <> f
RETURN o.label AS mitEmpfaenger, count(DISTINCT r) AS gemeinsam
ORDER BY gemeinsam DESC, mitEmpfaenger
"""


async def test_frage_9_wie_referenzabfrage():  # MCP-051: Tool = Abfrage aus Aufgabe 1
    uuid = await frankfurt_uuid()
    data = await call("co_recipients", entity_uuid=uuid, heft="4", include_subentries=False, limit=100)
    expected = [(r["mitEmpfaenger"], r["gemeinsam"]) for r in db.read(FRAGE_9_CYPHER)]
    assert data["total"] == len(expected)
    assert [(c["label"], c["count"]) for c in data["items"]] == expected[:100]
    top = data["items"][0]
    assert top["label"].startswith("Eppstein") and top["count"] == 8
    assert (data["items"][1]["label"], data["items"][1]["count"]) == ("Worms (Rheinland-Pfalz), Stadt", 7)
    assert len(top["regesta"]) == top["count"]
    assert all(set(r) == {"identifier", "exchangeIdentifier", "urn", "url"} for r in top["regesta"])
    assert all(r["url"] for r in top["regesta"])  # MCP-009


async def test_find_entity_orders_by_count():  # MCP-040
    data = await call("find_entity", name="frankfurt", type="Place", limit=100)
    labels = [h["label"] for h in data["items"]]
    assert FRANKFURT in labels
    counts = [h["regesta"] for h in data["items"]]
    assert counts == sorted(counts, reverse=True)
    assert all(h["type"] == "Place" for h in data["items"])


async def test_subentries():  # MCP-031, MCP-042 (Aufgabe 2, Fallstrick C: 389, mit Unterlemmata 460)
    uuid = await frankfurt_uuid()
    only_main = await call("regesta_by_entity", entity_uuid=uuid, heft="4", include_subentries=False)
    with_subs = await call("regesta_by_entity", entity_uuid=uuid, heft="4")
    assert only_main["total"] == 389
    assert with_subs["total"] == 460  # beliebige Tiefe, gemessen 10.12.2026 (offene Frage „Teilbaum-Zahlen“)
    roles = with_subs["items"][0]["roles"]
    assert roles and all(r["source"] in ("register", "llm", "manual") for r in roles)


async def test_regesta_by_entity_role_filter():  # MCP-042
    uuid = await frankfurt_uuid()
    data = await call("regesta_by_entity", entity_uuid=uuid, heft="4", role="empfaenger", include_subentries=False)
    assert 0 < data["total"] <= 389
    assert all(any(r["role"] == "empfaenger" for r in i["roles"]) for i in data["items"])


async def test_count_by_role_and_place():  # MCP-047, MCP-049
    uuid = await frankfurt_uuid()
    main = await call("count_regesta", group_by="role", entity_uuid=uuid, heft="4", include_subentries=False)
    # Register-Rollen wie in Aufgabe 2, C; dazu kommen die Rollen der LLM-Ergänzung (#39)
    register = [(g["group"], g["regesta"]) for g in main["items"] if g["source"] == "register"]
    assert register == [("empfaenger", 389)]
    assert all(g["source"] in ("register", "llm") for g in main["items"])
    roles = await call("count_regesta", group_by="role", entity_uuid=uuid, heft="4")
    assert {g["group"] for g in roles["items"]} >= {"empfaenger", "nennung", "austOrt"}
    places = await call("count_regesta", group_by="place", heft="4", limit=100)
    by_place = {g["group"]: g["regesta"] for g in places["items"]}
    assert by_place["ohne Ort"] == 442 and by_place["Linz an der Donau"] == 46


async def test_without_heft_excludes_chmel_duplicates():  # MCP-022, MCP-023
    dups = await chmel.duplicates()
    assert dups.chmel_uuids
    rows = db.read(
        "MATCH (:Department {label: 'RI13'})<-[:PART_OF]-(:Volume)<-[:PART_OF]-(r:Regesta) RETURN count(r) AS n"
    )
    all_ri13 = rows[0]["n"]
    data = await call("count_regesta", group_by="decade")
    assert data["total_regesta"] == all_ri13 - len(dups.chmel_uuids)
    rows = db.read(
        "MATCH (:Department {label: 'RI13'})<-[:PART_OF]-(:Volume {label: 'Chmel'})<-[:PART_OF]-(r:Regesta)"
        " RETURN count(r) AS n"
    )
    chmel_only = await call("count_regesta", group_by="decade", heft="Chmel")
    assert chmel_only["total_regesta"] == rows[0]["n"]  # Heft „Chmel“ streng: mit Dubletten


async def test_chmel_rule_matches_extraction_list():  # gleiche Regel wie extraction/chmel.py
    with CHMEL_CSV.open(encoding="utf-8") as f:
        expected = {(row["heft_uuid"], row["chmel_uuid"]) for row in csv.DictReader(f)}
    assert (await chmel.duplicates()).pairs == expected


async def test_get_regest_duplicates():  # MCP-038
    data = await call("get_regest", identifier="[RI XIII] H. 4 n. 21")
    assert "Chmel n. 558" in {d["identifier"] for d in data["regest"]["duplicates"]}
    chmel_558 = await call("get_regest", identifier="Chmel n. 558")
    assert "[RI XIII] H. 4 n. 21" in {d["identifier"] for d in chmel_558["regest"]["duplicates"]}


async def test_injection_is_plain_text():  # MCP-055
    data = await call("search_regesta", text="') RETURN 1 //")
    assert data["total"] == 0


async def test_paging():  # MCP-011, MCP-013
    first = await call("search_regesta", heft="4", limit=10)
    second = await call("search_regesta", heft="4", limit=10, offset=10)
    assert first["total"] == second["total"] == 1054
    assert first["truncated"] and len(first["items"]) == 10
    assert not {i["identifier"] for i in first["items"]} & {i["identifier"] for i in second["items"]}


async def test_timeout(monkeypatch):  # MCP-020
    monkeypatch.setattr(db, "QUERY_TIMEOUT_S", 0.001)
    async with Client(create_server()) as client:
        result = await client.call_tool("find_entity", {"name": "e"})
    assert result.is_error
    assert result.structured_content["error"]["code"] == "timeout"


# --- Review-Runde 1: positive Fälle und Wirkung der Filter ---------------------------------------


async def test_text_search_finds_known_regest():  # MCP-035
    data = await call("search_regesta", text="Landfrieden", heft="4")
    assert data["total"] == 7
    assert "[RI XIII] H. 4 n. 41" in {i["identifier"] for i in data["items"]}
    other_case = await call("search_regesta", text="lANDfrieden", heft="4")
    assert [i["identifier"] for i in other_case["items"]] == [i["identifier"] for i in data["items"]]
    for entry in data["items"]:
        regest = (await call("get_regest", identifier=entry["identifier"]))["regest"]
        if not regest["summary_truncated"]:  # sehr lange Texte sind nach 4.000 Zeichen gekürzt
            assert "landfrieden" in regest["summary"].lower()


@pytest.mark.parametrize(
    ("date_from", "date_to", "included"),
    [
        ("1443-06-15", "1443-06-15", True),  # mitten in der Spanne 1443-06-01 bis 1443-06-30
        ("1443-06-30", "1443-07-31", True),  # berührt das Ende
        ("1443-05-01", "1443-06-01", True),  # berührt den Anfang
        ("1443-07-01", "1443-12-31", False),  # danach
        ("1443-01-01", "1443-05-31", False),  # davor
    ],
)
async def test_date_overlap(date_from, date_to, included):  # MCP-025 (H. 4 n. 61, „[1443 etwa Mitte Juni]“)
    data = await call("search_regesta", heft="4", date_from=date_from, date_to=date_to, limit=100)
    assert ("[RI XIII] H. 4 n. 61" in {i["identifier"] for i in data["items"]}) is included
    for i in data["items"]:
        assert i["start_date"] <= date_to and i["end_date"] >= date_from


async def test_date_filter_drops_wrong_dates():  # MCP-025, Fallstrick L
    # H. 36 n. 97: endDate beim Import auf 2021-01-01 gesetzt, Original in endDateWrong.
    # (H. 36 n. 5 hatte denselben Fehler, ist in RI_alles.csv@8ae81a60 aber korrigiert: 1441–1446.)
    wrong = {"[RI XIII] H. 36 n. 97"}
    without_filter = await call("search_regesta", heft="36", limit=100)
    assert wrong <= {i["identifier"] for i in without_filter["items"]}
    late = await call("search_regesta", heft="36", date_from="1500")
    assert late["total"] == 0  # ohne den Ausschluss träfen beide wegen endDate 2021 zu
    in_range = await call("search_regesta", heft="36", date_from="1441", date_to="1474", limit=100)
    assert not wrong & {i["identifier"] for i in in_range["items"]}


async def test_sorting_on_same_day():  # MCP-012, Fallstrick J/K: n. 999 vor n. 1000
    data = await call("search_regesta", heft="4", date_from="1489-12-10", date_to="1489-12-10")
    assert [i["identifier"] for i in data["items"]] == [
        "[RI XIII] H. 4 n. 999", "[RI XIII] H. 4 n. 1000", "[RI XIII] H. 4 n. 1001", "[RI XIII] H. 4 n. 1002",
    ]


async def test_source_filter():  # MCP-044, MCP-033 (Register-Rollen ohne `source`, LLM-Rollen aus #39)
    uuid = await frankfurt_uuid()
    default = await call("regesta_by_entity", entity_uuid=uuid, heft="4", include_subentries=False)
    register = await call(
        "regesta_by_entity", entity_uuid=uuid, heft="4", include_subentries=False, source=["register"]
    )
    llm = await call("regesta_by_entity", entity_uuid=uuid, heft="4", include_subentries=False, source=["llm"])
    assert register["total"] == 389
    assert llm["total"] > 0
    # Standard: alle Herkünfte, jedes Regest einmal (MCP-029)
    assert max(register["total"], llm["total"]) <= default["total"] <= register["total"] + llm["total"]
    assert all(r["source"] == "register" for i in register["items"] for r in i["roles"])
    assert all(r["source"] == "llm" for i in llm["items"] for r in i["roles"])


async def test_register_is_default_source():  # MCP-033
    regest = (await call("get_regest", identifier="[RI XIII] H. 4 n. 21"))["regest"]
    sources = {e["source"] for e in regest["entities"]}
    assert "register" in sources and sources <= {"register", "llm"}
    uuid = await frankfurt_uuid()
    roles = await call("count_regesta", group_by="role", entity_uuid=uuid, heft="4", include_subentries=False)
    register = [(g["group"], g["source"], g["regesta"]) for g in roles["items"] if g["source"] != "llm"]
    assert register == [("empfaenger", "register", 389)]


async def test_itinerary_inferred_and_dates():  # MCP-045, gegengeprüft mit search_regesta
    places = {p["place"]: p for p in (await call("itinerary", heft="4"))["items"]}
    for name in ("Frankfurt am Main", "Graz", "Linz an der Donau"):
        regesta = await all_items("search_regesta", heft="4", place=name)
        entry = places[name]
        assert entry["regesta"] == len(regesta)
        assert entry["inferred"] == sum(i["place_inferred"] for i in regesta)
        assert entry["first_date"] == min(i["start_date"] for i in regesta)
        assert entry["last_date"] == max(i["end_date"] for i in regesta)
    assert places["Frankfurt am Main"]["inferred"] > 0


async def test_count_with_place_and_date_filters():  # MCP-047
    # Aufgabe 1, Frage 1, Variante über alle Jahre: 1442: 19 · 1474: 2 · 1485: 3 · 1486: 17
    by_year = await call("count_regesta", group_by="year", heft="4", place="Frankfurt am Main")
    assert [(g["group"], g["regesta"]) for g in by_year["items"]] == [
        ("1442", 19), ("1474", 2), ("1485", 3), ("1486", 17),
    ]
    assert by_year["total_regesta"] == 41
    fifties = await call("count_regesta", group_by="decade", heft="4", date_from="1450", date_to="1459")
    assert [(g["group"], g["regesta"]) for g in fifties["items"]] == [("1450er", 124)]
    one_year = await call("count_regesta", group_by="place", heft="4", date_from="1442", date_to="1442", limit=100)
    assert {g["group"]: g["regesta"] for g in one_year["items"]}["Frankfurt am Main"] == 19


async def test_count_with_role_filter():  # MCP-047, gegengeprüft mit regesta_by_entity
    uuid = await frankfurt_uuid()
    args = {"entity_uuid": uuid, "heft": "4", "role": "empfaenger"}
    expected = (await call("regesta_by_entity", **args, limit=1))["total"]
    for group_by in ("decade", "place", "role"):
        data = await call("count_regesta", group_by=group_by, **args, limit=100)
        assert data["query"]["role"] == "empfaenger"
        assert data["total_regesta"] == expected
    all_roles = await call("count_regesta", group_by="decade", entity_uuid=uuid, heft="4")
    assert expected < all_roles["total_regesta"]


async def test_co_recipients_excludes_subtree():  # MCP-051
    uuid = await frankfurt_uuid()
    tree = set(await subtree(uuid, True))
    without = await all_items("co_recipients", entity_uuid=uuid, heft="4", include_subentries=False)
    with_subs = await all_items("co_recipients", entity_uuid=uuid, heft="4")
    sub_labels = {c["label"] for c in without if c["label"].startswith(FRANKFURT + " //")}
    assert sub_labels  # ohne Teilbaum erscheinen Frankfurter Unterlemmata als Mit-Empfänger
    assert not {c["uuid"] for c in with_subs} & tree
    assert not any(c["label"].startswith(FRANKFURT) for c in with_subs)


async def test_heft_39_and_40():  # Heftliste extraction/data/hefte_ri13.csv
    assert (await call("search_regesta", heft="39", limit=1))["total"] == 459
    assert (await call("search_regesta", heft="40", limit=1))["total"] == 302


async def test_find_entity_in_heft_without_name():
    data = await call("find_entity", type="Person", heft="4", limit=10)
    counts = [h["regesta"] for h in data["items"]]
    assert data["total"] > 0 and counts == sorted(counts, reverse=True) and min(counts) > 0
    assert all(h["type"] == "Person" for h in data["items"])


async def test_find_entity_chancery_officials_in_heft_4():
    data = await call("find_entity", name="Kanzl", type="Person", heft="4", limit=100)
    assert any(h["label"].startswith("Weltzli // Ulrich") for h in data["items"])
    unrestricted = await call("find_entity", name="Kanzl", type="Person", limit=1)
    assert unrestricted["total"] > data["total"]


async def test_search_chancery_notation():
    data = await call("search_regesta", text="Vngnad", fields=["chancery_notation"], heft="4", limit=100)
    item = next(i for i in data["items"] if i["identifier"] == "[RI XIII] H. 4 n. 23")
    assert item["matches"][0]["field"] == "chancery_notation" and "Vngnad" in item["matches"][0]["text"]
    assert not data["fuzzy_fallback"]
    # im Regestentext steht „Vngnad“ nie wörtlich; die unscharfe Rückfallsuche findet dort „Ungnad“ (#160)
    summary_only = await call("search_regesta", text="Vngnad", heft="4", limit=1)
    assert summary_only["fuzzy_fallback"] and summary_only["total"] > 0


async def test_search_any_text():
    steuer = await call("search_regesta", text="steuer", heft="4", limit=1)
    zins = await call("search_regesta", text="zins", heft="4", limit=1)
    both = await call("search_regesta", any_text=["steuer", "zins"], heft="4", limit=1)
    assert max(steuer["total"], zins["total"]) <= both["total"] <= steuer["total"] + zins["total"]


async def test_place_suggestions():
    data = await call("search_regesta", place="Linz (Oberösterreich), Stadt")
    assert data["total"] == 0 and "Linz an der Donau" in data["place_suggestions"]


async def test_search_fields_without_text():
    data = await call("search_regesta", heft="7", fields=["witnesses"])
    assert data["total"] == 1 and data["items"][0]["identifier"] == "[RI XIII] H. 7 n. 12"
    assert data["items"][0]["matches"][0]["field"] == "witnesses"


async def test_co_recipients_all_roles():
    uuid = await frankfurt_uuid()
    only = await call("co_recipients", entity_uuid=uuid, heft="4", include_subentries=False, limit=1)
    every = await call(
        "co_recipients", entity_uuid=uuid, heft="4", include_subentries=False, all_roles=True, type="Person", limit=100
    )
    assert every["total"] > 0 and all(i["type"] == "Person" for i in every["items"])
    assert every["items"][0]["count"] >= only["items"][0]["count"]


async def test_place_suggestions_skip_the_place_itself():
    data = await call("search_regesta", place="Frankfurt am Main", date_from="1441", date_to="1441")
    assert data["total"] == 0 and "Frankfurt am Main" not in data["place_suggestions"]


# --- Unscharfe Suche (#160, MCP-062, MCP-063) -----------------------------------------------------


async def test_fuzzy_finds_spelling_variant():
    exact = await call("search_regesta", text="Nurenberg", limit=1)
    fuzzy = await call("search_regesta", text="Nurenberg", fuzzy=True, limit=5)
    assert fuzzy["query"]["fuzzy"] is True and not fuzzy["fuzzy_fallback"]
    assert fuzzy["total"] > 10 * exact["total"]
    regest = (await call("get_regest", identifier=fuzzy["items"][0]["identifier"]))["regest"]
    assert "nürnberg" in regest["summary"].lower()


async def test_fuzzy_fallback_without_exact_hits():
    data = await call("search_regesta", text="Franckfurth", heft="4", limit=100)
    assert data["fuzzy_fallback"] and data["query"]["fuzzy"] is True
    assert "[RI XIII] H. 4 n. 1" in {i["identifier"] for i in data["items"]}
    heft_4 = (await call("search_regesta", heft="4", limit=1))["total"]
    assert 0 < data["total"] <= heft_4  # Heftfilter gilt weiter
    alternatives = await call("search_regesta", any_text=["Lantfride", "zinss"], heft="4", limit=1)
    assert alternatives["fuzzy_fallback"] and alternatives["total"] > 0


async def test_no_fallback_with_exact_hits():
    data = await call("search_regesta", text="Landfrieden", heft="4")
    assert data["total"] == 7 and not data["fuzzy_fallback"] and data["query"]["fuzzy"] is False


async def test_fuzzy_lucene_syntax_is_plain_text():  # MCP-055
    for text in ['a+b:(c"~*', "nürnberg AND", "Wien~3 OR *"]:
        assert "total" in await call("search_regesta", text=text, fuzzy=True, limit=1)
        assert "total" in await call("find_entity", name=text, fuzzy=True, limit=1)


async def test_find_entity_fuzzy_typo():
    data = await call("find_entity", name="Franckfurth", type="Place", limit=100)
    assert data["fuzzy_fallback"]
    assert any(h["label"].startswith("Frankfurt (Hessen), Stadt") for h in data["items"])
    typo = await call("find_entity", name="Kanzlr", type="Person", heft="4", limit=100)
    assert typo["fuzzy_fallback"] and any(h["label"].startswith("Weltzli // Ulrich") for h in typo["items"])
    exact = await call("find_entity", name="Frankfurt", type="Place", limit=1)
    assert not exact["fuzzy_fallback"]


# --- legal_acts und person_network (#43, MCP-064 bis MCP-067) ------------------------------------


async def entity_uuid(name: str, type: str) -> str:
    hits = (await call("find_entity", name=name, type=type, limit=5))["items"]
    return next(h["uuid"] for h in hits if h["label"].startswith(name))


async def test_legal_acts_frage_3_privileges_for_frankfurt():
    frankfurt = await entity_uuid("Frankfurt (Hessen), Stadt", "Place")
    data = await call(
        "legal_acts", act=["privilege_confirmation", "privilege_grant"], heft="4", entity_uuid=frankfurt,
        role="empfaenger", limit=100,
    )
    n31 = next(i for i in data["items"] if i["identifier"] == "[RI XIII] H. 4 n. 31")
    assert n31["url"].startswith("https://www.regesta-imperii.de/id/")
    assert [a["act"] for a in n31["acts"]] == ["privilege_confirmation"]
    assert n31["acts"][0]["source"] == "llm" and n31["acts"][0]["status"] == "unreviewed"
    assert "ungeprüft" in data["note"]


async def test_legal_acts_frage_4_tax_receipt():
    data = await call("legal_acts", act=["receipt"], heft="4", limit=100)
    n21 = next(i for i in data["items"] if i["identifier"] == "[RI XIII] H. 4 n. 21")
    receipt = next(a for a in n21["acts"] if a["act"] == "receipt")
    assert receipt["year_ref"] == "1437" and "steuer" in receipt["object"].lower()
    assert all(a["status"] != "rejected" for i in data["items"] for a in i["acts"])


async def test_legal_acts_frage_7_mandates():
    items = await all_items("legal_acts", act=["mandate"], heft="4")
    numbers = {i["identifier"] for i in items}
    assert {"[RI XIII] H. 4 n. 35", "[RI XIII] H. 4 n. 107"} <= numbers
    assert len(numbers) == len(items)  # jedes Regest einmal


async def test_legal_acts_place_and_whole_ri13():
    all_receipts = await call("legal_acts", act=["receipt"], heft="4", limit=1)
    in_frankfurt = await call("legal_acts", act=["receipt"], heft="4", place="Frankfurt am Main", limit=100)
    assert 0 < in_frankfurt["total"] < all_receipts["total"]
    assert {i["place"] for i in in_frankfurt["items"]} == {"Frankfurt am Main"}
    whole = await call("legal_acts", act=["receipt"], limit=1)
    assert whole["query"]["heft"] is None and whole["total"] > all_receipts["total"]
    unknown = await call("legal_acts", place="Linz (Oberösterreich), Stadt")
    assert unknown["total"] == 0 and "Linz an der Donau" in unknown["place_suggestions"]


async def test_person_network_with_evidence_per_edge():
    from ri_mcp.tools import person_network

    person_network.reset_cache()
    weltzli = await entity_uuid("Weltzli // Ulrich", "Person")
    data = await call("person_network", heft="4", entity_uuid=weltzli, limit=10)
    assert weltzli in {n["uuid"] for n in data["nodes"]}
    assert data["edges"] and all(1 <= len(e["regesta"]) <= min(3, e["weight"]) for e in data["edges"])
    assert all(1 <= len(e["roles"]) <= 3 and e["roles"][0]["count"] <= e["weight"] for e in data["edges"])
    edge = data["edges"][0]
    both = [
        {i["identifier"] for i in await all_items("regesta_by_entity", entity_uuid=uuid, heft="4")}
        for uuid in (edge["source"], edge["target"])
    ]
    assert {r["identifier"] for r in edge["regesta"]} <= both[0] & both[1]
    assert all(r["url"] for r in edge["regesta"])
    assert (await call("person_network", heft="4", entity_uuid=weltzli, limit=10)) == data  # aus dem Speicher
    whole_heft = await call("person_network", heft="4", limit=10)
    assert whole_heft["stats"]["persons"] > data["stats"]["persons"]
