"""Tool `find_entity` (MCP-040, MCP-041)."""

from __future__ import annotations

from typing import Annotated

from pydantic import BaseModel, Field

from ri_mcp import db, fuzzy as fz
from ri_mcp.errors import invalid
from ri_mcp.models import Page, entity_type, page_fields
from ri_mcp.scope import IN_RI13, NOT_REJECTED, SCOPE, SCOPE_WHERE, scope_params
from ri_mcp.tools.params import EntityTypeName, Heft, HeftName, Limit, Offset, RoleName

NAME = "find_entity"
DESCRIPTION = (
    "Sucht Registereinträge (Personen, Orte, Sachen) und liefert uuid, vollständigen Eintrag, Typ und "
    "Zahl der Regesten, häufigste zuerst. name ist optional: ohne name die häufigsten Einträge "
    "überhaupt; mit heft nur Einträge, die in diesem Heft vorkommen (gezählt im Heft). Unterlemmata "
    "stehen mit „ // “ im Namen, Ämter im Eintrag (z. B. „Kanzler“). Erster Schritt für Fragen zu "
    "Personen, Orten, Klöstern; die uuid dient für regesta_by_entity. Ohne Treffer: unscharfe Suche. "
    "Beispiel: find_entity(name=\"Nürnberg\", type=\"Place\"), find_entity(type=\"Person\", heft=\"10\")"
)

# Zahl der Regesten je Registereintrag im Umfang nach MCP-022 bzw. im Heft, optional nur in einer Rolle.
QUERY = (
    """
MATCH (e:Entity)
WHERE ($name IS NULL OR toLower(e.label) CONTAINS toLower($name) OR e.uuid IN coalesce($fuzzy_ids, []))
  AND ($type IS NULL OR $type IN labels(e))
CALL (e) {
  OPTIONAL MATCH (e)-[:HAS_ANNOTATION]->(a:Annotation {type: 'ri:appearsIn'})-[:REFERS_TO]->"""
    + IN_RI13
    + """
  WHERE """
    + NOT_REJECTED
    + """ AND ($role IS NULL OR a.role = $role) AND """
    + SCOPE_WHERE
    + """
  RETURN count(DISTINCT r) AS regesta
}
WITH e, regesta WHERE regesta > 0 OR ($heft IS NULL AND $role IS NULL)
WITH e, regesta ORDER BY regesta DESC, e.label, e.uuid
WITH collect({uuid: e.uuid, label: e.label, labels: labels(e), regesta: regesta}) AS hits
RETURN size(hits) AS total, hits[$offset..($offset + $limit)] AS items
"""
)

# Ohne name: von den Regesten im Umfang aus zählen statt über alle Registereinträge.
QUERY_ALL = (
    SCOPE
    + """
MATCH (r)<-[:REFERS_TO]-(a:Annotation {type: 'ri:appearsIn'})<-[:HAS_ANNOTATION]-(e:Entity)
WHERE """
    + NOT_REJECTED
    + """ AND ($role IS NULL OR a.role = $role) AND ($type IS NULL OR $type IN labels(e))
WITH e, count(DISTINCT r) AS regesta ORDER BY regesta DESC, e.label, e.uuid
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
    name: str | None
    type: EntityTypeName | None
    heft: HeftName | None
    role: RoleName | None
    fuzzy: bool
    limit: int
    offset: int


class FindEntityResult(Page):
    query: FindEntityQuery
    items: list[EntityHit]
    fuzzy_fallback: bool = False
    """True, wenn name exakt nichts fand und das Tool unscharf weitergesucht hat."""


async def find_entity(
    name: Annotated[
        str | None,
        Field(
            min_length=1,
            description="Teil des Registereintrags (ein Wort, z. B. \"Kloster\", \"Kanzler\"), ohne Rücksicht "
            "auf Groß-/Kleinschreibung. Ohne Angabe: alle Einträge.",
        ),
    ] = None,
    type: Annotated[
        EntityTypeName | None,
        Field(description="Art des Registereintrags: Person, Place, Thing oder Event."),
    ] = None,
    heft: Heft = None,
    role: Annotated[
        RoleName | None,
        Field(description="Nur Regesten, in denen der Eintrag diese Rolle hat, z. B. empfaenger."),
    ] = None,
    fuzzy: Annotated[
        bool,
        Field(
            description="name zusätzlich unscharf suchen: findet abweichende Schreibweisen und Tippfehler "
            "(z. B. \"Franckfurth\", \"Kanzlr\"). Ohne Treffer der exakten Suche geschieht das automatisch."
        ),
    ] = False,
    limit: Limit = 25,
    offset: Offset = 0,
) -> FindEntityResult:
    if name is not None:
        name = name.strip()
        if not name:
            raise invalid("name", "Der Parameter 'name' ist leer.")
    params = {
        **await scope_params(heft, None, None),
        "name": name, "type": type, "role": role, "limit": limit, "offset": offset, "fuzzy_ids": None,
    }

    async def fuzzy_ids() -> list[str] | None:
        lucene = fz.phrase(name) if name else None
        if not lucene:
            return None
        rows = await db.aread(fz.ENTITY_QUERY, lucene=lucene)
        return rows[0]["uuids"] if rows else []

    async def run() -> tuple[int, list[dict]]:
        rows = await db.aread(QUERY if name is not None else QUERY_ALL, **params)
        return (rows[0]["total"], rows[0]["items"]) if rows else (0, [])

    fallback = False
    if fuzzy:
        params["fuzzy_ids"] = await fuzzy_ids()
    total, hits = await run()
    if total == 0 and not fuzzy and name:
        ids = await fuzzy_ids()
        if ids:
            fallback = True
            params["fuzzy_ids"] = ids
            total, hits = await run()
    return FindEntityResult(
        query=FindEntityQuery(name=name, type=type, heft=heft, role=role, fuzzy=fuzzy or fallback, limit=limit,
                              offset=offset),
        fuzzy_fallback=fallback,
        items=[
            EntityHit(uuid=h["uuid"], label=h["label"], type=entity_type(h["labels"]), regesta=h["regesta"])
            for h in hits
        ],
        **page_fields(total, offset, limit, len(hits)),
    )
