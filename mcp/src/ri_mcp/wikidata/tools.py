"""Tools `search_wikidata` und `wikidata_profile` (MCP-068 bis MCP-071)."""

from __future__ import annotations

import asyncio
import urllib.parse
from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field

from ri_mcp.errors import invalid
from ri_mcp.wikidata import client as wd

Kind = Literal["person", "place"]

# Friedrich III. regierte 1440–1493. Fehlt eines der Lebensdaten, gilt eine Lebensspanne von 80 Jahren.
REIGN = (1440, 1493)
LIFESPAN = 80

SEARCH_POOL = 20  # so viele Personen prüfen, bevor nach Zeitgenossen sortiert wird
SEARCH_FILTER = {"person": "haswbstatement:P31=Q5", "place": "haswbstatement:P625"}
HUMAN = "Q5"
MAX_LINKS = 20  # je Feld, z. B. Kinder oder Ämter

SEARCH_DESCRIPTION = (
    "Externe Quelle, keine Regesten: sucht Personen oder Orte in Wikidata und liefert Kandidaten mit qid, "
    "Beschreibung und Lebensdaten. Bei Personen stehen Zeitgenossen Friedrichs III. (contemporary: true) "
    "vorn. Der erste Treffer ist nicht sicher der richtige: Name, Amt und Daten mit dem Regest vergleichen. "
    "name in üblicher Form, ohne Registerzusätze. Danach wikidata_profile mit der qid. "
    "Beispiel: search_wikidata(name=\"Kaspar Schlick\", kind=\"person\")"
)
PROFILE_DESCRIPTION = (
    "Externe Quelle, keine Regesten: Steckbrief eines Wikidata-Eintrags. Personen: Lebensdaten, Ämter, "
    "Familie; Orte: Staat, Verwaltungseinheit, Koordinaten; dazu GND, Bild und deutscher Wikipedia-Artikel. "
    "Angaben als „laut Wikidata“ wiedergeben, nie als Beleg für ein Regest. qid aus search_wikidata. "
    "Beispiel: wikidata_profile(qid=\"Q1735093\")"
)


class Source(BaseModel):
    """Kennzeichnung als externe Quelle, in jedem Ergebnis (MCP-068)."""

    name: Literal["Wikidata"] = "Wikidata"
    external: Literal[True] = True
    url: str = "https://www.wikidata.org/"
    license: str = "CC0 1.0"
    note: str = "Externe Quelle: Die Angaben stammen aus Wikidata, nicht aus den Regesta Imperii."


class Candidate(BaseModel):
    qid: str
    label: str | None
    description: str | None
    url: str
    birth: str | None = None
    death: str | None = None
    contemporary: bool | None = None
    """Lebte zur Regierungszeit Friedrichs III.; null bei Orten und ohne Lebensdaten."""


class SearchQuery(BaseModel):
    name: str
    kind: Kind
    max_results: int


class SearchResult(BaseModel):
    query: SearchQuery
    source: Source = Source()
    items: list[Candidate]


class Link(BaseModel):
    qid: str
    label: str | None
    url: str


class Position(Link):
    start: str | None
    end: str | None


class Profile(BaseModel):
    qid: str
    kind: Literal["person", "place", "other"]
    label: str | None
    description: str | None
    url: str
    wikipedia: str | None
    image: str | None
    """Seite des Bildes auf Wikimedia Commons, mit Urheber und Lizenz."""
    gnd: str | None
    birth: str | None = None
    death: str | None = None
    birth_place: list[Link] = []
    death_place: list[Link] = []
    positions: list[Position] = []
    occupations: list[Link] = []
    father: list[Link] = []
    mother: list[Link] = []
    spouses: list[Link] = []
    children: list[Link] = []
    country: list[Link] = []
    located_in: list[Link] = []
    latitude: float | None = None
    longitude: float | None = None


class ProfileQuery(BaseModel):
    qid: str


class ProfileResult(BaseModel):
    query: ProfileQuery
    source: Source = Source()
    profile: Profile | None


PERSON_LINKS = {
    "birth_place": "P19", "death_place": "P20", "occupations": "P106", "father": "P22", "mother": "P25",
    "spouses": "P26", "children": "P40",
}
PLACE_LINKS = {"country": "P17", "located_in": "P131"}


def item_url(qid: str) -> str:
    return f"https://www.wikidata.org/wiki/{qid}"


def wiki_url(host: str, title: str) -> str:
    return f"https://{host}/wiki/{urllib.parse.quote(title.replace(' ', '_'), safe=':/(),')}"


def is_contemporary(birth: int | None, death: int | None) -> bool | None:
    if birth is None and death is None:
        return None
    born = birth if birth is not None else death - LIFESPAN
    died = death if death is not None else birth + LIFESPAN
    return born <= REIGN[1] and died >= REIGN[0]


