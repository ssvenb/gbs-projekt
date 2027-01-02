"""Goldstandard für die LLM-Ergänzung von RI XIII (#40).

Ablauf:
1. `gold-sample` zieht eine geschichtete Stichprobe (H. 4 und weitere Hefte, je n Regesten) und
   schreibt Leseansicht und Prüflisten nach db/goldstandard/.
2. Zwei Personen bewerten unabhängig; danach gleichen sie ab (`pruefung_final.csv`, `fehlend_final.csv`).
3. `gold-score` rechnet Übereinstimmung, Präzision, Trefferquote und F1.

Die CSV-Dateien sind für Excel gedacht: Semikolon als Trenner, UTF-8 mit BOM. Excel speichert sie
je nach Einstellung als cp1252 zurück; beim Lesen werden beide Kodierungen angenommen.
"""

from __future__ import annotations

import csv
import random
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable

from extraction.model import Regest

FIXED_HEFTE = ("4",)
CANDIDATE_HEFTE = tuple(str(n) for n in range(1, 41))
URTEILE = ("richtig", "falsch")
ARTEN = ("Rechtsakt", "Rolle")

SAMPLE_COLUMNS = ["regest", "heft", "uuid"]
REVIEW_COLUMNS = ["id", "regest", "art", "kategorie", "entity", "register_rolle", "angabe", "beleg",
                  "beleg_feld", "urteil", "anmerkung"]
MISSING_COLUMNS = ["regest", "art", "kategorie", "entity", "beleg", "anmerkung"]

ANNOTATIONS_QUERY = """
UNWIND $uuids AS uuid
MATCH (r:Regesta {uuid: uuid})
CALL (r) {
  MATCH (r)-[:HAS_ANNOTATION]->(a:Annotation {type: 'ri:legalAct', source: 'llm'})
  WHERE coalesce(a.status, '') <> 'rejected'
  RETURN 'Rechtsakt' AS art, a.act AS kategorie, null AS entity, null AS register_role,
         a.object AS object, a.year_ref AS year_ref, a.amount AS amount,
         a.evidence AS evidence, a.evidence_field AS evidence_field, a.importKey AS key
  UNION ALL
  MATCH (e:Entity)-[:HAS_ANNOTATION]->(a:Annotation {type: 'ri:appearsIn', source: 'llm'})-[:REFERS_TO]->(r)
  WHERE coalesce(a.status, '') <> 'rejected'
  RETURN 'Rolle' AS art, a.role AS kategorie, e.label AS entity, a.register_role AS register_role,
         null AS object, null AS year_ref, null AS amount,
         a.evidence AS evidence, a.evidence_field AS evidence_field, a.importKey AS key
}
RETURN r.uuid AS uuid, art, kategorie, entity, register_role, object, year_ref, amount,
       evidence, evidence_field, key
ORDER BY uuid, art, key
"""


def short_id(identifier: str) -> str:
    """'[RI XIII] H. 4 n. 35' -> 'H. 4 n. 35'."""
    return identifier.replace("[RI XIII]", "").strip()


def pick_hefte(available: Iterable[str], extra: int, seed: int) -> list[str]:
    """H. 4 und `extra` weitere Hefte aus H. 1–40, per Zufall mit festem Seed."""
    available = set(available)
    missing = [h for h in FIXED_HEFTE if h not in available]
    if missing:
        raise ValueError(f"Heft {', '.join(missing)} nicht in der Datenbank")
    candidates = [h for h in CANDIDATE_HEFTE if h in available and h not in FIXED_HEFTE]
    if extra > len(candidates):
        raise ValueError(f"nur {len(candidates)} weitere Hefte verfügbar")
    chosen = random.Random(seed).sample(candidates, extra)
    return list(FIXED_HEFTE) + sorted(chosen, key=int)


def sample_regests(regests: list[Regest], n: int, seed: int) -> list[Regest]:
    """n Regesten eines Hefts per Zufall (Seed je Heft), in der Reihenfolge des Hefts."""
    if not regests:
        return []
    heft = regests[0].heft
    picked = set(random.Random(f"{seed}:{heft}").sample(range(len(regests)), min(n, len(regests))))
    return [r for i, r in enumerate(regests) if i in picked]


@dataclass
class Annotation:
    id: str
    regest: str
    art: str
    kategorie: str
    entity: str = ""
    register_rolle: str = ""
    angabe: str = ""
    beleg: str = ""
    beleg_feld: str = ""

    def review_row(self) -> dict[str, str]:
        return {**{k: getattr(self, k) for k in REVIEW_COLUMNS[:9]}, "urteil": "", "anmerkung": ""}


