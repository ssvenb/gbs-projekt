#!/usr/bin/env bash
# Integration test for fix-llm-once.sh and fix-llm.cyp (#154) against a throwaway Neo4j container,
# with a tiny seeded graph instead of the real import.
# Run from anywhere: db/import/test_fix_llm_once.sh  (needs Docker, ~2 min)
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
IMAGE=neo4j:5.26
NET="fix-llm-test-$$"
DB="$NET-db"
FIXTURES="$(mktemp -d)"
LOG="$FIXTURES/last.log"
failures=0

# Host path for docker -v; Git Bash on Windows needs C:/… instead of /tmp/….
host() { if command -v cygpath >/dev/null; then cygpath -m "$1"; else printf '%s' "$1"; fi; }

cleanup() {
  docker rm -f "$DB" >/dev/null 2>&1 || true
  docker network rm "$NET" >/dev/null 2>&1 || true
  rm -rf "$FIXTURES"
}
trap cleanup EXIT

mkdir -p "$FIXTURES/llm"
for v in v2.1 v2.2; do
  cat >"$FIXTURES/llm/roles_$v.csv" <<EOF
importKey,regest_uuid,entity_xmlId,role,register_role,evidence,evidence_field,confidence,model
llm-$v:H4:u2:P1,u2,Y1,payer,empfaenger,Rat der Stadt Frankfurt,Summary,0.9,test-model
llm-$v:H4:u-missing:P1,u-missing,Y1,payer,empfaenger,Rat,Summary,0.9,test-model
EOF
done
echo "THIS IS NOT CYPHER;" >"$FIXTURES/broken.cyp"
chmod -R a+rX "$FIXTURES"

docker network create "$NET" >/dev/null

