"""Regesta behind map and timeline counts, listed as retrieved sources (#110).

itinerary and count_regesta return counts only. The backend loads the matching regesta
itself; they are not sent to the LLM and do not support citations in the answer.
"""

import asyncio
import json
import logging

from backend.mcp_client import MCPClient
from backend.models import Source
from backend.sources import SourceCollection, signature_key
from backend.visualization import Visualization

logger = logging.getLogger(__name__)

MAX_VISUALIZATION_SOURCES = 100  # MCP's maximum page size.
LOOKUP_TIMEOUT_SECONDS = 30

Request = tuple[str, dict[str, str | bool]]


def _without_none(arguments: dict[str, str | bool | None]) -> dict[str, str | bool]:
    return {key: value for key, value in arguments.items() if value is not None}


def _requests(visualization: Visualization) -> list[Request]:
    requests: list[Request] = []
    for itinerary in visualization.map:
        query = itinerary.query
        scope = {"heft": query.heft, "date_from": query.date_from, "date_to": query.date_to}
        if query.entity_uuid is None:
            requests.append(("search_regesta", _without_none(scope)))
        else:
            requests.append(("regesta_by_entity", _without_none({
                **scope, "entity_uuid": query.entity_uuid, "role": query.role,
                "include_subentries": query.include_subentries,
            })))
    for timeline in visualization.timeline:
        query = timeline.query
        scope = {"heft": query.heft, "date_from": query.date_from, "date_to": query.date_to}
        if query.entity_uuid is None:
            requests.append(("search_regesta", _without_none({**scope, "place": query.place})))
        elif query.place is None:
            requests.append(("regesta_by_entity", _without_none({
                **scope, "entity_uuid": query.entity_uuid, "role": query.role,
                "include_subentries": query.include_subentries,
            })))
        # regesta_by_entity has no place filter, so a count by entity and place has no listing.

    unique: list[Request] = []
    for request in requests:
        if request not in unique:
            unique.append(request)
    return unique


def _item_count(data: object) -> int:
    if isinstance(data, list):
        return sum(_item_count(block) for block in data)
    if isinstance(data, dict) and isinstance(data.get("items"), list):
        return len(data["items"])
    return 0


async def _call(mcp: MCPClient, name: str, arguments: dict) -> object:
    async with asyncio.timeout(LOOKUP_TIMEOUT_SECONDS):
        result = await mcp.call_tool(name, arguments)
    if result.is_error:
        raise RuntimeError("MCP tool returned an error")
    if result.structured_content is not None:
        return result.structured_content
    return [json.loads(item.text) for item in result.content if item.type == "text"]


async def load_visualization_sources(mcp: MCPClient, visualization: Visualization) -> list[Source]:
    collection = SourceCollection()
    remaining = MAX_VISUALIZATION_SOURCES
    for name, arguments in _requests(visualization):
        if remaining <= 0:
            break
        try:
            data = await _call(mcp, name, {**arguments, "limit": remaining, "offset": 0})
        except Exception as error:
            logger.warning("Visualization sources via %s failed (%s)", name, type(error).__name__)
            continue
        collection.add(data)
        remaining -= _item_count(data)
    _, sources = collection.finalize("")
    return sources[:MAX_VISUALIZATION_SOURCES]


def merge_sources(sources: list[Source], extra: list[Source]) -> list[Source]:
    def key(source: Source) -> object:
        return signature_key(source.identifier) or " ".join(source.identifier.split())

    known = {key(source) for source in sources}
    return sources + [source for source in extra if key(source) not in known]
