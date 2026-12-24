"""Personennetzwerk mit GDS (#41) gegen die lokale Neo4j.

Die Zahlen der Projektion werden mit einer unabhängigen Cypher-Abfrage über denselben Umfang
gegengeprüft; ohne erreichbare Datenbank werden die Tests übersprungen (MCP-060).
"""

from __future__ import annotations

from typing import Any

import pytest

from ri_mcp import chmel, db, gds
from ri_mcp.config import Settings

from conftest import db_settings

pytestmark = [pytest.mark.anyio, pytest.mark.usefixtures("live_db")]

async def independent(heft: str | None, date_from: str | None = None, date_to: str | None = None) -> dict[str, Any]:
    dups = (await chmel.duplicates()).chmel_uuids if heft is None else []
    # Personenpaare, die gemeinsam in mindestens einem Regest im Umfang vorkommen, ohne GDS.
    rows = db.read(
        """
MATCH (:Department {label: 'RI13'})<-[:PART_OF]-(v:Volume)<-[:PART_OF]-(r:Regesta)
WHERE ($heft IS NULL OR v.label = $heft) AND ($heft IS NOT NULL OR NOT r.uuid IN $dups)
  AND ($from IS NULL OR r.endDate >= $from) AND ($to IS NULL OR r.startDate <= $to)
  AND (($from IS NULL AND $to IS NULL) OR (r.startDateWrong IS NULL AND r.endDateWrong IS NULL))
MATCH (r)<-[:REFERS_TO]-(a:Annotation {type: 'ri:appearsIn'})<-[:HAS_ANNOTATION]-(p:Person)
WHERE coalesce(a.status, '') <> 'rejected'
WITH r, collect(DISTINCT p.uuid) AS ps
UNWIND ps AS p1
UNWIND ps AS p2
WITH p1, p2 WHERE p1 < p2
WITH p1, p2, count(*) AS weight
RETURN p1, p2, weight
""",
        heft=heft,
        dups=dups,
        **{"from": date_from, "to": date_to},
    )
    persons = {r["p1"] for r in rows} | {r["p2"] for r in rows}
    return {"pairs": {(r["p1"], r["p2"]): r["weight"] for r in rows}, "persons": len(persons)}


def edge_key(edge: gds.NetworkEdge) -> tuple[str, str]:
    return (edge.source, edge.target) if edge.source < edge.target else (edge.target, edge.source)


async def test_heft_4_counts_match_independent_query():
    net = await gds.person_network(heft="4", limit=40)
    expected = await independent("4")
    assert net.stats.persons == expected["persons"]
    assert net.stats.pairs == len(expected["pairs"])
    assert 0 < net.stats.communities < net.stats.persons


async def test_nodes_sorted_by_pagerank_with_edges_among_them():
    net = await gds.person_network(heft="4", limit=25)
    assert len(net.nodes) == 25
    scores = [n.pagerank for n in net.nodes]
    assert scores == sorted(scores, reverse=True)
    uuids = {n.uuid for n in net.nodes}
    assert all(n.label and n.degree > 0 and n.community is not None for n in net.nodes)
    assert net.edges, "zwischen den wichtigsten Personen gibt es Kanten"
    pairs = (await independent("4"))["pairs"]
    for edge in net.edges:
        assert edge.source in uuids and edge.target in uuids
        assert edge.weight == pairs[edge_key(edge)]
    # Jede Kante zwischen zwei ausgegebenen Personen ist enthalten, keine doppelt.
    expected = {k for k in pairs if k[0] in uuids and k[1] in uuids}
    assert sorted(edge_key(e) for e in net.edges) == sorted(expected)


async def test_degree_is_number_of_co_occurring_persons():
    net = await gds.person_network(heft="4", limit=5)
    pairs = (await independent("4"))["pairs"]
    for node in net.nodes:
        assert node.degree == sum(1 for k in pairs if node.uuid in k)


async def test_communities_are_deterministic_and_summarised():
    first = await gds.person_network(heft="4", limit=30)
    second = await gds.person_network(heft="4", limit=30)
    assert [(n.uuid, n.community, n.pagerank) for n in first.nodes] == [
        (n.uuid, n.community, n.pagerank) for n in second.nodes
    ]
    assert first.stats.communities == second.stats.communities
    shown = {n.community for n in first.nodes}
    assert {c.id for c in first.communities} == shown
    for c in first.communities:
        assert c.size >= sum(1 for n in first.nodes if n.community == c.id)
        assert 1 <= len(c.top_members) <= 3


