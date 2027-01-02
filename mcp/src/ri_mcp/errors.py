"""Tool-Fehler und ihre Abbildung auf `isError`-Ergebnisse (MCP-004, MCP-016, MCP-020, MCP-021)."""

from __future__ import annotations

import json
from typing import Any

from mcp.types import CallToolResult, TextContent
from pydantic import ValidationError

INVALID_PARAMETER = "invalid_parameter"
DB_UNAVAILABLE = "db_unavailable"
TIMEOUT = "timeout"
INTERNAL_ERROR = "internal_error"
WIKIDATA_UNAVAILABLE = "wikidata_unavailable"

HEFTE = ["Chmel", *[str(n) for n in range(1, 41)], "Suppl. 1"]
ROLES = [
    "nennung", "empfaenger", "austOrt", "zeuge", "datOrt", "p_tot", "p_komment", "notar",
    "adressat", "aussteller", "beneficiary", "commissioned", "affected", "petitioner", "payer",
    "relator", "registrator",
]
# Rollen im Personennetz: dazu die Kanzleirolle der LLM-Ergänzung, die in ROLES fehlt (#43).
NETWORK_ROLES = [*ROLES, "chancery"]
ENTITY_TYPES = ["Person", "Place", "Thing", "Event"]
SOURCES = ["register", "llm", "manual"]
GROUP_BY = ["year", "decade", "place", "role"]
# Rechtsakte der LLM-Ergänzung, Vokabular v2 (extraction/src/extraction/vocab_v2.json, #42).
LEGAL_ACTS = [
    "communication", "mandate", "summons", "receipt", "privilege_confirmation", "privilege_grant",
    "credential", "request", "commission", "prohibition", "appointment", "ban_enforcement",
    "public_peace", "enfeoffment", "consent", "ban_release", "treaty", "judgment", "sale",
    "pledge_debt", "protection", "ennoblement", "other",
]

# Erlaubte Werte bzw. Format je Parameter, für die Fehlermeldung (MCP-021).
ALLOWED: dict[str, str] = {
    "heft": "Chmel, 1 bis 40 oder Suppl. 1 (als Zeichenkette, z. B. \"4\")",
    "date_from": "Datum im Format JJJJ oder JJJJ-MM-TT, nicht nach date_to",
    "date_to": "Datum im Format JJJJ oder JJJJ-MM-TT, nicht vor date_from",
    "limit": "ganze Zahl von 1 bis 100",
    "offset": "ganze Zahl ab 0",
    "text": "Zeichenkette",
    "place": "Name eines normierten Ausstellungsorts, z. B. \"Wiener Neustadt\"",
    "identifier": "Signatur eines Regests, z. B. \"[RI XIII] H. 14 n. 10\"",
    "name": "Zeichenkette (Teil des Registereintrags), z. B. \"Nürnberg\"",
    "type": ", ".join(ENTITY_TYPES),
    "entity_uuid": "uuid eines Registereintrags aus find_entity",
    "role": ", ".join(ROLES),
    "roles": "nicht leere Liste aus " + ", ".join(NETWORK_ROLES),
    "min_weight": "ganze Zahl ab 1",
    "source": "Liste aus " + ", ".join(SOURCES),
    "group_by": ", ".join(GROUP_BY) + " (role nur zusammen mit entity_uuid)",
    "include_subentries": "true oder false",
    "kind": "person, place",
    "max_results": "ganze Zahl von 1 bis 10",
    "qid": "Wikidata-Nummer, z. B. \"Q1735093\"",
    "act": "Liste aus " + ", ".join(LEGAL_ACTS),
}


class ToolFailure(Exception):
    """Ein erwarteter Tool-Fehler mit Code; wird zentral in ein `isError`-Ergebnis umgesetzt."""

    def __init__(self, code: str, message: str, parameter: str | None = None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.parameter = parameter

    def to_json(self) -> dict[str, Any]:
        return {"error": {"code": self.code, "message": self.message, "parameter": self.parameter}}


def invalid(parameter: str, problem: str | None = None) -> ToolFailure:
    """Fehler `invalid_parameter` mit Parametername und erlaubten Werten."""
    allowed = ALLOWED.get(parameter, "siehe Tool-Beschreibung")
    text = problem or f"Ungültiger Wert für den Parameter '{parameter}'."
    return ToolFailure(INVALID_PARAMETER, f"{text} Erlaubt: {allowed}.", parameter)


def from_validation_error(exc: ValidationError) -> ToolFailure:
    """Erster Fehler der Argumentprüfung des SDK als `invalid_parameter`."""
    err = exc.errors()[0]
    parameter = str(err["loc"][0]) if err.get("loc") else None
    if parameter is None:
        return ToolFailure(INVALID_PARAMETER, "Ungültige Parameter.", None)
    if err.get("type") == "missing":
        return invalid(parameter, f"Der Pflichtparameter '{parameter}' fehlt.")
    return invalid(parameter)


def unknown_tool(name: str, tools: list[str]) -> ToolFailure:
    """Aufruf eines Tools, das es nicht gibt (MCP-016, MCP-021)."""
    return ToolFailure(
        INVALID_PARAMETER,
        f"Das Tool '{name}' gibt es nicht. Erlaubt: {', '.join(tools)}.",
        "name",
    )


def error_result(failure: ToolFailure) -> CallToolResult:
    payload = failure.to_json()
    return CallToolResult(
        content=[TextContent(type="text", text=json.dumps(payload, ensure_ascii=False))],
        structured_content=payload,
        is_error=True,
    )
