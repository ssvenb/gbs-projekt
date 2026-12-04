"""Automatische Prüfung der LLM-Ausgabe gegen Regesttext, Register und Vokabular."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from extraction.model import Regest, Vocab

_WS = re.compile(r"\s+")
_FOOTNOTE = re.compile(r"\[\d+\]")


def _norm(text: str) -> str:
    """Für den Belegvergleich: ohne Fußnotenmarken und ganz ohne Leerraum, weil der Quelltext
    an Formatierungsgrenzen Leerzeichen verliert (z. B. „Briefeein“)."""
    return _WS.sub("", _FOOTNOTE.sub("", text))


@dataclass
class ValidationResult:
    legal_acts: list[dict[str, Any]] = field(default_factory=list)
    roles: list[dict[str, Any]] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


def _check_evidence(item: dict[str, Any], regest: Regest) -> str | None:
    field_name = item.get("evidence_field")
    if field_name not in regest.fields:
        return f"unbekanntes Textfeld {field_name!r}"
    evidence = item.get("evidence")
    if not isinstance(evidence, str) or not evidence.strip():
        return "Beleg fehlt"
    if _norm(evidence) not in _norm(regest.fields[field_name]):
        return f"Beleg steht nicht wörtlich in {field_name}: {evidence!r}"
    return None


def _check_confidence(item: dict[str, Any]) -> str | None:
    value = item.get("confidence")
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 <= value <= 1:
        return f"confidence ungültig: {value!r}"
    return None


def _as_list(output: dict[str, Any], key: str, errors: list[str]) -> list[Any]:
    value = output.get(key, [])
    if value is None:
        return []
    if not isinstance(value, list):
        errors.append(f"{key} ist keine Liste")
        return []
    return value


def validate_output(output: dict[str, Any], regest: Regest, vocab: Vocab) -> ValidationResult:
    """Gültige Rechtsakte und Rollen zurückgeben, Verstöße als Fehlertexte sammeln."""
    result = ValidationResult()
    if not isinstance(output, dict):
        result.errors.append("Ausgabe ist kein JSON-Objekt")
        return result

    for i, item in enumerate(_as_list(output, "legal_acts", result.errors), start=1):
        prefix = f"{regest.identifier} Akt {i}"
        if not isinstance(item, dict):
            result.errors.append(f"{prefix}: kein Objekt")
            continue
        act = item.get("act")
        problem = None
        if act not in vocab.acts:
            problem = f"Rechtsakt {act!r} nicht im Vokabular"
        problem = problem or _check_evidence(item, regest) or _check_confidence(item)
        if problem:
            result.errors.append(f"{prefix}: {problem}")
            continue
        result.legal_acts.append(dict(item))

    ids = regest.entity_ids()
    for i, item in enumerate(_as_list(output, "roles", result.errors), start=1):
        prefix = f"{regest.identifier} Rolle {i}"
        if not isinstance(item, dict):
            result.errors.append(f"{prefix}: kein Objekt")
            continue
        role = item.get("role")
        entity = ids.get(item.get("entity_id"))
        problem = None
        if role not in vocab.roles:
            problem = f"Rolle {role!r} nicht im Vokabular"
        elif entity is None:
            problem = f"Entity {item.get('entity_id')!r} gehört nicht zum Regest"
        elif role in vocab.person_only_roles and entity.kind != "Person":
            problem = f"Rolle {role!r} nur für Person, nicht für {entity.kind}"
        problem = problem or _check_evidence(item, regest) or _check_confidence(item)
        if problem:
            result.errors.append(f"{prefix}: {problem}")
            continue
        clean = dict(item)
        clean["entity_uuid"] = entity.uuid
        clean["register_roles"] = list(entity.register_roles)
        result.roles.append(clean)

    return result
