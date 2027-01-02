"""Gemeinsame Parametertypen mit Beschreibung und Werteliste (MCP-013, MCP-018, MCP-053)."""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import Field

from ri_mcp.errors import ENTITY_TYPES, GROUP_BY, HEFTE, NETWORK_ROLES, ROLES, SOURCES

HeftName = Literal[tuple(HEFTE)]  # type: ignore[valid-type]
RoleName = Literal[tuple(ROLES)]  # type: ignore[valid-type]
NetworkRoleName = Literal[tuple(NETWORK_ROLES)]  # type: ignore[valid-type]
EntityTypeName = Literal[tuple(ENTITY_TYPES)]  # type: ignore[valid-type]
SourceName = Literal[tuple(SOURCES)]  # type: ignore[valid-type]
GroupByName = Literal[tuple(GROUP_BY)]  # type: ignore[valid-type]

DATE_PATTERN = r"^\s*\d{4}(-\d{2}-\d{2})?\s*$"

# Bestand bzw. Region je Heft, nach den Archivangaben der Regesten in der Datenbank. Damit das LLM
# „Thüringer Regesten“ oder „Sachsen-Heft“ auf die Heftnummer abbilden kann.
HEFT_REGIONEN = (
    "1/2 BayHStA München; 3 StA Marburg; 4 Frankfurt am Main; 5 HStA Wiesbaden; 6 Zürich; "
    "7 Köln (Regierungsbezirk); 8 Darmstadt/Gießen; 9 Koblenz/Trier; 10 Thüringen; 11 Sachsen; "
    "12, 13, 18, 22, 27, 30, 34, 35 HHStA Wien; 14, 19, 28 Nürnberg; 15 Regensburg; "
    "16 Sachsen-Anhalt; 17 Speyer; 20 Berlin/Brandenburg/Mecklenburg-Vorpommern; 21 Schlesien; "
    "23 Württemberg (HStA Stuttgart); 24 Deutscher Orden/Preußen/Livland; 25 Kurmainz (StA Würzburg); "
    "26 Tschechien; 29 Slowenien (Laibach); 31 Lübeck/Hamburg/Bremen/Skandinavien; "
    "32 Bamberg/Oberfranken; 33 Niedersachsen; 36 Westfalen (Münster); 37 Baden (GLA Karlsruhe); "
    "38 Würzburg; 39 Baden-Württemberg; 40 Wien (Stadtarchiv); Suppl. 1 Brüssel; "
    "Chmel ältere Sammlung aller Archive"
)

Heft = Annotated[
    HeftName | None,
    Field(
        description=(
            "Heft von RI XIII (ein Heft = Urkunden aus den Archiven einer Region). Ohne Angabe: ganz "
            "RI XIII ohne Chmel-Dubletten. Hefte: " + HEFT_REGIONEN + "."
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
    Field(
        description="Normierter Ausstellungsort (wo die Urkunde ausgestellt wurde), genauer Name, z. B. "
        "\"Wiener Neustadt\". Für Orte, die im Regest nur erwähnt werden (Empfänger, Versammlungen), "
        "text verwenden."
    ),
]
Limit = Annotated[int, Field(ge=1, le=100, description="Höchstzahl der Einträge (1–100).")]
Offset = Annotated[int, Field(ge=0, description="Anzahl der übersprungenen Einträge, zum Blättern.")]
EntityUuid = Annotated[str, Field(min_length=1, description="uuid eines Registereintrags aus find_entity.")]
IncludeSubentries = Annotated[
    bool,
    Field(description="Unterlemmata des Registereintrags (ri:isSubOf, beliebige Tiefe) mit auswerten."),
]
