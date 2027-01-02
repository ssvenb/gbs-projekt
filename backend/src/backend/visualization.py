import logging
import re
from typing import Any, Literal

from pydantic import BaseModel, Field, FiniteFloat, NonNegativeInt, ValidationError

from backend.external import ExternalProfile, collect_profile

logger = logging.getLogger(__name__)


class Page(BaseModel):
    total: NonNegativeInt
    offset: NonNegativeInt
    limit: NonNegativeInt
    truncated: bool


class DateQuery(BaseModel):
    heft: str | None
    date_from: str | None
    date_to: str | None
    limit: NonNegativeInt
    offset: NonNegativeInt


class ItineraryPlace(BaseModel):
    place: str
    regesta: NonNegativeInt
    inferred: NonNegativeInt
    first_date: str | None
    last_date: str | None
    latitude: FiniteFloat | None
    longitude: FiniteFloat | None


class MapQuery(DateQuery):
    entity_uuid: str | None = None
    role: str | None = None
    include_subentries: bool = True


class ItineraryResult(Page):
    query: MapQuery
    without_place: NonNegativeInt
    items: list[ItineraryPlace]


class TimelineQuery(DateQuery):
    group_by: Literal["year", "decade"]
    place: str | None
    entity_uuid: str | None
    role: str | None = None
    include_subentries: bool


class TimelineBucket(BaseModel):
    group: str
    regesta: NonNegativeInt
    source: str | None
    start_year: int | None = None
    end_year: int | None = None
    uncertain: bool | None = None

    def set_bounds(self, group_by: Literal["year", "decade"]) -> None:
        # Decode the tool's bucket label into inclusive calendar bounds.
        suffix = "er" if group_by == "decade" else ""
        single = re.fullmatch(rf"([0-9]{{1,4}}){suffix}", self.group)
        span = re.fullmatch(rf"unsicher ([0-9]{{1,4}}){suffix}–([0-9]{{1,4}}){suffix}", self.group)
        if single:
            start = end = int(single[1])
        elif span:
            start, end = int(span[1]), int(span[2])
        else:
            self.start_year = self.end_year = self.uncertain = None
            return
        self.start_year = start
        self.end_year = end + (9 if group_by == "decade" else 0)
        self.uncertain = span is not None


class TimelineResult(Page):
    query: TimelineQuery
    total_regesta: NonNegativeInt
    items: list[TimelineBucket]


class NetworkNode(BaseModel):
    uuid: str
    label: str | None
    pagerank: FiniteFloat | None = None
    degree: NonNegativeInt | None = None
    community: int | None = None


class NetworkEdge(BaseModel):
    source: str
    target: str
    weight: NonNegativeInt
    regesta: list[dict[str, Any]] = Field(default_factory=list)
    roles: list[dict[str, Any]] = Field(default_factory=list)


class NetworkCommunity(BaseModel):
    id: int
    size: NonNegativeInt
    top_members: list[str]


class NetworkStats(BaseModel):
    persons: NonNegativeInt
    pairs: NonNegativeInt
    communities: NonNegativeInt


class PersonNetworkResult(BaseModel):
    query: dict[str, Any]
    nodes: list[NetworkNode]
    edges: list[NetworkEdge]
    communities: list[NetworkCommunity]
    stats: NetworkStats


class Visualization(BaseModel):
    map: list[ItineraryResult] = Field(default_factory=list)
    timeline: list[TimelineResult] = Field(default_factory=list)
    network: list[PersonNetworkResult] = Field(default_factory=list)
    # External data, not from the Regesta Imperii; every entry carries source.external.
    profile: list[ExternalProfile] = Field(default_factory=list)


def collect_visualization(visualization: Visualization, tool_name: str, data: object) -> None:
    if tool_name == "wikidata_profile":
        collect_profile(visualization.profile, data)
        return
    if tool_name not in ("itinerary", "count_regesta", "person_network"):
        return

    # Text-only MCP results may supply one JSON object per content block.
    for payload in data if isinstance(data, list) else [data]:
        if not isinstance(payload, dict):
            continue
        try:
            if tool_name == "person_network":
                network = PersonNetworkResult.model_validate(payload, strict=True)
                if network.nodes:
                    visualization.network.append(network)
            elif tool_name == "itinerary":
                itinerary = ItineraryResult.model_validate(payload, strict=True)
                if itinerary.items or itinerary.without_place:
                    visualization.map.append(itinerary)
            else:
                query = payload.get("query")
                if not isinstance(query, dict) or query.get("group_by") not in ("year", "decade"):
                    continue
                timeline = TimelineResult.model_validate(payload, strict=True)
                if timeline.items or timeline.total_regesta:
                    for row in timeline.items:
                        row.set_bounds(timeline.query.group_by)
                    visualization.timeline.append(timeline)
        except ValidationError:
            logger.warning("Ignoring malformed visualization result from %s", tool_name)
