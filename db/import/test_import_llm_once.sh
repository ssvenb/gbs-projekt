#!/usr/bin/env bash
# Integration test for import-llm-once.sh and import-llm.cyp against a throwaway
# Neo4j container, with tiny CSV fixtures instead of the real extraction.
# Run from anywhere: db/import/test_import_llm_once.sh  (needs Docker, ~2 min)
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
IMAGE=neo4j:5.26
NET="import-llm-test-$$"
DB="$NET-db"
FIXTURES="$(mktemp -d)"
LOG="$FIXTURES/last.log"
failures=0

cleanup() {
  docker rm -f "$DB" >/dev/null 2>&1 || true
  docker network rm "$NET" >/dev/null 2>&1 || true
  rm -rf "$FIXTURES"
}
trap cleanup EXIT

mkdir -p "$FIXTURES/llm"
# u1 exists, u-missing does not; Y1 exists, Y-missing does not
cat >"$FIXTURES/llm/legal_acts_v2.csv" <<'EOF'
importKey,regest_uuid,act,object,year_ref,amount,evidence,evidence_field,confidence,model
llm-v2:H4:u1:A1,u1,request,"Zoll ""am Main"", Brücke",,,"ersucht, dem Johannes",Summary,0.9,test-model
llm-v2:H4:u-missing:A1,u-missing,sale,,1442,100 fl.,verkauft,Summary,0.8,test-model
EOF
cat >"$FIXTURES/llm/roles_v2.csv" <<'EOF'
importKey,regest_uuid,entity_xmlId,role,register_role,evidence,evidence_field,confidence,model
llm-v2:H4:u1:R1,u1,Y1,beneficiary,"nennung, empfaenger",dem Johannes,Summary,0.85,test-model
llm-v2:H4:u1:R2,u1,Y-missing,petitioner,,auf Bitten,Summary,0.7,test-model
llm-v2:H4:u1:R3,u1,Y-dup,affected,,betroffen,Summary,0.6,test-model
EOF
cat >"$FIXTURES/llm/legal_acts_v3.csv" <<'EOF'
importKey,regest_uuid,act,object,year_ref,amount,evidence,evidence_field,confidence,model
llm-v3:H4:u1:A1,u1,mandate,,,,befiehlt,Summary,0.9,test-model
EOF
cat >"$FIXTURES/llm/roles_v3.csv" <<'EOF'
importKey,regest_uuid,entity_xmlId,role,register_role,evidence,evidence_field,confidence,model
EOF
echo "THIS IS NOT CYPHER;" >"$FIXTURES/broken.cyp"
chmod -R a+rX "$FIXTURES"

docker network create "$NET" >/dev/null

start_db() {
  docker rm -f "$DB" >/dev/null 2>&1 || true
  docker run -d --name "$DB" --network "$NET" -e NEO4J_AUTH=neo4j/password \
    -v "$FIXTURES/llm:/import/llm:ro" "$IMAGE" >/dev/null
  for _ in $(seq 60); do
    docker exec "$DB" cypher-shell -u neo4j -p password "RETURN 1" >/dev/null 2>&1 && return 0
    sleep 2
  done
  echo "Neo4j did not start" >&2
  exit 1
}

cypher() {
  docker exec "$DB" cypher-shell -u neo4j -p password --format plain "$1" | tail -n 1 | tr -d '"'
}

seed() { # ri-import marker status
  cypher "CREATE (:Collection:Regesta {uuid: 'u1', identifier: 'r1'}),
    (:Entity:Person {uuid: 'e1'})-[:HAS_ANNOTATION]->(:Annotation {type: 'xmlId', value: 'Y1'}),
    (:Entity:Person {uuid: 'e2'})-[:HAS_ANNOTATION]->(:Annotation {type: 'xmlId', value: 'Y-dup'}),
    (:Entity:Person {uuid: 'e3'})-[:HAS_ANNOTATION]->(:Annotation {type: 'xmlId', value: 'Y-dup'}),
    (:ImportStatus {name: 'ri-import', status: '$1'})" >/dev/null
}

# Runs import-llm-once.sh like the compose 'setup' service does; prints its exit code.
run_setup() { # version, import script (default: the real one)
  local rc=0 script="${2:-}"
  local args=(--network "$NET" -v "$HERE/import-llm-once.sh:/import-llm-once.sh:ro"
    -v "$HERE/import-llm.cyp:/import-llm.cyp:ro" -v "$FIXTURES:/fixtures:ro"
    -e NEO4J_URI="neo4j://$DB:7687" -e LLM_VERSION="$1")
  [ -n "$script" ] && args+=(-e LLM_IMPORT_SCRIPT="/fixtures/$script")
  docker run --rm "${args[@]}" "$IMAGE" bash /import-llm-once.sh >"$LOG" 2>&1 || rc=$?
  cat "$LOG" >&2
  echo "$rc"
}

check() { # name expected actual
  if [ "$2" = "$3" ]; then echo "ok   $1"; else echo "FAIL $1: expected '$2', got '$3'"; failures=$((failures + 1)); fi
}

