"""Gemeinsame Regeln aller Tools: Umfang RI XIII, Heft, Chmel-Dubletten, Datum, Ort, Teilbaum.

Die Cypher-Bausteine sind feste Texte. Werte des Aufrufers gehen nur als Abfrageparameter
(`$heft`, `$date_from` …) an Neo4j (MCP-055).
"""

from __future__ import annotations

import datetime as dt
import re
from typing import Any, LiteralString

from ri_mcp import chmel, db
from ri_mcp.errors import invalid

# Umfang (MCP-022, MCP-023) und Datum (MCP-025) als Bedingung auf r und v.
# Erwartet $heft, $chmel_dups, $date_from, $date_to.
SCOPE_WHERE: LiteralString = """
  ($heft IS NULL OR v.label = $heft)
  AND ($heft IS NOT NULL OR NOT r.uuid IN $chmel_dups)
  AND ($date_from IS NULL OR r.endDate >= $date_from)
  AND ($date_to IS NULL OR r.startDate <= $date_to)
  AND (($date_from IS NULL AND $date_to IS NULL)
       OR (r.startDateWrong IS NULL AND r.endDateWrong IS NULL))
"""

# Alle Regesten im Umfang, Einstieg über die Abteilung (Fallstrick I).
SCOPE: LiteralString = """
MATCH (:Department {label: 'RI13'})<-[:PART_OF]-(v:Volume)<-[:PART_OF]-(r:Regesta)
WHERE """ + SCOPE_WHERE

# Pfad von einem Regest zu Heft und Abteilung, für Abfragen, die bei einer Entity beginnen.
IN_RI13: LiteralString = "(r:Regesta)-[:PART_OF]->(v:Volume)-[:PART_OF]->(:Department {label: 'RI13'})"

# Regesten, in denen einer der Registereinträge $ents vorkommt, mit $role in dieser Rolle (MCP-031, MCP-032).
ENTITY_FILTER: LiteralString = """
  AND ($ents IS NULL OR EXISTS {
    MATCH (r)<-[:REFERS_TO]-(a:Annotation {type: 'ri:appearsIn'})<-[:HAS_ANNOTATION]-(e:Entity)
    WHERE e.uuid IN $ents AND coalesce(a.status, '') <> 'rejected' AND ($role IS NULL OR a.role = $role) })
"""

# Zusätzliche Filter, angehängt an SCOPE (MCP-035, MCP-036).
# $fields: Labels der durchsuchten Textknoten (Standard nur Summary); $any_text: kleingeschriebene
# Alternativen, von denen mindestens eine vorkommen muss; $has_fields: ohne Suchtext nur Regesten,
# die eines dieser Textfelder haben.
# $fuzzy_text / $fuzzy_any: Regest-uuids aus der unscharfen Suche (fuzzy.py), sonst null.
TEXT_FILTER: LiteralString = """
  AND ($text IS NULL OR r.uuid IN coalesce($fuzzy_text, []) OR EXISTS {
    MATCH (r)<-[:PART_OF]-(s:Content)
    WHERE any(l IN labels(s) WHERE l IN $fields) AND toLower(s.text) CONTAINS toLower($text) })
  AND ($any_text IS NULL OR r.uuid IN coalesce($fuzzy_any, []) OR EXISTS {
    MATCH (r)<-[:PART_OF]-(s:Content)
    WHERE any(l IN labels(s) WHERE l IN $fields) AND any(t IN $any_text WHERE toLower(s.text) CONTAINS t) })
  AND ($has_fields IS NULL OR EXISTS {
    MATCH (r)<-[:PART_OF]-(s:Content)
    WHERE any(l IN labels(s) WHERE l IN $has_fields) AND trim(coalesce(s.text, '')) <> '' })
"""
PLACE_FILTER: LiteralString = """
  AND ($place IS NULL OR EXISTS {
    MATCH (r)-[:HAS_ANNOTATION]->(:Annotation {type: 'ri:placeOfIssue'})-[:REFERS_TO]->(p:Place)
    WHERE toLower(p.label) = toLower($place) })
"""

# Andere normierte Ausstellungsorte in RI XIII, deren Name $stem enthält, häufigste zuerst
# (Vorschläge, wenn `place` nichts trifft).
PLACE_SUGGESTIONS: LiteralString = """
MATCH (:Department {label: 'RI13'})<-[:PART_OF]-(:Volume)<-[:PART_OF]-(r:Regesta)
      -[:HAS_ANNOTATION]->(:Annotation {type: 'ri:placeOfIssue'})-[:REFERS_TO]->(p:Place)
WHERE p.label <> '-' AND toLower(p.label) CONTAINS toLower($stem) AND toLower(p.label) <> toLower($place)
RETURN p.label AS place, count(DISTINCT r) AS regesta
ORDER BY regesta DESC, place LIMIT 10
"""

# Normierter Ausstellungsort ohne Platzhalter „-“ (MCP-027); Ausdruck auf r.
PLACE_EXPR: LiteralString = """head(COLLECT {
    MATCH (r)-[:HAS_ANNOTATION]->(:Annotation {type: 'ri:placeOfIssue'})-[:REFERS_TO]->(p:Place)
    WHERE p.label <> '-' RETURN p.label AS label ORDER BY label })"""

