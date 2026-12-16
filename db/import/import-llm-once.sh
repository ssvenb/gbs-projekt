#!/usr/bin/env bash
# Imports the checked LLM extraction (db/import/llm/*_<version>.csv) once, after
# the RI import (import-once.sh) is complete.
#
# The state is kept in a marker node (:ImportStatus {name: 'llm-import'}) with
# status 'running', 'failed' or 'complete' and the imported version:
#   complete, same version -> skip, exit 0
#   no marker, running, failed -> (re)run the import: it is idempotent (MERGE on
#                                importKey), so an interrupted import just continues
#   other version          -> remove the LLM annotations of that version, then import
#                                (removed first: if the new import fails, the old
#                                version is gone and the next start continues the new one)
# At the end it counts the CSV rows that found no Regesta or no Entity and stores
# the numbers on the marker, also roles whose xmlId matches more than one Entity.
set -euo pipefail

VERSION="${LLM_VERSION:-v2}"
IMPORT_SCRIPT="${LLM_IMPORT_SCRIPT:-/import-llm.cyp}"
CS=(cypher-shell -a "${NEO4J_URI:-neo4j://neo4j:7687}" -u "${NEO4J_USER:-neo4j}" -p "${NEO4J_PASSWORD:-password}")
ACTS="'file:///llm/legal_acts_$VERSION.csv'"
ROLES="'file:///llm/roles_$VERSION.csv'"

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

# The version goes into Cypher strings and file names.
[[ $VERSION =~ ^[A-Za-z0-9._-]+$ ]] || fail "Ungültige LLM_VERSION '$VERSION' (erlaubt: Buchstaben, Ziffern, . _ -)."

ri=$(query "OPTIONAL MATCH (m:ImportStatus {name: 'ri-import'}) RETURN coalesce(m.status, 'none')") || exit 1
[ "$ri" = complete ] || fail "Der RI-Import ist nicht abgeschlossen (Status '$ri'), die LLM-Ergänzung wird nicht importiert."

state=$(query "OPTIONAL MATCH (m:ImportStatus {name: 'llm-import'}) RETURN coalesce(m.status, 'none') + '|' + coalesce(m.version, '')") || exit 1
status=${state%%|*}
old=${state#*|}

if [ "$status" = complete ] && [ "$old" = "$VERSION" ]; then
  finished=$(query "MATCH (m:ImportStatus {name: 'llm-import'}) RETURN m.finishedAt") || exit 1
  echo "LLM-Ergänzung $VERSION bereits importiert ($finished), wird übersprungen."
  exit 0
fi

[[ -z $old || $old =~ ^[A-Za-z0-9._-]+$ ]] || fail "Ungültige Version '$old' am Marker llm-import."
if [ -n "$old" ] && [ "$old" != "$VERSION" ]; then
  echo "LLM-Ergänzung $old wird durch $VERSION ersetzt: Annotationen von $old werden entfernt."
  query "MATCH (a:Annotation {source: 'llm', prompt_version: '$old'}) CALL (a) { DETACH DELETE a } IN TRANSACTIONS OF 1000 ROWS RETURN count(*)" >/dev/null || exit 1
fi

[ "$status" = none ] || [ "$old" != "$VERSION" ] || echo "Früherer Import von $VERSION unvollständig (Status '$status'), wird fortgesetzt."
query "MERGE (m:ImportStatus {name: 'llm-import'})
  SET m.status = 'running', m.version = '$VERSION', m.startedAt = toString(datetime())
  REMOVE m.finishedAt, m.failedAt
  RETURN m.status" >/dev/null || exit 1

echo "LLM-Ergänzung $VERSION: Import startet."
start=$(date +%s)
if ! "${CS[@]}" -P "version => '$VERSION'" -f "$IMPORT_SCRIPT"; then
  query "MATCH (m:ImportStatus {name: 'llm-import'}) SET m.status = 'failed', m.failedAt = toString(datetime()) RETURN m.status" >/dev/null || true
  fail "Import der LLM-Ergänzung abgebrochen. Ein erneuter Start setzt ihn fort."
fi

# CSV rows without a matching Regesta or Entity were skipped by the import.
acts=$(query "LOAD CSV WITH HEADERS FROM $ACTS AS row
  OPTIONAL MATCH (r:Regesta {uuid: row.regest_uuid})
  WITH count(*) AS n, count(r) AS ok RETURN n + '|' + (n - ok)") || exit 1
roles=$(query "LOAD CSV WITH HEADERS FROM $ROLES AS row
  OPTIONAL MATCH (r:Regesta {uuid: row.regest_uuid})
  OPTIONAL MATCH (x:Annotation {value: row.entity_xmlId, type: 'xmlId'})<-[:HAS_ANNOTATION]-(:Entity)
  WITH row, r, count(x) AS e
  WITH count(*) AS n, sum(CASE WHEN r IS NULL THEN 1 ELSE 0 END) AS noR, sum(CASE WHEN e = 0 THEN 1 ELSE 0 END) AS noE,
    sum(CASE WHEN e > 1 THEN 1 ELSE 0 END) AS multiE
  RETURN n + '|' + noR + '|' + noE + '|' + multiE") || exit 1
IFS='|' read -r acts_n acts_no_regest <<<"$acts"
IFS='|' read -r roles_n roles_no_regest roles_no_entity roles_multi_entity <<<"$roles"

query "MATCH (m:ImportStatus {name: 'llm-import'})
  SET m.status = 'complete', m.finishedAt = toString(datetime()),
    m.legalActRows = $acts_n, m.legalActsWithoutRegesta = $acts_no_regest,
    m.roleRows = $roles_n, m.rolesWithoutRegesta = $roles_no_regest, m.rolesWithoutEntity = $roles_no_entity,
    m.rolesWithSeveralEntities = $roles_multi_entity
  RETURN m.status" >/dev/null || exit 1

echo "LLM-Ergänzung $VERSION importiert nach $(( ($(date +%s) - start) / 60 )) min:"
echo "  Rechtsakte: $acts_n Zeilen, ohne Regest $acts_no_regest"
echo "  Rollen:     $roles_n Zeilen, ohne Regest $roles_no_regest, ohne Entity $roles_no_entity, mehrere Entities $roles_multi_entity"
if [ "$acts_no_regest" != 0 ] || [ "$roles_no_regest" != 0 ] || [ "$roles_no_entity" != 0 ]; then
  echo "WARNUNG: Nicht alle Zeilen wurden zugeordnet (Datenfassung von RI_alles.csv oder Register geändert?)." >&2
fi
if [ "$roles_multi_entity" != 0 ]; then
  echo "WARNUNG: $roles_multi_entity Rollen hängen an mehreren Entities mit derselben xmlId." >&2
fi
