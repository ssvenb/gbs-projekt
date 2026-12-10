#!/usr/bin/env bash
# Integration test for import-once.sh against a throwaway Neo4j container.
# Uses tiny fake import scripts instead of the real 30-minute RI import.
# Run from anywhere: db/import/test_import_once.sh  (needs Docker, ~2 min)
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
IMAGE=neo4j:5.26
NET="import-once-test-$$"
DB="$NET-db"
FIXTURES="$(mktemp -d)"
LOG="$FIXTURES/last.log"
failures=0

cleanup() {
  docker rm -f "$DB" "$NET-setup" "$NET-a" "$NET-b" >/dev/null 2>&1 || true
  docker network rm "$NET" >/dev/null 2>&1 || true
  rm -rf "$FIXTURES"
}
trap cleanup EXIT

mkdir -p "$FIXTURES/fake-bin" "$FIXTURES/nofetch"
echo "CREATE (:Collection:Regesta {identifier: 'r1'})-[:X]->(:Content:Text {label: 't'});" >"$FIXTURES/ok.cyp"
echo "CREATE (:Collection:Regesta {identifier: 'r1'}); THIS IS NOT CYPHER;" >"$FIXTURES/broken.cyp"
# First statement commits, the second one runs long enough to stop the container meanwhile.
cat >"$FIXTURES/slow.cyp" <<'EOF'
CREATE (:Collection:Regesta {identifier: 'r1'});
UNWIND range(1, 2000000000) AS x WITH x WHERE x < 0 RETURN count(x);
EOF
# Slow but successful import, used for two setups running at the same time.
cat >"$FIXTURES/ok-slow.cyp" <<'EOF'
UNWIND range(1, 30000000) AS x WITH x WHERE x < 0 RETURN count(x);
CREATE (:Collection:Regesta {identifier: 'r1'})-[:X]->(:Content:Text {label: 't'});
EOF
# fetch-import-script.sh failed: no setup.cyp, only its error file
echo "Download des Importskripts fehlgeschlagen: https://example.invalid/x.cyp" >"$FIXTURES/nofetch/fetch-error.txt"
# cypher-shell that fails the "is the database empty?" query, like a lost connection would
cat >"$FIXTURES/fake-bin/cypher-shell" <<'EOF'
#!/bin/sh
case "$*" in *"count(n) > 0"*) echo "Connection refused (fake)" >&2; exit 1 ;; esac
exec /var/lib/neo4j/bin/cypher-shell "$@"
EOF
chmod -R a+rX "$FIXTURES"
chmod a+x "$FIXTURES/fake-bin/cypher-shell"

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

setup_args() { # import script (relative to fixtures), extra docker args...
  local script="$1"; shift
  echo --network "$NET" -v "$HERE/import-once.sh:/import-once.sh:ro" -v "$FIXTURES:/fixtures:ro" \
    -e NEO4J_URI="neo4j://$DB:7687" -e IMPORT_SCRIPT="/fixtures/$script" "$@"
}

# Runs import-once.sh like the compose 'setup' service does; prints its exit code.
# Its output goes to $LOG (and to stderr).
run_setup() { # import script, extra docker args...
  local rc=0
  # shellcheck disable=SC2046
  docker run --rm $(setup_args "$@") "$IMAGE" bash /import-once.sh >"$LOG" 2>&1 || rc=$?
  cat "$LOG" >&2
  echo "$rc"
}

cypher() {
  docker exec "$DB" cypher-shell -u neo4j -p password --format plain "$1" | tail -n 1 | tr -d '"'
}

wait_for_marker() { # status
  for _ in $(seq 60); do
    [ "$(cypher "OPTIONAL MATCH (m:ImportStatus) RETURN coalesce(m.status, 'none')")" = "$1" ] && return 0
    sleep 1
  done
  echo "marker never reached '$1'" >&2
  return 1
}

check() { # name expected actual
  if [ "$2" = "$3" ]; then echo "ok   $1"; else echo "FAIL $1: expected '$2', got '$3'"; failures=$((failures + 1)); fi
}

log_has() { grep -qF "$1" "$LOG" && echo yes || echo no; }

