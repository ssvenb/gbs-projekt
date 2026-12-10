"""Tool `find_entity` (MCP-040, MCP-041)."""

from __future__ import annotations

from typing import Annotated

from pydantic import BaseModel, Field

from ri_mcp import chmel, db
from ri_mcp.errors import invalid
from ri_mcp.models import Page, entity_type, page_fields
from ri_mcp.scope import IN_RI13, NOT_REJECTED
from ri_mcp.tools.params import EntityTypeName, Limit, Offset

NAME = "find_entity"
DESCRIPTION = (
    "Sucht Registereinträge (Personen, Orte, Sachen, Ereignisse), deren Name den Suchtext "
    "enthält, und liefert uuid, vollständigen Registereintrag, Typ und Zahl der Regesten in RI XIII, "
    "häufigste zuerst. Unterlemmata stehen mit „ // “ im Namen. Erster Schritt für Fragen zu einer "
    "Person, Stadt oder Sache; die uuid dient dann für regesta_by_entity, co_recipients und "
    "count_regesta. Beispiel: find_entity(name=\"Frankfurt\", type=\"Place\")"
)

QUERY = (
    """
MATCH (e:Entity)
WHERE toLower(e.label) CONTAINS toLower($name) AND ($type IS NULL OR $type IN labels(e))
CALL (e) {
  OPTIONAL MATCH (e)-[:HAS_ANNOTATION]->(a:Annotation {type: 'ri:appearsIn'})-[:REFERS_TO]->"""
    + IN_RI13
    + """
  WHERE """
    + NOT_REJECTED
    + """ AND NOT r.uuid IN $chmel_dups
  RETURN count(DISTINCT r) AS regesta
}
WITH e, regesta ORDER BY regesta DESC, e.label, e.uuid
WITH collect({uuid: e.uuid, label: e.label, labels: labels(e), regesta: regesta}) AS hits
RETURN size(hits) AS total, hits[$offset..($offset + $limit)] AS items
"""
)


class EntityHit(BaseModel):
    uuid: str | None
    label: str | None
    type: str | None
    regesta: int


class FindEntityQuery(BaseModel):
    name: str
    type: EntityTypeName | None
    limit: int
    offset: int


class FindEntityResult(Page):
    query: FindEntityQuery
    items: list[EntityHit]


async def find_entity(
    name: Annotated[
        str,
        Field(min_length=1, description="Teil des Registereintrags, ohne Rücksicht auf Groß-/Kleinschreibung."),
    ],
    type: Annotated[
        EntityTypeName | None,
        Field(description="Art des Registereintrags: Person, Place, Thing oder Event."),
    ] = None,
    limit: Limit = 25,
    offset: Offset = 0,
) -> FindEntityResult:
    name = name.strip()
    if not name:
        raise invalid("name", "Der Parameter 'name' ist leer.")
    dups = (await chmel.duplicates()).chmel_uuids
    rows = await db.aread(QUERY, name=name, type=type, chmel_dups=dups, limit=limit, offset=offset)
    total, hits = (rows[0]["total"], rows[0]["items"]) if rows else (0, [])
    return FindEntityResult(
        query=FindEntityQuery(name=name, type=type, limit=limit, offset=offset),
        items=[
            EntityHit(uuid=h["uuid"], label=h["label"], type=entity_type(h["labels"]), regesta=h["regesta"])
            for h in hits
        ],
        **page_fields(total, offset, limit, len(hits)),
    )
