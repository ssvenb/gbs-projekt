"""Abfrage auf die Rechtsakte der LLM-Ergänzung (#42), Grundlage für das Tool `legal_acts` (#43).

Fragen 3 (Privilegien) und 7 (Befehle und Betroffene) aus Aufgabe 1, für jedes Heft von RI XIII.
Es gelten dieselben Regeln wie in den übrigen Tools: nur RI XIII, ohne Heft keine
Chmel-Dubletten, Datum als Spanne, abgelehnte Annotationen nie, jedes Regest einmal.
"""

from __future__ import annotations

from typing import Any, LiteralString

from pydantic import BaseModel

from ri_mcp import db
from ri_mcp.errors import LEGAL_ACTS, invalid
from ri_mcp.models import Page, RegestItem, item, page_fields, page_rows
from ri_mcp.scope import (
    ENTITY_FILTER, NOT_REJECTED, ORDER_R, PAGE, PLACE_FILTER, SCOPE, date_range, scope_params, subtree,
)

LEGAL_ACT_NAMES = LEGAL_ACTS

# Erwartet zusätzlich zu SCOPE: $ents/$role (ENTITY_FILTER), $place (PLACE_FILTER), $acts (Liste oder null).
# extra.acts: passende Rechtsakte des Regests; extra.roles: Rollen aus der Ergänzung (nicht Register),
# z. B. affected = Betroffener, beneficiary = Begünstigter.
QUERY: LiteralString = (
    SCOPE
    + ENTITY_FILTER
    + PLACE_FILTER
    + """
MATCH (r)-[:HAS_ANNOTATION]->(a:Annotation {type: 'ri:legalAct'})
WHERE """
    + NOT_REJECTED
    + """ AND ($acts IS NULL OR a.act IN $acts)
WITH r, collect({act: a.act, object: a.object, year_ref: a.year_ref, amount: a.amount,
                 evidence: a.evidence, confidence: a.confidence, source: coalesce(a.source, 'register'),
                 prompt_version: a.prompt_version, status: a.status}) AS acts
WITH r, acts, COLLECT {
  MATCH (r)<-[:REFERS_TO]-(p:Annotation {type: 'ri:appearsIn'})<-[:HAS_ANNOTATION]-(e:Entity)
  WHERE p.source IS NOT NULL AND coalesce(p.status, '') <> 'rejected'
  RETURN DISTINCT {role: p.role, source: p.source, uuid: e.uuid, label: e.label} AS role
} AS roles
WITH r, {acts: acts, roles: roles} AS extra ORDER BY """
    + ORDER_R
    + """
WITH collect({r: r, extra: extra}) AS rs"""
    + PAGE
)


class LegalAct(BaseModel):
    """Rechtsakt mit Herkunft (MCP-033); `source` ist bei der Ergänzung `llm`."""

    act: str
    object: str | None
    year_ref: str | None
    amount: str | None
    evidence: str | None
    confidence: float | None
    source: str
    prompt_version: str | None
    status: str | None


class ExtractedRole(BaseModel):
    """Rolle eines Registereintrags aus der Ergänzung, z. B. affected oder beneficiary."""

    role: str | None
    source: str
    uuid: str | None
    label: str | None


class LegalActRegest(RegestItem):
    acts: list[LegalAct]
    roles: list[ExtractedRole]


class LegalActsPage(Page):
    items: list[LegalActRegest]


async def legal_acts(
    acts: list[str] | None = None,
    heft: str | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
    place: str | None = None,
    entity_uuid: str | None = None,
    role: str | None = None,
    include_subentries: bool = True,
    limit: int = 25,
    offset: int = 0,
) -> LegalActsPage:
    """Regesten mit Rechtsakten aus `acts` (ohne: alle), optional nur mit Registereintrag in `role`."""
    if acts is not None:
        unknown = sorted(set(acts) - set(LEGAL_ACTS))
        if unknown or not acts:
            raise invalid("act", f"Unbekannte Rechtsakte: {', '.join(unknown)}." if unknown else None)
    start, end = date_range(date_from, date_to)
    ents: list[str] | None = None
    if entity_uuid is not None:
        ents = await subtree(entity_uuid, include_subentries)
        if ents is None:
            return LegalActsPage(items=[], **page_fields(0, offset, limit, 0))
    params: dict[str, Any] = await scope_params(heft, start, end)
    rows = await db.aread(
        QUERY, acts=acts, ents=ents, role=role, place=place, limit=limit, offset=offset, **params
    )
    total, page = page_rows(rows)
    items = [
        LegalActRegest(
            **item(x["item"]).model_dump(),
            acts=sorted((LegalAct(**a) for a in x["extra"]["acts"]), key=lambda a: (a.act, a.object or "")),
            roles=sorted((ExtractedRole(**r) for r in x["extra"]["roles"]),
                         key=lambda r: (r.role or "", r.label or "", r.source)),
        )
        for x in page
    ]
    return LegalActsPage(items=items, **page_fields(total, offset, limit, len(items)))
