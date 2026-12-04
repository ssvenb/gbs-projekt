"""Prompt für ein Regest und Auswertung der LLM-Antwort."""

from __future__ import annotations

import json
import re
from typing import Any

from extraction.model import Regest, Vocab

SYSTEM = """Du bist Historiker für die Regesta Imperii (RI XIII, Friedrich III.).
Du liest ein Regest und erschließt daraus Rechtsakte und zusätzliche Rollen der Register-Entities.

Regeln:
- Verwende nur Werte aus dem Vokabular.
- Rollen nur für die aufgeführten Entities, angegeben über ihre ID (E1, E2, ...). Lege keine neuen Entities an.
- Jede Angabe braucht einen Beleg: eine wörtlich aus dem Textfeld kopierte Stelle (keine Umformulierung, keine Auslassungen) und den Namen des Textfelds.
- Die Rollen relator, registrator und chancery gelten nur für Personen und stammen aus dem Kanzleivermerk.
- Ein Regest kann mehrere Rechtsakte enthalten. Gibt es keine, gib leere Listen zurück.
- object: knapp und auf Deutsch, in der Sprache des Regests.
- confidence: deine Sicherheit zwischen 0 und 1.
- Antworte ausschließlich mit einem JSON-Objekt nach diesem Schema:
{"legal_acts": [{"act": "...", "object": "... oder null", "year_ref": "... oder null", "amount": "... oder null",
  "evidence": "...", "evidence_field": "...", "confidence": 0.0}],
 "roles": [{"entity_id": "E1", "role": "...", "evidence": "...", "evidence_field": "...", "confidence": 0.0}]}"""


def _vocab_text(vocab: Vocab) -> str:
    lines = []
    if vocab.prompt_rules:
        lines.append("Zusätzliche Regeln:")
        lines += [f"- {rule}" for rule in vocab.prompt_rules]
        lines.append("")
    lines.append("Rechtsakte (act):")
    lines += [f"- {k}: {v}" for k, v in vocab.acts.items()]
    lines.append("Rollen (role):")
    lines += [f"- {k}: {v}" for k, v in vocab.roles.items()]
    for name, acts in vocab.act_fields.items():
        lines.append(f"Feld {name} nur bei: {', '.join(acts)}")
    return "\n".join(lines)


def build_messages(regest: Regest, vocab: Vocab) -> list[dict[str, str]]:
    parts = [f"Regest: {regest.identifier}", ""]
    for name, text in regest.fields.items():
        parts.append(f"[{name}]\n{text}")
    if regest.context:
        parts.append(f"[Kontext: vorhergehendes Regest, nur zum Verständnis, keine Belege daraus]\n{regest.context}")
    parts.append("")
    parts.append("Register-Entities (ID | Art | Registereintrag | Register-Rollen):")
    for eid, entity in regest.entity_ids().items():
        roles = ", ".join(entity.register_roles) or "-"
        parts.append(f"{eid} | {entity.kind} | {entity.label} | {roles}")
    return [
        {"role": "system", "content": f"{SYSTEM}\n\n{_vocab_text(vocab)}"},
        {"role": "user", "content": "\n".join(parts)},
    ]


_FENCE = re.compile(r"```(?:json)?\s*(.*?)```", re.DOTALL)


def parse_response(text: str) -> dict[str, Any]:
    """JSON-Objekt aus der Antwort lesen, auch aus Codeblöcken oder mit Begleittext."""
    candidates = [text.strip()]
    candidates += [m.strip() for m in _FENCE.findall(text)]
    start, end = text.find("{"), text.rfind("}")
    if start != -1 and end > start:
        candidates.append(text[start : end + 1])
    for candidate in candidates:
        try:
            value = json.loads(candidate)
        except (json.JSONDecodeError, ValueError):
            continue
        if isinstance(value, dict):
            return value
    raise ValueError("Antwort enthält kein JSON-Objekt")
