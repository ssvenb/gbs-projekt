"""Tool `person_network` (MCP-066, MCP-067, MCP-072, MCP-073): Personennetzwerk mit GDS-Kennzahlen (#43).

Die Berechnung steht in `ri_mcp.gds` (#41). Die Daten ändern sich zur Laufzeit nicht; der Server
behält deshalb die letzten CACHE_SIZE Netze im Speicher. Ganz RI XIII dauert beim ersten Aufruf
etwa 35 s, Heft 4 etwa 7 s.
"""

from __future__ import annotations

from collections import OrderedDict
from typing import Annotated

from pydantic import BaseModel, Field

from ri_mcp import gds
from ri_mcp.gds import Community, NetworkEdge, NetworkNode, NetworkStats
from ri_mcp.scope import date_range
from ri_mcp.tools.params import DateFrom, DateTo, Heft, HeftName, IncludeSubentries, NetworkRoleName

NAME = "person_network"
DESCRIPTION = (
    "Personennetzwerk: Personen, die in denselben Regesten vorkommen, mit Bedeutung (PageRank), Zahl "
    "der Kontakte (degree) und Gruppen (community, Louvain); lange Namenslisten zählen dafür weniger. "
    "Kanten zählen gemeinsame Regesten, mit bis zu drei Belegen und Rollenpaaren (roles). Filter: Heft, "
    "Zeitraum, Registereintrag (uuid aus find_entity), Rollen, min_weight. Für „Wer stand im Zentrum?“, "
    "„Mit wem trat Ulrich Weltzli auf?“. Ganz RI XIII dauert beim ersten Aufruf etwa 35 s. "
    "Beispiel: person_network(heft=\"14\", limit=20)"
)

CACHE_SIZE = 16
_cache: OrderedDict[tuple, gds.PersonNetwork] = OrderedDict()


def reset_cache() -> None:
    _cache.clear()


class PersonNetworkQuery(BaseModel):
    heft: HeftName | None
    date_from: str | None
    date_to: str | None
    entity_uuid: str | None
    include_subentries: bool
    roles: list[NetworkRoleName] | None
    min_weight: int
    limit: int


class PersonNetworkResult(BaseModel):
    query: PersonNetworkQuery
    nodes: list[NetworkNode]
    """Die limit Personen mit dem höchsten PageRank, absteigend."""
    edges: list[NetworkEdge]
    """Kanten zwischen den gezeigten Personen, nach Gewicht absteigend."""
    communities: list[Community]
    stats: NetworkStats
    """Kennzahlen des ganzen Netzes im Umfang, nicht nur der gezeigten Personen."""


async def person_network(
    heft: Heft = None,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    entity_uuid: Annotated[
        str | None,
        Field(
            min_length=1,
            description="Nur Regesten, in denen dieser Registereintrag (uuid aus find_entity) vorkommt: "
            "das Netz um eine Person oder einen Ort.",
        ),
    ] = None,
    include_subentries: IncludeSubentries = True,
    roles: Annotated[
        list[NetworkRoleName] | None,
        Field(
            min_length=1,
            description="Nur Vorkommen in einer dieser Rollen: Beide Personen eines Paars müssen im "
            "gemeinsamen Regest eine davon haben. Ohne Angabe alle Rollen.",
        ),
    ] = None,
    min_weight: Annotated[
        int,
        Field(
            ge=1,
            description="Nur Paare mit mindestens so vielen gemeinsamen Regesten; PageRank, degree, "
            "Gruppen und stats gelten dann für dieses kleinere Netz.",
        ),
    ] = 1,
    limit: Annotated[int, Field(ge=1, le=100, description="Höchstzahl der Personen (1–100).")] = 30,
) -> PersonNetworkResult:
    start, end = date_range(date_from, date_to)
    roles = list(dict.fromkeys(roles)) if roles is not None else None
    query = PersonNetworkQuery(
        heft=heft, date_from=start, date_to=end, entity_uuid=entity_uuid,
        include_subentries=include_subentries, roles=roles, min_weight=min_weight, limit=limit,
    )
    key = (
        heft, start, end, entity_uuid, include_subentries if entity_uuid else True,
        frozenset(roles) if roles is not None else None, min_weight, limit,
    )
    network = _cache.get(key)
    if network is None:
        network = await gds.person_network(
            heft=heft, date_from=date_from, date_to=date_to, limit=limit,
            entity_uuid=entity_uuid, include_subentries=include_subentries,
            roles=roles, min_weight=min_weight,
        )
        _cache[key] = network
        while len(_cache) > CACHE_SIZE:
            _cache.popitem(last=False)
    else:
        _cache.move_to_end(key)
    return PersonNetworkResult(query=query, **network.model_dump())
