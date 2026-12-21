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
