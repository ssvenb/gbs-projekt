"""Tool `get_regest` (MCP-015, MCP-037 bis MCP-039)."""

from __future__ import annotations

import re
from typing import Annotated

from pydantic import BaseModel, Field

from ri_mcp import chmel, db
from ri_mcp.errors import invalid
from ri_mcp.models import (
    TEXT_MAX, RegestItem, RegestRef, clean_text, entity_type, item, ref, shorten,
)
from ri_mcp.scope import ITEM_MAP, NOT_REJECTED

NAME = "get_regest"
DESCRIPTION = (
    "Liefert ein einzelnes Regest zu seiner Signatur: Regestentext (bis 4.000 Zeichen, "
    "mit full_text=True vollständig), Datum, "
    "Ausstellungsort (normiert und im Original), Originaldatierung, Rückvermerk, "
    "Überlieferung, Fußnoten, Kanzleivermerk, Zeugen, Kommentar, alle Registereinträge mit Rolle und Herkunft sowie Chmel-Dubletten. "
    "Für Fragen nach dem Inhalt eines bestimmten Regests, z. B. „Was regelte der Landfrieden "
    "von 1442?“, nachdem die Signatur bekannt ist. "
    "Beispiel: get_regest(identifier=\"[RI XIII] H. 14 n. 10\")"
)

QUERY = (
    """
MATCH (:Department {label: 'RI13'})<-[:PART_OF]-(:Volume)<-[:PART_OF]-(r:Regesta {identifier: $identifier})
WITH r ORDER BY r.uuid LIMIT 1
RETURN """
    + ITEM_MAP
    + """ AS item,
  COLLECT {
    MATCH (r)<-[:PART_OF]-(c:Content)
    WHERE c:OriginalDate OR c:VersoNote OR c:ArchivalHistory OR c:Footnotes OR c:ChanceryNotation
       OR c:Witnesses OR c:Commentary OR c:Recipient OR c:Incipit
    RETURN {labels: labels(c), text: c.text} AS t
  } AS texts,
  COLLECT {
    MATCH (r)<-[:REFERS_TO]-(a:Annotation {type: 'ri:appearsIn'})<-[:HAS_ANNOTATION]-(e:Entity)
    WHERE """
    + NOT_REJECTED
    + """
    RETURN DISTINCT {uuid: e.uuid, label: e.label, labels: labels(e), role: a.role,
                     source: coalesce(a.source, 'register')} AS x
  } AS entities
"""
)

REFS_QUERY = """
MATCH (r:Regesta) WHERE r.uuid IN $uuids
RETURN r.identifier AS identifier, r.exchangeIdentifier AS exchangeIdentifier, r.urn AS urn,
  r.url AS url
ORDER BY r.startDate, r.identifier
"""

TEXT_FIELDS = {
    "OriginalDate": "original_date",
    "VersoNote": "verso_note",
    "ArchivalHistory": "archival_history",
    "Footnotes": "footnotes",
    "ChanceryNotation": "chancery_notation",
    "Witnesses": "witnesses",
    "Commentary": "commentary",
    "Recipient": "recipient",
    "Incipit": "incipit",
}
_TAG = re.compile(r"<[^>]+>")


class TextField(BaseModel):
    text: str
    truncated: bool


class EntityRole(BaseModel):
    """Registereintrag mit Rolle und Herkunft (MCP-033)."""

    uuid: str | None
    label: str | None
    type: str | None
    role: str | None
    source: str


class RegestDetail(RegestItem):
    place_original: str | None
    original_date: TextField | None
    verso_note: TextField | None
    archival_history: TextField | None
    footnotes: TextField | None
    chancery_notation: TextField | None
    """Kanzleivermerk, z. B. „A.m.d.r. d. Johanne Vngnad ref.“ (auf Befehl des Herrn König, Referent)."""
    witnesses: TextField | None
    commentary: TextField | None
    recipient: TextField | None
    incipit: TextField | None
    entities: list[EntityRole]
    duplicates: list[RegestRef]


class GetRegestQuery(BaseModel):
    identifier: str


class GetRegestResult(BaseModel):
    query: GetRegestQuery
    regest: RegestDetail | None


def text_field(text: str | None, *, keep_footnote_marks: bool = False) -> TextField | None:
    if text is None:
        return None
    value, cut = shorten(text.strip() if keep_footnote_marks else clean_text(text), TEXT_MAX)
    return TextField(text=value or "", truncated=cut)


async def get_regest(
    identifier: Annotated[
        str,
        Field(min_length=1, description="Signatur des Regests, z. B. \"[RI XIII] H. 14 n. 10\"."),
    ],
    full_text: Annotated[
        bool,
        Field(description="Regestentext für die Quellenansicht vollständig ausgeben; standardmäßig auf 4.000 Zeichen begrenzt."),
    ] = False,
) -> GetRegestResult:
    identifier = identifier.strip()
    if not identifier:
        raise invalid("identifier", "Der Parameter 'identifier' ist leer.")
    rows = await db.aread(QUERY, identifier=identifier)
    query = GetRegestQuery(identifier=identifier)
    if not rows:
        return GetRegestResult(query=query, regest=None)  # MCP-039
    row = rows[0]
    base = item(row["item"], summary_max=TEXT_MAX)
    if full_text:
        base.summary = clean_text(row["item"].get("summary"))
        base.summary_truncated = False

    texts: dict[str, TextField | None] = dict.fromkeys(TEXT_FIELDS.values())
    for t in row["texts"]:
        for label, key in TEXT_FIELDS.items():
            if label in t["labels"] and texts[key] is None:
                texts[key] = text_field(t["text"], keep_footnote_marks=label == "Footnotes")

    entities = sorted(
        (
            EntityRole(
                uuid=e["uuid"], label=e["label"], type=entity_type(e["labels"]),
                role=e["role"], source=e["source"],
            )
            for e in row["entities"]
        ),
        key=lambda e: (e.type or "", e.label or "", e.role or "", e.source),
    )

    partners = (await chmel.duplicates()).partners(row["item"]["uuid"])
    duplicates = [ref(r) for r in await db.aread(REFS_QUERY, uuids=partners)] if partners else []

    original = row["item"].get("place_original")
    return GetRegestResult(
        query=query,
        regest=RegestDetail(
            **base.model_dump(),
            place_original=_TAG.sub("", original).strip() if original else None,
            **texts,
            entities=entities,
            duplicates=duplicates,
        ),
    )
