#!/bin/sh
# Downloads the RAMEN import script for RI and prepares it for cypher-shell:
#   - removes the Browser-only ':auto' lines (statements auto-commit in cypher-shell)
#   - pins RI_alles.csv to commit 8ae81a60 (2026-12-11, includes RI XIII H. 39/40).
#     The version from 2026-12-10 (ee185d4d) contains Oxygen markers
#     (<?oxy_insert_start ...?>) that make atag.text.import.html fail;
#     8ae81a60 removes them. See CONTRIBUTING.md.
#
# Usage: fetch-import-script.sh [OUT_DIR]   (default /scripts)
# Writes OUT_DIR/setup.cyp on success. On failure it writes no setup.cyp but
# OUT_DIR/fetch-error.txt with the reason, and still exits 0: an already
# imported database must start without the network. import-once.sh reports
# the error if an import is actually needed.
set -eu

URL="${IMPORT_SCRIPT_URL:-https://raw.githubusercontent.com/RAMEN-Suite/ramen-projects/dev/imports/ri/99_combined-script.cyp}"
CSV_MAIN='regesta-imperii-data/-/raw/main/data/regesta-csv/RI_alles.csv'
CSV_PINNED='regesta-imperii-data/-/raw/8ae81a60/data/regesta-csv/RI_alles.csv'

OUT="${1:-/scripts}"
TMP="$OUT/setup.cyp.download"
rm -f "$OUT/setup.cyp" "$OUT/fetch-error.txt" "$TMP"

fail() {
  echo "FEHLER: $1" >&2
  echo "$1" >"$OUT/fetch-error.txt"
  rm -f "$TMP"
  exit 0
}

curl -fsSL -o "$TMP" "$URL" || fail "Download des Importskripts fehlgeschlagen: $URL"

grep -qF "$CSV_MAIN" "$TMP" \
  || fail "Pin auf RI_alles.csv@8ae81a60 greift nicht: '$CSV_MAIN' kommt im Importskript nicht vor (URL upstream geändert?). Pin in db/import/fetch-import-script.sh anpassen."

sed -e '/^[[:space:]]*:auto[[:space:]]*$/d' -e "s#$CSV_MAIN#$CSV_PINNED#g" "$TMP" >"$TMP.new"
mv "$TMP.new" "$TMP"

# every reference to RI_alles.csv must now point to the pinned version
if grep -F 'RI_alles.csv' "$TMP" | grep -vqF "$CSV_PINNED"; then
  fail "Pin auf RI_alles.csv@8ae81a60 greift nicht für alle Verweise im Importskript. Pin in db/import/fetch-import-script.sh anpassen."
fi

mv "$TMP" "$OUT/setup.cyp"
echo "Importskript geladen, RI_alles.csv auf 8ae81a60 gepinnt."
