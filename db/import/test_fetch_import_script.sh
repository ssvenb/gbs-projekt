#!/usr/bin/env bash
# Tests fetch-import-script.sh in the image the compose service uses, with local
# file:// fixtures instead of the real downloads (import script and RI_alles.csv).
# Run from anywhere: db/import/test_fetch_import_script.sh  (needs Docker)
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
IMAGE=curlimages/curl:8.11.1
WORK="$(mktemp -d)"
trap 'docker run --rm -v "$WORK:/w" alpine rm -rf /w/out /w/csv >/dev/null 2>&1; rm -rf "$WORK"' EXIT
failures=0

MAIN='https://gitlab.rlp.net/adwmainz/regesta-imperii/lab/regesta-imperii-data/-/raw/main/data/regesta-csv/RI_alles.csv'
OTHER='https://gitlab.rlp.net/adwmainz/regesta-imperii/lab/regesta-imperii-data/-/raw/v2/data/regesta-csv/RI_alles.csv'
PLACES='https://gitlab.rlp.net/adwmainz/regesta-imperii/lab/regesta-imperii-data/-/raw/main/data/places/RI-Places.csv'
LOCAL_NAME='RI_alles-8ae81a60.csv'
LOCAL_URL="file:///ri/$LOCAL_NAME"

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
printf 'uid\tsummary\nA1\tfirst\nA2\tsecond\n' >"$WORK/fixtures/ri.csv"
CSV_SHA="$(sha256sum "$WORK/fixtures/ri.csv" | cut -d' ' -f1)"
chmod -R a+rX "$WORK"

# /ri-data is kept between runs like the named volume; these reset or fill it.
reset_csv() { docker run --rm -v "$WORK:/w" alpine sh -c 'rm -rf /w/csv; mkdir /w/csv; chmod a+rwX /w/csv'; }
damage_csv() { docker run --rm -v "$WORK:/w" alpine sh -c "printf 'uid\tsummary\nA1\tfir' > /w/csv/$LOCAL_NAME"; }

# Runs the script like the compose service does (fresh /scripts with a stale
# setup.cyp from an earlier start); prints the exit code, output in $WORK/log.
# Extra arguments are environment settings that override the defaults below.
run_fetch() { # fixture file name [NAME=value ...]
  local rc=0 fixture="$1" envs=() e
  shift
  for e in RI_CSV_URL=file:///fixtures/ri.csv "RI_CSV_SHA256=$CSV_SHA" RI_CSV_RETRIES=0 "$@"; do envs+=(-e "$e"); done
  docker run --rm -v "$WORK:/w" alpine sh -c 'rm -rf /w/out; mkdir /w/out; echo stale > /w/out/setup.cyp; chmod -R a+rwX /w/out'
  docker run --rm --user root -v "$HERE/fetch-import-script.sh:/fetch-import-script.sh:ro" \
    -v "$WORK/fixtures:/fixtures:ro" -v "$WORK/out:/scripts" -v "$WORK/csv:/ri-data" \
    -e IMPORT_SCRIPT_URL="file:///fixtures/$fixture" "${envs[@]}" "$IMAGE" sh /fetch-import-script.sh >"$WORK/log" 2>&1 || rc=$?
  cat "$WORK/log" >&2
  echo "$rc"
}

out() { cat "$WORK/out/$1" 2>/dev/null || echo "<missing>"; }
csv() { cat "$WORK/csv/$LOCAL_NAME" 2>/dev/null || echo "<missing>"; }
has() { grep -qF -- "$1" "$2" 2>/dev/null && echo yes || echo no; }

check() { # name expected actual
  if [ "$2" = "$3" ]; then echo "ok   $1"; else echo "FAIL $1: expected '$2', got '$3'"; failures=$((failures + 1)); fi
}

