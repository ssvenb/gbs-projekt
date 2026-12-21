#!/usr/bin/env bash
# Applies the corrections of the LLM extraction (fix-llm.cyp, #154) once per version, after the
# LLM import (import-llm-once.sh) of the base version is complete.
#
# The state is kept in a marker node (:ImportStatus {name: 'llm-fixes'}) with status 'running',
# 'failed' or 'complete', the fix version and the base version:
#   complete, same version -> skip, exit 0
#   no marker, running, failed -> (re)run: the rules and the import are idempotent
#   other version          -> undo the corrections of that version, then apply the new one
# At the end it counts the corrected annotations and stores the numbers on the marker.
set -euo pipefail

BASE="${LLM_VERSION:-v2}"
VERSION="${LLM_FIX_VERSION:-v2.1}"
FIX_SCRIPT="${LLM_FIX_SCRIPT:-/fix-llm.cyp}"
CS=(cypher-shell -a "${NEO4J_URI:-neo4j://neo4j:7687}" -u "${NEO4J_USER:-neo4j}" -p "${NEO4J_PASSWORD:-password}")

fail() {
  echo "FEHLER: $*" >&2
  exit 1
}

# Runs a query and prints the single value it returns, without quotes.
query() {
  local out
  out=$("${CS[@]}" --format plain "$1") || fail "Abfrage fehlgeschlagen: $1"
  printf '%s\n' "$out" | tail -n 1 | tr -d '"'
}

# Both versions go into Cypher strings and file names.
for v in "$BASE" "$VERSION"; do
  [[ $v =~ ^[A-Za-z0-9._-]+$ ]] || fail "Ungültige Version '$v' (erlaubt: Buchstaben, Ziffern, . _ -)."
done

llm=$(query "OPTIONAL MATCH (m:ImportStatus {name: 'llm-import'}) RETURN coalesce(m.status, 'none') + '|' + coalesce(m.version, '')") || exit 1
if [ "$llm" != "complete|$BASE" ]; then
  echo "LLM-Ergänzung $BASE nicht vollständig importiert (Stand '${llm/|/ }'), Korrekturen $VERSION werden nicht angewendet."
  exit 0
fi

state=$(query "OPTIONAL MATCH (m:ImportStatus {name: 'llm-fixes'}) RETURN coalesce(m.status, 'none') + '|' + coalesce(m.version, '')") || exit 1
status=${state%%|*}
old=${state#*|}

if [ "$status" = complete ] && [ "$old" = "$VERSION" ]; then
  finished=$(query "MATCH (m:ImportStatus {name: 'llm-fixes'}) RETURN m.finishedAt") || exit 1
  echo "Korrekturen $VERSION bereits angewendet ($finished), wird übersprungen."
  exit 0
fi

[[ -z $old || $old =~ ^[A-Za-z0-9._-]+$ ]] || fail "Ungültige Version '$old' am Marker llm-fixes."
if [ -n "$old" ] && [ "$old" != "$VERSION" ]; then
  echo "Korrekturen $old werden durch $VERSION ersetzt: $old wird zurückgenommen."
  query "MATCH (a:Annotation {fix_version: '$old', fix_reason: 'kanzleirolle-ohne-kanzleivermerk'})
    SET a.status = a.status_llm REMOVE a.status_llm, a.fix_reason, a.fix_version RETURN count(a)" >/dev/null || exit 1
  query "MATCH (a:Annotation {fix_version: '$old', fix_reason: 'steuerjahr-ohne-beleg'})
    SET a.year_ref = a.year_ref_llm REMOVE a.year_ref_llm, a.fix_reason, a.fix_version RETURN count(a)" >/dev/null || exit 1
  query "MATCH (a:Annotation {source: 'llm', prompt_version: '$old'}) CALL (a) { DETACH DELETE a } IN TRANSACTIONS OF 1000 ROWS RETURN count(*)" >/dev/null || exit 1
fi

[ "$status" = none ] || [ "$old" != "$VERSION" ] || echo "Frühere Korrektur $VERSION unvollständig (Status '$status'), wird fortgesetzt."
query "MERGE (m:ImportStatus {name: 'llm-fixes'})
  SET m.status = 'running', m.version = '$VERSION', m.base = '$BASE', m.startedAt = toString(datetime())
  REMOVE m.finishedAt, m.failedAt
  RETURN m.status" >/dev/null || exit 1

echo "Korrekturen $VERSION der LLM-Ergänzung $BASE: Start."
if ! "${CS[@]}" -P "base => '$BASE'" -P "version => '$VERSION'" -f "$FIX_SCRIPT"; then
  query "MATCH (m:ImportStatus {name: 'llm-fixes'}) SET m.status = 'failed', m.failedAt = toString(datetime()) RETURN m.status" >/dev/null || true
  fail "Korrekturen abgebrochen. Ein erneuter Start setzt sie fort."
fi

counts=$(query "MATCH (a:Annotation {fix_version: '$VERSION'})
  WITH count(CASE WHEN a.fix_reason = 'kanzleirolle-ohne-kanzleivermerk' THEN 1 END) AS roles,
       count(CASE WHEN a.fix_reason = 'steuerjahr-ohne-beleg' THEN 1 END) AS years
  OPTIONAL MATCH (p:Annotation {source: 'llm', prompt_version: '$VERSION'})
  WITH roles, years, count(p) AS payers
  RETURN roles + '|' + years + '|' + payers") || exit 1
IFS='|' read -r rejected_roles cleared_years payers <<<"$counts"

query "MATCH (m:ImportStatus {name: 'llm-fixes'})
  SET m.status = 'complete', m.finishedAt = toString(datetime()),
    m.rejectedChanceryRoles = $rejected_roles, m.clearedTaxYears = $cleared_years, m.addedPayers = $payers
  RETURN m.status" >/dev/null || exit 1

echo "Korrekturen $VERSION angewendet:"
echo "  Kanzleirollen ohne Kanzleivermerk verworfen: $rejected_roles"
echo "  Steuerjahre ohne Beleg geleert:              $cleared_years"
echo "  Zahler aus der Nachprüfung ergänzt:          $payers"
