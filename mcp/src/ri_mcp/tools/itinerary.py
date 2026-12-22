"""Tool `itinerary` (MCP-045, MCP-046)."""

from __future__ import annotations

from typing import Annotated

from pydantic import BaseModel, Field

from ri_mcp import db
from ri_mcp.errors import invalid
from ri_mcp.models import Page, page_fields
from ri_mcp.scope import ENTITY_FILTER, SCOPE, date_range, none_if_blank, scope_params, subtree
from ri_mcp.tools.params import (
    DateFrom, DateTo, Heft, HeftName, IncludeSubentries, Limit, Offset, RoleName,
)

NAME = "itinerary"
DESCRIPTION = (
    "Zählt die Regesten je normiertem Ausstellungsort, häufigste zuerst, mit Zahl der erschlossenen "
    "Orte („[Graz]“), frühestem und spätestem Datum und Koordinaten; dazu die Zahl der Regesten ohne "
    "Ort. Optional nur Regesten mit einem Registereintrag (entity_uuid aus find_entity) in einer Rolle, "
    "z. B. role=\"empfaenger\" für die Schreiben an eine Stadt oder Person. Nur Zahlen, keine Regesten. "
    "Für Itinerar, Karte und Fragen wie „Von wo aus schrieb Friedrich an X?“ (mit entity_uuid von X "
    "und role=\"empfaenger\"). Beispiel: itinerary(entity_uuid=\"<uuid>\", role=\"empfaenger\"), "
    "itinerary(heft=\"10\")"
)

QUERY = (
    SCOPE
    + ENTITY_FILTER
    + """
OPTIONAL MATCH (r)-[:HAS_ANNOTATION]->(:Annotation {type: 'ri:placeOfIssue'})-[:REFERS_TO]->(p:Place)
WHERE p.label <> '-'
WITH r, p.label AS place, collect(p) AS nodes
WITH place,
     count(DISTINCT r) AS regesta,
     count(DISTINCT CASE WHEN trim(coalesce(r.origPlaceOfIssue, '')) STARTS WITH '[' THEN r END) AS inferred,
     min(r.startDate) AS first, max(r.endDate) AS last,
     collect(DISTINCT nodes[0]) AS places, collect(r.nLatLong) AS points
// Zuerst die häufigste Koordinate der Regesten: sie ist für RI XIII berichtigt (#25), der Registerort
// gilt für alle Abteilungen und hat teils keine oder falsche Werte.
OPTIONAL CALL (points) {
  UNWIND points AS point
  WITH point, count(*) AS n ORDER BY n DESC, point.latitude, point.longitude LIMIT 1
  RETURN point
}
// Sonst die Koordinaten des Registerorts: nach dem Import als Annotation (Fallstrick O), vorher als Eigenschaft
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
RETURN place, regesta, inferred, first, last,
       coalesce(point.latitude, latitude) AS latitude, coalesce(point.longitude, longitude) AS longitude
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
    entity_uuid: str | None
    role: RoleName | None
    include_subentries: bool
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
    entity_uuid: Annotated[
        str | None,
        Field(description="Nur Regesten mit diesem Registereintrag (uuid aus find_entity)."),
    ] = None,
    role: Annotated[
        RoleName | None,
        Field(
            description="Nur Regesten, in denen der Registereintrag diese Rolle hat, z. B. empfaenger "
            "(nur mit entity_uuid)."
        ),
    ] = None,
    include_subentries: IncludeSubentries = True,
    limit: Limit = 25,
    offset: Offset = 0,
) -> ItineraryResult:
    start, end = date_range(date_from, date_to)
    entity_uuid = none_if_blank(entity_uuid)
    if role is not None and entity_uuid is None:
        raise invalid("role", "Der Parameter 'role' braucht den Parameter entity_uuid.")
    query = ItineraryQuery(
        heft=heft, date_from=start, date_to=end, entity_uuid=entity_uuid, role=role,
        include_subentries=include_subentries, limit=limit, offset=offset,
    )
    ents = None
    if entity_uuid is not None:
        ents = await subtree(entity_uuid, include_subentries)
        if ents is None:
            return ItineraryResult(query=query, without_place=0, items=[], **page_fields(0, offset, limit, 0))
    rows = await db.aread(QUERY, **await scope_params(heft, start, end), ents=ents, role=role)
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
        query=query,
        without_place=without_place,
        items=page,
        **page_fields(len(places), offset, limit, len(page)),
    )
