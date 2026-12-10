#!/usr/bin/env bash
# Integration test for import-once.sh against a throwaway Neo4j container.
# Uses tiny fake import scripts instead of the real 30-minute RI import.
# Run from anywhere: db/import/test_import_once.sh  (needs Docker)
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
IMAGE=neo4j:5.26
NET="import-once-test-$$"
DB="$NET-db"
FIXTURES="$(mktemp -d)"
failures=0

cleanup() {
  docker rm -f "$DB" >/dev/null 2>&1 || true
  docker network rm "$NET" >/dev/null 2>&1 || true
  rm -rf "$FIXTURES"
}
trap cleanup EXIT

echo "CREATE (:Collection:Regesta {identifier: 'r1'})-[:X]->(:Content:Text {label: 't'});" >"$FIXTURES/ok.cyp"
echo "CREATE (:Collection:Regesta {identifier: 'r1'}); THIS IS NOT CYPHER;" >"$FIXTURES/broken.cyp"
chmod -R a+rX "$FIXTURES"

docker network create "$NET" >/dev/null

start_db() {
  docker rm -f "$DB" >/dev/null 2>&1 || true
  docker run -d --name "$DB" --network "$NET" -e NEO4J_AUTH=neo4j/password "$IMAGE" >/dev/null
  for _ in $(seq 60); do
    docker exec "$DB" cypher-shell -u neo4j -p password "RETURN 1" >/dev/null 2>&1 && return 0
    sleep 2
  done
  echo "Neo4j did not start" >&2
  exit 1
}

# Runs import-once.sh like the compose 'setup' service does; prints its exit code.
run_setup() {
  local rc=0
  docker run --rm --network "$NET" \
    -v "$HERE/import-once.sh:/import-once.sh:ro" -v "$FIXTURES:/fixtures:ro" \
    -e NEO4J_URI="neo4j://$DB:7687" -e IMPORT_SCRIPT="/fixtures/$1" \
    "$IMAGE" bash /import-once.sh >&2 || rc=$?
  echo "$rc"
}

cypher() {
  docker exec "$DB" cypher-shell -u neo4j -p password --format plain "$1" | tail -n 1 | tr -d '"'
}

check() { # name expected actual
  if [ "$2" = "$3" ]; then echo "ok   $1"; else echo "FAIL $1: expected '$2', got '$3'"; failures=$((failures + 1)); fi
}

echo "--- empty database: imports once, second run skips"
start_db
check "first run exits 0" 0 "$(run_setup ok.cyp)"
check "marker complete" complete "$(cypher "MATCH (m:ImportStatus {name:'ri-import'}) RETURN m.status")"
check "data imported" 1 "$(cypher "MATCH (r:Regesta) RETURN count(r)")"
check "second run exits 0" 0 "$(run_setup ok.cyp)"
check "no duplicates after second run" 1 "$(cypher "MATCH (t:Text) RETURN count(t)")"
check "still one marker" 1 "$(cypher "MATCH (m:ImportStatus) RETURN count(m)")"

echo "--- failing import: marked failed, next run refuses"
start_db
check "failing run exits non-zero" true "$([ "$(run_setup broken.cyp)" != 0 ] && echo true || echo false)"
check "marker failed" failed "$(cypher "MATCH (m:ImportStatus {name:'ri-import'}) RETURN m.status")"
check "rerun on failed import exits 1" 1 "$(run_setup ok.cyp)"
check "rerun created nothing" 1 "$(cypher "MATCH (r:Regesta) RETURN count(r)")"

echo "--- interrupted import (marker still running): next run refuses"
start_db
cypher "CREATE (:ImportStatus {name:'ri-import', status:'running'}) RETURN 1" >/dev/null
check "rerun on running import exits 1" 1 "$(run_setup ok.cyp)"
check "rerun created nothing" 0 "$(cypher "MATCH (r:Regesta) RETURN count(r)")"

echo "--- data without marker: refuses"
start_db
cypher "CREATE (:Regesta) RETURN 1" >/dev/null
check "run on unmarked data exits 1" 1 "$(run_setup ok.cyp)"
check "no marker created" 0 "$(cypher "MATCH (m:ImportStatus) RETURN count(m)")"

[ "$failures" -eq 0 ] && echo "All checks passed." || { echo "$failures check(s) failed."; exit 1; }