def _search(terms: str, kind: Kind, max_results: int) -> list[Candidate]:
    person = kind == "person"
    pool = SEARCH_POOL if person else max_results
    qids = wd.search(f"{terms} {SEARCH_FILTER[kind]}", pool)[:pool]
    if not qids:
        return []
    found = wd.entities(qids, "labels|descriptions|claims" if person else "labels|descriptions")
    items = [
        Candidate(
            qid=qid, label=wd.text(e, "labels"), description=wd.text(e, "descriptions"), url=item_url(qid),
            birth=wd.date(e, "P569"), death=wd.date(e, "P570"),
            contemporary=is_contemporary(wd.year(e, "P569"), wd.year(e, "P570")),
        )
        for qid in qids if (e := found.get(qid))
    ]
    order = {True: 0, None: 1, False: 2}
    return sorted(items, key=lambda i: order[i.contemporary])[:max_results]


def _linked_ids(entity: dict[str, Any], prop: str, current_only: bool) -> list[str]:
    """Verknüpfte Einträge ohne Doppelte; bei Orten ohne frühere Staaten (Aussagen mit Enddatum)."""
    found = [s for s in wd.statements(entity, prop) if not (current_only and "P582" in s.get("qualifiers", {}))]
    return list(dict.fromkeys(s["mainsnak"]["datavalue"]["value"]["id"] for s in found))


def _profile(qid: str) -> Profile | None:
    found = wd.entities([qid], "labels|descriptions|claims|sitelinks")
    if not found:
        return None
    e = next(iter(found.values()))
    qid = e["id"]  # nach einer Weiterleitung die neue Nummer
    person = any(v["id"] == HUMAN for v in wd.values(e, "P31"))
    coordinates = wd.values(e, "P625")
    kind = "person" if person else "place" if coordinates else "other"

    fields = PERSON_LINKS if person else PLACE_LINKS if kind == "place" else {}
    linked = {name: _linked_ids(e, prop, current_only=not person)[:MAX_LINKS] for name, prop in fields.items()}
    offices = wd.statements(e, "P39")[:MAX_LINKS] if person else []
    office_ids = [s["mainsnak"]["datavalue"]["value"]["id"] for s in offices]
    needed = list(dict.fromkeys([q for ids in linked.values() for q in ids] + office_ids))
    names = wd.entities(needed, "labels") if needed else {}

    def link(q: str) -> dict[str, Any]:
        return {"qid": q, "label": wd.text(names.get(q, {}), "labels"), "url": item_url(q)}

    article = e.get("sitelinks", {}).get("dewiki", {}).get("title")
    image = next(iter(wd.values(e, "P18")), None)
    return Profile(
        qid=qid, kind=kind, label=wd.text(e, "labels"), description=wd.text(e, "descriptions"), url=item_url(qid),
        wikipedia=wiki_url("de.wikipedia.org", article) if article else None,
        image=wiki_url("commons.wikimedia.org", f"File:{image}") if image else None,
        gnd=next(iter(wd.values(e, "P227")), None),
        birth=wd.date(e, "P569") if person else None,
        death=wd.date(e, "P570") if person else None,
        positions=[
            Position(**link(q), start=wd.qualifier_date(s, "P580"), end=wd.qualifier_date(s, "P582"))
            for q, s in zip(office_ids, offices)
        ],
        latitude=coordinates[0]["latitude"] if kind == "place" else None,
        longitude=coordinates[0]["longitude"] if kind == "place" else None,
        **{name: [Link(**link(q)) for q in ids] for name, ids in linked.items()},
    )


async def search_wikidata(
    name: Annotated[
        str,
        Field(description="Name in üblicher Form, z. B. \"Kaspar Schlick\" oder \"Wiener Neustadt\". Alle Wörter "
              "müssen vorkommen; ohne Treffer Wörter weglassen."),
    ],
    kind: Annotated[Kind, Field(description="person oder place.")],
    max_results: Annotated[int, Field(ge=1, le=10, description="Höchstzahl der Kandidaten.")] = 5,
) -> SearchResult:
    terms = wd.plain_terms(name)
    if not terms:
        raise invalid("name", "Der Parameter 'name' enthält kein Suchwort.")
    items = await asyncio.to_thread(_search, terms, kind, max_results)
    return SearchResult(query=SearchQuery(name=name, kind=kind, max_results=max_results), items=items)


async def wikidata_profile(
    qid: Annotated[str, Field(pattern=r"^Q[1-9]\d*$", description="Wikidata-Nummer, z. B. \"Q1735093\".")],
) -> ProfileResult:
    return ProfileResult(query=ProfileQuery(qid=qid), profile=await asyncio.to_thread(_profile, qid))
