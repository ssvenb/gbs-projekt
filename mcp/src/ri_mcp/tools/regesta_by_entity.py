"""Tool `regesta_by_entity` (MCP-042 bis MCP-044)."""

from __future__ import annotations

from typing import Annotated

from pydantic import BaseModel, Field

from ri_mcp import db
from ri_mcp.errors import SOURCES, invalid
from ri_mcp.models import Page, RegestItem, item, page_fields, page_rows
from ri_mcp.scope import IN_RI13, NOT_REJECTED, ORDER_R, PAGE, SCOPE_WHERE, date_range, scope_params, subtree
from ri_mcp.tools.params import (
    DateFrom, DateTo, EntityUuid, Heft, HeftName, IncludeSubentries, Limit, Offset, RoleName, SourceName,
)

NAME = "regesta_by_entity"
DESCRIPTION = (
    "Liefert die Regesten, in denen ein Registereintrag (uuid aus find_entity) vorkommt, mit "
    "seinen Rollen dort (z. B. empfaenger = Empfänger, nennung = genannt) und deren Herkunft "
    "(register, llm, manual); optional gefiltert nach Rolle, Heft, Zeitraum und Herkunft, mit "
    "Unterlemmata. Für Fragen wie „Welche Urkunden erhielt Nürnberg?“ oder „Wo wird Person X "
    "genannt?“. Beispiel: regesta_by_entity(entity_uuid=\"<uuid>\", role=\"empfaenger\", heft=\"14\")"
)

QUERY = (
    """
MATCH (e:Entity) WHERE e.uuid IN $ents
MATCH (e)-[:HAS_ANNOTATION]->(a:Annotation {type: 'ri:appearsIn'})-[:REFERS_TO]->"""
    + IN_RI13
    + """
WHERE """
    + NOT_REJECTED
    + """ AND coalesce(a.source, 'register') IN $sources AND """
    + SCOPE_WHERE
    + """
WITH r, collect(DISTINCT {role: a.role, source: coalesce(a.source, 'register'),
                          uuid: e.uuid, label: e.label}) AS roles
WHERE $role IS NULL OR any(x IN roles WHERE x.role = $role)
WITH r, roles ORDER BY """
    + ORDER_R
    + """
WITH collect({r: r, extra: roles}) AS rs"""
    + PAGE
)


class Role(BaseModel):
    """Rolle eines Registereintrags in einem Regest, mit Herkunft (MCP-033)."""

    role: str | None
    source: str
    uuid: str | None
    label: str | None


class EntityRegest(RegestItem):
    roles: list[Role]


class RegestaByEntityQuery(BaseModel):
    entity_uuid: str
    role: RoleName | None
    heft: HeftName | None
    date_from: str | None
    date_to: str | None
    source: list[SourceName]
    include_subentries: bool
    limit: int
    offset: int


class RegestaByEntityResult(Page):
    query: RegestaByEntityQuery
    items: list[EntityRegest]


async def regesta_by_entity(
    entity_uuid: EntityUuid,
    role: Annotated[
        RoleName | None,
        Field(description="Nur Regesten, in denen der Eintrag diese Rolle hat, z. B. empfaenger."),
    ] = None,
    heft: Heft = None,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    source: Annotated[
        list[SourceName] | None,
        Field(description="Herkunft der Rollen: register (RI-Register), llm (Sprachmodell), manual. Standard: alle."),
    ] = None,
    include_subentries: IncludeSubentries = True,
    limit: Limit = 25,
    offset: Offset = 0,
) -> RegestaByEntityResult:
    start, end = date_range(date_from, date_to)
    sources = sorted(set(source), key=SOURCES.index) if source is not None else list(SOURCES)
    if not sources:
        raise invalid("source", "Der Parameter 'source' ist eine leere Liste.")
    query = RegestaByEntityQuery(
        entity_uuid=entity_uuid, role=role, heft=heft, date_from=start, date_to=end, source=sources,
        include_subentries=include_subentries, limit=limit, offset=offset,
    )
    ents = await subtree(entity_uuid, include_subentries)
    if ents is None:
        return RegestaByEntityResult(query=query, items=[], **page_fields(0, offset, limit, 0))
    params = await scope_params(heft, start, end)
    rows = await db.aread(
        QUERY, ents=ents, sources=sources, role=role, limit=limit, offset=offset, **params
    )
    total, page = page_rows(rows)
    items = [
        EntityRegest(
            **item(x["item"]).model_dump(),
            roles=sorted((Role(**r) for r in x["extra"]), key=lambda r: (r.label or "", r.role or "", r.source)),
        )
        for x in page
    ]
    return RegestaByEntityResult(query=query, items=items, **page_fields(total, offset, limit, len(items)))