def annotations_from_rows(rows: list[dict[str, Any]], regests: list[Regest]) -> dict[str, list[Annotation]]:
    """Abfrageergebnis je Regest-uuid; `id` ist der importKey (eindeutig, auch zwischen Bewertern)."""
    ids = {r.uuid: short_id(r.identifier) for r in regests}
    out: dict[str, list[Annotation]] = defaultdict(list)
    for row in rows:
        details = [row.get("object"), row.get("year_ref") and f"Jahr {row['year_ref']}", row.get("amount")]
        details = [str(d) for d in details if d]
        out[row["uuid"]].append(Annotation(
            id=row["key"], regest=ids[row["uuid"]], art=row["art"], kategorie=row["kategorie"],
            entity=row.get("entity") or "", register_rolle=row.get("register_role") or "",
            angabe=" · ".join(details), beleg=row.get("evidence") or "", beleg_feld=row.get("evidence_field") or "",
        ))
    return out


def write_csv(path: Path, rows: list[dict[str, str]], columns: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=columns, delimiter=";", lineterminator="\r\n")
        writer.writeheader()
        writer.writerows(rows)


def read_csv(path: Path, columns: list[str]) -> list[dict[str, str]]:
    raw = path.read_bytes()
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("cp1252")
    reader = csv.DictReader(text.splitlines(), delimiter=";")
    missing = [c for c in columns if c not in (reader.fieldnames or [])]
    if missing:
        raise ValueError(f"{path.name}: Spalten fehlen: {', '.join(missing)} (Trenner muss ';' sein)")
    return [{k: (v or "").strip() for k, v in row.items() if k} for row in reader
            if any((v or "").strip() for v in row.values())]


def render_markdown(regests: list[Regest], annotations: dict[str, list[Annotation]], seed: int) -> str:
    hefte = list(dict.fromkeys(r.heft for r in regests))
    lines = [
        "# Goldstandard RI XIII – Stichprobe (#40)",
        "",
        f"{len(regests)} Regesten aus {len(hefte)} Heften ({', '.join('H. ' + h for h in hefte)}), Seed {seed}. "
        "Bewertet wird die Ergänzung `v2` mit den Korrekturen `v2.1`. Anleitung in [README.md](README.md).",
        "",
    ]
    for regest in regests:
        anns = annotations.get(regest.uuid, [])
        lines += [f"## {short_id(regest.identifier)}", ""]
        for name, text in regest.fields.items():
            lines += [f"**{name}:** {text}", ""]
        if regest.context:
            lines += [f"*Kontext (vorhergehendes Regest):* {regest.context}", ""]
        if regest.entities:
            lines.append("**Register:** " + "; ".join(
                f"{e.label} ({', '.join(e.register_roles) or '-'})" for e in regest.entities))
            lines.append("")
        if anns:
            lines += ["| Art | Kategorie | Entity / Angabe | Beleg |", "|---|---|---|---|"]
            for a in anns:
                what = a.entity if a.art == "Rolle" else a.angabe
                lines.append(f"| {a.art} | {a.kategorie} | {_cell(what)} | {_cell(a.beleg)} ({a.beleg_feld}) |")
        else:
            lines.append("*Keine LLM-Annotation.*")
        lines.append("")
    return "\n".join(lines)


def _cell(text: str) -> str:
    return text.replace("|", "\\|").replace("\n", " ")


# --- Auswertung -------------------------------------------------------------------------------


@dataclass
class Counts:
    richtig: int = 0
    falsch: int = 0
    fehlend: int = 0

    @property
    def bewertet(self) -> int:
        return self.richtig + self.falsch

    @property
    def precision(self) -> float | None:
        return self.richtig / self.bewertet if self.bewertet else None

    @property
    def recall(self) -> float | None:
        total = self.richtig + self.fehlend
        return self.richtig / total if total else None

    @property
    def f1(self) -> float | None:
        p, r = self.precision, self.recall
        if p is None or r is None:
            return None
        return 2 * p * r / (p + r) if p + r else 0.0


@dataclass
class Score:
    gesamt: Counts = field(default_factory=Counts)
    je_heft: dict[str, Counts] = field(default_factory=lambda: defaultdict(Counts))
    je_kategorie: dict[tuple[str, str], Counts] = field(default_factory=lambda: defaultdict(Counts))


