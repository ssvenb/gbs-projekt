"""Zugriff auf die Wikidata-API und Auslesen der Aussagen. Nur lesend, ohne Anmeldung."""

from __future__ import annotations

import json
import logging
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from functools import lru_cache
from typing import Any

from ri_mcp.errors import WIKIDATA_UNAVAILABLE, ToolFailure

log = logging.getLogger(__name__)

API = "https://www.wikidata.org/w/api.php"
USER_AGENT = os.environ.get("WIKIDATA_USER_AGENT") or "ri-chatbot/1.0"
TIMEOUT_S = 10
MAX_WAIT_S = 5  # so lange wartet ein Aufruf bei 429 selbst, sonst meldet er die Wartezeit
DEFAULT_WAIT_S = 30  # 429 ohne Retry-After
LANG = "de"
MAX_IDS = 50  # Grenze von wbgetentities je Aufruf

CIRCA = "Q5727902"
PRECISION_CENTURY, PRECISION_DECADE, PRECISION_YEAR, PRECISION_MONTH = 7, 8, 9, 10


_blocked_until = 0.0  # time.monotonic(), bis zu dem Wikidata keine Anfragen annimmt


def _limited(wait: float) -> ToolFailure:
    return ToolFailure(
        WIKIDATA_UNAVAILABLE, f"Wikidata nimmt gerade keine weiteren Anfragen an. Erneut möglich in {wait:.0f} s."
    )


def _open(query: str) -> dict[str, Any]:
    """Eine Anfrage. Nach 429 gehen bis zum Ende der Wartezeit keine weiteren hinaus."""
    global _blocked_until
    wait = _blocked_until - time.monotonic()
    if wait > MAX_WAIT_S:
        raise _limited(wait)
    if wait > 0:
        time.sleep(wait)
    request = urllib.request.Request(f"{API}?{query}", headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_S) as response:
            return json.load(response)
    except urllib.error.HTTPError as exc:
        if exc.code != 429:
            raise
        after = exc.headers.get("Retry-After") or ""
        wait = int(after) if after.isdigit() else DEFAULT_WAIT_S
        _blocked_until = time.monotonic() + wait
        log.warning("Wikidata: zu viele Anfragen (429), Retry-After: %r", after)
        raise _limited(wait) from exc


@lru_cache(maxsize=64)
def _fetch(query: str) -> dict[str, Any]:
    try:
        try:
            data = _open(query)
        except ToolFailure:
            if _blocked_until - time.monotonic() > MAX_WAIT_S:
                raise
            data = _open(query)  # kurze Sperre: einmal warten und wiederholen
    except (OSError, ValueError) as exc:  # URLError, HTTPError und TimeoutError sind OSError
        log.warning("Wikidata-Anfrage fehlgeschlagen: %r", exc)
        raise ToolFailure(WIKIDATA_UNAVAILABLE, "Wikidata ist gerade nicht erreichbar.") from exc
    if data.get("error", {}).get("code") == "no-such-entity":  # Nummer außerhalb des vergebenen Bereichs
        return {"entities": {}}
    if "error" in data:
        log.warning("Wikidata meldet einen Fehler: %s", data["error"].get("code"))
        raise ToolFailure(WIKIDATA_UNAVAILABLE, "Wikidata hat die Anfrage abgelehnt.")
    return data


def get(params: dict[str, Any]) -> dict[str, Any]:
    """GET an die API. Gleiche Anfragen kommen bis zum Neustart aus dem Speicher (nur Erfolge)."""
    return _fetch(urllib.parse.urlencode({**params, "format": "json"}))


get.cache_clear = _fetch.cache_clear  # type: ignore[attr-defined]


def search(terms: str, limit: int) -> list[str]:
    result = get({"action": "query", "list": "search", "srsearch": terms, "srlimit": limit, "srnamespace": 0})
    return [hit["title"] for hit in result["query"]["search"]]


def entities(qids: list[str], props: str) -> dict[str, dict[str, Any]]:
    """Einträge je angefragter QID; fehlende Einträge fallen heraus."""
    found: dict[str, dict[str, Any]] = {}
    for start in range(0, len(qids), MAX_IDS):
        result = get({
            "action": "wbgetentities", "ids": "|".join(qids[start:start + MAX_IDS]), "props": props,
            "languages": LANG, "languagefallback": 1, "sitefilter": "dewiki",
        })
        found.update({qid: e for qid, e in result["entities"].items() if "missing" not in e})
    return found


def plain_terms(name: str) -> str:
    """Suchwörter ohne Suchsyntax: Operatoren wie `haswbstatement:` oder `-wort` wirken nicht."""
    words = re.sub(r"[^\w\s.'’-]", " ", name.replace("_", " ")).split()
    return " ".join(w for w in (word.strip("-.'’") for word in words) if w)


def text(entity: dict[str, Any], field: str) -> str | None:
    return entity.get(field, {}).get(LANG, {}).get("value")


def statements(entity: dict[str, Any], prop: str) -> list[dict[str, Any]]:
    """Gültige Aussagen mit Wert; bevorzugte Aussagen verdrängen die übrigen wie auf Wikidata."""
    found = [
        s for s in entity.get("claims", {}).get(prop, [])
        if s.get("rank") != "deprecated" and s["mainsnak"]["snaktype"] == "value"
    ]
    return [s for s in found if s.get("rank") == "preferred"] or found


def values(entity: dict[str, Any], prop: str) -> list[Any]:
    return [s["mainsnak"]["datavalue"]["value"] for s in statements(entity, prop)]


def year(entity: dict[str, Any], prop: str) -> int | None:
    found = values(entity, prop)
    return int(re.match(r"[+-]\d+", found[0]["time"]).group()) if found else None


def format_time(value: dict[str, Any], circa: bool = False) -> str:
    """Zeitangabe nur so genau, wie Wikidata sie kennt: 1459-05-06, 1459-05, 1459, 1450er, 15. Jh."""
    sign, y, month, day = re.match(r"([+-])(\d+)-(\d\d)-(\d\d)", value["time"]).groups()
    number, precision = int(y), value["precision"]
    if precision < PRECISION_CENTURY:
        result = f"ungefähr {number}"
    elif precision == PRECISION_CENTURY:
        result = f"{(number + 99) // 100}. Jh."
    elif precision == PRECISION_DECADE:
        result = f"{number // 10 * 10}er"
    elif precision == PRECISION_YEAR:
        result = str(number)
    elif precision == PRECISION_MONTH:
        result = f"{number:04d}-{month}"
    else:
        result = f"{number:04d}-{month}-{day}"
    if sign == "-":
        result += " v. Chr."
    return f"um {result}" if circa else result


def date(entity: dict[str, Any], prop: str) -> str | None:
    found = statements(entity, prop)
    if not found:
        return None
    marks = found[0].get("qualifiers", {}).get("P1480", [])
    circa = any(m.get("datavalue", {}).get("value", {}).get("id") == CIRCA for m in marks)
    return format_time(found[0]["mainsnak"]["datavalue"]["value"], circa)


def qualifier_date(statement: dict[str, Any], prop: str) -> str | None:
    for snak in statement.get("qualifiers", {}).get(prop, []):
        if snak["snaktype"] == "value":
            return format_time(snak["datavalue"]["value"])
    return None
