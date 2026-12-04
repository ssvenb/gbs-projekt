"""Auswertung von Extraktionsergebnissen als Grundlage für ein neues Vokabular (#15)."""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from collections.abc import Iterable
from typing import Any

from extraction.model import Regest, Vocab
from extraction.validate import validate_output

_UNKNOWN = re.compile(r"(Rechtsakt|Rolle) '([^']*)' nicht im Vokabular")


def _reason(error: str) -> str:
    if "nicht im Vokabular" in error:
        return "Vokabular"
    if "Beleg" in error:
        return "Beleg nicht wörtlich"
    if "Entity" in error:
        return "Entity nicht im Regest"
    if "nur für Person" in error:
        return "Personenrolle auf Nicht-Person"
    if "Textfeld" in error:
        return "unbekanntes Textfeld"
    if "confidence" in error:
        return "confidence ungültig"
    return "sonstiges"


def analyze(records: Iterable[dict[str, Any]], vocab: Vocab) -> dict[str, Any]:
    """Zählungen über alle Regesten; ungültige Angaben werden nach Grund aufgeschlüsselt."""
    latest: dict[str, dict[str, Any]] = {}
    for record in records:
        if record.get("ok") and record.get("output") is not None:
            latest[record["regest"]["uuid"]] = record

    hefte: dict[str, Counter[str]] = defaultdict(Counter)
    acts: Counter[str] = Counter()
    roles: Counter[str] = Counter()
    unknown: Counter[str] = Counter()
    rejections: Counter[str] = Counter()
    other: list[dict[str, str]] = []

    for record in latest.values():
        regest = Regest.from_dict(record["regest"])
        result = validate_output(record["output"], regest, vocab)
        h = hefte[regest.heft]
        h["regesten"] += 1
        h["akte"] += len(result.legal_acts)
        h["rollen"] += len(result.roles)
        h["verworfen"] += len(result.errors)
        if not result.legal_acts:
            h["ohne_akt"] += 1
        acts.update(a["act"] for a in result.legal_acts)
        roles.update(r["role"] for r in result.roles)
        for a in result.legal_acts:
            if a["act"] == "other":
                other.append({"regest": regest.identifier, "object": a.get("object") or "", "evidence": a["evidence"]})
        for error in result.errors:
            rejections[_reason(error)] += 1
            match = _UNKNOWN.search(error)
            if match:
                kind = "act" if match.group(1) == "Rechtsakt" else "role"
                unknown[f"{kind}:{match.group(2)}"] += 1

    return {
        "hefte": {k: dict(v) | {"ohne_akt": v["ohne_akt"]} for k, v in sorted(hefte.items())},
        "acts": acts, "roles": roles, "unknown": unknown, "rejections": rejections, "other": other,
    }


def _table(header: list[str], rows: list[list[Any]]) -> str:
    lines = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    lines += ["| " + " | ".join(str(c) for c in row) + " |" for row in rows]
    return "\n".join(lines)


def render_markdown(report: dict[str, Any]) -> str:
    parts = ["# Auswertung der Extraktion", ""]
    parts += ["## Hefte", ""]
    parts.append(_table(
        ["Heft", "Regesten", "Akte", "Rollen", "ohne Akt", "verworfen"],
        [[k, v.get("regesten", 0), v.get("akte", 0), v.get("rollen", 0), v.get("ohne_akt", 0), v.get("verworfen", 0)]
         for k, v in report["hefte"].items()],
    ))
    parts += ["", "## Rechtsakte", "", _table(["act", "Anzahl"], [[k, n] for k, n in report["acts"].most_common()])]
    parts += ["", "## Rollen", "", _table(["role", "Anzahl"], [[k, n] for k, n in report["roles"].most_common()])]
    parts += ["", "## Sonstige Rechtsakte (other)", ""]
    parts.append(_table(["Regest", "object", "Beleg"],
                        [[o["regest"], o["object"], o["evidence"]] for o in report["other"]]) if report["other"] else "keine")
    parts += ["", "## Werte außerhalb des Vokabulars", ""]
    parts.append(_table(["Wert", "Anzahl"], [[k, n] for k, n in report["unknown"].most_common()])
                 if report["unknown"] else "keine")
    parts += ["", "## Verwerfungsgründe", ""]
    parts.append(_table(["Grund", "Anzahl"], [[k, n] for k, n in report["rejections"].most_common()])
                 if report["rejections"] else "keine")
    return "\n".join(parts) + "\n"
