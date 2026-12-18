#!/usr/bin/env bash
# Integration test for create-mcp-user.sh against a throwaway Neo4j container.
# Run from anywhere: db/import/test_create_mcp_user.sh  (needs Docker, ~1 min)
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
IMAGE=neo4j:5.26
NET="mcp-user-test-$$"
DB="$NET-db"
failures=0

cleanup() {
  docker rm -f "$DB" >/dev/null 2>&1 || true
  docker network rm "$NET" >/dev/null 2>&1 || true
}
trap cleanup EXIT

docker network create "$NET" >/dev/null
docker run -d --name "$DB" --network "$NET" -e NEO4J_AUTH=neo4j/password "$IMAGE" >/dev/null
for _ in $(seq 60); do
  docker exec "$DB" cypher-shell -u neo4j -p password "RETURN 1" >/dev/null 2>&1 && break
  sleep 2
done
docker exec "$DB" cypher-shell -u neo4j -p password "CREATE (:Regesta {identifier: 'r1'})" >/dev/null

# Runs create-mcp-user.sh like the compose 'setup' service does; prints its exit code.
run_script() { # mcp password
  local rc=0
  docker run --rm --network "$NET" -v "$HERE/create-mcp-user.sh:/create-mcp-user.sh:ro" \
    -e NEO4J_URI="neo4j://$DB:7687" -e MCP_NEO4J_PASSWORD="$1" \
    "$IMAGE" bash /create-mcp-user.sh >&2 || rc=$?
  echo "$rc"
}

# Runs a query as user mcp; prints the last line, or "error" and the first message line.
as_mcp() { # password, access mode, query
  local out
  if out=$(docker exec "$DB" cypher-shell -u mcp -p "$1" --access-mode "$2" --format plain "$3" 2>&1); then
    printf '%s\n' "$out" | tail -n 1 | tr -d '"'
  else
    echo "error $(printf '%s\n' "$out" | head -n 1)"
  fi
}

check() { # name expected actual
  if [ "$2" = "$3" ]; then echo "ok   $1"; else echo "FAIL $1: expected '$2', got '$3'"; failures=$((failures + 1)); fi
}

echo "--- first run creates the user"
check "exits 0" 0 "$(run_script geheim-1)"
check "mcp can read" r1 "$(as_mcp geheim-1 read "MATCH (r:Regesta) RETURN r.identifier")"
check "write in read mode is rejected" "error Writing in read access mode not allowed. Attempted write to neo4j" \
  "$(as_mcp geheim-1 read "CREATE (:Regesta {identifier: 'r2'})")"
check "nothing was written" 1 "$(docker exec "$DB" cypher-shell -u neo4j -p password --format plain \
  "MATCH (r:Regesta) RETURN count(r)" | tail -n 1)"

echo "--- second run is idempotent and sets a changed password"
check "exits 0" 0 "$(run_script geheim-2)"
check "new password works" r1 "$(as_mcp geheim-2 read "MATCH (r:Regesta) RETURN r.identifier")"
check "old password fails" "error The client is unauthorized due to authentication failure." \
  "$(as_mcp geheim-1 read "RETURN 1")"
check "exactly one user mcp" 1 "$(docker exec "$DB" cypher-shell -u neo4j -p password -d system --format plain \
  "SHOW USERS YIELD user WHERE user = 'mcp' RETURN count(*)" | tail -n 1)"

echo "--- invalid input"
check "empty password exits 1" 1 "$(run_script "")"
check "quote in password exits 1" 1 "$(run_script "a'b")"

if [ "$failures" -eq 0 ]; then echo "All checks passed."; else echo "$failures check(s) failed."; exit 1; fi
