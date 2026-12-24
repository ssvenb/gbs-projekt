"""Personennetzwerk mit Neo4j Graph Data Science (#41).

Projektion „Personen, die in denselben Regesten vorkommen“ über denselben Umfang wie die übrigen
Tools (`heft`, Zeitraum, ohne `heft` ohne Chmel-Dubletten, abgelehnte LLM-Rollen ausgeschlossen).
Das Gewicht einer Kante (`weight`) ist die Zahl der gemeinsamen Regesten. Berechnet werden PageRank,
Degree (Zahl der Personen, mit denen jemand vorkommt) und Louvain-Communities. Für PageRank und
Louvain zählt ein gemeinsames Regest mit n Personen nur 1/(n-1) (`share`): Ein Regest mit 146
Personen ergibt über 10.000 Paare, und solche Namenslisten würden sonst beides bestimmen.
Mit `entity_uuid` zählen nur die Regesten, in denen dieser Registereintrag vorkommt (Netz um eine
Person oder einen Ort, #43). Jede gezeigte Kante trägt bis zu drei gemeinsame Regesten als Beleg
und ihre häufigsten Rollenpaare. `roles` und `min_weight` verkleinern das Netz schon in der
Projektion, alle Kennzahlen gelten also für das gefilterte Netz.

Alles läuft in einer Lesetransaktion im Stream-Modus; die Projektion im GDS-Katalog wird danach
wieder gelöscht, in der Datenbank wird nichts geschrieben. `concurrency: 1` macht PageRank und
Louvain reproduzierbar und ist hier schneller: Louvain brauchte mit 4 Threads 16–28 s statt 2 s.
"""

from __future__ import annotations

import uuid
from collections import Counter
from collections.abc import Iterable
from typing import Any, Literal, LiteralString

import anyio.to_thread
from pydantic import BaseModel

from ri_mcp import db
from ri_mcp.models import RegestRef, ref
from ri_mcp.scope import (
    ENTITY_FILTER, NOT_REJECTED, ORDER_R, SCOPE, SCOPE_WHERE, date_range, scope_params, subtree,
)

GRAPH_PREFIX = "person-network-"

EXAMPLES_PER_EDGE = 3
ROLE_PAIRS_PER_EDGE = 3

PROJECT: LiteralString = (
    SCOPE
    + ENTITY_FILTER
    + """
MATCH (r)<-[:REFERS_TO]-(a:Annotation {type: 'ri:appearsIn'})<-[:HAS_ANNOTATION]-(p:Person)
WHERE """
    + NOT_REJECTED
    + """ AND ($roles IS NULL OR a.role IN $roles)
WITH r, collect(DISTINCT p) AS ps
WITH ps, size(ps) AS n
UNWIND ps AS p1
UNWIND ps AS p2
WITH p1, p2, n WHERE elementId(p1) < elementId(p2)
WITH p1, p2, count(*) AS weight, sum(1.0 / (n - 1)) AS share WHERE weight >= $min_weight
WITH gds.graph.project($graph, p1, p2, {relationshipProperties: {weight: weight, share: share}},
    {undirectedRelationshipTypes: ['*']}) AS g
RETURN g.nodeCount AS persons, g.relationshipCount AS relationships
"""
)

PAGERANK: LiteralString = """
CALL gds.pageRank.stream($graph, {concurrency: 1, relationshipWeightProperty: 'share'})
YIELD nodeId, score
RETURN nodeId, score
"""

DEGREE: LiteralString = """
CALL gds.degree.stream($graph, {concurrency: 1}) YIELD nodeId, score
RETURN nodeId, toInteger(score) AS degree
"""

LOUVAIN: LiteralString = """
CALL gds.louvain.stream($graph, {concurrency: 1, relationshipWeightProperty: 'share'})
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

# Regesten im Umfang, in denen mindestens zwei der gezeigten Personen (interne GDS-Knoten-IDs)
# vorkommen, früheste zuerst, mit den Rollen dieser Personen; daraus die Belege und Rollenpaare je
# Kante. Einstieg über die Personen, nicht über alle Regesten, damit es auch für ganz RI XIII schnell
# bleibt.
EXAMPLES: LiteralString = (
    """
UNWIND $ids AS id
WITH id, gds.util.asNode(id) AS p
MATCH (p)-[:HAS_ANNOTATION]->(ap:Annotation {type: 'ri:appearsIn'})-[:REFERS_TO]->(r:Regesta)
      -[:PART_OF]->(v:Volume)-[:PART_OF]->(:Department {label: 'RI13'})
WHERE coalesce(ap.status, '') <> 'rejected' AND ($roles IS NULL OR ap.role IN $roles) AND """
    + SCOPE_WHERE
    + ENTITY_FILTER
    + """
WITH r, collect(DISTINCT {id: id, role: ap.role, source: ap.source}) AS found, count(DISTINCT id) AS persons
WHERE persons > 1
RETURN r.identifier AS identifier, r.exchangeIdentifier AS exchangeIdentifier, r.urn AS urn,
       r.url AS url, found
