"""Unscharfe Suche über die Volltextindizes `regesta_text_de` und `entity_label_de` (#160, MCP-062, MCP-063).

Die exakte Suche der Tools bleibt `CONTAINS`: Sie findet auch Wortteile in Komposita
(„steuer“ in „Stadtsteuer“), die eine Lucene-Suche nach Wortanfängen verlöre. Der Index
mit dem Analyzer `german` (Umlautfaltung, Stammformen) ergänzt sie um Schreibvarianten:
„Nurenberg“ findet Nürnberg, „Franckfurth“ Frankfurt. Die Indizes legt `setup` an
(db/import/create-indexes.sh).

Die Eingabe wird für Lucene maskiert und geht nur als Parameter `$lucene` an Neo4j (MCP-055).
"""

from __future__ import annotations

import re
from typing import LiteralString

TEXT_INDEX = "regesta_text_de"
ENTITY_INDEX = "entity_label_de"

# Textfelder, die regesta_text_de abdeckt (Knotenlabels).
TEXT_LABELS = ("Summary", "Commentary")

MIN_LENGTH = 4  # kürzere Wörter (Kg., Bf., der) unscharf zu suchen, trifft fast alles
_SPECIAL = re.compile(r'([+\-!(){}\[\]^"~*?:\\/&|])')
_WORD = re.compile(r"\S+")

# Regesten in RI XIII, deren durchsuchte Textfelder unscharf zu $lucene passen.
TEXT_QUERY: LiteralString = """
CALL db.index.fulltext.queryNodes('regesta_text_de', $lucene) YIELD node
WHERE any(l IN labels(node) WHERE l IN $fields)
MATCH (node)-[:PART_OF]->(r:Regesta)-[:PART_OF]->(:Volume)-[:PART_OF]->(:Department {label: 'RI13'})
RETURN collect(DISTINCT r.uuid) AS uuids
"""

# Registereinträge, deren Label unscharf zu $lucene passt.
ENTITY_QUERY: LiteralString = """
CALL db.index.fulltext.queryNodes('entity_label_de', $lucene) YIELD node
WHERE node:Entity
RETURN collect(DISTINCT node.uuid) AS uuids
"""


def escape(word: str) -> str:
    """Lucene-Sonderzeichen maskieren, damit die Eingabe nur als Text gilt."""
    return _SPECIAL.sub(r"\\\1", word)


def _term(word: str) -> str | None:
    word = word.strip(".,;:!?()[]{}\"'«»„“”")
    letters = sum(c.isalnum() for c in word)
    if letters < MIN_LENGTH:
        return None
    edits = 1 if letters <= 6 else 2
    return f"{escape(word.lower())}~{edits}"


def phrase(text: str) -> str | None:
    """Alle Wörter ab 4 Zeichen unscharf und per UND verknüpft; None, wenn keines übrig bleibt."""
    terms = [t for t in (_term(w) for w in _WORD.findall(text)) if t]
    if not terms:
        return None
    return terms[0] if len(terms) == 1 else "(" + " AND ".join(terms) + ")"


def any_of(texts: list[str]) -> str | None:
    """Alternativen per ODER; None, wenn keine Alternative ein Wort ab 4 Zeichen hat."""
    parts = [p for p in (phrase(t) for t in texts) if p]
    return " OR ".join(parts) if parts else None