def check_review(rows: list[dict[str, str]], name: str) -> None:
    """Jede Zeile braucht ein gültiges Urteil, jede id kommt genau einmal vor."""
    seen: set[str] = set()
    for row in rows:
        if row["id"] in seen:
            raise ValueError(f"{name}: id {row['id']} doppelt")
        seen.add(row["id"])
        if row["urteil"].lower() not in URTEILE:
            raise ValueError(f"{name}: Urteil {row['urteil']!r} bei {row['regest']} ({row['id']}), "
                             f"erlaubt: {', '.join(URTEILE)}")


def score(review: list[dict[str, str]], missing: list[dict[str, str]], heft_of: dict[str, str],
          name: str = "final") -> Score:
    """Präzision aus den Urteilen, Trefferquote zusätzlich aus den übersehenen Annotationen."""
    check_review(review, f"pruefung_{name}")
    result = Score()
    for row in review:
        heft = heft_of[row["regest"]]
        attr = row["urteil"].lower()
        for counts in (result.gesamt, result.je_heft[heft], result.je_kategorie[(row["art"], row["kategorie"])]):
            setattr(counts, attr, getattr(counts, attr) + 1)
    for row in missing:
        if row["regest"] not in heft_of:
            raise ValueError(f"fehlend_{name}: Regest {row['regest']!r} gehört nicht zur Stichprobe")
        if row["art"] not in ARTEN or not row["kategorie"]:
            raise ValueError(f"fehlend_{name}: {row['regest']}: Art muss {' oder '.join(ARTEN)} sein, Kategorie angeben")
        for counts in (result.gesamt, result.je_heft[heft_of[row["regest"]]],
                       result.je_kategorie[(row["art"], row["kategorie"])]):
            counts.fehlend += 1
    return result


def agreement(a: list[dict[str, str]], b: list[dict[str, str]],
              names: tuple[str, str] = ("A", "B")) -> tuple[int, float, float | None]:
    """Anzahl gemeinsamer Urteile, Anteil gleicher Urteile und Cohens κ."""
    check_review(a, f"pruefung_{names[0]}")
    check_review(b, f"pruefung_{names[1]}")
    ua = {r["id"]: r["urteil"].lower() for r in a}
    ub = {r["id"]: r["urteil"].lower() for r in b}
    if set(ua) != set(ub):
        raise ValueError(f"Prüflisten passen nicht zusammen: {len(set(ua) ^ set(ub))} ids nur in einer Liste")
    n = len(ua)
    if not n:
        return 0, 0.0, None
    observed = sum(ua[i] == ub[i] for i in ua) / n
    expected = sum((sum(v == u for v in ua.values()) / n) * (sum(v == u for v in ub.values()) / n) for u in URTEILE)
    kappa = None if expected == 1 else (observed - expected) / (1 - expected)
    return n, observed, kappa


def _pct(value: float | None) -> str:
    return "–" if value is None else f"{value:.0%}".replace("%", " %")


def _row(label: str, c: Counts) -> str:
    return (f"| {label} | {c.bewertet} | {c.richtig} | {c.falsch} | {c.fehlend} | "
            f"{_pct(c.precision)} | {_pct(c.recall)} | {_pct(c.f1)} |")


def render_score(result: Score, agree: list[tuple[str, int, float, float | None]]) -> str:
    head = ["| | bewertet | richtig | falsch | fehlend | Präzision | Trefferquote | F1 |",
            "|---|---|---|---|---|---|---|---|"]
    lines = ["# Goldstandard RI XIII – Auswertung (#40)", ""]
    if agree:
        lines += ["## Übereinstimmung", "", "| Personen | Urteile | gleich | Cohens κ |", "|---|---|---|---|"]
        for label, n, obs, kappa in agree:
            lines.append(f"| {label} | {n} | {_pct(obs)} | {'–' if kappa is None else f'{kappa:.2f}'} |")
        lines.append("")
    lines += ["## Je Heft", ""] + head
    for heft in sorted(result.je_heft, key=lambda h: int(h) if h.isdigit() else 999):
        lines.append(_row(f"H. {heft}", result.je_heft[heft]))
    lines.append(_row("**gesamt**", result.gesamt))
    lines += ["", "## Je Rechtsakt und Rolle", ""] + head
    for (art, kat) in sorted(result.je_kategorie):
        lines.append(_row(f"{art}: {kat}", result.je_kategorie[(art, kat)]))
    lines.append("")
    return "\n".join(lines)
