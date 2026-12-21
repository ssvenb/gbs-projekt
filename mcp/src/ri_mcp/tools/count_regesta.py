"""Tool `count_regesta` (MCP-047 bis MCP-050)."""

from __future__ import annotations

from typing import Annotated

from pydantic import BaseModel, Field

from ri_mcp import db
from ri_mcp.errors import invalid
from ri_mcp.models import Page, page_fields
from ri_mcp.scope import (
    ENTITY_FILTER, NOT_REJECTED, PLACE_FILTER, SCOPE, date_range, none_if_blank, scope_params, subtree,
)
from ri_mcp.tools.params import (
    DateFrom, DateTo, GroupByName, Heft, HeftName, IncludeSubentries, Limit, Offset, Place, RoleName,
)

NAME = "count_regesta"
DESCRIPTION = (
    "Zählt Regesten je Jahr, Jahrzehnt, Ausstellungsort oder Rolle (mit Herkunft) eines Registereintrags, "
    "optional gefiltert nach Heft, Zeitraum, Ort und Registereintrag (entity_uuid, role). Regesten mit "
    "Datumsspanne über zwei Gruppen stehen in „unsicher …“, ortlose in „ohne Ort“. Nur Zahlen, "
    "keine Regesten (Belege mit search_regesta). Für Fragen wie „Wie entwickelte sich der Kontakt "
    "über die Jahrzehnte?“. Beispiel: count_regesta(group_by=\"decade\", entity_uuid=\"<uuid>\")"
)

FILTERED = SCOPE + PLACE_FILTER + ENTITY_FILTER

QUERIES = {
    "date": FILTERED
    + """
WITH toInteger(left(r.startDate, 4)) AS from_year, toInteger(left(r.endDate, 4)) AS to_year, r
RETURN from_year, to_year, count(DISTINCT r) AS regesta
""",
    "place": FILTERED
    + """
OPTIONAL MATCH (r)-[:HAS_ANNOTATION]->(:Annotation {type: 'ri:placeOfIssue'})-[:REFERS_TO]->(p:Place)
WHERE p.label <> '-'
WITH r, collect(DISTINCT p.label) AS places
UNWIND CASE WHEN size(places) = 0 THEN [null] ELSE places END AS place
RETURN place AS grp, count(DISTINCT r) AS regesta
""",
    "role": FILTERED
    + """
MATCH (r)<-[:REFERS_TO]-(a:Annotation {type: 'ri:appearsIn'})<-[:HAS_ANNOTATION]-(e:Entity)
WHERE e.uuid IN $ents AND """
    + NOT_REJECTED
    + """
RETURN a.role AS grp, coalesce(a.source, 'register') AS source, count(DISTINCT r) AS regesta
""",
}

TOTAL_QUERY = FILTERED + "\nRETURN count(DISTINCT r) AS regesta"

WITHOUT_PLACE = "ohne Ort"


class GroupCount(BaseModel):
    group: str
    regesta: int
    source: str | None = None
    """Nur bei group_by role: Herkunft der Rolle (register, llm, manual; MCP-033)."""


class CountQuery(BaseModel):
    group_by: GroupByName
    heft: HeftName | None
    date_from: str | None
    date_to: str | None
    place: str | None
    entity_uuid: str | None
    role: RoleName | None
    include_subentries: bool
    limit: int
    offset: int


class CountResult(Page):
    query: CountQuery
    total_regesta: int
    items: list[GroupCount]


def date_groups(rows: list[dict], group_by: str) -> list[GroupCount]:
    """Gruppen je Jahr oder Jahrzehnt; Spannen über zwei Gruppen in „unsicher <von>–<bis>“ (MCP-048)."""
    counts: dict[tuple[int, int], int] = {}
    for row in rows:
        a, b = row["from_year"], row["to_year"]
        if a is None or b is None:
            continue
        if group_by == "decade":
            a, b = a // 10 * 10, b // 10 * 10
        counts[(a, b)] = counts.get((a, b), 0) + row["regesta"]

    def label(year: int) -> str:
        return f"{year}er" if group_by == "decade" else str(year)

    return [
        GroupCount(group=label(a) if a == b else f"unsicher {label(a)}–{label(b)}", regesta=n)
        for (a, b), n in sorted(counts.items())
    ]


async def count_regesta(
    group_by: Annotated[
        GroupByName,
        Field(description="Gruppierung: year, decade, place (Ausstellungsort) oder role (nur mit entity_uuid)."),
    ],
    heft: Heft = None,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    place: Place = None,
    entity_uuid: Annotated[
        str | None,
        Field(description="Nur Regesten mit diesem Registereintrag (uuid aus find_entity)."),
    ] = None,
    role: Annotated[
        RoleName | None,
        Field(
            description="Nur Regesten, in denen der Registereintrag diese Rolle hat, z. B. empfaenger "
            "(nur mit entity_uuid)."
        ),
    ] = None,
    include_subentries: IncludeSubentries = True,
    limit: Limit = 25,
    offset: Offset = 0,
) -> CountResult:
    start, end = date_range(date_from, date_to)
    place, entity_uuid = none_if_blank(place), none_if_blank(entity_uuid)
    if group_by == "role" and entity_uuid is None:
        raise invalid("group_by", "group_by 'role' braucht den Parameter entity_uuid.")  # MCP-050
    if role is not None and entity_uuid is None:
        raise invalid("role", "Der Parameter 'role' braucht den Parameter entity_uuid.")
    query = CountQuery(
        group_by=group_by, heft=heft, date_from=start, date_to=end, place=place,
        entity_uuid=entity_uuid, role=role, include_subentries=include_subentries, limit=limit, offset=offset,
    )

    ents = None
    if entity_uuid is not None:
        ents = await subtree(entity_uuid, include_subentries)
        if ents is None:
            return CountResult(query=query, total_regesta=0, items=[], **page_fields(0, offset, limit, 0))

    params = {**await scope_params(heft, start, end), "place": place, "ents": ents, "role": role}
    if group_by in ("year", "decade"):
        groups = date_groups(await db.aread(QUERIES["date"], **params), group_by)
    else:
        rows = await db.aread(QUERIES[group_by], **params)
        groups = sorted(
            (
                GroupCount(
                    group=r["grp"] if r["grp"] is not None else WITHOUT_PLACE,
                    regesta=r["regesta"],
                    source=r.get("source"),
                )
                for r in rows
            ),
            key=lambda g: (-g.regesta, g.group, g.source or ""),
        )
    total_rows = await db.aread(TOTAL_QUERY, **params)
    page = groups[offset : offset + limit]
    return CountResult(
        query=query,
        total_regesta=total_rows[0]["regesta"] if total_rows else 0,
        items=page,
        **page_fields(len(groups), offset, limit, len(page)),
    )
