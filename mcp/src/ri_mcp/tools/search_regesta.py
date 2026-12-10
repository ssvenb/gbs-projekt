"""Tool `search_regesta` (MCP-034 bis MCP-036)."""

from __future__ import annotations

from typing import Annotated

from pydantic import BaseModel, Field

from ri_mcp import db
from ri_mcp.models import Page, RegestItem, item, page_fields, page_rows
from ri_mcp.scope import (
    ORDER_R, PAGE, PLACE_FILTER, SCOPE, TEXT_FILTER, date_range, none_if_blank, scope_params,
)
from ri_mcp.tools.params import DateFrom, DateTo, Heft, HeftName, Limit, Offset, Place

NAME = "search_regesta"
DESCRIPTION = (
    "Sucht Regesten Friedrichs III. (RI XIII) nach Text, Heft, Zeitraum und normiertem "
    "Ausstellungsort; alle Filter sind optional und werden kombiniert. Liefert Trefferliste mit "
    "Signatur, Link, Datum, Ort und gekürztem Regestentext, nach Datum geordnet. Für Fragen wie "
    "„Welche Urkunden wurden 1442 in Frankfurt ausgestellt?“ oder „Regesten zum Landfrieden“. "
    "Beispiel: search_regesta(place=\"Frankfurt am Main\", heft=\"4\", date_from=\"1442\", "
    "date_to=\"1442\")"
)

QUERY = (
    SCOPE
    + TEXT_FILTER
    + PLACE_FILTER
    + "WITH r ORDER BY "
    + ORDER_R
    + "\nWITH collect({r: r, extra: null}) AS rs"
    + PAGE
)


class SearchQuery(BaseModel):
    text: str | None
    heft: HeftName | None
    date_from: str | None
    date_to: str | None
    place: str | None
    limit: int
    offset: int


class SearchResult(Page):
    query: SearchQuery
    items: list[RegestItem]


async def search_regesta(
    text: Annotated[
        str | None,
        Field(description="Teilzeichenkette im Regestentext, ohne Rücksicht auf Groß-/Kleinschreibung."),
    ] = None,
    heft: Heft = None,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    place: Place = None,
    limit: Limit = 25,
    offset: Offset = 0,
) -> SearchResult:
    start, end = date_range(date_from, date_to)
    text, place = none_if_blank(text), none_if_blank(place)
    params = await scope_params(heft, start, end)
    rows = await db.aread(QUERY, text=text, place=place, limit=limit, offset=offset, **params)
    total, items = page_rows(rows)
    return SearchResult(
        query=SearchQuery(
            text=text, heft=heft, date_from=start, date_to=end, place=place, limit=limit, offset=offset
        ),
        items=[item(x["item"]) for x in items],
        **page_fields(total, offset, limit, len(items)),
    )
