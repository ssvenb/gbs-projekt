"""Tabellen zum Vokabular für VOKABULAR.md: Bedeutung aus der JSON-Datei, Anzahl aus den Import-CSVs."""

from __future__ import annotations

import csv
from collections import Counter
from pathlib import Path

from extraction.model import Vocab

START = "<!-- vocab-doc:start (erzeugt mit `extraction vocab-doc --update VOKABULAR.md`, nicht von Hand ändern) -->"
END = "<!-- vocab-doc:end -->"
REGISTER_COLUMNS = ("empfaenger", "nennung")
FIELDS = ("object", "year_ref", "amount")


def _heft(import_key: str) -> str:
    # llm-v2:H4:<uuid>:A1 -> H4
    parts = import_key.split(":")
    return parts[1] if len(parts) > 1 else ""


def _rows(path: Path):
    with open(path, encoding="utf-8", newline="") as f:
        yield from csv.DictReader(f)


def count_import(acts_csv: Path, roles_csv: Path) -> dict[str, Counter]:
    """Rechtsakte und Rollen zählen, gesamt und für Heft 4, dazu Rolle gegen Register-Rolle."""
    counts = {k: Counter() for k in ("acts", "acts_h4", "roles", "roles_h4", "register")}
    for row in _rows(acts_csv):
        counts["acts"][row["act"]] += 1
        if _heft(row["importKey"]) == "H4":
            counts["acts_h4"][row["act"]] += 1
    for row in _rows(roles_csv):
        role = row["role"]
        counts["roles"][role] += 1
        if _heft(row["importKey"]) == "H4":
            counts["roles_h4"][role] += 1
        register = [r.strip() for r in row["register_role"].split(",") if r.strip()] or ["–"]
        for r in register:
            counts["register"][(role, r)] += 1
    return counts


def _cell(text: str) -> str:
    return text.replace("|", "\\|")


def _n(value: int) -> str:
    return f"{value:,}".replace(",", ".")


def render_markdown(vocab: Vocab, counts: dict[str, Counter], stand: str) -> str:
    acts, acts_h4 = counts["acts"], counts["acts_h4"]
    roles, roles_h4 = counts["roles"], counts["roles_h4"]
    lines = [
        f"Anzahl in der importierten Ergänzung (`db/import/llm/*_v2.csv`, Stand {stand}).",
        "",
        f"**Rechtsakte** ({len(vocab.acts)}, Schlüssel `act`)",
        "",
        "| `act` | Bedeutung | Zusatzfelder | RI XIII | Heft 4 |",
        "|---|---|---|---|---|",
    ]
    for act, meaning in vocab.acts.items():
        fields = [f"`{f}`" for f in FIELDS if act in vocab.act_fields.get(f, [])]
        lines.append(f"| `{act}` | {_cell(meaning)} | {', '.join(fields) or '–'} | {_n(acts[act])} | {_n(acts_h4[act])} |")
    lines.append(f"| **Summe** | | | **{_n(sum(acts.values()))}** | **{_n(sum(acts_h4.values()))}** |")
    lines += [
        "",
        f"**Rollen** ({len(vocab.roles)}, Schlüssel `role`; „nur Personen“ = `person_only_roles`)",
        "",
        "| `role` | Bedeutung | nur Personen | RI XIII | Heft 4 |",
        "|---|---|---|---|---|",
    ]
    for role, meaning in vocab.roles.items():
        only = "ja" if role in vocab.person_only_roles else "nein"
        lines.append(f"| `{role}` | {_cell(meaning)} | {only} | {_n(roles[role])} | {_n(roles_h4[role])} |")
    lines.append(f"| **Summe** | | | **{_n(sum(roles.values()))}** | **{_n(sum(roles_h4.values()))}** |")

    register = counts["register"]
    lines += [
        "",
        "**Rolle der Ergänzung gegen die Register-Rolle** (RI XIII; hat ein Eintrag mehrere Register-Rollen, zählt jede)",
        "",
        "| `role` | " + " | ".join(f"`{c}`" for c in REGISTER_COLUMNS) + " | andere | ohne |",
        "|---|" + "---|" * (len(REGISTER_COLUMNS) + 2),
    ]
    for role in vocab.roles:
        own = {r: n for (ro, r), n in register.items() if ro == role}
        cols = [own.get(c, 0) for c in REGISTER_COLUMNS]
        other = sum(n for r, n in own.items() if r not in REGISTER_COLUMNS and r != "–")
        cols += [other, own.get("–", 0)]
        lines.append(f"| `{role}` | " + " | ".join(_n(c) for c in cols) + " |")
    return "\n".join(lines)


def replace_section(document: str, generated: str) -> str:
    """Den Teil zwischen START und END durch den erzeugten Text ersetzen."""
    start, end = document.find(START), document.find(END)
    if start < 0 or end < start:
        raise ValueError("Markierungen für vocab-doc fehlen")
    head = document[: start + len(START)]
    return f"{head}\n{generated}\n{document[end:]}"
