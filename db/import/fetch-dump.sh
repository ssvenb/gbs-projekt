#!/bin/sh
# Downloads the dump of the checked instance for the first start (#51), only if
# the database folder has no database yet. restore-once.sh then loads it.
#
# Usage: fetch-dump.sh [DATA_DIR] [DUMP_DIR]   (default /data /dump)
#   DUMP_URL      release asset (empty: no dump, setup imports as before)
#   DUMP_SHA256   its SHA-256
# On success DUMP_DIR holds neo4j.dump and neo4j.dump.ok (the checked checksum).
# A valid copy from an earlier start is reused; a broken-off download continues.
# It always exits 0: without the network or with a wrong checksum it leaves
# DUMP_DIR/fetch-error.txt, restore loads nothing and setup imports as before.
set -eu

DATA="${1:-/data}"
DIR="${2:-/dump}"
URL="${DUMP_URL:-}"
SHA="${DUMP_SHA256:-}"
RETRIES="${DUMP_RETRIES:-5}"
DUMP="$DIR/neo4j.dump"
rm -f "$DIR/fetch-error.txt"

fail() {
  echo "Dump nicht verfügbar: $1 Es wird importiert wie bisher." >&2
  echo "$1" >"$DIR/fetch-error.txt"
  rm -f "$DUMP.ok"
  exit 0
}

sha_ok() { # file
  [ "$(sha256sum "$1" | cut -d' ' -f1)" = "$SHA" ]
}

if [ -d "$DATA/databases/neo4j" ]; then
  echo "Datenbank vorhanden, kein Dump nötig."
  exit 0
fi
[ -n "$URL" ] || fail "DUMP_URL ist nicht gesetzt."
[ -n "$SHA" ] || fail "DUMP_SHA256 ist nicht gesetzt."

if [ -s "$DUMP" ] && [ "$(cat "$DUMP.ok" 2>/dev/null)" = "$SHA" ]; then
  echo "Dump bereits geladen und geprüft ($DUMP), kein Download."
  exit 0
fi
if [ -s "$DUMP" ] && sha_ok "$DUMP"; then
  echo "$SHA" >"$DUMP.ok"
  echo "Dump bereits vorhanden ($DUMP), Prüfsumme stimmt."
  exit 0
fi

rm -f "$DUMP" "$DUMP.ok"
echo "Lade Dump $URL nach $DUMP ..."
# -C - continues a partial .download from an earlier, broken-off start
curl -fsSL --retry "$RETRIES" --retry-all-errors --retry-delay 5 -C - -o "$DUMP.download" "$URL" \
  || fail "Download fehlgeschlagen: $URL."
if ! sha_ok "$DUMP.download"; then
  rm -f "$DUMP.download"
  fail "Prüfsumme stimmt nicht (erwartet SHA-256 $SHA): $URL."
fi
mv "$DUMP.download" "$DUMP"
echo "$SHA" >"$DUMP.ok"
echo "Dump geladen und geprüft."
