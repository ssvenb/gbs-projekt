"""Chmel-Dubletten (MCP-022, MCP-038; Aufgabe 2, Fallstricke I und 1).

Ein Chmel-Regest ist Dublette, wenn ein Heft-Regest von RI XIII im `Reg.:`-Teil seiner
`archivalHistory` darauf verweist. Die Regel ist dieselbe wie in
`extraction/src/extraction/chmel.py` (Liste: `extraction/data/chmel_dubletten.csv`); ein Test
prüft, dass beide dasselbe Ergebnis liefern. Die Paare werden beim ersten Tool-Aufruf aus der
Datenbank berechnet und für die Laufzeit des Prozesses behalten.
"""

from __future__ import annotations

import html
import re
import threading
from dataclasses import dataclass, field

import anyio.to_thread

from ri_mcp import db

CHMEL_VOLUME = "Chmel"
CHMEL_BANDPK = ["13000000", "13000001"]  # Hauptteil und Anhang

_LINK = re.compile(r"riregesten:([^>\s]+)>")
_TAG = re.compile(r"<[^>]+>")
_WS = re.compile(r"\s+")
_REF = re.compile(r"Chmel(, Anh\.)? ?n\. ?((?:(?:CA-)?\d+[a-z]?(?:\s*,\s*)?)+)", re.IGNORECASE)
_SECTION_END = re.compile(r"\bLit\.:")
_NUM = re.compile(r"(?:CA-)?\d+[a-z]?")

HEFT_TEXT_QUERY = """
MATCH (:Department {label: 'RI13'})<-[:PART_OF]-(v:Volume)<-[:PART_OF]-(r:Regesta)
WHERE v.label <> $chmel
MATCH (r)<-[:PART_OF]-(t:ArchivalHistory)
WHERE t.origText CONTAINS 'Reg.:'
RETURN r.uuid AS uuid, t.origText AS text
"""

CHMEL_QUERY = """
MATCH (c:Regesta) WHERE c.bandpk IN $bandpk
RETURN c.uuid AS uuid, c.identifier AS identifier, c.exchangeIdentifier AS exchange
"""


def reg_section(text: str) -> str:
    """Der `Reg.:`-Teil von archivalHistory (bis `Lit.:` oder zum Ende), sonst leer."""
    i = text.find("Reg.:")
    if i < 0:
        return ""
    part = text[i:]
    end = _SECTION_END.search(part)
    return part[: end.start()] if end else part


def chmel_refs(text: str) -> tuple[set[str], set[str]]:
    """Verweise im Reg.-Teil: (riregesten-Links, Chmel-Identifier aus dem Text)."""
    part = reg_section(text or "")
    if not part:
        return set(), set()
    links = set(_LINK.findall(part))
    plain = _WS.sub(" ", html.unescape(_TAG.sub("", part))).replace("\xa0", " ")
    numbers: set[str] = set()
    for match in _REF.finditer(plain):
        prefix = "Chmel, Anh. n. " if match.group(1) else "Chmel n. "
        numbers.update(prefix + n for n in _NUM.findall(match.group(2)))
    return links, numbers


@dataclass
class Duplicates:
    """Paare (Heft-Regest, Chmel-Regest), jeweils als uuid."""

    pairs: set[tuple[str, str]] = field(default_factory=set)

    @property
    def chmel_uuids(self) -> list[str]:
        """Chmel-Regesten, die ohne `heft` nicht ausgewertet werden."""
        return sorted({c for _, c in self.pairs})

    def partners(self, uuid: str) -> list[str]:
        """Dubletten eines Regests, in beide Richtungen."""
        return sorted({c for h, c in self.pairs if h == uuid} | {h for h, c in self.pairs if c == uuid})


def find_pairs(heft_rows: list[dict], chmel_rows: list[dict]) -> Duplicates:
    by_exchange = {c["exchange"]: c["uuid"] for c in chmel_rows if c["exchange"]}
    by_identifier = {c["identifier"]: c["uuid"] for c in chmel_rows}
    dups = Duplicates()
    for row in heft_rows:
        links, numbers = chmel_refs(row["text"] or "")
        found = {by_exchange[x] for x in links if x in by_exchange}
        found |= {by_identifier[n] for n in numbers if n in by_identifier}
        dups.pairs.update((row["uuid"], c) for c in found)
    return dups


_cache: Duplicates | None = None
_lock = threading.Lock()


def _load() -> Duplicates:
    global _cache
    with _lock:
        if _cache is None:
            heft_rows = db.read(HEFT_TEXT_QUERY, chmel=CHMEL_VOLUME)
            chmel_rows = db.read(CHMEL_QUERY, bandpk=CHMEL_BANDPK)
            _cache = find_pairs(heft_rows, chmel_rows)
        return _cache


async def duplicates() -> Duplicates:
    return await anyio.to_thread.run_sync(_load)


def reset_cache() -> None:
    global _cache
    with _lock:
        _cache = None
