#!/usr/bin/env bash
# Runs the RI import script exactly once per database.
#
# The import's state is kept in a marker node (:ImportStatus {name: 'ri-import'})
# with status 'running', 'failed' or 'complete':
#   complete        -> skip the import, exit 0 (nothing is created)
#   running/failed  -> earlier import did not finish, exit 1 (nothing is created)
#   no marker, but data in the database -> unknown state, exit 1
#   empty database  -> run the import, set the marker to 'complete' on success
# Any failing query aborts (exit 1) instead of importing.
#
# The import script comes from fetch-import-script.sh. If that failed, there is
# no script but a fetch-error.txt next to it; this only matters for an empty
# database, a complete one is skipped without it.
#
# For a deliberate reimport, back up and move the data folder out of the
# repository first (see CONTRIBUTING.md).
set -euo pipefail

IMPORT_SCRIPT="${IMPORT_SCRIPT:-/scripts/setup.cyp}"
FETCH_ERROR="$(dirname "$IMPORT_SCRIPT")/fetch-error.txt"
CS=(cypher-shell -a "${NEO4J_URI:-neo4j://neo4j:7687}" -u "${NEO4J_USER:-neo4j}" -p "${NEO4J_PASSWORD:-password}")
REIMPORT_HINT="Daten zuerst sichern und den Zustand prüfen. Ein bewusster Neuimport in ein leeres Verzeichnis ist in CONTRIBUTING.md beschrieben."

fail() {
  echo "FEHLER: $*" >&2
  exit 1
}

# Runs a query and prints the single value it returns, without quotes.
# Exits the script if the query fails. Call it as var=$(query ...) || exit 1,
# so the failure is not lost in a test or a pipeline.
query() {
  local out
  out=$("${CS[@]}" --format plain "$1") || fail "Abfrage fehlgeschlagen, es wird nichts importiert: $1"
  printf '%s\n' "$out" | tail -n 1 | tr -d '"'
}

status=$(query "OPTIONAL MATCH (m:ImportStatus {name: 'ri-import'}) RETURN coalesce(m.status, 'none')") || exit 1

case "$status" in
  complete)
    finished=$(query "MATCH (m:ImportStatus {name: 'ri-import'}) RETURN m.finishedAt") || exit 1
    echo "Import bereits abgeschlossen ($finished), wird übersprungen."
    exit 0
    ;;
  running | failed)
    fail "Ein früherer Import ist unvollständig (Status '$status'). Es wird nichts importiert. $REIMPORT_HINT"
    ;;
  none) ;;
  *)
    fail "Unbekannter Importstatus '$status'."
    ;;
esac

has_data=$(query "MATCH (n) RETURN count(n) > 0") || exit 1
case "$has_data" in
  FALSE) ;;
  TRUE) fail "Die Datenbank enthält Daten, aber keinen Import-Marker. Ob der Import vollständig ist, ist unbekannt; es wird nichts importiert. $REIMPORT_HINT" ;;
  *) fail "Unerwartete Antwort auf 'Datenbank leer?': '$has_data'. Es wird nichts importiert." ;;
esac

if [ ! -s "$IMPORT_SCRIPT" ]; then
  [ -f "$FETCH_ERROR" ] && fail "Kein Importskript: $(cat "$FETCH_ERROR")"
  fail "Importskript $IMPORT_SCRIPT fehlt."
fi

# Claim the import atomically: the marker is only created if the database is
# still empty, in the same transaction, and the unique constraint stops a second
# setup running at the same time from creating its own marker.
query "CREATE CONSTRAINT import_status_name IF NOT EXISTS FOR (m:ImportStatus) REQUIRE m.name IS UNIQUE" >/dev/null || exit 1
claimed=$(query "MATCH (n) WITH count(n) AS c
  FOREACH (_ IN CASE WHEN c = 0 THEN [1] ELSE [] END |
    CREATE (:ImportStatus {name: 'ri-import', status: 'running', startedAt: toString(datetime())}))
  RETURN c = 0") || fail "Import-Marker konnte nicht angelegt werden (läuft ein zweites setup?)."
[ "$claimed" = TRUE ] || fail "Die Datenbank ist inzwischen nicht mehr leer (läuft ein zweites setup?). Es wird nichts importiert."

echo "Leere Datenbank: Import startet ($IMPORT_SCRIPT)."
start=$(date +%s)

if "${CS[@]}" -f "$IMPORT_SCRIPT"; then
  query "MATCH (m:ImportStatus {name: 'ri-import'}) SET m.status = 'complete', m.finishedAt = toString(datetime()) RETURN m.status" >/dev/null || exit 1
  echo "Import abgeschlossen nach $(( ($(date +%s) - start) / 60 )) min."
else
  rc=$?
  query "MATCH (m:ImportStatus {name: 'ri-import'}) SET m.status = 'failed', m.failedAt = toString(datetime()) RETURN m.status" >/dev/null || true
  fail "Import abgebrochen (Exit-Code $rc). $REIMPORT_HINT"
fi
