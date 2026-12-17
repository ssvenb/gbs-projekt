"""CSV-Dateien für den Import der geprüften Ergebnisse (db/import/llm/).

Regesten werden über ihre deterministische uuid verknüpft, Entities über die feste
Register-ID (Annotation {type:'xmlId'}), weil die Entity-uuid bei jedem Import neu entsteht.
"""

from __future__ import annotations

import csv
from collections import Counter
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from extraction.model import Regest, Vocab
from extraction.to_cypher import heft_key
from extraction.validate import validate_output

ACT_COLUMNS = ["importKey", "regest_uuid", "act", "object", "year_ref", "amount",
               "evidence", "evidence_field", "confidence", "model"]
ROLE_COLUMNS = ["importKey", "regest_uuid", "entity_xmlId", "role", "register_role",
                "evidence", "evidence_field", "confidence", "model"]

# Im RAMEN-Importskript hängen an Suppl. 1 die Register-Entities von Heft 1: Rollen dort nicht importieren.
SKIP_ROLES_HEFTE = frozenset({"Suppl. 1"})


XML_IDS_QUERY = """
MATCH (e:Entity)-[:HAS_ANNOTATION]->(x:Annotation {type: 'xmlId'})
RETURN e.uuid AS uuid, x.value AS xmlId
"""


def fetch_xml_ids(session: Any) -> dict[str, str]:
    """Zuordnung Entity-uuid -> xmlId aus der Instanz, in der extrahiert wurde."""
    return {row["uuid"]: row["xmlId"] for row in session.run(XML_IDS_QUERY)}


def write_xml_ids(path: Path, ids: dict[str, str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh, lineterminator="\n")
        writer.writerow(["uuid", "xmlId"])
        writer.writerows(sorted(ids.items()))


def load_xml_ids(path: Path) -> dict[str, str]:
    """Zuordnung Entity-uuid -> xmlId (CSV mit Spalten uuid, xmlId); leere xmlIds fehlen."""
    with path.open(encoding="utf-8", newline="") as fh:
        return {row["uuid"]: row["xmlId"] for row in csv.DictReader(fh) if row["xmlId"]}


def build_rows(records: Iterable[dict[str, Any]], vocab: Vocab, xml_ids: dict[str, str],
               skip_roles_hefte: frozenset[str] = SKIP_ROLES_HEFTE
               ) -> tuple[list[dict[str, Any]], list[dict[str, Any]], Counter]:
    acts: list[dict[str, Any]] = []
    roles: list[dict[str, Any]] = []
    stats: Counter = Counter()
    for record in records:
        if not record.get("ok") or record.get("output") is None:
            continue
        if record.get("prompt_version") != vocab.version:
            continue
        regest = Regest.from_dict(record["regest"])
        result = validate_output(record["output"], regest, vocab)
        stats["regesten"] += 1
        stats["verworfen"] += len(result.errors)
        # uuid statt Nummer: manche Regesten haben keine oder eine doppelte Nummer im Heft
        prefix = f"llm-{vocab.version}:{heft_key(regest.heft)}:{regest.uuid}"
        model = record.get("model")
        for i, a in enumerate(result.legal_acts, start=1):
            acts.append({
                "importKey": f"{prefix}:A{i}", "regest_uuid": regest.uuid, "act": a["act"],
                "object": a.get("object"), "year_ref": a.get("year_ref"), "amount": a.get("amount"),
                "evidence": a["evidence"], "evidence_field": a["evidence_field"],
                "confidence": a.get("confidence"), "model": model,
            })
        if regest.heft in skip_roles_hefte:
            stats["rollen_ausgelassen"] += len(result.roles)
            continue
        for i, r in enumerate(result.roles, start=1):
            xml_id = xml_ids.get(r["entity_uuid"])
            if not xml_id:
                stats["rollen_ohne_xml_id"] += 1
                continue
            roles.append({
                "importKey": f"{prefix}:R{i}", "regest_uuid": regest.uuid, "entity_xmlId": xml_id,
                "role": r["role"], "register_role": ", ".join(r.get("register_roles", [])) or None,
                "evidence": r["evidence"], "evidence_field": r["evidence_field"],
                "confidence": r.get("confidence"), "model": model,
            })
    stats["legal_acts"] = len(acts)
    stats["roles"] = len(roles)
    return acts, roles, stats


def write_csv(path: Path, rows: list[dict[str, Any]], columns: list[str]) -> None:
    """RFC-4180-CSV mit LF; leere Felder für None. Lehnt Backslashes vor Anführungszeichen ab,
    weil LOAD CSV \\" als maskiertes Anführungszeichen liest."""
    for row in rows:
        for key, value in row.items():
            if isinstance(value, str) and '\\"' in value:
                raise ValueError(f"Backslash vor Anführungszeichen in {row['importKey']} ({key})")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=columns, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
