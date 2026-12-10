#!/usr/bin/env bash
# Tests fetch-import-script.sh in the image the compose service uses, with local
# file:// fixtures instead of the real download.
# Run from anywhere: db/import/test_fetch_import_script.sh  (needs Docker)
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
IMAGE=curlimages/curl:8.11.1
WORK="$(mktemp -d)"
trap 'docker run --rm -v "$WORK:/w" alpine rm -rf /w/out >/dev/null 2>&1; rm -rf "$WORK"' EXIT
failures=0

MAIN='https://gitlab.rlp.net/adwmainz/regesta-imperii/lab/regesta-imperii-data/-/raw/main/data/regesta-csv/RI_alles.csv'
PINNED='https://gitlab.rlp.net/adwmainz/regesta-imperii/lab/regesta-imperii-data/-/raw/182ce5fc/data/regesta-csv/RI_alles.csv'
OTHER='https://gitlab.rlp.net/adwmainz/regesta-imperii/lab/regesta-imperii-data/-/raw/v2/data/regesta-csv/RI_alles.csv'
PLACES='https://gitlab.rlp.net/adwmainz/regesta-imperii/lab/regesta-imperii-data/-/raw/main/data/places/RI-Places.csv'

mkdir -p "$WORK/fixtures"
cat >"$WORK/fixtures/applies.cyp" <<CYP
:auto
LOAD CSV WITH HEADERS FROM '$MAIN' AS line FIELDTERMINATOR '\t' RETURN count(line);
  :auto  
LOAD CSV WITH HEADERS FROM '$PLACES' AS line RETURN count(line);
// again: '$MAIN'
CYP
printf "LOAD CSV FROM '%s' AS l RETURN 1;\n" "$OTHER" >"$WORK/fixtures/moved.cyp"
printf "LOAD CSV FROM '%s' AS l RETURN 1;\nLOAD CSV FROM '%s' AS l RETURN 1;\n" "$MAIN" "$OTHER" >"$WORK/fixtures/partly.cyp"
chmod -R a+rX "$WORK"

# Runs the script like the compose service does (fresh /scripts with a stale
# setup.cyp from an earlier start); prints the exit code, output in $WORK/log.
run_fetch() { # fixture file name
  local rc=0
  docker run --rm -v "$WORK:/w" alpine sh -c 'rm -rf /w/out; mkdir /w/out; echo stale > /w/out/setup.cyp; chmod -R a+rwX /w/out'
  docker run --rm --user root -v "$HERE/fetch-import-script.sh:/fetch-import-script.sh:ro" \
    -v "$WORK/fixtures:/fixtures:ro" -v "$WORK/out:/scripts" \
    -e IMPORT_SCRIPT_URL="file:///fixtures/$1" "$IMAGE" sh /fetch-import-script.sh >"$WORK/log" 2>&1 || rc=$?
  cat "$WORK/log" >&2
  echo "$rc"
}

out() { cat "$WORK/out/$1" 2>/dev/null || echo "<missing>"; }
has() { grep -qF -- "$1" "$2" 2>/dev/null && echo yes || echo no; }

check() { # name expected actual
  if [ "$2" = "$3" ]; then echo "ok   $1"; else echo "FAIL $1: expected '$2', got '$3'"; failures=$((failures + 1)); fi
}

echo "--- pin applies"
check "exits 0" 0 "$(run_fetch applies.cyp)"
check "no fetch error" "<missing>" "$(out fetch-error.txt)"
check "all RI_alles.csv references pinned" 2 "$(grep -cF "$PINNED" "$WORK/out/setup.cyp")"
check "no unpinned reference left" no "$(has "$MAIN" "$WORK/out/setup.cyp")"
check "other sources unchanged" yes "$(has "$PLACES" "$WORK/out/setup.cyp")"
check ":auto lines removed" 0 "$(grep -c ':auto' "$WORK/out/setup.cyp" || true)"
check "rest of the script kept" 5 "$(( $(wc -l <"$WORK/out/setup.cyp") + 2 ))"
check "no temporary file left" "" "$(ls "$WORK/out" | grep -v -e '^setup.cyp$' || true)"

echo "--- pin does not apply (URL changed upstream)"
check "exits 0, so neo4j still starts" 0 "$(run_fetch moved.cyp)"
check "no import script (stale one removed)" "<missing>" "$(out setup.cyp)"
check "error says the pin does not apply" yes "$(has "greift nicht" "$WORK/out/fetch-error.txt")"
check "error is in the log" yes "$(has "greift nicht" "$WORK/log")"

echo "--- pin applies only to some references"
check "exits 0" 0 "$(run_fetch partly.cyp)"
check "no import script" "<missing>" "$(out setup.cyp)"
check "error names the references" yes "$(has "nicht für alle Verweise" "$WORK/out/fetch-error.txt")"

echo "--- download fails"
check "exits 0" 0 "$(run_fetch missing.cyp)"
check "no import script" "<missing>" "$(out setup.cyp)"
check "error says the download failed" yes "$(has "Download des Importskripts fehlgeschlagen" "$WORK/out/fetch-error.txt")"
check "error does not blame the pin" no "$(has "greift nicht" "$WORK/out/fetch-error.txt")"
check "no temporary file left" "fetch-error.txt" "$(ls "$WORK/out")"

[ "$failures" -eq 0 ] && echo "All checks passed." || { echo "$failures check(s) failed."; exit 1; }
