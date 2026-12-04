"""Idempotentes Cypher-Importskript pro Heft aus den geprüften Ergebnissen."""

from __future__ import annotations

import json
import re
from collections.abc import Iterable
from typing import Any

from extraction.model import Regest, Vocab
from extraction.validate import validate_output

BATCH = 100


def heft_key(heft: str) -> str:
    """Kurze Heft-Kennung für den importKey: '4' -> 'H4', 'Suppl. 1' -> 'S1'."""
    if heft.strip() == "Chmel":
        return "C"
    match = re.fullmatch(r"Suppl\.?\s*(\d+)", heft.strip())
    if match:
        return f"S{match.group(1)}"
    return "H" + re.sub(r"[^0-9A-Za-z]", "", heft)


def _lit(value: Any) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return repr(value)
    if isinstance(value, list):
        return "[" + ", ".join(_lit(v) for v in value) + "]"
    return json.dumps(str(value), ensure_ascii=False)


def _map(row: dict[str, Any]) -> str:
    return "{" + ", ".join(f"{k}: {_lit(v)}" for k, v in row.items()) + "}"


def _batches(rows: list[dict[str, Any]], title: str, body: str) -> list[str]:
    parts = []
    for start in range(0, len(rows), BATCH):
        chunk = rows[start : start + BATCH]
        lines = ",\n".join(f"  {_map(r)}" for r in chunk)
        parts.append(f"// {title} {start + 1}–{start + len(chunk)}\nUNWIND [\n{lines}\n] AS row\n{body}\n")
    return parts


ACT_BODY = """MATCH (r:Regesta {uuid: row.r})
MERGE (a:Annotation {importKey: row.k})
  ON CREATE SET a.uuid = randomUUID(), a.type = 'ri:legalAct', a.label = 'ri:legalAct',
    a.act = row.act, a.object = row.obj, a.year_ref = row.y, a.amount = row.amt,
    a.evidence = row.ev, a.evidence_field = row.f, a.confidence = row.c,
    a.source = 'llm', a.model = row.m, a.prompt_version = row.pv, a.status = 'unreviewed', a.created = datetime()
MERGE (r)-[:HAS_ANNOTATION]->(a);"""

ROLE_BODY = """MATCH (r:Regesta {uuid: row.r})
MATCH (e:Entity {uuid: row.e})
MERGE (a:Annotation {importKey: row.k})
  ON CREATE SET a.uuid = randomUUID(), a.type = 'ri:appearsIn', a.label = 'ri:appearsIn',
    a.role = row.role, a.register_role = row.rr, a.evidence = row.ev, a.evidence_field = row.f, a.confidence = row.c,
    a.source = 'llm', a.model = row.m, a.prompt_version = row.pv, a.status = 'unreviewed', a.created = datetime()
MERGE (e)-[:HAS_ANNOTATION]->(a)
MERGE (a)-[:REFERS_TO]->(r);"""


def build_cypher(records: Iterable[dict[str, Any]], vocab: Vocab) -> tuple[str, dict[str, int]]:
    acts: list[dict[str, Any]] = []
    roles: list[dict[str, Any]] = []
    stats = {"regesten": 0, "legal_acts": 0, "roles": 0, "verworfen": 0}
    hefte: set[str] = set()
    versions: set[str] = set()

    for record in records:
        if not record.get("ok") or record.get("output") is None:
            continue
        regest = Regest.from_dict(record["regest"])
        version = record.get("prompt_version") or vocab.version
        result = validate_output(record["output"], regest, vocab)
        stats["regesten"] += 1
        stats["verworfen"] += len(result.errors)
        key = heft_key(regest.heft)
        hefte.add(key)
        versions.add(version)
        prefix = f"llm-{version}:{key}:{regest.nr}"
        for i, a in enumerate(result.legal_acts, start=1):
            acts.append({
                "k": f"{prefix}:A{i}", "r": regest.uuid, "act": a["act"], "obj": a.get("object"),
                "y": a.get("year_ref"), "amt": a.get("amount"), "ev": a["evidence"], "f": a["evidence_field"],
                "c": a.get("confidence"), "m": record.get("model"), "pv": version,
            })
        for i, r in enumerate(result.roles, start=1):
            roles.append({
                "k": f"{prefix}:R{i}", "r": regest.uuid, "e": r["entity_uuid"], "role": r["role"],
                "rr": ", ".join(r.get("register_roles", [])) or None, "ev": r["evidence"], "f": r["evidence_field"],
                "c": r.get("confidence"), "m": record.get("model"), "pv": version,
            })
    stats["legal_acts"] = len(acts)
    stats["roles"] = len(roles)

    undo = "\n".join(
        f"//   MATCH (a:Annotation) WHERE a.importKey STARTS WITH 'llm-{v}:{h}:' DETACH DELETE a;"
        for v in sorted(versions) for h in sorted(hefte)
    ) or "//   (keine Einträge)"
    header = f"""// Import der LLM-Ergänzung für RI XIII ({', '.join(sorted(hefte)) or '-'})
// {stats['legal_acts']} Rechtsakte (ri:legalAct) | {stats['roles']} Rollen (ri:appearsIn) | {stats['verworfen']} verworfen
// source='llm', status='unreviewed'. Idempotent: MERGE über importKey.
// Ausführen z. B. mit:  cypher-shell -u neo4j -p <pw> -f <datei>
//
// Rückgängig machen:
{undo}

CREATE INDEX annotation_importKey IF NOT EXISTS FOR (a:Annotation) ON (a.importKey);
CREATE INDEX regesta_uuid IF NOT EXISTS FOR (r:Regesta) ON (r.uuid);
CREATE INDEX entity_uuid IF NOT EXISTS FOR (e:Entity) ON (e.uuid);
"""
    parts = [header]
    parts += _batches(acts, "Rechtsakte", ACT_BODY)
    parts += _batches(roles, "Rollen", ROLE_BODY)
    return "\n".join(parts), stats
