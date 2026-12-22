#!/usr/bin/env bash
# Loads the dump from fetch-dump.sh into an empty database folder before neo4j
# starts (#51). Runs in the neo4j image as root, like the compose service restore.
#
#   database folder has a database -> nothing to do (every later start)
#   no checked dump                 -> nothing to do, setup imports as before
#   otherwise                       -> neo4j-admin database load neo4j
#
# The dump holds the import markers (:ImportStatus), so setup skips the import
# afterwards and only adds newer LLM versions. The user mcp lives in the system
# database, which is not part of the dump; setup creates it on every start.
# If the load fails, the half-loaded store is removed and the script exits 1:
# neo4j does not start on an unknown state.
set -euo pipefail

DATA="${1:-/data}"
DIR="${2:-/dump}"
DUMP="$DIR/neo4j.dump"
OWNER="${NEO4J_OWNER:-neo4j:neo4j}"

if [ -d "$DATA/databases/neo4j" ]; then
  echo "Datenbank vorhanden, Dump wird nicht geladen."
  exit 0
fi
if [ ! -s "$DUMP" ] || [ ! -s "$DUMP.ok" ]; then
  reason="kein geprüfter Dump"
  [ -s "$DIR/fetch-error.txt" ] && reason="$(cat "$DIR/fetch-error.txt")"
  echo "Kein Dump geladen ($reason). setup importiert wie bisher."
  exit 0
fi

echo "Lade Dump in die leere Datenbank ..."
if ! neo4j-admin database load neo4j --from-path="$DIR" --overwrite-destination=false; then
  rm -rf "$DATA/databases/neo4j" "$DATA/transactions/neo4j"
  echo "FEHLER: Laden des Dumps fehlgeschlagen, die Datenbank wurde wieder entfernt." >&2
  exit 1
fi
# neo4j-admin ran as root; the server runs as the neo4j user. Docker Desktop's
# bind mounts on Windows do not allow chown and need none.
chown -R "$OWNER" "$DATA/databases/neo4j" "$DATA/transactions/neo4j" 2>/dev/null \
  || echo "Hinweis: Eigentümer nicht geändert (Bind-Mount ohne chown, z. B. Docker Desktop unter Windows)."
echo "Dump geladen. setup prüft die Marker und ergänzt neuere Versionen."
