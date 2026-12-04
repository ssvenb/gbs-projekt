"""Chmel-Dubletten: Chmel-Regesten, die in einem Heft von RI XIII neu bearbeitet sind.

Regel (Aufgabe 2, Fallstrick 1): Als Dublette gilt nur ein Verweis auf Chmel im `Reg.:`-Teil von
`archivalHistory`. Erkannt wird er über `riregesten:`-Links und über Chmel-Nummern im Text, denn
spätere Hefte haben keine Links und bei „Chmel n. 2, 9“ ist nur die erste Nummer verlinkt.
"""

from __future__ import annotations

import html
import re
from collections import defaultdict
from typing import Any

CHMEL_VOLUME = "Chmel"
CHMEL_BANDPK = ("13000000", "13000001")  # Hauptteil und Anhang

_LINK = re.compile(r"riregesten:([^>\s]+)>")
_TAG = re.compile(r"<[^>]+>")
_WS = re.compile(r"\s+")
_REF = re.compile(r"Chmel(, Anh\.)? ?n\. ?((?:(?:CA-)?\d+[a-z]?(?:\s*,\s*)?)+)", re.IGNORECASE)
_SECTION_END = re.compile(r"\bLit\.:")
_NUM = re.compile(r"(?:CA-)?\d+[a-z]?")

HEFT_TEXT_QUERY = """
MATCH (:Department {label: 'RI13'})<-[:PART_OF]-(v:Volume)<-[:PART_OF]-(r:Regesta)
WHERE v.label <> $chmel
OPTIONAL MATCH (r)<-[:PART_OF]-(t:ArchivalHistory)
RETURN v.label AS heft, r.identifier AS identifier, r.uuid AS uuid, t.origText AS text
"""

CHMEL_QUERY = """
MATCH (c:Regesta) WHERE c.bandpk IN $bandpk
RETURN c.uuid AS uuid, c.identifier AS identifier, c.exchangeIdentifier AS exchange
"""


def reg_section(text: str) -> str:
    """Den `Reg.:`-Teil von archivalHistory (bis `Lit.:` oder zum Ende), sonst leer."""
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
    numbers = set()
    for match in _REF.finditer(plain):
        prefix = "Chmel, Anh. n. " if match.group(1) else "Chmel n. "
        numbers.update(prefix + n for n in _NUM.findall(match.group(2)))
    return links, numbers


def find_duplicates(session: Any) -> list[dict[str, str]]:
    """Paare (Chmel-Regest, Heft-Regest), bei denen das Heft-Regest im Reg.-Teil auf Chmel verweist."""
    chmel = session.run(CHMEL_QUERY, bandpk=list(CHMEL_BANDPK)).data()
    by_exchange = {c["exchange"]: c for c in chmel if c["exchange"]}
    by_identifier = {c["identifier"]: c for c in chmel}
    pairs: list[dict[str, str]] = []
    for row in session.run(HEFT_TEXT_QUERY, chmel=CHMEL_VOLUME).data():
        links, numbers = chmel_refs(row["text"] or "")
        found: dict[str, dict[str, Any]] = {}
        for x in links:
            if x in by_exchange:
                found[by_exchange[x]["uuid"]] = by_exchange[x]
        for ident in numbers:
            if ident in by_identifier:
                found[by_identifier[ident]["uuid"]] = by_identifier[ident]
        for c in found.values():
            pairs.append({
                "chmel_uuid": c["uuid"], "chmel": c["identifier"],
                "heft": row["heft"], "heft_regest": row["identifier"], "heft_uuid": row["uuid"],
            })
    return pairs


def duplicate_uuids(session: Any) -> set[str]:
    return {p["chmel_uuid"] for p in find_duplicates(session)}


def per_heft(pairs: list[dict[str, str]]) -> dict[str, int]:
    """Anzahl Heft-Regesten mit Chmel-Dublette je Heft."""
    regests: dict[str, set[str]] = defaultdict(set)
    for p in pairs:
        regests[p["heft"]].add(p["heft_uuid"])
    return {h: len(u) for h, u in regests.items()}
