"""Regesten eines Hefts von RI XIII aus Neo4j lesen."""

from __future__ import annotations

import re
from typing import Any

from extraction.chmel import CHMEL_VOLUME, duplicate_uuids
from extraction.model import Entity, Regest

DEPARTMENT = "RI13"
TEXT_FIELDS = ("Summary", "VersoNote")
ENTITY_KINDS = ("Person", "Place", "Thing", "Event")

_DESGLEICHEN = re.compile(r"\bdesgleichen\b", re.IGNORECASE)
_FOOTNOTE = re.compile(r"\[\d+\]")
_TAG = re.compile(r"<[^>]+>")
_WS = re.compile(r"\s+")


def clean_text(text: str) -> str:
    """Fußnotenmarken ([2]) und HTML entfernen, Leerraum vereinheitlichen."""
    return _WS.sub(" ", _TAG.sub("", _FOOTNOTE.sub("", text))).strip()

HEFTE_QUERY = """
MATCH (:Department {label: $dep})<-[:PART_OF]-(v:Volume)<-[:PART_OF]-(r:Regesta)
RETURN v.label AS heft, count(r) AS regesten
ORDER BY regesten DESC
"""

REGESTEN_QUERY = """
MATCH (:Department {label: $dep})<-[:PART_OF]-(:Volume {label: $heft})<-[:PART_OF]-(r:Regesta)
OPTIONAL MATCH (r)<-[:PART_OF]-(t:Content:Text)
WHERE any(l IN labels(t) WHERE l IN $fields)
WITH r, collect({field: [l IN labels(t) WHERE l IN $fields][0], text: t.text}) AS texts
OPTIONAL MATCH (r)<-[:REFERS_TO]-(a:Annotation {type: 'ri:appearsIn'})<-[:HAS_ANNOTATION]-(e:Entity)
WHERE coalesce(a.source, 'register') <> 'llm'
WITH r, texts, e, collect(DISTINCT a.role) AS roles
WITH r, texts, collect(CASE WHEN e IS NULL THEN null ELSE {
  uuid: e.uuid, label: e.label, roles: roles,
  kind: [l IN labels(e) WHERE l IN $kinds][0]
} END) AS entities
RETURN r.uuid AS uuid, r.identifier AS identifier,
       coalesce(r.regestennummernorm, toString(r.laufendenummer)) AS nr,
       r.laufendenummer AS lfd, texts, entities
ORDER BY lfd, identifier
"""


def list_hefte(session: Any) -> list[dict[str, Any]]:
    return session.run(HEFTE_QUERY, dep=DEPARTMENT).data()


def rows_to_regests(rows: list[dict[str, Any]], heft: str) -> list[Regest]:
    """Abfrageergebnis in Regest-Objekte umwandeln; bei „desgleichen“ das vorige Regest als Kontext."""
    regests: list[Regest] = []
    previous_summary: str | None = None
    for row in rows:
        fields = {}
        for name in TEXT_FIELDS:  # feste Reihenfolge
            texts = [clean_text(t["text"]) for t in row["texts"] if t and t.get("field") == name and t.get("text")]
            texts = [t for t in texts if t]
            if texts:
                fields[name] = " ".join(texts)
        entities = sorted(
            (Entity(uuid=e["uuid"], label=e["label"] or "", kind=e["kind"] or "Entity",
                    register_roles=sorted(r for r in e["roles"] if r))
             for e in row["entities"] if e),
            key=lambda e: (e.kind, e.label),
        )
        summary = fields.get("Summary", "")
        context = previous_summary if previous_summary and _DESGLEICHEN.search(summary[:60]) else None
        regests.append(Regest(uuid=row["uuid"], identifier=row["identifier"], heft=heft, nr=str(row["nr"]),
                              fields=fields, entities=entities, context=context))
        if summary:
            previous_summary = summary
    return regests


def fetch_regests(session: Any, heft: str) -> list[Regest]:
    """Regesten eines Hefts mit Summary. Beim Chmel-Band ohne die Regesten, die in einem Heft
    neu bearbeitet sind (nur die Heftfassung wird extrahiert, siehe chmel.py)."""
    rows = session.run(REGESTEN_QUERY, dep=DEPARTMENT, heft=heft, fields=list(TEXT_FIELDS),
                       kinds=list(ENTITY_KINDS)).data()
    if not rows:
        raise ValueError(f"Heft {heft!r} nicht gefunden")
    skip = duplicate_uuids(session) if heft == CHMEL_VOLUME else set()
    return [r for r in rows_to_regests(rows, heft) if r.fields.get("Summary") and r.uuid not in skip]
