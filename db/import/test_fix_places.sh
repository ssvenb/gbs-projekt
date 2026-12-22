#!/usr/bin/env bash
# Integration test for fix-places.sh and fix-places.cyp (#25) against a throwaway Neo4j container,
# with a tiny seeded graph instead of the real import.
# Run from anywhere: db/import/test_fix_places.sh  (needs Docker, ~1 min)
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
IMAGE=neo4j:5.26
NET="fix-places-test-$$"
DB="$NET-db"
LOG="$(mktemp)"
failures=0

# Host path for docker -v; Git Bash on Windows needs C:/… instead of /tmp/….
host() { if command -v cygpath >/dev/null; then cygpath -m "$1"; else printf '%s' "$1"; fi; }

cleanup() {
  docker rm -f "$DB" >/dev/null 2>&1 || true
  docker network rm "$NET" >/dev/null 2>&1 || true
  rm -f "$LOG"
}
trap cleanup EXIT

docker network create "$NET" >/dev/null
docker run -d --name "$DB" --network "$NET" -e NEO4J_AUTH=neo4j/password "$IMAGE" >/dev/null
for _ in $(seq 60); do
  docker exec "$DB" cypher-shell -u neo4j -p password "RETURN 1" >/dev/null 2>&1 && break
  sleep 2
done

cypher() {
  docker exec "$DB" cypher-shell -u neo4j -p password --format plain "$1" | tail -n 1 | tr -d '"'
}

run_fix() { # extra docker args
  MSYS_NO_PATHCONV=1 docker run --rm --network "$NET" -e NEO4J_URI="neo4j://$DB:7687" \
    -v "$(host "$HERE/fix-places.sh"):/fix-places.sh:ro" \
    -v "$(host "$HERE/fix-places.cyp"):/fix-places.cyp:ro" \
    "$@" "$IMAGE" bash /fix-places.sh >"$LOG" 2>&1
}

check() { # name, expected, actual
  if [ "$2" = "$3" ]; then
    echo "ok   $1"
  else
    echo "FAIL $1: expected '$2', got '$3'"
    failures=$((failures + 1))
  fi
}

# graz: wrong coordinates. neu: none. neu-pf: „Neustadt“ of another department.
# baden40: two annotations, wrong place on the regest. baden85: unresolved, stays. strich: no place.
cypher "CREATE (d:Department {label: 'RI13'})<-[:PART_OF]-(v:Volume {label: '4'}),
    (o:Department {label: 'Pfalzgrafen 2'})<-[:PART_OF]-(w:Volume {label: '1'}),
    (graz:Regesta {uuid: 'graz', placeOfIssue: 'Graz', origPlaceOfIssue: 'Graz', latitude: '47.0400', longitude: '15.2600',
      latLong: '47.0400,15.2600', nLatLong: point({latitude: 47.04, longitude: 15.26})})-[:PART_OF]->(v),
    (:Regesta {uuid: 'neu', placeOfIssue: 'Neustadt'})-[:PART_OF]->(v),
    (:Regesta {uuid: 'neu-pf', placeOfIssue: 'Neustadt'})-[:PART_OF]->(w),
    (:Regesta {uuid: 'strich', placeOfIssue: '-'})-[:PART_OF]->(v),
    (:Regesta {uuid: 'unklar', placeOfIssue: 'Romund'})-[:PART_OF]->(v),
    (aargau:Place {uuid: 'p1', label: 'Baden im Aargau'}), (baden:Place {uuid: 'p2', label: 'Baden'}),
    (:Place {uuid: 'p3', label: 'Baden (Niederösterreich)'})
  WITH v, aargau, baden
  UNWIND [['baden40', '1440-10-06'], ['baden85', '1485-09-06']] AS b
  CREATE (r:Regesta {uuid: b[0], startDate: b[1], placeOfIssue: 'Baden im Aargau', origPlaceOfIssue: 'Baden',
      latLong: '47.47333,8.30592', nLatLong: point({latitude: 47.47333, longitude: 8.30592})})-[:PART_OF]->(v),
    (r)-[:HAS_ANNOTATION]->(:Annotation {type: 'ri:placeOfIssue'})-[:REFERS_TO]->(aargau),
    (r)-[:HAS_ANNOTATION]->(:Annotation {type: 'ri:placeOfIssue'})-[:REFERS_TO]->(baden)" >/dev/null

regest() { # uuid
  cypher "MATCH (r:Regesta {uuid: '$1'}) RETURN r.placeOfIssue + '|' + coalesce(r.latLong, '') + '|'
    + coalesce(toString(round(r.nLatLong.latitude, 2)), '') + '|' + coalesce(r.latLong_ri, 'none')"
}
places() { # uuid
  cypher "MATCH (:Regesta {uuid: '$1'})-[:HAS_ANNOTATION]->(:Annotation {type: 'ri:placeOfIssue'})-[:REFERS_TO]->(p:Place)
    WITH p.label AS l ORDER BY l RETURN reduce(s = '', x IN collect(l) | s + x + ';')"
}

for run in first second; do
  if run_fix; then code=0; else code=$?; cat "$LOG"; fi
  check "$run run: exit code" 0 "$code"
  check "$run run: wrong coordinates replaced, old value kept" "Graz|47.07083,15.43861|47.07|47.0400,15.2600" "$(regest graz)"
  check "$run run: missing coordinates added" "Neustadt|47.80485,16.23196|47.8|" "$(regest neu)"
  check "$run run: other department untouched" "Neustadt|||none" "$(regest neu-pf)"
  check "$run run: no place, no coordinates" "-|||none" "$(regest strich)"
  check "$run run: unresolved place untouched" "Romund|||none" "$(regest unklar)"
  check "$run run: Baden 1440 reassigned" "Baden (Niederösterreich)|48.0075,16.23444|48.01|47.47333,8.30592" "$(regest baden40)"
  check "$run run: one place annotation" "Baden (Niederösterreich);" "$(places baden40)"
  check "$run run: Baden 1485 untouched" "Baden;Baden im Aargau;" "$(places baden85)"
  check "$run run: rejected annotations kept" 2 "$(cypher "MATCH (a:Annotation {type: 'ri:placeOfIssue:rejected'}) RETURN count(a)")"
  check "$run run: counts" "3 1 1" "$(grep -oE '[0-9]+$' "$LOG" | tr '\n' ' ' | sed 's/ $//')"
done

if run_fix -e NEO4J_PASSWORD=wrong-password; then code=0; else code=$?; fi
check "wrong password: exit code" 1 "$code"
check "wrong password: message" 1 "$(grep -c 'FEHLER' "$LOG")"

if [ "$failures" -eq 0 ]; then echo "All checks passed"; else echo "$failures check(s) failed"; exit 1; fi