async def test_whole_ri13_excludes_chmel_duplicates():
    net = await gds.person_network(limit=10)
    expected = await independent(None)
    assert net.stats.persons == expected["persons"]
    assert net.stats.pairs == len(expected["pairs"])
    assert net.stats.persons > 10_000


async def test_date_range_restricts_the_network():
    whole = await gds.person_network(heft="4", limit=5)
    part = await gds.person_network(heft="4", date_from="1450", date_to="1459", limit=5)
    expected = await independent("4", "1450-01-01", "1459-12-31")
    assert part.stats.persons == expected["persons"]
    assert 0 < part.stats.persons < whole.stats.persons


async def test_empty_scope_gives_empty_network():
    net = await gds.person_network(heft="4", date_from="1300", date_to="1301")
    assert net.nodes == [] and net.edges == [] and net.communities == []
    assert net.stats.persons == 0 and net.stats.pairs == 0 and net.stats.communities == 0


INDEPENDENT_ROLES = """
MATCH (:Department {label: 'RI13'})<-[:PART_OF]-(:Volume {label: $heft})<-[:PART_OF]-(r:Regesta)
WHERE $entity IS NULL OR EXISTS {
  (r)<-[:REFERS_TO]-(:Annotation {type: 'ri:appearsIn'})<-[:HAS_ANNOTATION]-(:Entity {uuid: $entity}) }
MATCH (r)<-[:REFERS_TO]-(a:Annotation {type: 'ri:appearsIn'})<-[:HAS_ANNOTATION]-(p:Person)
WHERE ($with_rejected OR coalesce(a.status, '') <> 'rejected') AND ($roles IS NULL OR a.role IN $roles)
WITH r, p, collect(DISTINCT [a.role, CASE a.source WHEN 'llm' THEN 'llm' ELSE 'register' END]) AS found
WITH r, p.uuid AS person, CASE WHEN any(f IN found WHERE f[1] = 'llm')
     THEN [f IN found WHERE f[1] = 'llm'] ELSE found END AS found
WITH r, collect({person: person, found: found}) AS ps
UNWIND ps AS a
UNWIND ps AS b
WITH r, a, b WHERE a.person < b.person
RETURN a.person AS p1, b.person AS p2, count(*) AS weight, collect(r.identifier) AS regesta,
       collect([a.found, b.found]) AS found
"""


def independent_roles(
    heft: str, roles: list[str] | None = None, min_weight: int = 1, entity: str | None = None,
    with_rejected: bool = False,
) -> dict[tuple[str, str], dict[str, Any]]:
    """Kanten mit Gewicht, Regesten und Zahl je Rollenpaar, ohne GDS und ohne den Code des Tools."""
    rows = db.read(
        INDEPENDENT_ROLES, heft=heft, roles=roles, entity=entity, with_rejected=with_rejected
    )
    edges: dict[tuple[str, str], dict[str, Any]] = {}
    for r in rows:
        if r["weight"] < min_weight:
            continue
        counts: dict[tuple, int] = {}
        for first, second in r["found"]:
            for a in first:
                for b in second:
                    counts[(*a, *b)] = counts.get((*a, *b), 0) + 1
        edges[r["p1"], r["p2"]] = {"weight": r["weight"], "regesta": set(r["regesta"]), "roles": counts}
    return edges


def assert_network_matches(net: gds.PersonNetwork, expected: dict[tuple[str, str], dict[str, Any]]) -> None:
    persons = {p for pair in expected for p in pair}
    assert (net.stats.persons, net.stats.pairs) == (len(persons), len(expected))
    shown = {n.uuid for n in net.nodes}
    for node in net.nodes:
        assert node.degree == sum(1 for pair in expected if node.uuid in pair)
    assert {edge_key(e) for e in net.edges} == {k for k in expected if k[0] in shown and k[1] in shown}
    for edge in net.edges:
        want = expected[edge_key(edge)]
        assert edge.weight == want["weight"]
        assert len(edge.regesta) == min(3, edge.weight)
        assert {r.identifier for r in edge.regesta} <= want["regesta"]
        counts = want["roles"]
        if edge.source > edge.target:
            counts = {(c, d, a, b): n for (a, b, c, d), n in counts.items()}
        ranked = sorted(counts.items(), key=lambda c: (-c[1], c[0]))[:3]
        assert [
            ((r.source_role, r.source_origin, r.target_role, r.target_origin), r.count) for r in edge.roles
        ] == ranked


