"""Tool `search_regesta` (MCP-034 bis MCP-036)."""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, Field

from ri_mcp import db, fuzzy as fz
from ri_mcp.models import SUMMARY_MAX, Page, RegestItem, clean_text, item, page_fields, page_rows, shorten
from ri_mcp.scope import (
    ORDER_R, PAGE, PLACE_FILTER, SCOPE, TEXT_FILTER, date_range, none_if_blank, place_suggestions,
    scope_params,
)
from ri_mcp.tools.params import DateFrom, DateTo, Heft, HeftName, Limit, Offset, Place

NAME = "search_regesta"
DESCRIPTION = (
    "Sucht Regesten Friedrichs III. (RI XIII) nach Text, Heft, Zeitraum und normiertem "
    "Ausstellungsort; alle Filter optional und kombiniert. Liefert Signatur, Link, Datum, Ort und "
    "gekürzten Regestentext, nach Datum geordnet. text ist EINE Zeichenkette (ein Wort, kein Satz); "
    "Synonyme in any_text. Für Fragen wie „Welche Urkunden wurden 1471 in Regensburg ausgestellt?“ "
    "oder „Regesten zum Landfrieden“. Ohne Texttreffer: unscharfe Suche (fuzzy_fallback). "
    "Beispiel: search_regesta(place=\"Regensburg\", "
    "date_from=\"1471\", date_to=\"1471\"), search_regesta(any_text=[\"steuer\", \"zins\"], heft=\"10\")"
)

# Durchsuchbare Textfelder (Parameter `fields`) und ihre Knotenlabels.
FIELDS = {
    "summary": "Summary",
    "chancery_notation": "ChanceryNotation",
    "witnesses": "Witnesses",
    "commentary": "Commentary",
    "original_date": "OriginalDate",
    "archival_history": "ArchivalHistory",
    "footnotes": "Footnotes",
}
FieldName = Literal[tuple(FIELDS)]  # type: ignore[valid-type]

# Fundstellen außerhalb des Regestentexts für die Regesten einer Seite.
MATCHES_QUERY = """
MATCH (r:Regesta)<-[:PART_OF]-(s:Content)
WHERE r.uuid IN $uuids AND any(l IN labels(s) WHERE l IN $fields)
  AND ($text IS NULL OR toLower(s.text) CONTAINS toLower($text))
  AND ($any_text IS NULL OR any(t IN $any_text WHERE toLower(s.text) CONTAINS t))
RETURN r.uuid AS uuid, [l IN labels(s) WHERE l IN $fields][0] AS label, s.text AS text
ORDER BY label
"""

QUERY = (
    SCOPE
    + TEXT_FILTER
    + PLACE_FILTER
    + "WITH r ORDER BY "
    + ORDER_R
    + "\nWITH collect({r: r, extra: null}) AS rs"
    + PAGE
)


class FieldMatch(BaseModel):
    field: str
    text: str
    truncated: bool


class SearchItem(RegestItem):
    matches: list[FieldMatch] | None = None
    """Nur bei `fields` außer summary: die passenden Textfelder (gekürzt)."""


class SearchQuery(BaseModel):
    text: str | None
    any_text: list[str] | None
    fields: list[FieldName]
    heft: HeftName | None
    date_from: str | None
    date_to: str | None
    place: str | None
    fuzzy: bool
    limit: int
    offset: int


class SearchResult(Page):
    query: SearchQuery
    items: list[SearchItem]
    fuzzy_fallback: bool = False
    """True, wenn die exakte Textsuche nichts fand und das Tool unscharf weitergesucht hat."""
    place_suggestions: list[str] | None = None
    """Nur wenn `place` nichts trifft: normierte Ausstellungsorte mit ähnlichem Namen."""


