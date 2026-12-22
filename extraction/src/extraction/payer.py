"""Nachprüfung der Ergänzung v2: Zahler in Quittungen (#154).

In 323 von 776 Regesten mit Quittung hat die Extraktion keinen Zahler (`payer`) erfasst. Ein kurzer
Prompt fragt nur nach dem Zahler unter den Registereinträgen. Die Antwort wird in das Format der
Extraktion übersetzt und mit derselben Prüfung angenommen (Beleg wörtlich, Eintrag gehört zum
Regest). Das Ergebnis geht als roles_v2.1.csv in den Import (db/import/fix-llm.cyp).
"""

from __future__ import annotations

from dataclasses import replace
from typing import Any

from extraction.model import Regest, Vocab, load_vocab

BASE_VOCAB = "vocab_v2.json"
VERSION = "v2.1"

CANDIDATES_QUERY = """
MATCH (:Department {label: $dep})<-[:PART_OF]-(v:Volume)<-[:PART_OF]-(r:Regesta)
WHERE EXISTS {
  (r)-[:HAS_ANNOTATION]->(a:Annotation {type: 'ri:legalAct', act: 'receipt'})
  WHERE coalesce(a.status, '') <> 'rejected'
} AND NOT EXISTS {
  (r)<-[:REFERS_TO]-(p:Annotation {type: 'ri:appearsIn', role: 'payer'})
  WHERE coalesce(p.status, '') <> 'rejected'
}
RETURN v.label AS heft, r.uuid AS uuid
ORDER BY heft, uuid
"""

SYSTEM = """Du bist Historiker für die Regesta Imperii (RI XIII, Friedrich III.).
Das Regest enthält eine Quittung: Jemand bestätigt den Empfang einer Zahlung, meist der König,
manchmal quittiert auch jemand dem König.
Bestimme, welche der aufgeführten Register-Entities die quittierte Zahlung leisten (Zahler).

Regeln:
- Nur Entities aus der Liste, angegeben über ihre ID (E1, E2, ...).
- Zahler ist, wer das Geld gibt, nicht wer es entgegennimmt oder einzieht.
- Steht der Zahler nicht in der Liste (z. B. der König selbst) oder ist er nicht eindeutig, gib eine leere Liste zurück.
- Jede Angabe braucht einen Beleg: eine wörtlich aus dem Textfeld kopierte Stelle und den Namen des Textfelds.
- confidence: deine Sicherheit zwischen 0 und 1.
- Antworte ausschließlich mit einem JSON-Objekt nach diesem Schema:
{"payers": [{"entity_id": "E1", "evidence": "...", "evidence_field": "...", "confidence": 0.0}]}"""


def payer_vocab() -> Vocab:
    """Vokabular v2 mit der Version der Nachprüfung (prompt_version und importKey)."""
    return replace(load_vocab(BASE_VOCAB), version=VERSION)


def build_payer_messages(regest: Regest, vocab: Vocab) -> list[dict[str, str]]:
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
    return [{"role": "system", "content": SYSTEM}, {"role": "user", "content": "\n".join(parts)}]


def as_extraction_output(output: Any) -> Any:
    """Antwort der Nachprüfung im Format der Extraktion, damit validate_output sie prüft."""
    if not isinstance(output, dict):
        return output
    payers = output.get("payers")
    if not isinstance(payers, list):
        return {"legal_acts": [], "roles": payers}
    roles = [{**p, "role": "payer"} if isinstance(p, dict) else p for p in payers]
    return {"legal_acts": [], "roles": roles}


def as_extraction_records(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [{**r, "output": as_extraction_output(r.get("output"))} for r in records]