async def test_role_pairs_match_independent_query():
    net = await gds.person_network(heft="14", limit=40)
    assert_network_matches(net, independent_roles("14"))
    pairs = [r for e in net.edges for r in e.roles]
    assert {r.source_origin for r in pairs} == {"llm", "register"}
    # Mehrere Rollen einer Person in einem Regest: die Paare ergeben zusammen mehr als das Gewicht.
    assert any(sum(r.count for r in e.roles) > e.weight for e in net.edges)


async def test_rejected_annotations_do_not_count():  # Heft 23: Friedrich III. fälschlich als Relator (#154)
    for roles in (None, ["relator", "beneficiary"]):
        expected = independent_roles("23", roles)
        assert expected != independent_roles("23", roles, with_rejected=True)
        assert_network_matches(await gds.person_network(heft="23", roles=roles, limit=100), expected)


async def test_roles_filter():
    roles = ["nennung", "registrator"]
    net = await gds.person_network(heft="14", roles=roles, limit=40)
    assert_network_matches(net, independent_roles("14", roles))
    assert {r.source_role for e in net.edges for r in e.roles} <= set(roles)
    # Der Filter gilt vor dem Vorrang der LLM-Rollen: Mit `nennung` allein zählen auch Personen, die im
    # selben Regest eine LLM-Rolle haben.
    only = await gds.person_network(heft="14", roles=["nennung"], limit=40)
    assert_network_matches(only, independent_roles("14", ["nennung"]))
    assert {r.source_origin for e in only.edges for r in e.roles} == {"register"}


async def test_min_weight():
    net = await gds.person_network(heft="14", min_weight=3, limit=40)
    assert_network_matches(net, independent_roles("14", min_weight=3))
    assert net.edges and all(e.weight >= 3 for e in net.edges)
    assert net.stats.persons < (await gds.person_network(heft="14", limit=1)).stats.persons


async def test_roles_and_min_weight_combined():
    roles = ["petitioner", "beneficiary", "nennung"]
    expected = independent_roles("14", roles, min_weight=2)
    assert expected
    assert_network_matches(await gds.person_network(heft="14", roles=roles, min_weight=2, limit=40), expected)


async def test_entity_selects_regesta_in_any_role():
    rows = db.read("MATCH (p:Place) WHERE p.label STARTS WITH 'Frankfurt (Hessen), Stadt' RETURN p.uuid AS uuid LIMIT 1")
    roles = ["relator", "registrator", "chancery"]
    expected = independent_roles("4", roles, entity=rows[0]["uuid"])
    assert expected
    net = await gds.person_network(
        heft="4", entity_uuid=rows[0]["uuid"], include_subentries=False, roles=roles, limit=100
    )
    assert_network_matches(net, expected)


async def test_filters_that_leave_nothing_give_the_empty_network():
    for kwargs in ({"min_weight": 100_000}, {"roles": ["austOrt"]}):
        assert await gds.person_network(heft="14", **kwargs) == gds.EMPTY


async def test_results_without_new_parameters_are_unchanged():
    """Werte vom Stand vor `roles` und `min_weight` (Commit f580bfc)."""
    net = await gds.person_network(heft="14", limit=30)
    assert net.stats.model_dump() == {"persons": 799, "pairs": 17569, "communities": 12}
    assert len(net.edges) == 348 and net.edges[0].weight == 25
    assert [(n.degree, n.community, round(n.pagerank, 6)) for n in net.nodes[:3]] == [(233, 78, 11.24278), (145, 78, 9.207026), (154, 78, 8.554113)]


async def test_projection_is_dropped_afterwards():
    await gds.person_network(heft="4", limit=5)
    rows = db.read("CALL gds.graph.list() YIELD graphName RETURN collect(graphName) AS names")
    assert not [n for n in rows[0]["names"] if n.startswith(gds.GRAPH_PREFIX)]


async def test_runs_as_read_only_mcp_user():
    s = db_settings()
    db.configure(Settings(s.neo4j_uri, "mcp", "mcp-password", s.host, s.port))
    try:
        db.read("RETURN 1 AS ok")
    except Exception:
        pytest.skip("Benutzer mcp nicht angelegt (setup nicht gelaufen)")
    net = await gds.person_network(heft="4", limit=5)
    assert len(net.nodes) == 5