SUMMARY_EXPR: LiteralString = "head(COLLECT { MATCH (r)<-[:PART_OF]-(s:Summary) RETURN s.text AS text })"

# Felder eines Regest-Eintrags (MCP-008, MCP-010); Map-Ausdruck auf r.
ITEM_MAP: LiteralString = (
    """{
    uuid: r.uuid, identifier: r.identifier, exchangeIdentifier: r.exchangeIdentifier, urn: r.urn,
    url: r.url,
    date: r.date, start_date: r.startDate, end_date: r.endDate, sorting: r.sorting,
    place_original: r.origPlaceOfIssue,
    place: """
    + PLACE_EXPR
    + """,
    summary: """
    + SUMMARY_EXPR
    + """
  }"""
)

# Sortierung von Regesten (MCP-012). `sorting` ist ein Text mit führenden Nullen
# („013_000_004_000001_0000000001“), sortiert also auch als Text richtig.
ORDER_R: LiteralString = "r.startDate, r.sorting, r.identifier"

# Seite einer sortierten Liste `rs` aus Maps {r, extra}, mit Gesamtzahl (MCP-011, MCP-013).
PAGE: LiteralString = """
WITH size(rs) AS total, rs[$offset..($offset + $limit)] AS page
CALL (page) {
  UNWIND range(0, size(page) - 1) AS pos
  WITH pos, page[pos].r AS r, page[pos].extra AS extra
  RETURN collect({pos: pos, extra: extra, item: """ + ITEM_MAP + """}) AS items
}
RETURN total, items
"""

# Registereintrag und alle Einträge, die über ri:isSubOf in beliebiger Tiefe darunter stehen (MCP-031).
SUBTREE: LiteralString = """
MATCH (root:Entity {uuid: $entity_uuid})
OPTIONAL MATCH (e:Entity)
  ((:Entity)-[:HAS_ANNOTATION]->(:Annotation {type: 'ri:isSubOf'})-[:REFERS_TO]->(:Entity)){1,}
  (root)
WHERE $include_subentries
RETURN root.uuid AS root, collect(DISTINCT e.uuid) AS subs
"""

# Annotation a ist nicht abgelehnt (MCP-032).
NOT_REJECTED: LiteralString = "coalesce(a.status, '') <> 'rejected'"

_YEAR = re.compile(r"^\d{4}$")
_DAY = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def parse_date(value: str | None, parameter: str, *, end: bool) -> str | None:
    """`JJJJ` oder `JJJJ-MM-TT` als ISO-Tag; `JJJJ` ist 1.1. bzw. 31.12. (MCP-018)."""
    if value is None:
        return None
    value = value.strip()
    if _YEAR.match(value):
        return f"{value}-12-31" if end else f"{value}-01-01"
    if _DAY.match(value):
        try:
            dt.date.fromisoformat(value)
        except ValueError:
            raise invalid(parameter, f"'{value}' ist kein gültiges Datum.") from None
        return value
    raise invalid(parameter, f"'{value}' hat nicht das Format JJJJ oder JJJJ-MM-TT.")


def date_range(date_from: str | None, date_to: str | None) -> tuple[str | None, str | None]:
    start = parse_date(date_from, "date_from", end=False)
    end = parse_date(date_to, "date_to", end=True)
    if start and end and start > end:
        raise invalid("date_from", f"date_from ({start}) liegt nach date_to ({end}).")  # MCP-019
    return start, end


def none_if_blank(value: str | None) -> str | None:
    return value if value is not None and value.strip() else None


def place_stem(place: str) -> str:
    """Kern eines Ortsnamens für Vorschläge: ohne Klammerzusatz und Komma-Teil („Erfurt (Thüringen), Stadt“)."""
    return re.split(r"[(,/]", place, maxsplit=1)[0].strip() or place.strip()


async def place_suggestions(place: str | None) -> list[str]:
    """Ähnliche normierte Ausstellungsorte, wenn `place` keinen Treffer hat."""
    if place is None:
        return []
    rows = await db.aread(PLACE_SUGGESTIONS, stem=place_stem(place), place=place.strip())
    return [r["place"] for r in rows]


async def scope_params(heft: str | None, date_from: str | None, date_to: str | None) -> dict[str, Any]:
    """Abfrageparameter für SCOPE. Die Chmel-Dubletten werden nur ohne `heft` gebraucht."""
    dups = [] if heft is not None else (await chmel.duplicates()).chmel_uuids
    return {"heft": heft, "chmel_dups": dups, "date_from": date_from, "date_to": date_to}


async def subtree(entity_uuid: str, include_subentries: bool) -> list[str] | None:
    """uuids des Registereintrags und (mit `include_subentries`) seines Teilbaums; None, wenn unbekannt."""
    rows = await db.aread(SUBTREE, entity_uuid=entity_uuid, include_subentries=include_subentries)
    if not rows:
        return None
    return [rows[0]["root"], *rows[0]["subs"]]
