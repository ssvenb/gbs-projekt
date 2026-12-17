import asyncio
import logging
import re
from datetime import date
from decimal import Decimal
from typing import Self

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, NonNegativeInt, field_validator, model_validator

from backend.mcp_client import MCPClient
from backend.visualization import Page, TimelineBucket, TimelineQuery

logger = logging.getLogger(__name__)

SEARCH_PAGE_SIZE = 100  # MCP's maximum page size.
MAX_CANDIDATES = 2_000  # The H. 4 reference dataset has 1,054 records.
LOOKUP_TIMEOUT_SECONDS = 30

# Neo4j converts the first four characters with an integer or decimal parse.
YEAR_PREFIX = re.compile(r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?")


class LookupQuery(TimelineQuery):
    model_config = ConfigDict(strict=True, extra="forbid")

    heft: str | None = Field(pattern=r"^(?:[1-9]|[12][0-9]|3[0-8]|Chmel|Suppl\. 1)$")
    limit: int = Field(ge=1, le=100)

    @field_validator("date_from", "date_to")
    @classmethod
    def validate_date(cls, value: str | None) -> str | None:
        if value is not None:
            try:
                if date.fromisoformat(value).isoformat() == value:
                    return value
            except ValueError:
                pass
            raise ValueError("Datumsgrenzen müssen dem Format JJJJ-MM-TT entsprechen.")
        return value

    @field_validator("place", "entity_uuid")
    @classmethod
    def validate_filter(cls, value: str | None) -> str | None:
        if value is not None and not value.strip():
            raise ValueError("Ein leerer Filter muss als null angegeben werden.")
        return value

    @model_validator(mode="after")
    def validate_date_order(self) -> Self:
        if self.date_from and self.date_to and self.date_from > self.date_to:
            raise ValueError("Der Beginn des Abfragezeitraums liegt nach seinem Ende.")
        return self


class LookupBucket(TimelineBucket):
    model_config = ConfigDict(strict=True, extra="forbid")

    source: None = None
    start_year: int = Field(ge=0, le=9999)
    end_year: int = Field(ge=0, le=9999)
    uncertain: bool


class TimelineLookupRequest(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    query: LookupQuery
    bucket: LookupBucket
    offset: NonNegativeInt = 0
    limit: int = Field(default=25, ge=1, le=100)

    @property
    def bucket_keys(self) -> tuple[int, int]:
        # TimelineBucket exposes the inclusive final calendar year of a decade.
        end = self.bucket.end_year - 9 if self.query.group_by == "decade" else self.bucket.end_year
        return self.bucket.start_year, end

    @model_validator(mode="after")
    def validate_bucket(self) -> Self:
        start, end = self.bucket_keys
        suffix = "er" if self.query.group_by == "decade" else ""
        if suffix and (start % 10 or end % 10 or end < 0):
            raise ValueError("Jahrzehntgrenzen müssen ein vollständiges Jahrzehnt abdecken.")

        uncertain = start != end
        group = f"unsicher {start}{suffix}–{end}{suffix}" if uncertain else f"{start}{suffix}"
        if self.bucket.group != group or self.bucket.uncertain != uncertain:
            raise ValueError("Zeitgruppe, Jahresgrenzen und Unsicherheitsangabe müssen übereinstimmen.")
        return self


class TimelineRegest(BaseModel):
    identifier: str = Field(min_length=1)
    exchange_identifier: str | None = Field(validation_alias="exchangeIdentifier")
    urn: str | None
    url: str | None
    date: str | None
    start_date: str | None
    end_date: str | None
    date_uncertain: bool
    place: str | None
    place_inferred: bool
    summary: str | None
    summary_truncated: bool


class TimelineLookupResponse(Page):
    query: LookupQuery
    bucket: LookupBucket
    items: list[TimelineRegest]


class SearchPage(Page):
    query: dict[str, str | int | None]
    items: list[TimelineRegest]


def _lookup_error(status: int, code: str, message: str) -> HTTPException:
    return HTTPException(status, detail={"code": code, "message": message})


def _year_key(value: str | None, step: int) -> int | None:
    prefix = value[:4] if value is not None else ""
    if not YEAR_PREFIX.fullmatch(prefix):
        return None
    return int(Decimal(prefix)) // step * step


async def _search_page(client: MCPClient, arguments: dict[str, str | int | None]) -> SearchPage:
    try:
        result = await client.call_tool("search_regesta", arguments)
        if result.is_error:
            raise ValueError("search_regesta returned a tool error")
        if result.structured_content is not None:
            return SearchPage.model_validate(result.structured_content, strict=True)
        text, = (item.text for item in result.content if item.type == "text")
        return SearchPage.model_validate_json(text, strict=True)
    except TimeoutError:
        raise
    except Exception as error:
        logger.warning("Timeline search_regesta failed (%s)", type(error).__name__)
        raise _lookup_error(502, "mcp_search_failed", "Die Regesten konnten nicht vom MCP-Server abgerufen werden.") from error


async def _matching_regesta(request: TimelineLookupRequest, client: MCPClient) -> list[TimelineRegest]:
    # Both tools use SCOPE and PLACE_FILTER. Without an entity, count_regesta's
    # ENTITY_FILTER is a no-op, as is search_regesta's TEXT_FILTER with text=None.
    scope = request.query.model_dump(include={"heft", "place", "date_from", "date_to"})
    bucket = request.bucket_keys
    step = 10 if request.query.group_by == "decade" else 1
    matches: list[TimelineRegest] = []
    seen: set[tuple[str, str | None]] = set()
    offset = 0
    candidate_total = None

    while candidate_total is None or offset < candidate_total:
        arguments = dict(scope, text=None, limit=SEARCH_PAGE_SIZE, offset=offset)
        page = await _search_page(client, arguments)
        if page.total > MAX_CANDIDATES:
            raise _lookup_error(
                422, "candidate_limit_exceeded",
                f"Die ursprüngliche Abfrage umfasst mehr als {MAX_CANDIDATES} Regesten.",
            )
        if candidate_total is None:
            candidate_total = page.total
        expected_length = min(SEARCH_PAGE_SIZE, candidate_total - offset)
        if (
            page.total != candidate_total
            or page.offset != offset
            or page.limit != SEARCH_PAGE_SIZE
            or any(key not in page.query or page.query[key] != value for key, value in arguments.items())
            or len(page.items) != expected_length
            or page.truncated != (offset + expected_length < candidate_total)
        ):
            raise _lookup_error(502, "inconsistent_candidate_pages", "Die MCP-Ergebnisseiten sind nicht konsistent.")

        # Retain MCP's startDate, sorting, identifier order through filtering.
        for item in page.items:
            key = (item.identifier, item.exchange_identifier)
            if key in seen:
                raise _lookup_error(502, "inconsistent_candidate_pages", "Die MCP-Ergebnisseiten enthalten doppelte Regesten.")
            seen.add(key)
            if (_year_key(item.start_date, step), _year_key(item.end_date, step)) == bucket:
                matches.append(item)
        offset += SEARCH_PAGE_SIZE

    return matches


async def lookup_timeline(request: TimelineLookupRequest, client: MCPClient) -> TimelineLookupResponse:
    if request.query.entity_uuid is not None or request.query.role is not None:
        raise _lookup_error(
            422, "unsupported_entity_scope",
            "Die Regesten einer Zeitgruppe mit Registerfilter lassen sich mit der verfügbaren Suche nicht genau bestimmen.",
        )

    try:
        async with asyncio.timeout(LOOKUP_TIMEOUT_SECONDS):
            matches = await _matching_regesta(request, client)
    except TimeoutError as error:
        raise _lookup_error(504, "lookup_timeout", "Die Regestensuche hat zu lange gedauert.") from error

    total = len(matches)
    if total != request.bucket.regesta:
        raise HTTPException(409, detail={
            "code": "count_mismatch",
            "message": "Die gefundenen Regesten stimmen nicht mit der Anzahl in der Zeitgruppe überein.",
            "expected": request.bucket.regesta,
            "actual": total,
        })

    items = matches[request.offset : request.offset + request.limit]
    return TimelineLookupResponse(
        query=request.query,
        bucket=request.bucket,
        items=items,
        total=total,
        offset=request.offset,
        limit=request.limit,
        truncated=request.offset + len(items) < total,
    )
