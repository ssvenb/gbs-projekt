"""Gemeinsame Parametertypen mit Beschreibung und Werteliste (MCP-013, MCP-018, MCP-053)."""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import Field

from ri_mcp.errors import ENTITY_TYPES, GROUP_BY, HEFTE, ROLES, SOURCES

HeftName = Literal[tuple(HEFTE)]  # type: ignore[valid-type]
RoleName = Literal[tuple(ROLES)]  # type: ignore[valid-type]
EntityTypeName = Literal[tuple(ENTITY_TYPES)]  # type: ignore[valid-type]
SourceName = Literal[tuple(SOURCES)]  # type: ignore[valid-type]
GroupByName = Literal[tuple(GROUP_BY)]  # type: ignore[valid-type]

DATE_PATTERN = r"^\s*\d{4}(-\d{2}-\d{2})?\s*$"

Heft = Annotated[
    HeftName | None,
    Field(
        description=(
            "Heft von RI XIII, z. B. \"4\" für Heft 4 (Frankfurt am Main). Ohne Angabe: ganz RI XIII "
            "ohne Chmel-Dubletten."
        )
    ),
]
DateFrom = Annotated[
    str | None,
    Field(
        pattern=DATE_PATTERN,
        description="Frühestes Datum, JJJJ oder JJJJ-MM-TT (JJJJ = 1. Januar).",
    ),
]
DateTo = Annotated[
    str | None,
    Field(
        pattern=DATE_PATTERN,
        description="Spätestes Datum, JJJJ oder JJJJ-MM-TT (JJJJ = 31. Dezember).",
    ),
]
Place = Annotated[
    str | None,
    Field(description="Normierter Ausstellungsort, genauer Name, z. B. \"Frankfurt am Main\"."),
]
Limit = Annotated[int, Field(ge=1, le=100, description="Höchstzahl der Einträge (1–100).")]
Offset = Annotated[int, Field(ge=0, description="Anzahl der übersprungenen Einträge, zum Blättern.")]
EntityUuid = Annotated[str, Field(min_length=1, description="uuid eines Registereintrags aus find_entity.")]
IncludeSubentries = Annotated[
    bool,
    Field(description="Unterlemmata des Registereintrags (ri:isSubOf, beliebige Tiefe) mit auswerten."),
]
