#!/usr/bin/env bash
# Tests restore-once.sh with a real dump: a small graph with import markers is
# dumped from a throwaway Neo4j, loaded into an empty folder like the compose
# service restore does, and then checked with import-once.sh (must skip).
# Run from anywhere: db/import/test_restore_once.sh  (needs Docker, about 3 minutes)
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
IMAGE=neo4j:5.26
WORK="$(mktemp -d)"
NAME="restore-test-$$"
failures=0

host() { # path for docker -v (Git Bash on Windows needs a Windows path)
  if command -v cygpath >/dev/null; then cygpath -m "$1"; else printf '%s' "$1"; fi
}
export MSYS_NO_PATHCONV=1
cleanup() {
  docker rm -f "$NAME" >/dev/null 2>&1 || true
  docker run --rm -v "$(host "$WORK"):/w" alpine rm -rf /w/src /w/dst /w/dump >/dev/null 2>&1 || true
  rm -rf "$WORK"
}
trap cleanup EXIT
mkdir -p "$WORK/src" "$WORK/dst" "$WORK/dump"

check() { # name expected actual
  if [ "$2" = "$3" ]; then echo "ok   $1"; else echo "FAIL $1: expected '$2', got '$3'"; failures=$((failures + 1)); fi
}
has() { grep -qF -- "$1" "$2" 2>/dev/null && echo yes || echo no; }

start_neo4j() { # data dir
  docker run -d --name "$NAME" -e NEO4J_AUTH=neo4j/password -v "$(host "$1"):/data" "$IMAGE" >/dev/null
  local deadline=$((SECONDS + 300))
  until docker exec "$NAME" cypher-shell -u neo4j -p password 'RETURN 1' >/dev/null 2>&1; do
    if [ "$SECONDS" -ge "$deadline" ]; then
      docker logs --tail 20 "$NAME" >&2
      echo "FAIL neo4j did not start" >&2
      exit 1
    fi
    sleep 2
  done
}
stop_neo4j() { docker stop -t 60 "$NAME" >/dev/null; docker rm "$NAME" >/dev/null; }  # clean shutdown, else dump refuses
q() { docker exec "$NAME" cypher-shell -u neo4j -p password --format plain "$1" | tail -n 1 | tr -d '"'; }

run_restore() { # prints the exit code, output in $WORK/log
  local rc=0
  docker run --rm -v "$(host "$HERE/restore-once.sh"):/restore-once.sh:ro" -v "$(host "$WORK/dst"):/data" \
    -v "$(host "$WORK/dump"):/dump:ro" "$IMAGE" bash /restore-once.sh /data /dump >"$WORK/log" 2>&1 || rc=$?
  cat "$WORK/log" >&2
  echo "$rc"
}

echo "--- source database with markers, dumped"
start_neo4j "$WORK/src"
q "CREATE (:Regesta {uuid: 'r1'})<-[:PART_OF]-(:Content:Text:Summary {text: 'Kg. F. quittiert'}),
          (:ImportStatus {name: 'ri-import', status: 'complete', finishedAt: '2026-12-17'}),
          (:ImportStatus {name: 'llm-import', status: 'complete', version: 'v2'})" >/dev/null
stop_neo4j
docker run --rm -v "$(host "$WORK/src"):/data" -v "$(host "$WORK/dump"):/dumps" "$IMAGE" \
  neo4j-admin database dump neo4j --to-path=/dumps >/dev/null 2>&1
check "dump written" yes "$([ -s "$WORK/dump/neo4j.dump" ] && echo yes || echo no)"

echo "--- no check file (fetch-dump failed): nothing loaded"
echo "Download fehlgeschlagen: file:///x." >"$WORK/dump/fetch-error.txt"
check "exits 0" 0 "$(run_restore)"
check "reason from fetch-dump in the log" yes "$(has "Download fehlgeschlagen" "$WORK/log")"
check "no database created" no "$([ -d "$WORK/dst/databases/neo4j" ] && echo yes || echo no)"
rm -f "$WORK/dump/fetch-error.txt"

echo "--- empty folder and checked dump: loaded"
echo checked >"$WORK/dump/neo4j.dump.ok"
check "exits 0" 0 "$(run_restore)"
check "says it loaded the dump" yes "$(has "Dump geladen" "$WORK/log")"
start_neo4j "$WORK/dst"
check "regest from the dump" 1 "$(q "MATCH (r:Regesta {uuid: 'r1'})<-[:PART_OF]-(:Summary) RETURN count(r)")"
check "markers from the dump" "complete" "$(q "MATCH (m:ImportStatus {name: 'ri-import'}) RETURN m.status")"

echo "--- setup afterwards: import-once.sh skips, no duplicate texts"
docker cp "$(host "$HERE/import-once.sh")" "$NAME:/tmp/import-once.sh" >/dev/null
rc=0
docker exec -e NEO4J_URI=neo4j://localhost:7687 -e IMPORT_SCRIPT=/tmp/missing.cyp "$NAME" \
  bash /tmp/import-once.sh >"$WORK/log" 2>&1 || rc=$?
cat "$WORK/log" >&2
check "import-once.sh exits 0" 0 "$rc"
check "import skipped" yes "$(has "übersprungen" "$WORK/log")"
check "still one Summary" 1 "$(q "MATCH (t:Summary) RETURN count(t)")"
q "CREATE (:Note {text: 'nach dem Start'})" >/dev/null
stop_neo4j

echo "--- second start: database there, dump not loaded again"
check "exits 0" 0 "$(run_restore)"
check "says the database exists" yes "$(has "Datenbank vorhanden" "$WORK/log")"
start_neo4j "$WORK/dst"
check "data written after the first start kept" 1 "$(q "MATCH (n:Note) RETURN count(n)")"
stop_neo4j

echo "--- broken dump: load fails, no half-loaded database left"
docker run --rm -v "$(host "$WORK"):/w" alpine sh -c 'rm -rf /w/dst; mkdir /w/dst; printf broken > /w/dump/neo4j.dump'
check "exits 1" 1 "$(run_restore)"
check "error in the log" yes "$(has "Laden des Dumps fehlgeschlagen" "$WORK/log")"
check "no database left" no "$([ -d "$WORK/dst/databases/neo4j" ] && echo yes || echo no)"

[ "$failures" -eq 0 ] && echo "All checks passed." || { echo "$failures check(s) failed."; exit 1; }