echo "--- empty database: imports once, second run skips"
start_db
check "first run exits 0" 0 "$(run_setup ok.cyp)"
check "marker complete" complete "$(cypher "MATCH (m:ImportStatus {name:'ri-import'}) RETURN m.status")"
check "data imported" 1 "$(cypher "MATCH (r:Regesta) RETURN count(r)")"
check "second run exits 0" 0 "$(run_setup ok.cyp)"
check "second run says it skips" yes "$(log_has "wird übersprungen")"
check "no duplicates after second run" 1 "$(cypher "MATCH (t:Text) RETURN count(t)")"
check "still one marker" 1 "$(cypher "MATCH (m:ImportStatus) RETURN count(m)")"
check "complete database skips even without import script" 0 "$(run_setup nofetch/setup.cyp)"

echo "--- failing import: marked failed, next run refuses"
start_db
check "failing run exits non-zero" true "$([ "$(run_setup broken.cyp)" != 0 ] && echo true || echo false)"
check "marker failed" failed "$(cypher "MATCH (m:ImportStatus {name:'ri-import'}) RETURN m.status")"
check "rerun on failed import exits 1" 1 "$(run_setup ok.cyp)"
check "rerun says incomplete" yes "$(log_has "unvollständig")"
check "rerun created nothing" 1 "$(cypher "MATCH (r:Regesta) RETURN count(r)")"

echo "--- setup container stopped during the import: next run refuses"
start_db
# shellcheck disable=SC2046
docker run -d --name "$NET-setup" $(setup_args slow.cyp) "$IMAGE" bash /import-once.sh >/dev/null
wait_for_marker running
check "first statement of the import committed" 1 "$(cypher "MATCH (r:Regesta) RETURN count(r)")"
docker stop -t 1 "$NET-setup" >/dev/null
check "marker stays running" running "$(cypher "MATCH (m:ImportStatus {name:'ri-import'}) RETURN m.status")"
check "rerun after stop exits 1" 1 "$(run_setup ok.cyp)"
check "rerun says incomplete" yes "$(log_has "unvollständig")"
check "rerun created nothing" 1 "$(cypher "MATCH (r:Regesta) RETURN count(r)")"

echo "--- data without marker: refuses"
start_db
cypher "CREATE (:Regesta) RETURN 1" >/dev/null
check "run on unmarked data exits 1" 1 "$(run_setup ok.cyp)"
check "no marker created" 0 "$(cypher "MATCH (m:ImportStatus) RETURN count(m)")"

echo "--- 'is the database empty?' query fails: aborts instead of importing"
cypher "MATCH (n) DETACH DELETE n RETURN 1" >/dev/null
cypher "CREATE (:Regesta) RETURN 1" >/dev/null
check "run with failing query exits 1" 1 "$(run_setup ok.cyp -v "$FIXTURES/fake-bin:/fake-bin:ro" -e PATH=/fake-bin:/var/lib/neo4j/bin:/opt/java/openjdk/bin:/usr/bin:/bin)"
check "nothing imported" 1 "$(cypher "MATCH (r:Regesta) RETURN count(r)")"
check "no marker created" 0 "$(cypher "MATCH (m:ImportStatus) RETURN count(m)")"

echo "--- empty database, import script could not be fetched: refuses with the fetch error"
start_db
check "run without import script exits 1" 1 "$(run_setup nofetch/setup.cyp)"
check "reports the fetch error" yes "$(log_has "Download des Importskripts fehlgeschlagen")"
check "no marker created" 0 "$(cypher "MATCH (m:ImportStatus) RETURN count(m)")"

echo "--- two setups at the same time: only one imports"
start_db
# shellcheck disable=SC2046
docker run -d --name "$NET-a" $(setup_args ok-slow.cyp) "$IMAGE" bash /import-once.sh >/dev/null
# shellcheck disable=SC2046
docker run -d --name "$NET-b" $(setup_args ok-slow.cyp) "$IMAGE" bash /import-once.sh >/dev/null
rc_a=$(docker wait "$NET-a"); rc_b=$(docker wait "$NET-b")
check "exactly one run succeeded" 1 "$(( (rc_a == 0) + (rc_b == 0) ))"
check "imported once" 1 "$(cypher "MATCH (r:Regesta) RETURN count(r)")"
check "one marker, complete" "1 complete" "$(cypher "MATCH (m:ImportStatus) RETURN count(m) + ' ' + collect(m.status)[0]")"

[ "$failures" -eq 0 ] && echo "All checks passed." || { echo "$failures check(s) failed."; exit 1; }
