"""Tool `itinerary` (MCP-045, MCP-046)."""

from __future__ import annotations

from pydantic import BaseModel

from ri_mcp import db
from ri_mcp.models import Page, page_fields
from ri_mcp.scope import SCOPE, date_range, scope_params
from ri_mcp.tools.params import DateFrom, DateTo, Heft, HeftName, Limit, Offset

NAME = "itinerary"
DESCRIPTION = (
    "Zählt die Regesten je normiertem Ausstellungsort, häufigste zuerst, mit Zahl der erschlossenen "
    "Orte („[Graz]“), frühestem und spätestem Datum und Koordinaten; dazu die Zahl der Regesten ohne "
    "Ort. Nur Zahlen, keine Regesten (Belege mit search_regesta und place). Für Fragen wie „Von wo "
    "aus schrieb Friedrich an Frankfurt?“, Itinerar oder Karte. "
    "Beispiel: itinerary(heft=\"4\")"
)

QUERY = (
    SCOPE
    + """
OPTIONAL MATCH (r)-[:HAS_ANNOTATION]->(:Annotation {type: 'ri:placeOfIssue'})-[:REFERS_TO]->(p:Place)
WHERE p.label <> '-'
WITH r, p.label AS place, collect(p) AS nodes
WITH place,
     count(DISTINCT r) AS regesta,
     count(DISTINCT CASE WHEN trim(coalesce(r.origPlaceOfIssue, '')) STARTS WITH '[' THEN r END) AS inferred,
     min(r.startDate) AS first, max(r.endDate) AS last,
     collect(DISTINCT nodes[0]) AS places
// Koordinaten des Orts: nach dem Import als Annotation (Fallstrick O), vorher als Eigenschaft
OPTIONAL CALL (places) {
  UNWIND places AS n
  WITH n,
       coalesce(n.latitude, head(COLLECT {
         MATCH (n)-[:HAS_ANNOTATION]->(x:Annotation {type: 'latitude'}) RETURN x.value AS v })) AS lat,
       coalesce(n.longitude, head(COLLECT {
         MATCH (n)-[:HAS_ANNOTATION]->(x:Annotation {type: 'longitude'}) RETURN x.value AS v })) AS lon
  WHERE lat IS NOT NULL AND lon IS NOT NULL
  WITH lat, lon ORDER BY n.uuid LIMIT 1
  RETURN toFloatOrNull(lat) AS latitude, toFloatOrNull(lon) AS longitude
}
RETURN place, regesta, inferred, first, last, latitude, longitude
ORDER BY regesta DESC, place
"""
)


class PlaceCount(BaseModel):
    place: str
    regesta: int
    inferred: int
    first_date: str | None
    last_date: str | None
    latitude: float | None
    longitude: float | None


class ItineraryQuery(BaseModel):
    heft: HeftName | None
    date_from: str | None
    date_to: str | None
    limit: int
    offset: int


class ItineraryResult(Page):
    query: ItineraryQuery
    without_place: int
    items: list[PlaceCount]


async def itinerary(
    heft: Heft = None,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    limit: Limit = 25,
    offset: Offset = 0,
) -> ItineraryResult:
    start, end = date_range(date_from, date_to)
    rows = await db.aread(QUERY, **await scope_params(heft, start, end))
    without_place = sum(r["regesta"] for r in rows if r["place"] is None)
    places = [
        PlaceCount(
            place=r["place"], regesta=r["regesta"], inferred=r["inferred"],
            first_date=r["first"], last_date=r["last"],
            latitude=r["latitude"], longitude=r["longitude"],
        )
        for r in rows
        if r["place"] is not None
    ]
    page = places[offset : offset + limit]
    return ItineraryResult(
        query=ItineraryQuery(heft=heft, date_from=start, date_to=end, limit=limit, offset=offset),
        without_place=without_place,
        items=page,
        **page_fields(len(places), offset, limit, len(page)),
    )
