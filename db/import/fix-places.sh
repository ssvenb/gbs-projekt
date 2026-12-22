#!/usr/bin/env bash
# Corrects and completes the coordinates of the places of issue in RI XIII (fix-places.cyp, #25).
# Safe to run on every start: it only touches regesta that differ from the table, so existing
# instances, fresh imports and instances loaded from the dump (#51) all get the same state.
set -euo pipefail

FIX_SCRIPT="${PLACES_FIX_SCRIPT:-/fix-places.cyp}"
CS=(cypher-shell -a "${NEO4J_URI:-neo4j://neo4j:7687}" -u "${NEO4J_USER:-neo4j}" -p "${NEO4J_PASSWORD:-password}")

fail() {
  echo "FEHLER: $*" >&2
  exit 1
}

"${CS[@]}" -f "$FIX_SCRIPT" || fail "Koordinaten der Ausstellungsorte konnten nicht berichtigt werden."

counts=$("${CS[@]}" --format plain "MATCH (:Department {label: 'RI13'})<-[:PART_OF]-(:Volume)<-[:PART_OF]-(r:Regesta)
  WHERE NOT trim(r.placeOfIssue) IN ['-', '']
  RETURN count(r.latLong_ri) + '|' + count(r.placeOfIssue_ri) + '|' + (count(r) - count(r.nLatLong))") \
  || fail "Zählung der Koordinaten fehlgeschlagen."
IFS='|' read -r fixed moved missing <<<"$(printf '%s\n' "$counts" | tail -n 1 | tr -d '"')"

echo "Ausstellungsorte in RI XIII:"
echo "  Regesten mit berichtigten oder ergänzten Koordinaten: $fixed"
echo "  Regesten mit berichtigtem Ort:                        $moved"
echo "  Regesten mit Ort, aber ohne Koordinaten:              $missing"
