"""Personennetzwerk mit Neo4j Graph Data Science (#41).

Projektion „Personen, die in denselben Regesten vorkommen“ über denselben Umfang wie die übrigen
Tools (`heft`, Zeitraum, ohne `heft` ohne Chmel-Dubletten, abgelehnte LLM-Rollen ausgeschlossen).
Das Gewicht einer Kante ist die Zahl der gemeinsamen Regesten. Berechnet werden PageRank
(gewichtet), Degree (Zahl der Personen, mit denen jemand vorkommt) und Louvain-Communities
(gewichtet).

Alles läuft in einer Lesetransaktion im Stream-Modus; die Projektion im GDS-Katalog wird danach
wieder gelöscht, in der Datenbank wird nichts geschrieben. `concurrency: 1` macht PageRank und
Louvain reproduzierbar und ist hier schneller: Louvain brauchte mit 4 Threads 16–28 s statt 2 s.
"""

from __future__ import annotations

import uuid
from typing import Any, LiteralString

import anyio.to_thread
from pydantic import BaseModel

from ri_mcp import db
from ri_mcp.scope import NOT_REJECTED, SCOPE, date_range, scope_params

GRAPH_PREFIX = "person-network-"

PROJECT: LiteralString = (
    SCOPE
    + """
MATCH (r)<-[:REFERS_TO]-(a:Annotation {type: 'ri:appearsIn'})<-[:HAS_ANNOTATION]-(p:Person)
WHERE """
    + NOT_REJECTED
    + """
WITH r, collect(DISTINCT p) AS ps
UNWIND ps AS p1
UNWIND ps AS p2
WITH p1, p2 WHERE elementId(p1) < elementId(p2)
WITH p1, p2, count(*) AS weight
WITH gds.graph.project($graph, p1, p2, {relationshipProperties: {weight: weight}},
    {undirectedRelationshipTypes: ['*']}) AS g
RETURN g.nodeCount AS persons, g.relationshipCount AS relationships
"""
)

PAGERANK: LiteralString = """
CALL gds.pageRank.stream($graph, {concurrency: 1, relationshipWeightProperty: 'weight'})
YIELD nodeId, score
RETURN nodeId, score
"""

DEGREE: LiteralString = """
CALL gds.degree.stream($graph, {concurrency: 1}) YIELD nodeId, score
RETURN nodeId, toInteger(score) AS degree
"""

LOUVAIN: LiteralString = """
CALL gds.louvain.stream($graph, {concurrency: 1, relationshipWeightProperty: 'weight'})
YIELD nodeId, communityId
RETURN nodeId, communityId
"""

NODES: LiteralString = """
UNWIND $ids AS id
WITH id, gds.util.asNode(id) AS p
RETURN id, p.uuid AS uuid, p.label AS label
"""

EDGES: LiteralString = """
CALL gds.graph.relationshipProperty.stream($graph, 'weight')
YIELD sourceNodeId AS s, targetNodeId AS t, propertyValue AS weight
WITH s, t, weight WHERE s < t AND s IN $ids AND t IN $ids
RETURN s, t, toInteger(weight) AS weight
"""

DROP: LiteralString = "CALL gds.graph.drop($graph, false) YIELD graphName RETURN graphName"


class NetworkNode(BaseModel):
    uuid: str
    label: str | None
    pagerank: float
    degree: int
    community: int


class NetworkEdge(BaseModel):
    source: str
    target: str
    weight: int


class Community(BaseModel):
    id: int
    size: int
    top_members: list[str]


class NetworkStats(BaseModel):
    persons: int
    pairs: int
    communities: int


class PersonNetwork(BaseModel):
    nodes: list[NetworkNode]
    edges: list[NetworkEdge]
    communities: list[Community]
    stats: NetworkStats


EMPTY = PersonNetwork(nodes=[], edges=[], communities=[], stats=NetworkStats(persons=0, pairs=0, communities=0))


def _compute(tx: Any, params: dict[str, Any], limit: int) -> PersonNetwork:
    graph = params["graph"]
    projected = tx.run(PROJECT, params).single()
    if projected is None or projected["persons"] is None:
        return EMPTY
    try:
        pagerank = {r["nodeId"]: r["score"] for r in tx.run(PAGERANK, graph=graph)}
        degree = {r["nodeId"]: r["degree"] for r in tx.run(DEGREE, graph=graph)}
        community = {r["nodeId"]: r["communityId"] for r in tx.run(LOUVAIN, graph=graph)}

        ranked = sorted(pagerank, key=lambda n: (-pagerank[n], n))
        sizes: dict[int, int] = {}
        for c in community.values():
            sizes[c] = sizes.get(c, 0) + 1
        # Pro gezeigter Community bis zu drei Mitglieder mit dem höchsten PageRank.
        top: dict[int, list[int]] = {}
        for n in ranked:
            members = top.setdefault(community[n], [])
            if len(members) < 3:
                members.append(n)

        shown = ranked[:limit]
        shown_communities = list(dict.fromkeys(community[n] for n in shown))
        lookup = shown + [m for c in shown_communities for m in top[c] if m not in shown]
        names = {r["id"]: (r["uuid"], r["label"]) for r in tx.run(NODES, ids=lookup)}
        edges = [
            NetworkEdge(source=names[r["s"]][0], target=names[r["t"]][0], weight=r["weight"])
            for r in tx.run(EDGES, graph=graph, ids=shown)
        ]
        edges.sort(key=lambda e: (-e.weight, e.source, e.target))
        return PersonNetwork(
            nodes=[
                NetworkNode(
                    uuid=names[n][0],
                    label=names[n][1],
                    pagerank=pagerank[n],
                    degree=degree[n],
                    community=community[n],
                )
                for n in shown
            ],
            edges=edges,
            communities=[
                Community(id=c, size=sizes[c], top_members=[names[m][1] or names[m][0] for m in top[c]])
                for c in shown_communities
            ],
            stats=NetworkStats(
                persons=projected["persons"], pairs=projected["relationships"] // 2, communities=len(sizes)
            ),
        )
    finally:
        tx.run(DROP, graph=graph).consume()


def _drop(graph: str) -> None:
    """Löscht die Projektion, falls die Transaktion vor dem Löschen abgebrochen ist."""
    try:
        db.read(DROP, graph=graph)
    except Exception:  # noqa: BLE001 - Aufräumen darf den eigentlichen Fehler nicht verdecken
        pass


async def person_network(
    heft: str | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
    limit: int = 50,
) -> PersonNetwork:
    """Personennetzwerk im Umfang: die `limit` Personen mit dem höchsten PageRank, ihre Kanten
    untereinander, ihre Communities und Kennzahlen des ganzen Netzes."""
    start, end = date_range(date_from, date_to)
    params = await scope_params(heft, start, end)
    graphs: list[str] = []

    def work(tx: Any) -> PersonNetwork:
        # Eigener Name je Versuch: execute_read wiederholt die Funktion bei vorübergehenden Fehlern.
        graph = GRAPH_PREFIX + str(uuid.uuid4())
        graphs.append(graph)
        return _compute(tx, {**params, "graph": graph}, limit)

    try:
        return await anyio.to_thread.run_sync(lambda: db.read_tx(work))
    finally:
        for graph in graphs:
            _drop(graph)
