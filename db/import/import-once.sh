#!/usr/bin/env bash
# Runs the RI import script exactly once per database.
#
# The import's state is kept in a marker node (:ImportStatus {name: 'ri-import'})
# with status 'running', 'failed' or 'complete':
#   complete        -> skip the import, exit 0 (nothing is created)
#   running/failed  -> earlier import did not finish, exit 1 (nothing is created)
#   no marker, but data in the database -> unknown state, exit 1
#   empty database  -> run the import, set the marker to 'complete' on success
#
# For a clean reimport, stop the stack, delete the data folder and start again
# (see CONTRIBUTING.md).
set -euo pipefail

IMPORT_SCRIPT="${IMPORT_SCRIPT:-/scripts/setup.cyp}"
CS=(cypher-shell -a "${NEO4J_URI:-neo4j://neo4j:7687}" -u "${NEO4J_USER:-neo4j}" -p "${NEO4J_PASSWORD:-password}")

# Runs a query and prints the single value it returns, without quotes.
query() {
  "${CS[@]}" --format plain "$1" | tail -n 1 | tr -d '"'
}

reimport_hint="Für einen sauberen Neuimport: 'docker compose down', den Ordner db/neo4j-data löschen, 'docker compose up -d'."

status=$(query "OPTIONAL MATCH (m:ImportStatus {name: 'ri-import'}) RETURN coalesce(m.status, 'none')")

case "$status" in
  complete)
    echo "Import bereits abgeschlossen ($(query "MATCH (m:ImportStatus {name: 'ri-import'}) RETURN m.finishedAt")), wird übersprungen."
    exit 0
    ;;
  running | failed)
    echo "FEHLER: Ein früherer Import ist unvollständig (Status '$status'). Es wird nichts importiert." >&2
    echo "$reimport_hint" >&2
    exit 1
    ;;
  none) ;;
  *)
    echo "FEHLER: Unbekannter Importstatus '$status'." >&2
    exit 1
    ;;
esac

if [ "$(query "MATCH (n) RETURN count(n) > 0")" = "TRUE" ]; then
  echo "FEHLER: Die Datenbank enthält Daten, aber keinen Import-Marker. Ob der Import vollständig ist, ist unbekannt; es wird nichts importiert." >&2
  echo "$reimport_hint" >&2
  exit 1
fi

echo "Leere Datenbank: Import startet ($IMPORT_SCRIPT)."
query "CREATE (m:ImportStatus {name: 'ri-import', status: 'running', startedAt: toString(datetime())}) RETURN m.status" >/dev/null
start=$(date +%s)

if "${CS[@]}" -f "$IMPORT_SCRIPT"; then
  query "MATCH (m:ImportStatus {name: 'ri-import'}) SET m.status = 'complete', m.finishedAt = toString(datetime()) RETURN m.status" >/dev/null
  echo "Import abgeschlossen nach $(( ($(date +%s) - start) / 60 )) min."
else
  rc=$?
  query "MATCH (m:ImportStatus {name: 'ri-import'}) SET m.status = 'failed', m.failedAt = toString(datetime()) RETURN m.status" >/dev/null || true
  echo "FEHLER: Import abgebrochen (Exit-Code $rc). $reimport_hint" >&2
  exit "$rc"
fi
