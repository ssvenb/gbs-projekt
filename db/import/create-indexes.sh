#!/usr/bin/env bash
# Creates the fulltext indexes for the fuzzy search of the MCP tools (#160) and
# waits until they are online. Safe to run on every start (IF NOT EXISTS), so
# existing instances and instances loaded from the dump (#51) get them too.
#
# The RAMEN import already has fulltext indexes (summary_search, entity_search ...)
# with the analyzer 'standard-no-stop-words', which does not fold umlauts:
# 'nurenberg~' finds 43 regesta of RI XIII there, 2,124 with 'german'.
# Neo4j rejects a second fulltext index on exactly (Entity).label as equivalent,
# whatever the analyzer; entity_label_de therefore covers Entity|Person|Place|Thing|Event,
# which are the same nodes. To change an index: DROP INDEX <name>, then start setup.
#
# First build on the full database: about 1 minute (texts) and 2.5 minutes (register).
set -euo pipefail

CS=(cypher-shell -a "${NEO4J_URI:-neo4j://neo4j:7687}" -u "${NEO4J_USER:-neo4j}" -p "${NEO4J_PASSWORD:-password}")
WAIT_SECONDS="${INDEX_WAIT_SECONDS:-1800}"

fail() {
  echo "FEHLER: $*" >&2
  exit 1
}

"${CS[@]}" "CREATE FULLTEXT INDEX regesta_text_de IF NOT EXISTS
  FOR (n:Summary|Commentary) ON EACH [n.text]
  OPTIONS {indexConfig: {\`fulltext.analyzer\`: 'german'}}" \
  || fail "Volltextindex regesta_text_de konnte nicht angelegt werden."
"${CS[@]}" "CREATE FULLTEXT INDEX entity_label_de IF NOT EXISTS
  FOR (e:Entity|Person|Place|Thing|Event) ON EACH [e.label]
  OPTIONS {indexConfig: {\`fulltext.analyzer\`: 'german'}}" \
  || fail "Volltextindex entity_label_de konnte nicht angelegt werden."

"${CS[@]}" "CALL db.awaitIndex('regesta_text_de', $WAIT_SECONDS)" >/dev/null \
  || fail "Volltextindex regesta_text_de ist nach $WAIT_SECONDS s nicht bereit."
"${CS[@]}" "CALL db.awaitIndex('entity_label_de', $WAIT_SECONDS)" >/dev/null \
  || fail "Volltextindex entity_label_de ist nach $WAIT_SECONDS s nicht bereit."
echo "Volltextindizes regesta_text_de und entity_label_de sind bereit."