start_db() {
  docker rm -f "$DB" >/dev/null 2>&1 || true
  docker run -d --name "$DB" --network "$NET" -e NEO4J_AUTH=neo4j/password \
    -v "$(host "$FIXTURES/llm"):/import/llm:ro" "$IMAGE" >/dev/null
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

# u1: tax year 1437 in the Summary, registrator from the VersoNote, relator from the Summary.
# u2: no year in Summary or VersoNote, only in the Commentary (the model did not see it).
# u3: two tax years, both in the Summary. u4: year_ref without a year.
seed() { # llm-import marker status and version
  cypher "CREATE (u1:Collection:Regesta {uuid: 'u1'}), (u2:Collection:Regesta {uuid: 'u2'}),
      (u3:Collection:Regesta {uuid: 'u3'}), (u4:Collection:Regesta {uuid: 'u4'}),
    (:Content:Text:Summary {text: 'Kg. F. quittiert die Stadtsteuer des Jahres 1437.'})-[:PART_OF]->(u1),
    (:Content:Text:VersoNote {text: 'R. Jacobus Widerl'})-[:PART_OF]->(u1),
    (:Content:Text:Summary {text: 'K. F. quittiert dem Rat der Stadt Frankfurt die am Martinstag fällige Stadtsteuer.'})-[:PART_OF]->(u2),
    (:Content:Text:Commentary {text: 'Vgl. das Privileg von 1442.'})-[:PART_OF]->(u2),
    (:Content:Text:Summary {text: 'Kg. F. quittiert die Stadtsteuern für 1445 und 1446.'})-[:PART_OF]->(u3),
    (:Content:Text:Summary {text: 'K. F. quittiert die Stadtsteuer.'})-[:PART_OF]->(u4),
    (e1:Entity:Person {uuid: 'e1'})-[:HAS_ANNOTATION]->(:Annotation {type: 'xmlId', value: 'Y1'}),
    (e1)-[:HAS_ANNOTATION]->(:Annotation {type: 'ri:appearsIn', source: 'llm', prompt_version: 'v2', status: 'unreviewed',
      role: 'relator', evidence_field: 'Summary', importKey: 'k-relator'})-[:REFERS_TO]->(u1),
    (e1)-[:HAS_ANNOTATION]->(:Annotation {type: 'ri:appearsIn', source: 'llm', prompt_version: 'v2', status: 'unreviewed',
      role: 'registrator', evidence_field: 'VersoNote', importKey: 'k-registrator'})-[:REFERS_TO]->(u1),
    (e1)-[:HAS_ANNOTATION]->(:Annotation {type: 'ri:appearsIn', source: 'llm', prompt_version: 'v2', status: 'rejected',
      role: 'chancery', evidence_field: 'Summary', importKey: 'k-chancery-rejected'})-[:REFERS_TO]->(u1),
    (u1)-[:HAS_ANNOTATION]->(:Annotation {type: 'ri:legalAct', source: 'llm', prompt_version: 'v2', act: 'receipt',
      year_ref: '1437', importKey: 'k-year-u1'}),
    (u2)-[:HAS_ANNOTATION]->(:Annotation {type: 'ri:legalAct', source: 'llm', prompt_version: 'v2', act: 'receipt',
      year_ref: '1442', importKey: 'k-year-u2'}),
    (u2)-[:HAS_ANNOTATION]->(:Annotation {type: 'ri:legalAct', source: 'llm', prompt_version: 'v2', act: 'mandate',
      year_ref: '1442', importKey: 'k-mandate-u2'}),
    (u3)-[:HAS_ANNOTATION]->(:Annotation {type: 'ri:legalAct', source: 'llm', prompt_version: 'v2', act: 'receipt',
      year_ref: '1445, 1446', importKey: 'k-year-u3'}),
    (u4)-[:HAS_ANNOTATION]->(:Annotation {type: 'ri:legalAct', source: 'llm', prompt_version: 'v2', act: 'receipt',
      year_ref: 'letztem Martinstag', importKey: 'k-year-u4'}),
    (:ImportStatus {name: 'llm-import', status: '$1', version: '$2'})" >/dev/null
}

# Runs fix-llm-once.sh like the compose 'setup' service does; prints its exit code.
run_setup() { # fix version, fix script (default: the real one)
  local rc=0 script="${2:-}"
  local args=(--network "$NET" -v "$(host "$HERE/fix-llm-once.sh"):/fix-llm-once.sh:ro"
    -v "$(host "$HERE/fix-llm.cyp"):/fix-llm.cyp:ro" -v "$(host "$FIXTURES"):/fixtures:ro"
    -e NEO4J_URI="neo4j://$DB:7687" -e LLM_FIX_VERSION="$1")
  [ -n "$script" ] && args+=(-e LLM_FIX_SCRIPT="/fixtures/$script")
  docker run --rm "${args[@]}" "$IMAGE" bash /fix-llm-once.sh >"$LOG" 2>&1 || rc=$?
  cat "$LOG" >&2
  echo "$rc"
}

check() { # name expected actual
  if [ "$2" = "$3" ]; then echo "ok   $1"; else echo "FAIL $1: expected '$2', got '$3'"; failures=$((failures + 1)); fi
}

log_has() { grep -qF "$1" "$LOG" && echo yes || echo no; }
key() { cypher "MATCH (a:Annotation {importKey: '$1'}) RETURN $2"; }
payers() { cypher "MATCH (a:Annotation {role: 'payer'}) RETURN count(a)"; }

echo "--- LLM import not complete: nothing happens"
start_db
seed running v2
check "exits 0" 0 "$(run_setup v2.1)"
check "says not imported" yes "$(log_has "nicht vollständig importiert")"
check "relator untouched" unreviewed "$(key k-relator a.status)"
check "no marker" 0 "$(cypher "MATCH (m:ImportStatus {name: 'llm-fixes'}) RETURN count(m)")"

echo "--- apply v2.1"
start_db
seed complete v2
check "exits 0" 0 "$(run_setup v2.1)"
check "relator from Summary rejected" "rejected unreviewed kanzleirolle-ohne-kanzleivermerk v2.1" \
  "$(key k-relator "a.status + ' ' + a.status_llm + ' ' + a.fix_reason + ' ' + a.fix_version")"
check "registrator from VersoNote kept" "unreviewed true" "$(key k-registrator "a.status + ' ' + toString(a.fix_reason IS NULL)")"
check "already rejected role untouched" TRUE "$(key k-chancery-rejected "a.fix_reason IS NULL")"
check "year in Summary kept" "1437 true" "$(key k-year-u1 "a.year_ref + ' ' + toString(a.fix_reason IS NULL)")"
check "year only in Commentary cleared" "true 1442 steuerjahr-ohne-beleg" \
  "$(key k-year-u2 "toString(a.year_ref IS NULL) + ' ' + a.year_ref_llm + ' ' + a.fix_reason")"
check "only receipts" 1442 "$(key k-mandate-u2 a.year_ref)"
check "two years both in Summary kept" "1445, 1446" "$(key k-year-u3 a.year_ref)"
check "year_ref without a year cleared" "true letztem Martinstag" "$(key k-year-u4 "toString(a.year_ref IS NULL) + ' ' + a.year_ref_llm")"
check "payer imported via xmlId" 1 "$(cypher "MATCH (:Entity {uuid: 'e1'})-[:HAS_ANNOTATION]->(a {role: 'payer'})-[:REFERS_TO]->(:Regesta {uuid: 'u2'}) RETURN count(a)")"
check "payer provenance" "llm v2.1 unreviewed test-model 0.9" \
  "$(cypher "MATCH (a:Annotation {role: 'payer'}) RETURN a.source + ' ' + a.prompt_version + ' ' + a.status + ' ' + a.model + ' ' + a.confidence")"
check "marker complete" "complete v2.1 v2" "$(cypher "MATCH (m:ImportStatus {name: 'llm-fixes'}) RETURN m.status + ' ' + m.version + ' ' + m.base")"
check "counts on marker" "1 2 1" "$(cypher "MATCH (m:ImportStatus {name: 'llm-fixes'}) RETURN m.rejectedChanceryRoles + ' ' + m.clearedTaxYears + ' ' + m.addedPayers")"
check "second run skips" yes "$(run_setup v2.1 >/dev/null; log_has "wird übersprungen")"

echo "--- interrupted run continues without changing values twice"
cypher "MATCH (m:ImportStatus {name: 'llm-fixes'}) SET m.status = 'running'" >/dev/null
check "rerun exits 0" 0 "$(run_setup v2.1)"
check "rerun says it continues" yes "$(log_has "wird fortgesetzt")"
check "original status kept" unreviewed "$(key k-relator a.status_llm)"
check "original year kept" 1442 "$(key k-year-u2 a.year_ref_llm)"
check "no duplicate payer" 1 "$(payers)"

echo "--- failed run is marked"
cypher "MATCH (m:ImportStatus {name: 'llm-fixes'}) SET m.status = 'running'" >/dev/null
check "broken script exits 1" 1 "$(run_setup v2.1 broken.cyp)"
check "marker failed" failed "$(cypher "MATCH (m:ImportStatus {name: 'llm-fixes'}) RETURN m.status")"

echo "--- new version v2.2 replaces v2.1"
check "exits 0" 0 "$(run_setup v2.2)"
check "says replaced" yes "$(log_has "zurückgenommen")"
check "relator rejected by v2.2" "rejected unreviewed v2.2" "$(key k-relator "a.status + ' ' + a.status_llm + ' ' + a.fix_version")"
check "year cleared by v2.2" "true 1442 v2.2" "$(key k-year-u2 "toString(a.year_ref IS NULL) + ' ' + a.year_ref_llm + ' ' + a.fix_version")"
check "v2.1 payer removed, v2.2 payer added" "0 1" \
  "$(cypher "MATCH (a:Annotation {role: 'payer'}) RETURN count(CASE WHEN a.prompt_version = 'v2.1' THEN 1 END) + ' ' + count(CASE WHEN a.prompt_version = 'v2.2' THEN 1 END)")"
check "kept values untouched" "1437 unreviewed" "$(cypher "MATCH (y:Annotation {importKey: 'k-year-u1'}), (r:Annotation {importKey: 'k-registrator'}) RETURN y.year_ref + ' ' + r.status")"

echo "--- invalid version is refused"
check "quote in LLM_FIX_VERSION exits 1" 1 "$(run_setup "v2'x")"
check "says invalid version" yes "$(log_has "Ungültige Version")"

if [ "$failures" -eq 0 ]; then echo "All checks passed."; else echo "$failures check(s) failed."; exit 1; fi