async def search_regesta(
    text: Annotated[
        str | None,
        Field(description="Teilzeichenkette im Regestentext, ohne Rücksicht auf Groß-/Kleinschreibung."),
    ] = None,
    any_text: Annotated[
        list[str] | None,
        Field(
            description="Alternativen: Treffer, wenn der Text mindestens eine davon enthält, "
            "z. B. [\"steuer\", \"zins\", \"pfennig\"]. Wortstämme genügen."
        ),
    ] = None,
    fields: Annotated[
        list[FieldName] | None,
        Field(
            description="Durchsuchte Textfelder für text und any_text. Standard: [\"summary\"] "
            "(Regestentext). chancery_notation = Kanzleivermerk (Referent, z. B. „A.m.d.r. … ref.“), "
            "witnesses = Zeugen. Ohne text/any_text: nur Regesten, die eines der Felder haben."
        ),
    ] = None,
    heft: Heft = None,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    place: Place = None,
    fuzzy: Annotated[
        bool,
        Field(
            description="Zusätzlich unscharf suchen: findet abweichende Schreibweisen und Tippfehler "
            "(z. B. \"Nurenberg\" für Nürnberg) in Regestentext und Kommentar. Wörter unter 4 Zeichen "
            "nur exakt. Ohne Treffer der exakten Suche geschieht das automatisch."
        ),
    ] = False,
    limit: Limit = 25,
    offset: Offset = 0,
) -> SearchResult:
    start, end = date_range(date_from, date_to)
    text, place = none_if_blank(text), none_if_blank(place)
    terms = sorted({t.strip().lower() for t in any_text or [] if t.strip()}) or None
    fields = list(dict.fromkeys(fields)) if fields else ["summary"]
    labels = [FIELDS[f] for f in fields if f != "summary"]
    has_fields = labels if labels and not (text or terms) else None
    params = await scope_params(heft, start, end)
    fuzzy_labels = [FIELDS[f] for f in fields if FIELDS[f] in fz.TEXT_LABELS]

    async def run(fuzzy_text: list[str] | None, fuzzy_any: list[str] | None) -> list[dict]:
        return await db.aread(
            QUERY, text=text, any_text=terms, fields=[FIELDS[f] for f in fields], has_fields=has_fields,
            place=place, limit=limit, offset=offset, fuzzy_text=fuzzy_text, fuzzy_any=fuzzy_any, **params,
        )

    async def fuzzy_ids(lucene: str | None) -> list[str] | None:
        if not lucene or not fuzzy_labels:
            return None
        rows = await db.aread(fz.TEXT_QUERY, lucene=lucene, fields=fuzzy_labels)
        return rows[0]["uuids"] if rows else []

    async def fuzzy_lists() -> tuple[list[str] | None, list[str] | None]:
        return (await fuzzy_ids(fz.phrase(text)) if text else None,
                await fuzzy_ids(fz.any_of(terms)) if terms else None)

    fallback = False
    rows = await run(*(await fuzzy_lists() if fuzzy else (None, None)))
    total, items = page_rows(rows)
    if total == 0 and not fuzzy and (text or terms):
        lists = await fuzzy_lists()
        if any(lists):
            fallback = True
            total, items = page_rows(await run(*lists))
    found: dict[str, list[FieldMatch]] = {}
    if labels and items:
        names = {v: k for k, v in FIELDS.items()}
        for m in await db.aread(
            MATCHES_QUERY, uuids=[x["item"]["uuid"] for x in items], fields=labels, text=text, any_text=terms
        ):
            if not (m["text"] or "").strip():
                continue
            value, cut = shorten(clean_text(m["text"]), SUMMARY_MAX)
            found.setdefault(m["uuid"], []).append(FieldMatch(field=names[m["label"]], text=value or "", truncated=cut))
    return SearchResult(
        query=SearchQuery(
            text=text, any_text=terms, fields=fields, heft=heft, date_from=start, date_to=end, place=place,
            fuzzy=fuzzy or fallback, limit=limit, offset=offset,
        ),
        fuzzy_fallback=fallback,
        items=[
            SearchItem(**item(x["item"]).model_dump(), matches=found.get(x["item"]["uuid"]) if labels else None)
            for x in items
        ],
        place_suggestions=await place_suggestions(place) if total == 0 and place else None,
        **page_fields(total, offset, limit, len(items)),
    )
