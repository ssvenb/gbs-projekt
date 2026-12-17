#!/bin/sh
# Downloads the RAMEN import script for RI and prepares it for cypher-shell:
#   - removes the Browser-only ':auto' lines (statements auto-commit in cypher-shell)
#   - pins RI_alles.csv to commit 8ae81a60 (2026-12-11, includes RI XIII H. 39/40).
#     The version from 2026-12-10 (ee185d4d) contains Oxygen markers
#     (<?oxy_insert_start ...?>) that make atag.text.import.html fail;
#     8ae81a60 removes them. See CONTRIBUTING.md.
#   - downloads that RI_alles.csv (333 MB) itself, with retries and a SHA-256
#     check, into CSV_DIR and points the import script to the local copy
#     (file:///ri/..., neo4j mounts CSV_DIR as /import/ri). Neo4j's LOAD CSV
#     from the URL took a broken-off download for the end of the file and
#     aborted the import. A valid local copy is reused, not downloaded again.
#
# Usage: fetch-import-script.sh [OUT_DIR] [CSV_DIR]   (default /scripts /ri-data)
# Writes OUT_DIR/setup.cyp on success. On failure it writes no setup.cyp but
# OUT_DIR/fetch-error.txt with the reason, and still exits 0: an already
# imported database must start without the network. import-once.sh reports
# the error if an import is actually needed.
set -eu

URL="${IMPORT_SCRIPT_URL:-https://raw.githubusercontent.com/RAMEN-Suite/ramen-projects/dev/imports/ri/99_combined-script.cyp}"
CSV_MAIN='https://gitlab.rlp.net/adwmainz/regesta-imperii/lab/regesta-imperii-data/-/raw/main/data/regesta-csv/RI_alles.csv'
# Pin: change RI_CSV_URL, RI_CSV_SHA256 and CSV_NAME together.
CSV_URL="${RI_CSV_URL:-https://gitlab.rlp.net/adwmainz/regesta-imperii/lab/regesta-imperii-data/-/raw/8ae81a60/data/regesta-csv/RI_alles.csv}"
CSV_SHA256="${RI_CSV_SHA256:-bee77700acf54b7ef6b502cad84eeaa613279f06c66d549fa9e28e603beb919f}"
CSV_RETRIES="${RI_CSV_RETRIES:-5}"
CSV_NAME='RI_alles-8ae81a60.csv'
CSV_LOCAL="file:///ri/$CSV_NAME"

OUT="${1:-/scripts}"
CSV_DIR="${2:-/ri-data}"
TMP="$OUT/setup.cyp.download"
CSV="$CSV_DIR/$CSV_NAME"
rm -f "$OUT/setup.cyp" "$OUT/fetch-error.txt" "$TMP"

fail() {
  echo "FEHLER: $1" >&2
  echo "$1" >"$OUT/fetch-error.txt"
  rm -f "$TMP"
  exit 0
}

sha_ok() { # file
  [ "$(sha256sum "$1" | cut -d' ' -f1)" = "$CSV_SHA256" ]
}

curl -fsSL -o "$TMP" "$URL" || fail "Download des Importskripts fehlgeschlagen: $URL"

grep -qF "$CSV_MAIN" "$TMP" \
  || fail "Pin auf RI_alles.csv@8ae81a60 greift nicht: '$CSV_MAIN' kommt im Importskript nicht vor (URL upstream geändert?). Pin in db/import/fetch-import-script.sh anpassen."

sed -e '/^[[:space:]]*:auto[[:space:]]*$/d' -e "s#$CSV_MAIN#$CSV_LOCAL#g" "$TMP" >"$TMP.new"
mv "$TMP.new" "$TMP"

# every reference to RI_alles.csv must now point to the local copy
if grep -qF 'RI_alles.csv' "$TMP"; then
  fail "Pin auf RI_alles.csv@8ae81a60 greift nicht für alle Verweise im Importskript. Pin in db/import/fetch-import-script.sh anpassen."
fi

if [ -s "$CSV" ] && sha_ok "$CSV"; then
  echo "RI_alles.csv@8ae81a60 bereits vorhanden ($CSV), kein Download."
else
  rm -f "$CSV"
  echo "Lade RI_alles.csv@8ae81a60 nach $CSV ..."
  # -C - continues a partial .download from an earlier, broken-off start
  curl -fsSL --retry "$CSV_RETRIES" --retry-all-errors --retry-delay 5 -C - -o "$CSV.download" "$CSV_URL" \
    || fail "Download von RI_alles.csv fehlgeschlagen: $CSV_URL"
  if ! sha_ok "$CSV.download"; then
    rm -f "$CSV.download"
    fail "Prüfsumme von RI_alles.csv stimmt nicht (erwartet SHA-256 $CSV_SHA256): $CSV_URL"
  fi
  mv "$CSV.download" "$CSV"
fi

mv "$TMP" "$OUT/setup.cyp"
echo "Importskript geladen, RI_alles.csv@8ae81a60 lokal als $CSV_LOCAL eingebunden."
