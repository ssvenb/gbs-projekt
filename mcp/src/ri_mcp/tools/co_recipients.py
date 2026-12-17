"""Tool `co_recipients` (MCP-051)."""

from __future__ import annotations

from typing import Annotated

from pydantic import BaseModel, Field

from ri_mcp import db
from ri_mcp.models import Page, RegestRef, entity_type, page_fields, ref
from ri_mcp.scope import IN_RI13, NOT_REJECTED, ORDER_R, SCOPE_WHERE, scope_params, subtree
from ri_mcp.tools.params import EntityTypeName, EntityUuid, Heft, HeftName, IncludeSubentries, Limit, Offset

NAME = "co_recipients"
DESCRIPTION = (
    "Liefert die anderen Empfänger (Städte, Herren, Personen), die in denselben Regesten wie ein "
    "Registereintrag (uuid aus find_entity) Empfänger sind, mit Zahl und Liste der gemeinsamen "
    "Regesten, häufigste zuerst; optional nur ein Heft. Mit all_roles=true alle Einträge, die "
    "gemeinsam mit ihm vorkommen (jede Rolle), mit type nur Personen o. Ä. Für Fragen wie „Welche "
    "Städte wurden zusammen mit Frankfurt angeschrieben?“ oder „Mit wem tritt X gemeinsam auf?“. "
    "Beispiel: co_recipients(entity_uuid=\"<uuid>\", heft=\"4\", include_subentries=false)"
)

QUERY = (
    """
MATCH (e:Entity) WHERE e.uuid IN $ents
MATCH (e)-[:HAS_ANNOTATION]->(a:Annotation {type: 'ri:appearsIn'})-[:REFERS_TO]->"""
    + IN_RI13
    + """
WHERE """
    + NOT_REJECTED
    + " AND ($all_roles OR a.role = 'empfaenger') AND "
    + SCOPE_WHERE
    + """
WITH DISTINCT r
MATCH (r)<-[:REFERS_TO]-(a:Annotation {type: 'ri:appearsIn'})<-[:HAS_ANNOTATION]-(o:Entity)
WHERE """
    + NOT_REJECTED
    + """ AND ($all_roles OR a.role = 'empfaenger') AND NOT o.uuid IN $ents
  AND ($type IS NULL OR $type IN labels(o))
WITH DISTINCT o, r ORDER BY """
    + ORDER_R
    + """
WITH o, collect({identifier: r.identifier, exchangeIdentifier: r.exchangeIdentifier, urn: r.urn,
    url: r.url}) AS regesta
RETURN o.uuid AS uuid, o.label AS label, labels(o) AS labels, size(regesta) AS count, regesta
ORDER BY count DESC, label, uuid
"""
)


class CoRecipient(BaseModel):
    uuid: str | None
    label: str | None
    type: str | None
    count: int
    regesta: list[RegestRef]


class CoRecipientsQuery(BaseModel):
    entity_uuid: str
    heft: HeftName | None
    include_subentries: bool
    all_roles: bool
    type: EntityTypeName | None
    limit: int
    offset: int


class CoRecipientsResult(Page):
    query: CoRecipientsQuery
    items: list[CoRecipient]


async def co_recipients(
    entity_uuid: EntityUuid,
    heft: Heft = None,
    include_subentries: IncludeSubentries = True,
    all_roles: Annotated[
        bool,
        Field(
            description="false: nur Mit-Empfänger (Rolle empfaenger auf beiden Seiten). true: alle Einträge, "
            "die in denselben Regesten in irgendeiner Rolle vorkommen."
        ),
    ] = False,
    type: Annotated[
        EntityTypeName | None,
        Field(description="Nur Einträge dieser Art: Person, Place, Thing oder Event."),
    ] = None,
    limit: Limit = 25,
    offset: Offset = 0,
) -> CoRecipientsResult:
    query = CoRecipientsQuery(
        entity_uuid=entity_uuid, heft=heft, include_subentries=include_subentries, all_roles=all_roles,
        type=type, limit=limit, offset=offset,
    )
    ents = await subtree(entity_uuid, include_subentries)
    rows = []
    if ents is not None:
        rows = await db.aread(
            QUERY, ents=ents, all_roles=all_roles, type=type, **await scope_params(heft, None, None)
        )
    page = rows[offset : offset + limit]
    return CoRecipientsResult(
        query=query,
        items=[
            CoRecipient(
                uuid=r["uuid"], label=r["label"], type=entity_type(r.get("labels") or []), count=r["count"],
                regesta=[ref(x) for x in r["regesta"]],
            )
            for r in page
        ],
        **page_fields(len(rows), offset, limit, len(page)),
    )