ORDER BY """
    + ORDER_R
    + "\n"
)

DROP: LiteralString = "CALL gds.graph.drop($graph, false) YIELD graphName RETURN graphName"


class NetworkNode(BaseModel):
    uuid: str
    label: str | None
    pagerank: float
    degree: int
    community: int


RoleOrigin = Literal["llm", "register"]


class RolePair(BaseModel):
    source_role: str
    """Rolle der Person `source` der Kante."""
    source_origin: RoleOrigin
    target_role: str
    """Rolle der Person `target` der Kante."""
    target_origin: RoleOrigin
    count: int
    """Zahl der gemeinsamen Regesten mit diesem Paar."""


class NetworkEdge(BaseModel):
    source: str
    target: str
    weight: int
    """Zahl der gemeinsamen Regesten im Umfang, ohne die Gewichtung für PageRank und Louvain."""
    regesta: list[RegestRef] = []
    """Bis zu drei dieser Regesten als Beleg, früheste zuerst."""
    roles: list[RolePair] = []
    """Die bis zu drei häufigsten Rollenpaare. Wer in einem Regest mehrere Rollen hat, zählt dort in
    mehreren Paaren; die Summe kann deshalb größer als `weight` sein."""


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


def _roles_by_person(found: Iterable[dict[str, Any]]) -> dict[int, list[tuple[str, RoleOrigin]]]:
    """Rollen je Person in einem Regest: die der LLM-Ergänzung, ohne solche die des Registers."""
    roles: dict[int, dict[RoleOrigin, set[str]]] = {}
    for f in found:
        origin: RoleOrigin = "llm" if f["source"] == "llm" else "register"
        roles.setdefault(f["id"], {}).setdefault(origin, set()).add(f["role"])
    result: dict[int, list[tuple[str, RoleOrigin]]] = {}
    for person, by in roles.items():
        origin = "llm" if "llm" in by else "register"
        result[person] = [(role, origin) for role in by[origin]]
    return result


def _edge_details(
    rows: Iterable[Any], pairs: Iterable[tuple[int, int]]
) -> dict[tuple[int, int], tuple[list[RegestRef], list[RolePair]]]:
    """Belege und häufigste Rollenpaare je Kante aus den Zeilen von EXAMPLES."""
    examples: dict[tuple[int, int], list[RegestRef]] = {pair: [] for pair in pairs}
    counts: dict[tuple[int, int], Counter[tuple[str, RoleOrigin, str, RoleOrigin]]] = {
        pair: Counter() for pair in examples
    }
    for row in rows:
        roles = _roles_by_person(row["found"])
        ids = sorted(roles)
        for i, s in enumerate(ids):
            for t in ids[i + 1:]:
                if (s, t) not in examples:
                    continue
                if len(examples[s, t]) < EXAMPLES_PER_EDGE:
                    examples[s, t].append(ref(row))
                counts[s, t].update((*a, *b) for a in roles[s] for b in roles[t])
    return {
        pair: (
            examples[pair],
            [
                RolePair(source_role=sr, source_origin=so, target_role=tr, target_origin=to, count=n)
                # Bei gleicher Zahl alphabetisch, damit die Auswahl immer dieselbe ist.
                for (sr, so, tr, to), n in sorted(counts[pair].items(), key=lambda c: (-c[1], c[0]))[
                    :ROLE_PAIRS_PER_EDGE
                ]
            ],
        )
        for pair in examples
    }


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
        pairs = [(r["s"], r["t"], r["weight"]) for r in tx.run(EDGES, graph=graph, ids=shown)]
        details = _edge_details(tx.run(EXAMPLES, {**params, "ids": shown}), [(s, t) for s, t, _ in pairs])
        edges = [
            NetworkEdge(
                source=names[s][0], target=names[t][0], weight=w,
                regesta=details[s, t][0], roles=details[s, t][1],
            )
            for s, t, w in pairs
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
    entity_uuid: str | None = None,
    include_subentries: bool = True,
    roles: list[str] | None = None,
    min_weight: int = 1,
) -> PersonNetwork:
    """Personennetzwerk im Umfang: die `limit` Personen mit dem höchsten PageRank, ihre Kanten
    untereinander, ihre Communities und Kennzahlen des ganzen Netzes. Mit `entity_uuid` nur über
    die Regesten, in denen dieser Registereintrag (wahlweise mit Unterlemmata) vorkommt. Mit `roles`
    zählen nur Vorkommen in einer dieser Rollen, mit `min_weight` nur Paare mit mindestens so vielen
    gemeinsamen Regesten. Regesten mit vielen Personen zählen für PageRank und Communities weniger."""
    start, end = date_range(date_from, date_to)
    ents: list[str] | None = None
    if entity_uuid is not None:
        ents = await subtree(entity_uuid, include_subentries)
        if ents is None:
            return EMPTY
    params = {**await scope_params(heft, start, end), "ents": ents, "role": None,
              "roles": roles, "min_weight": min_weight}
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
