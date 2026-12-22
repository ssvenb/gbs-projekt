"""Tool `legal_acts` (MCP-064, MCP-065): Regesten nach Rechtsakt aus der LLM-Ergänzung (#43).

Die Abfrage steht in `ri_mcp.legal_acts` (#42); hier kommen Parametertypen, Beschreibung,
Query-Echo und der Hinweis auf die ungeprüfte Herkunft dazu.
"""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, Field

from ri_mcp.errors import LEGAL_ACTS
from ri_mcp.legal_acts import LegalActRegest, legal_acts as query_legal_acts
from ri_mcp.models import Page
from ri_mcp.scope import date_range, none_if_blank, place_suggestions
from ri_mcp.tools.params import (
    DateFrom, DateTo, Heft, HeftName, IncludeSubentries, Limit, Offset, Place, RoleName,
)

NAME = "legal_acts"
DESCRIPTION = (
    "Sucht Regesten nach Rechtsakt (Privileg, Befehl, Quittung, Belehnung …) aus der Ergänzung durch "
    "ein Sprachmodell, mit Gegenstand, Steuerjahr, Betrag und Textbeleg; optional nach Heft, Zeitraum, "
    "Ausstellungsort und Registereintrag (uuid aus find_entity, mit Rolle). Ungeprüft: Belege lesen. "
    "Für „Welche Privilegien bestätigte Friedrich Nürnberg?“, „Welche Steuern quittierte er?“, "
    "„Wem befahl er etwas?“. Beispiel: legal_acts(act=[\"privilege_confirmation\", \"privilege_grant\"], "
    "entity_uuid=\"<uuid>\", role=\"empfaenger\")"
)

NOTE = (
    "Rechtsakte und Rollen in acts/roles hat ein Sprachmodell aus den Regestentexten extrahiert "
    "(Ergänzung, status unreviewed = ungeprüft). Vor einer Aussage den Regestentext (summary, "
    "evidence) prüfen; fehlende Treffer heißen nicht, dass es den Rechtsakt nicht gibt."
)

ActName = Literal[tuple(LEGAL_ACTS)]  # type: ignore[valid-type]

ACT_DESCRIPTION = (
    "Rechtsakte, von denen das Regest mindestens einen enthält; ohne Angabe alle. "
    "privilege_confirmation = Privileg bestätigt, privilege_grant = Privileg verliehen, "
    "mandate = Befehl, summons = Ladung, prohibition = Verbot, ban_enforcement = Acht vollstrecken, "
    "ban_release = Lösung aus der Acht, receipt = Quittung (Steuern, Zahlungen), "
    "communication = Mitteilung, credential = Beglaubigung, request = Bitte, commission = Auftrag, "
    "appointment = Ernennung, public_peace = Landfrieden, enfeoffment = Belehnung, consent = Zustimmung, "
    "treaty = Vertrag, judgment = Urteil, sale = Verkauf, pledge_debt = Verpfändung/Schuld, "
    "protection = Schutz, ennoblement = Adelserhebung, other = Sonstiges."
)


class LegalActsQuery(BaseModel):
    act: list[ActName] | None
    heft: HeftName | None
    date_from: str | None
    date_to: str | None
    place: str | None
    entity_uuid: str | None
    role: RoleName | None
    include_subentries: bool
    limit: int
    offset: int


class LegalActsResult(Page):
    query: LegalActsQuery
    note: str
    items: list[LegalActRegest]
    place_suggestions: list[str] | None = None


async def legal_acts(
    act: Annotated[list[ActName] | None, Field(description=ACT_DESCRIPTION)] = None,
    heft: Heft = None,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    place: Place = None,
    entity_uuid: Annotated[
        str | None,
        Field(min_length=1, description="Nur Regesten mit diesem Registereintrag (uuid aus find_entity)."),
    ] = None,
    role: Annotated[
        RoleName | None,
        Field(description="Mit entity_uuid: nur, wenn der Eintrag diese Rolle hat, z. B. empfaenger."),
    ] = None,
    include_subentries: IncludeSubentries = True,
    limit: Limit = 25,
    offset: Offset = 0,
) -> LegalActsResult:
    place = none_if_blank(place)
    acts = list(dict.fromkeys(act)) if act is not None else None
    start, end = date_range(date_from, date_to)
    page = await query_legal_acts(
        acts=acts, heft=heft, date_from=date_from, date_to=date_to, place=place, entity_uuid=entity_uuid,
        role=role, include_subentries=include_subentries, limit=limit, offset=offset,
    )
    return LegalActsResult(
        query=LegalActsQuery(
            act=acts, heft=heft, date_from=start, date_to=end, place=place, entity_uuid=entity_uuid,
            role=role, include_subentries=include_subentries, limit=limit, offset=offset,
        ),
        note=NOTE,
        items=page.items,
        total=page.total, offset=page.offset, limit=page.limit, truncated=page.truncated,
        place_suggestions=await place_suggestions(place) if page.total == 0 and place else None,
    )
