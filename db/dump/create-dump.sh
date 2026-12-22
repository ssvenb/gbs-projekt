#!/usr/bin/env bash
# Creates a dump of the checked Neo4j instance (RI-alles, LLM extraction and its
# corrections) for the first start of other installations (#51).
#
# Run on the host from the project folder while the stack is up:
#   bash db/dump/create-dump.sh [OUT_DIR]          (default db/dump/out)
# Writes OUT_DIR/neo4j-<date>.dump and OUT_DIR/neo4j-<date>.dump.sha256.
#
# It refuses to dump unless every import marker is 'complete' and the database
# has no duplicate texts. Neo4j Community can only dump an offline database, so
# the script stops the service neo4j and starts it again afterwards (also on error).
set -euo pipefail

OUT="${1:-db/dump/out}"
STAND="${DUMP_DATE:-$(date +%Y-%m-%d)}"
NAME="neo4j-$STAND.dump"
IMAGE=neo4j:5.26
CS=(docker compose exec -T neo4j cypher-shell -u neo4j -p password --format plain)

fail() {
  echo "FEHLER: $*" >&2
  exit 1
}

value() { # query -> single value without quotes
  "${CS[@]}" "$1" | tail -n 1 | tr -d '"'
}

[ -f docker-compose.yml ] || fail "Im Projektordner aufrufen (dort liegt docker-compose.yml)."

for marker in ri-import llm-import llm-fixes; do
  status=$(value "OPTIONAL MATCH (m:ImportStatus {name: '$marker'}) RETURN coalesce(m.status, 'none')") \
    || fail "Neo4j nicht erreichbar ('docker compose up -d neo4j')."
  [ "$status" = complete ] || fail "Marker '$marker' ist '$status', nicht 'complete'. Erst 'docker compose run --rm setup'."
done
# The RAMEN import uses CREATE: a second run would create every regest again with
# the same uuid. (Two Summary nodes alone are no sign: RI VI,1 n. 736A has two in the source.)
dups=$(value "MATCH (r:Regesta) WITH r.uuid AS uuid, count(*) AS n WHERE n > 1 RETURN count(uuid)")
[ "$dups" = 0 ] || fail "$dups Regest-uuids kommen mehrfach vor (doppelter Import?). Kein Dump."
summary=$(value "MATCH (m:ImportStatus) RETURN apoc.text.join(collect(m.name + '=' + coalesce(m.version, m.status)), ', ')")

mkdir -p "$OUT"
OUT_ABS="$(cd "$OUT" && pwd)"
DATA_ABS="$(pwd)/db/neo4j-data"
if command -v cygpath >/dev/null; then # Git Bash: Docker needs Windows paths
  OUT_ABS="$(cygpath -m "$OUT_ABS")"
  DATA_ABS="$(cygpath -m "$DATA_ABS")"
fi

echo "Stoppe neo4j für den Dump ..."
docker compose stop neo4j >/dev/null
trap 'echo "Starte neo4j wieder ..."; docker compose up -d neo4j >/dev/null' EXIT

rm -f "$OUT/neo4j.dump"
MSYS_NO_PATHCONV=1 docker run --rm -v "$DATA_ABS:/data" -v "$OUT_ABS:/dumps" "$IMAGE" \
  neo4j-admin database dump neo4j --to-path=/dumps --overwrite-destination=true
mv "$OUT/neo4j.dump" "$OUT/$NAME"
(cd "$OUT" && sha256sum "$NAME" >"$NAME.sha256")

echo "Dump: $OUT/$NAME ($(du -h "$OUT/$NAME" | cut -f1)), Stand: $summary"
echo "SHA-256: $(cut -d' ' -f1 "$OUT/$NAME.sha256")"