log_has() { grep -qF "$1" "$LOG" && echo yes || echo no; }
llm() { cypher "MATCH (a:Annotation {source: 'llm'}) $1"; }

echo "--- RI import not complete: refuses"
start_db
seed running
check "exits 1" 1 "$(run_setup v2)"
check "says RI import incomplete" yes "$(log_has "nicht abgeschlossen")"
check "nothing imported" 0 "$(llm "RETURN count(a)")"

echo "--- import v2: matched rows imported, unmatched rows counted"
start_db
seed complete
check "exits 0" 0 "$(run_setup v2)"
check "one legal act" 1 "$(llm "WHERE a.type = 'ri:legalAct' RETURN count(a)")"
check "legal act hangs at the Regesta" 1 "$(cypher "MATCH (:Regesta {uuid:'u1'})-[:HAS_ANNOTATION]->(a {type:'ri:legalAct'}) RETURN count(a)")"
raw_object=$(docker exec "$DB" cypher-shell -u neo4j -p password --format plain \
  "MATCH (a:Annotation {type: 'ri:legalAct', source: 'llm'}) RETURN a.object" | tail -n 1)
check "quoted field with comma and quotes" '"Zoll \"am Main\", Brücke"' "$raw_object"
check "empty field is null" TRUE "$(llm "WHERE a.type = 'ri:legalAct' RETURN a.year_ref IS NULL")"
check "confidence is a number" 0.9 "$(llm "WHERE a.type = 'ri:legalAct' RETURN a.confidence")"
check "provenance" "v2 unreviewed test-model" "$(llm "WHERE a.type = 'ri:legalAct' RETURN a.prompt_version + ' ' + a.status + ' ' + a.model")"
check "one role, entity found via xmlId" 1 "$(cypher "MATCH (:Entity {uuid:'e1'})-[:HAS_ANNOTATION]->(a {type:'ri:appearsIn'})-[:REFERS_TO]->(:Regesta {uuid:'u1'}) RETURN count(a)")"
check "register role kept" "nennung, empfaenger" "$(llm "WHERE a.importKey = 'llm-v2:H4:u1:R1' RETURN a.register_role")"
check "marker complete v2" "complete v2" "$(cypher "MATCH (m:ImportStatus {name:'llm-import'}) RETURN m.status + ' ' + m.version")"
check "counts on marker" "2 1 3 0 1 1" "$(cypher "MATCH (m:ImportStatus {name:'llm-import'}) RETURN m.legalActRows + ' ' + m.legalActsWithoutRegesta + ' ' + m.roleRows + ' ' + m.rolesWithoutRegesta + ' ' + m.rolesWithoutEntity + ' ' + m.rolesWithSeveralEntities")"
check "warns about several entities" yes "$(log_has "mehreren Entities")"
check "warns about unmatched rows" yes "$(log_has "WARNUNG")"
check "second run exits 0" 0 "$(run_setup v2)"
check "second run skips" yes "$(log_has "wird übersprungen")"
check "no duplicates" 3 "$(llm "RETURN count(a)")"

echo "--- failed import: marked failed, rerun continues without duplicates"
check "broken script exits 1" 1 "$(run_setup v3 broken.cyp)"
check "marker failed" "failed v3" "$(cypher "MATCH (m:ImportStatus {name:'llm-import'}) RETURN m.status + ' ' + m.version")"
check "v2 removed when switching" 0 "$(llm "WHERE a.prompt_version = 'v2' RETURN count(a)")"
cypher "MATCH (m:ImportStatus {name:'llm-import'}) SET m.status = 'failed', m.version = 'v2'" >/dev/null
check "rerun of failed v2 exits 0" 0 "$(run_setup v2)"
check "rerun says it continues" yes "$(log_has "wird fortgesetzt")"
check "rerun imports" 3 "$(llm "RETURN count(a)")"
check "rerun again: still no duplicates" 3 "$(cypher "MATCH (m:ImportStatus {name:'llm-import'}) SET m.status = 'running' WITH 1 AS x MATCH (a:Annotation {source:'llm'}) RETURN count(a)")"
run_setup v2 >/dev/null
check "after interrupted rerun no duplicates" 3 "$(llm "RETURN count(a)")"

echo "--- invalid version is refused"
check "quote in LLM_VERSION exits 1" 1 "$(run_setup "v2'x")"
check "says invalid version" yes "$(log_has "Ungültige LLM_VERSION")"

echo "--- new version v3 replaces v2"
check "exits 0" 0 "$(run_setup v3)"
check "v2 annotations removed" 0 "$(llm "WHERE a.prompt_version = 'v2' RETURN count(a)")"
check "v3 imported" 1 "$(llm "WHERE a.prompt_version = 'v3' RETURN count(a)")"
check "marker complete v3" "complete v3" "$(cypher "MATCH (m:ImportStatus {name:'llm-import'}) RETURN m.status + ' ' + m.version")"
check "no warning when everything matched" no "$(log_has "WARNUNG")"

if [ "$failures" -eq 0 ]; then echo "All checks passed."; else echo "$failures check(s) failed."; exit 1; fi
