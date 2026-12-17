"""Ergebnismodelle der Tools und Aufbereitung der Datenbankzeilen (Abschnitte 2 und 4).

Das SDK erzeugt aus den Modellen das Ausgabeschema und `structuredContent` (MCP-005, MCP-006).
"""

from __future__ import annotations

import re
from typing import Any

from pydantic import BaseModel

SUMMARY_MAX = 300  # MCP-014
TEXT_MAX = 4000  # MCP-015

_REGEST_URL = re.compile(r"https?://(www\.regesta-imperii\.de/id/[A-Za-z0-9_-]+)")
_FOOTNOTE = re.compile(r"\s?\[\d{1,3}\]")


class RegestRef(BaseModel):
    """Beleg für ein Regest (MCP-008, MCP-009)."""

    identifier: str
    exchangeIdentifier: str | None
    urn: str | None
    url: str | None


class RegestItem(RegestRef):
    """Regest in einer Trefferliste (MCP-010, MCP-014)."""

    date: str | None
    start_date: str | None
    end_date: str | None
    date_uncertain: bool
    place: str | None
    place_inferred: bool
    summary: str | None
    summary_truncated: bool


class Page(BaseModel):
    """Gemeinsame Felder einer Trefferliste (MCP-011)."""

    total: int
    offset: int
    limit: int
    truncated: bool


def url_for(url: str | None) -> str | None:
    """Link aus `Regesta.url` als https; `None`, wenn er nicht auf ein Regest zeigt (MCP-009)."""
    match = _REGEST_URL.fullmatch(url or "")
    return f"https://{match[1]}" if match else None


def clean_text(text: str | None) -> str | None:
    """Text ohne Fußnotenziffern der Form `[1]` (MCP-030)."""
    if text is None:
        return None
    return _FOOTNOTE.sub("", text).strip()


def shorten(text: str | None, limit: int) -> tuple[str | None, bool]:
    """Text auf höchstens `limit` Zeichen, mit „…“ am Ende, wenn gekürzt."""
    if text is None or len(text) <= limit:
        return text, False
    return text[: limit - 1].rstrip() + "…", True


def date_uncertain(date: str | None, start: str | None, end: str | None) -> bool:
    """Unsicher, wenn Spanne oder erschlossenes Datum in eckigen Klammern (MCP-026)."""
    return start != end or "[" in (date or "")


def place_inferred(original: str | None) -> bool:
    """Ortsangabe im Original beginnt mit „[“ (MCP-028)."""
    return (original or "").lstrip().startswith("[")


def ref(row: dict[str, Any]) -> RegestRef:
    return RegestRef(
        identifier=row["identifier"],
        exchangeIdentifier=row.get("exchangeIdentifier"),
        urn=row.get("urn"),
        url=url_for(row.get("url")),
    )


def item(row: dict[str, Any], summary_max: int = SUMMARY_MAX) -> RegestItem:
    summary, cut = shorten(clean_text(row.get("summary")), summary_max)
    return RegestItem(
        **ref(row).model_dump(),
        date=row.get("date"),
        start_date=row.get("start_date"),
        end_date=row.get("end_date"),
        date_uncertain=date_uncertain(row.get("date"), row.get("start_date"), row.get("end_date")),
        place=row.get("place"),
        place_inferred=place_inferred(row.get("place_original")),
        summary=summary,
        summary_truncated=cut,
    )


def page_fields(total: int, offset: int, limit: int, returned: int) -> dict[str, Any]:
    return {"total": total, "offset": offset, "limit": limit, "truncated": total > offset + returned}


def page_rows(rows: list[dict[str, Any]]) -> tuple[int, list[dict[str, Any]]]:
    """Gesamtzahl und Einträge ({item, extra}) aus `scope.PAGE`, in Seitenreihenfolge."""
    if not rows:
        return 0, []
    return rows[0]["total"], sorted(rows[0]["items"], key=lambda x: x["pos"])


def entity_type(labels: list[str]) -> str | None:
    for label in ("Person", "Place", "Thing", "Event"):
        if label in labels:
            return label
    return None
