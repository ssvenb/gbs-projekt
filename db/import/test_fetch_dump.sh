#!/usr/bin/env bash
# Tests fetch-dump.sh in the image the compose service uses, with a local
# file:// fixture instead of the release asset.
# Run from anywhere: db/import/test_fetch_dump.sh  (needs Docker, about 1 minute)
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
IMAGE=curlimages/curl:8.11.1
WORK="$(mktemp -d)"
failures=0

host() { # path for docker -v (Git Bash on Windows needs a Windows path)
  if command -v cygpath >/dev/null; then cygpath -m "$1"; else printf '%s' "$1"; fi
}
export MSYS_NO_PATHCONV=1
trap 'docker run --rm -v "$(host "$WORK"):/w" alpine rm -rf /w/dump /w/data >/dev/null 2>&1; rm -rf "$WORK"' EXIT

mkdir -p "$WORK/fixtures" "$WORK/data"
printf 'dump fixture\n%.0s' $(seq 1 200) >"$WORK/fixtures/neo4j.dump"
SHA="$(sha256sum "$WORK/fixtures/neo4j.dump" | cut -d' ' -f1)"
chmod -R a+rX "$WORK"

reset_dump() { docker run --rm -v "$(host "$WORK"):/w" alpine sh -c 'rm -rf /w/dump; mkdir /w/dump; chmod a+rwX /w/dump'; }
damage_dump() { docker run --rm -v "$(host "$WORK"):/w" alpine sh -c 'printf "dump fix" > /w/dump/neo4j.dump; rm -f /w/dump/neo4j.dump.ok'; }

# Runs the script like the compose service; prints the exit code, output in $WORK/log.
run_fetch() { # [NAME=value ...] overriding the defaults
  local rc=0 envs=() e
  for e in DUMP_URL=file:///fixtures/neo4j.dump "DUMP_SHA256=$SHA" DUMP_RETRIES=0 "$@"; do envs+=(-e "$e"); done
  docker run --rm --user root -v "$(host "$HERE/fetch-dump.sh"):/fetch-dump.sh:ro" \
    -v "$(host "$WORK/fixtures"):/fixtures:ro" -v "$(host "$WORK/data"):/data:ro" -v "$(host "$WORK/dump"):/dump" \
    "${envs[@]}" "$IMAGE" sh /fetch-dump.sh /data /dump >"$WORK/log" 2>&1 || rc=$?
  cat "$WORK/log" >&2
  echo "$rc"
}

file() { cat "$WORK/dump/$1" 2>/dev/null || echo "<missing>"; }
has() { grep -qF -- "$1" "$2" 2>/dev/null && echo yes || echo no; }

check() { # name expected actual
  if [ "$2" = "$3" ]; then echo "ok   $1"; else echo "FAIL $1: expected '$2', got '$3'"; failures=$((failures + 1)); fi
}

echo "--- empty database folder: dump downloaded and checked"
reset_dump
check "exits 0" 0 "$(run_fetch)"
check "dump stored" "$(cat "$WORK/fixtures/neo4j.dump")" "$(file neo4j.dump)"
check "checked checksum recorded" "$SHA" "$(file neo4j.dump.ok)"
check "no error" "<missing>" "$(file fetch-error.txt)"
check "no temporary file left" "neo4j.dump neo4j.dump.ok" "$(ls "$WORK/dump" | xargs)"

echo "--- dump already there: no download"
check "exits 0 although the URL is unreachable" 0 "$(run_fetch DUMP_URL=file:///fixtures/gone.dump)"
check "says it reused the dump" yes "$(has "kein Download" "$WORK/log")"
check "dump kept" "$(cat "$WORK/fixtures/neo4j.dump")" "$(file neo4j.dump)"

echo "--- dump there without check file (earlier start broke off after the move)"
docker run --rm -v "$(host "$WORK"):/w" alpine rm -f /w/dump/neo4j.dump.ok
check "exits 0 although the URL is unreachable" 0 "$(run_fetch DUMP_URL=file:///fixtures/gone.dump)"
check "checksum checked again and recorded" "$SHA" "$(file neo4j.dump.ok)"

echo "--- dump damaged: downloaded again"
damage_dump
check "exits 0" 0 "$(run_fetch)"
check "dump replaced by the full file" "$(cat "$WORK/fixtures/neo4j.dump")" "$(file neo4j.dump)"
check "checked checksum recorded" "$SHA" "$(file neo4j.dump.ok)"

echo "--- new pin: dump of the old pin is not used"
check "exits 0" 0 "$(run_fetch DUMP_SHA256=1111 DUMP_URL=file:///fixtures/gone.dump)"
check "error says the download failed" yes "$(has "Download fehlgeschlagen" "$WORK/dump/fetch-error.txt")"
check "no check file, restore will not load it" "<missing>" "$(file neo4j.dump.ok)"

echo "--- checksum does not match"
reset_dump
check "exits 0" 0 "$(run_fetch DUMP_SHA256=0000)"
check "error names the checksum" yes "$(has "Prüfsumme" "$WORK/dump/fetch-error.txt")"
check "nothing left but the error" "fetch-error.txt" "$(ls "$WORK/dump" | xargs)"
check "log says setup imports" yes "$(has "importiert wie bisher" "$WORK/log")"

echo "--- no DUMP_URL"
reset_dump
check "exits 0" 0 "$(run_fetch DUMP_URL=)"
check "error names DUMP_URL" yes "$(has "DUMP_URL" "$WORK/dump/fetch-error.txt")"

echo "--- database folder has a database: nothing to do"
reset_dump
mkdir -p "$WORK/data/databases/neo4j"
check "exits 0 although the URL is unreachable" 0 "$(run_fetch DUMP_URL=file:///fixtures/gone.dump)"
check "says no dump is needed" yes "$(has "kein Dump nötig" "$WORK/log")"
check "nothing downloaded" "" "$(ls "$WORK/dump" | xargs)"

[ "$failures" -eq 0 ] && echo "All checks passed." || { echo "$failures check(s) failed."; exit 1; }
