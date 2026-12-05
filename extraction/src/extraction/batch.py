"""Lauf über alle Hefte von RI XIII mit Prüfung und Protokoll pro Heft (#26)."""

from __future__ import annotations

import csv
import logging
import time
from collections.abc import Callable, Iterable, Sequence
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from extraction.extract import load_records
from extraction.model import Regest, Vocab
from extraction.validate import validate_output

log = logging.getLogger(__name__)

# Regesten pro Heft und davon mit Frankfurt-Bezug im Register (Fokus des Teams)
ORDER_QUERY = """
MATCH (:Department {label: $dep})<-[:PART_OF]-(v:Volume)<-[:PART_OF]-(r:Regesta)
OPTIONAL MATCH (r)<-[:REFERS_TO]-(:Annotation {type: 'ri:appearsIn'})<-[:HAS_ANNOTATION]-(e:Entity)
WHERE e.label STARTS WITH 'Frankfurt (Hessen)'
WITH v.label AS heft, r, count(e) > 0 AS frankfurt
RETURN heft, count(r) AS regesten, sum(CASE WHEN frankfurt THEN 1 ELSE 0 END) AS frankfurt
"""

PROTOCOL_FIELDS = ["heft", "soll", "erledigt", "offen", "rechtsakte", "rollen", "other", "anteil_other",
                   "verworfen", "fehlerquote", "dauer_min", "zeitpunkt"]


def order_hefte(rows: Iterable[dict[str, Any]]) -> list[str]:
    """Hefte mit vielen Frankfurt-Bezügen zuerst, bei Gleichstand die größeren; Chmel zuletzt."""
    return [r["heft"] for r in sorted(rows, key=lambda r: (r["heft"] == "Chmel", -r["frankfurt"], -r["regesten"]))]


def _current(records: dict[str, dict[str, Any]], uuids: set[str], vocab: Vocab) -> list[dict[str, Any]]:
    return [r for uuid, r in records.items()
            if uuid in uuids and r.get("ok") and r.get("prompt_version") == vocab.version]


def heft_report(heft: str, regests: Sequence[Regest], records: dict[str, dict[str, Any]], vocab: Vocab) -> dict:
    """Zählungen für ein Heft; nur erfolgreiche Ergebnisse der aktuellen Vokabular-Version."""
    done = _current(records, {r.uuid for r in regests}, vocab)
    acts = roles = other = rejected = 0
    for record in done:
        result = validate_output(record["output"], Regest.from_dict(record["regest"]), vocab)
        acts += len(result.legal_acts)
        roles += len(result.roles)
        other += sum(a["act"] == "other" for a in result.legal_acts)
        rejected += len(result.errors)
    given = acts + roles + rejected
    return {
        "heft": heft,
        "soll": len(regests),
        "erledigt": len(done),
        "offen": len(regests) - len(done),
        "rechtsakte": acts,
        "rollen": roles,
        "other": other,
        "anteil_other": round(other / acts, 3) if acts else 0.0,
        "verworfen": rejected,
        "fehlerquote": round(rejected / given, 3) if given else 0.0,
    }


def read_protocol(path: Path) -> list[dict[str, str]]:
    if not path.exists():
        return []
    with path.open(encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def _append_protocol(path: Path, report: dict[str, Any]) -> None:
    new = not path.exists()
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=PROTOCOL_FIELDS)
        if new:
            writer.writeheader()
        writer.writerow(report)


def run_all(
    hefte: Sequence[str],
    fetch: Callable[[str], list[Regest]],
    extract: Callable[[list[Regest], Path], dict[str, Any]],
    out_file: Callable[[str], Path],
    vocab: Vocab,
    protocol: Path,
    clock: Callable[[], float] = time.monotonic,
) -> tuple[list[dict[str, Any]], bool]:
    """Hefte nacheinander extrahieren; fehlgeschlagene Regesten in einem zweiten Durchgang wiederholen,
    danach prüfen und protokollieren. Wiederaufnehmbar; bricht bei einem dauerhaften Fehler ab.
    Gibt die neuen Protokollzeilen zurück und ob abgebrochen wurde."""
    logged = {row["heft"] for row in read_protocol(protocol)}
    reports = []
    for heft in hefte:
        regests = fetch(heft)
        log.info("Heft %s: %d Regesten", heft, len(regests))
        start = clock()
        stats = extract(regests, out_file(heft))
        worked = stats["processed"] + stats["failed"]
        if stats["failed"] and not stats["aborted"]:
            log.info("Heft %s: zweiter Durchgang für %d fehlgeschlagene Regesten", heft, stats["failed"])
            stats = extract(regests, out_file(heft))
            worked += stats["processed"] + stats["failed"]
        if stats["aborted"]:
            log.error("Lauf bei Heft %s abgebrochen", heft)
            return reports, True
        if not worked and heft in logged:
            continue  # bereits vollständig und protokolliert
        report = heft_report(heft, regests, load_records(out_file(heft)), vocab)
        report["dauer_min"] = round((clock() - start) / 60, 1)
        report["zeitpunkt"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
        _append_protocol(protocol, report)
        log.info("Heft %s: %d/%d erledigt, other %.1f %%, Fehlerquote %.1f %%", heft, report["erledigt"],
                 report["soll"], 100 * report["anteil_other"], 100 * report["fehlerquote"])
        reports.append(report)
    return reports, False


def status_rows(hefte_csv: Path, out_file: Callable[[str], Path], vocab: Vocab) -> list[dict[str, Any]]:
    """Fortschritt pro Heft ohne Datenbank: Soll aus der Heftliste, erledigt aus den Ausgabedateien."""
    with hefte_csv.open(encoding="utf-8", newline="") as fh:
        hefte = list(csv.DictReader(fh))
    rows = []
    for h in hefte:
        records = load_records(out_file(h["heft"]))
        done = sum(1 for r in records.values() if r.get("ok") and r.get("prompt_version") == vocab.version)
        rows.append({"heft": h["heft"], "soll": int(h["zu_extrahieren"]), "erledigt": done})
    return rows