echo "--- pin applies, RI_alles.csv downloaded"
reset_csv
check "exits 0" 0 "$(run_fetch applies.cyp)"
check "no fetch error" "<missing>" "$(out fetch-error.txt)"
check "RI_alles.csv stored locally" "$(cat "$WORK/fixtures/ri.csv")" "$(csv)"
check "all RI_alles.csv references point to the local file" 2 "$(grep -cF "$LOCAL_URL" "$WORK/out/setup.cyp")"
check "no RI_alles.csv URL left" no "$(has "RI_alles.csv" "$WORK/out/setup.cyp")"
check "other sources unchanged" yes "$(has "$PLACES" "$WORK/out/setup.cyp")"
check ":auto lines removed" 0 "$(grep -c ':auto' "$WORK/out/setup.cyp" || true)"
check "rest of the script kept" 5 "$(( $(wc -l <"$WORK/out/setup.cyp") + 2 ))"
check "no temporary file left in /scripts" "" "$(ls "$WORK/out" | grep -v -e '^setup.cyp$' || true)"
check "no temporary file left in /ri-data" "$LOCAL_NAME" "$(ls "$WORK/csv")"

echo "--- RI_alles.csv already there: no download"
check "exits 0 although the URL is unreachable" 0 "$(run_fetch applies.cyp RI_CSV_URL=file:///fixtures/gone.csv)"
check "import script written" yes "$(has "$LOCAL_URL" "$WORK/out/setup.cyp")"
check "says it used the local file" yes "$(has "bereits vorhanden" "$WORK/log")"

echo "--- local RI_alles.csv damaged: downloaded again"
damage_csv
check "exits 0" 0 "$(run_fetch applies.cyp)"
check "RI_alles.csv replaced by the full file" "$(cat "$WORK/fixtures/ri.csv")" "$(csv)"
check "import script written" yes "$(has "$LOCAL_URL" "$WORK/out/setup.cyp")"

echo "--- checksum does not match"
reset_csv
check "exits 0" 0 "$(run_fetch applies.cyp RI_CSV_SHA256=0000)"
check "no import script" "<missing>" "$(out setup.cyp)"
check "error names the checksum" yes "$(has "Prüfsumme" "$WORK/out/fetch-error.txt")"
check "no file left in /ri-data" "" "$(ls "$WORK/csv")"

echo "--- RI_alles.csv download fails"
reset_csv
check "exits 0" 0 "$(run_fetch applies.cyp RI_CSV_URL=file:///fixtures/gone.csv)"
check "no import script" "<missing>" "$(out setup.cyp)"
check "error says the download failed" yes "$(has "Download von RI_alles.csv fehlgeschlagen" "$WORK/out/fetch-error.txt")"

echo "--- pin does not apply (URL changed upstream)"
reset_csv
check "exits 0, so neo4j still starts" 0 "$(run_fetch moved.cyp)"
check "no import script (stale one removed)" "<missing>" "$(out setup.cyp)"
check "error says the pin does not apply" yes "$(has "greift nicht" "$WORK/out/fetch-error.txt")"
check "error is in the log" yes "$(has "greift nicht" "$WORK/log")"
check "RI_alles.csv not downloaded" "" "$(ls "$WORK/csv")"

echo "--- pin applies only to some references"
check "exits 0" 0 "$(run_fetch partly.cyp)"
check "no import script" "<missing>" "$(out setup.cyp)"
check "error names the references" yes "$(has "nicht für alle Verweise" "$WORK/out/fetch-error.txt")"

echo "--- download of the import script fails"
check "exits 0" 0 "$(run_fetch missing.cyp)"
check "no import script" "<missing>" "$(out setup.cyp)"
check "error says the download failed" yes "$(has "Download des Importskripts fehlgeschlagen" "$WORK/out/fetch-error.txt")"
check "error does not blame the pin" no "$(has "greift nicht" "$WORK/out/fetch-error.txt")"
check "no temporary file left" "fetch-error.txt" "$(ls "$WORK/out")"

[ "$failures" -eq 0 ] && echo "All checks passed." || { echo "$failures check(s) failed."; exit 1; }
