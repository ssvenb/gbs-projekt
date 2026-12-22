#!/usr/bin/env bash
# Tests create-indexes.sh against a throwaway Neo4j with a few nodes.
# Run from anywhere: db/import/test_create_indexes.sh  (needs Docker, about 2 minutes)
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
IMAGE=neo4j:5.26
NAME="index-test-$$"
failures=0

host() { # path for docker (Git Bash on Windows needs a Windows path)
  if command -v cygpath >/dev/null; then cygpath -m "$1"; else printf '%s' "$1"; fi
}
export MSYS_NO_PATHCONV=1
trap 'docker rm -f "$NAME" >/dev/null 2>&1 || true' EXIT

check() { # name expected actual
  if [ "$2" = "$3" ]; then echo "ok   $1"; else echo "FAIL $1: expected '$2', got '$3'"; failures=$((failures + 1)); fi
}
q() { docker exec "$NAME" cypher-shell -u neo4j -p password --format plain "$1" | tail -n 1 | tr -d '"'; }
run_script() { # prints the exit code, output in $LOG
  local rc=0
  docker exec -e NEO4J_URI=neo4j://localhost:7687 "$NAME" bash /tmp/create-indexes.sh >"$LOG" 2>&1 || rc=$?
  cat "$LOG" >&2
  echo "$rc"
}
LOG="$(mktemp)"

docker run -d --name "$NAME" -e NEO4J_AUTH=neo4j/password "$IMAGE" >/dev/null
timeout 300 bash -c "until docker exec $NAME cypher-shell -u neo4j -p password 'RETURN 1' >/dev/null 2>&1; do sleep 2; done" \
  || { docker logs --tail 20 "$NAME" >&2; echo "FAIL neo4j did not start"; exit 1; }
docker cp "$(host "$HERE/create-indexes.sh")" "$NAME:/tmp/create-indexes.sh" >/dev/null

# like RAMEN: an existing fulltext index on Entity.label with another analyzer
q "CREATE FULLTEXT INDEX entity_search FOR (e:Entity) ON EACH [e.label]" >/dev/null
q "CREATE (:Content:Text:Summary {text: 'Kg. F. quittiert der Stadt Nürnberg die Stadtsteuer.'}),
          (:Content:Text:Commentary {text: 'Zur Datierung vgl. Franckfurt.'}),
          (:Entity:Place {label: 'Nürnberg (Bayern), Reichsstadt'}),
          (:Entity:Person {label: 'Ungnad, Johann'})" >/dev/null

echo "--- first run: indexes created and online"
check "exits 0" 0 "$(run_script)"
check "says they are ready" yes "$(grep -q "sind bereit" "$LOG" && echo yes || echo no)"
check "regesta_text_de online, analyzer german" "ONLINE german" \
  "$(q "SHOW INDEXES YIELD name, state, options WHERE name = 'regesta_text_de' RETURN state + ' ' + options.indexConfig['fulltext.analyzer']")"
check "entity_label_de online next to entity_search" "ONLINE" \
  "$(q "SHOW INDEXES YIELD name, state WHERE name = 'entity_label_de' RETURN state")"
check "fuzzy text search folds umlauts (nurenberg~)" 1 \
  "$(q "CALL db.index.fulltext.queryNodes('regesta_text_de', 'nurenberg~') YIELD node RETURN count(node)")"
check "commentary is indexed too (frankfurt~)" 1 \
  "$(q "CALL db.index.fulltext.queryNodes('regesta_text_de', 'frankfurt~') YIELD node RETURN count(node)")"
check "fuzzy register search (ungnat~)" "Ungnad, Johann" \
  "$(q "CALL db.index.fulltext.queryNodes('entity_label_de', 'ungnat~') YIELD node RETURN node.label")"

echo "--- second run: nothing to do, no error"
check "exits 0" 0 "$(run_script)"
check "still two indexes of ours" 2 \
  "$(q "SHOW INDEXES YIELD name WHERE name IN ['regesta_text_de', 'entity_label_de'] RETURN count(*)")"

echo "--- login fails: error"
rc=0
docker exec -e NEO4J_URI=neo4j://localhost:7687 -e NEO4J_PASSWORD=wrong "$NAME" bash /tmp/create-indexes.sh >"$LOG" 2>&1 || rc=$?
check "exits 1" 1 "$rc"
check "error names the index" yes "$(grep -q "regesta_text_de konnte nicht angelegt" "$LOG" && echo yes || echo no)"

rm -f "$LOG"
[ "$failures" -eq 0 ] && echo "All checks passed." || { echo "$failures check(s) failed."; exit 1; }
