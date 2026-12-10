"""Tool `co_recipients` (MCP-051)."""

from __future__ import annotations

from pydantic import BaseModel

from ri_mcp import db
from ri_mcp.models import Page, RegestRef, page_fields, ref
from ri_mcp.scope import IN_RI13, NOT_REJECTED, ORDER_R, SCOPE_WHERE, scope_params, subtree
from ri_mcp.tools.params import EntityUuid, Heft, HeftName, IncludeSubentries, Limit, Offset

NAME = "co_recipients"
DESCRIPTION = (
    "Liefert die anderen Empfänger (Städte, Herren, Personen), die in denselben Regesten wie ein "
    "Registereintrag (uuid aus find_entity) Empfänger sind, mit Zahl und Liste der gemeinsamen "
    "Regesten, häufigste zuerst; optional nur ein Heft. Für Fragen wie „Welche anderen Städte und "
    "Herren wurden zusammen mit Frankfurt angeschrieben?“. "
    "Beispiel: co_recipients(entity_uuid=\"<uuid>\", heft=\"4\", include_subentries=false)"
)

QUERY = (
    """
MATCH (e:Entity) WHERE e.uuid IN $ents
MATCH (e)-[:HAS_ANNOTATION]->(a:Annotation {type: 'ri:appearsIn', role: 'empfaenger'})-[:REFERS_TO]->"""
    + IN_RI13
    + """
WHERE """
    + NOT_REJECTED
    + " AND "
    + SCOPE_WHERE
    + """
WITH DISTINCT r
MATCH (r)<-[:REFERS_TO]-(a:Annotation {type: 'ri:appearsIn', role: 'empfaenger'})<-[:HAS_ANNOTATION]-(o:Entity)
WHERE """
    + NOT_REJECTED
    + """ AND NOT o.uuid IN $ents
WITH DISTINCT o, r ORDER BY """
    + ORDER_R
    + """
WITH o, collect({identifier: r.identifier, exchangeIdentifier: r.exchangeIdentifier, urn: r.urn}) AS regesta
RETURN o.uuid AS uuid, o.label AS label, size(regesta) AS count, regesta
ORDER BY count DESC, label, uuid
"""
)


class CoRecipient(BaseModel):
    uuid: str | None
    label: str | None
    count: int
    regesta: list[RegestRef]


class CoRecipientsQuery(BaseModel):
    entity_uuid: str
    heft: HeftName | None
    include_subentries: bool
    limit: int
    offset: int


class CoRecipientsResult(Page):
    query: CoRecipientsQuery
    items: list[CoRecipient]


async def co_recipients(
    entity_uuid: EntityUuid,
    heft: Heft = None,
    include_subentries: IncludeSubentries = True,
    limit: Limit = 25,
    offset: Offset = 0,
) -> CoRecipientsResult:
    query = CoRecipientsQuery(
        entity_uuid=entity_uuid, heft=heft, include_subentries=include_subentries, limit=limit, offset=offset
    )
    ents = await subtree(entity_uuid, include_subentries)
    rows = []
    if ents is not None:
        rows = await db.aread(QUERY, ents=ents, **await scope_params(heft, None, None))
    page = rows[offset : offset + limit]
    return CoRecipientsResult(
        query=query,
        items=[
            CoRecipient(uuid=r["uuid"], label=r["label"], count=r["count"], regesta=[ref(x) for x in r["regesta"]])
            for r in page
        ],
        **page_fields(len(rows), offset, limit, len(page)),
    )
