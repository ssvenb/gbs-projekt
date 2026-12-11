import logging
import re
from collections.abc import Iterator
from unicodedata import normalize

from markdown_it import MarkdownIt
from pydantic import ValidationError

from backend.models import Source

logger = logging.getLogger(__name__)

REJECTED_ANSWER = "Die Antwort konnte nicht ausgegeben werden, da sie nicht belegte Regestennummern enthält."

_MARKDOWN = MarkdownIt("commonmark")
_DASHES = str.maketrans("‐‑‒–—−", "------")
_VOLUME = r"h(?:eft)?|suppl(?:ement)?"
_NUMBER_MARKER = r"(?:n(?:r|rn|n)?\.?|nummern?)\s*"
_NUMBER = r"(?:ca\s*-\s*)?[0-9]+[a-z]*(?:[./][0-9]+[a-z]*|\s*-\s*(?:[0-9]+[a-z]*|[a-z](?!\w)))?"
_NUMBER_END = r"(?![\w/]|-[\w]|\.[0-9])"
_SIGNATURE = re.compile(
    rf"""(?<![\w-])(?:
        (?:\[\s*ri\s+(?P<bracket_series>[a-z0-9]+)\s*\]\s*,?\s*
           |ri\s+(?P<series>[a-z0-9]+)\b\s*,?\s*
           |(?=(?:{_VOLUME})\.?\s*[0-9]))
        (?:(?P<volume>{_VOLUME})\.?\s*)?(?P<part>[0-9]+)\s*,?\s*
        | chmel\b\s*(?P<appendix>,?\s*anh(?:ang)?\.?)?\s*,?\s*
    ){_NUMBER_MARKER}(?P<number>{_NUMBER}){_NUMBER_END}""",
    re.VERBOSE,
)
_UNQUALIFIED = re.compile(
    rf"\b(?:regest(?:en)?\s+{_NUMBER_MARKER}|regestennummern?\s+){_NUMBER}{_NUMBER_END}"
)
_LIST_ENTRY = re.compile(
    rf"(?:\s*,\s*|\s+(?:und|oder)\s+)(?:{_NUMBER_MARKER})?"
    rf"(?P<number>{_NUMBER}){_NUMBER_END}(?=\s*(?:[,;.)\]]|$|\b(?:und|oder)\b))"
)
_RECORD_URL = re.compile(
    r"https?://(?:www\.)?regesta-imperii\.de/"
    r"(?:id/[a-z0-9_-]+|regesten/suche/result/nr/[a-z0-9_-]+\.html)",
    re.IGNORECASE | re.ASCII,
)

type Signature = tuple[str, str, str, str]


def _normalized_text(text: str) -> str:
    return normalize("NFC", text).casefold().translate(_DASHES)


def _signature(match: re.Match[str]) -> Signature:
    number = re.sub(r"\s+", "", match["number"])
    if match["part"] is None:
        return ("chmel", "appendix" if match["appendix"] else "main", "", number)
    series = match["bracket_series"] or match["series"] or "xiii"
    volume = "supplement" if (match["volume"] or "").startswith("suppl") else "heft"
    return ("xiii" if series == "13" else series, volume, match["part"], number)


def signature_key(identifier: str) -> Signature | None:
    match = _SIGNATURE.fullmatch(_normalized_text(identifier.strip()))
    return _signature(match) if match else None


def cited_signatures(answer: str) -> set[Signature]:
    signatures: set[Signature] = set()
    for token in _MARKDOWN.parse(answer):
        if token.type == "inline":
            text = "".join(
                "\n" if child.type in {"softbreak", "hardbreak"} else child.content
                for child in token.children or []
                if child.type in {"text", "code_inline", "softbreak", "hardbreak"}
            )
        elif token.type in {"fence", "code_block"}:
            text = token.content
        else:
            continue

        text = _normalized_text(text)
        # A numbered Regest with no series or volume cannot identify a record.
        signatures.update(("unqualified", "", "", match[0]) for match in _UNQUALIFIED.finditer(text))
        for match in _SIGNATURE.finditer(text):
            signature = _signature(match)
            signatures.add(signature)
            end = match.end()
            while entry := _LIST_ENTRY.match(text, end):
                number = re.sub(r"\s+", "", entry["number"])
                signatures.add((*signature[:3], number))
                end = entry.end()
    return signatures


def _records(data: object) -> Iterator[tuple[dict, bool]]:
    if isinstance(data, list):
        # Text-only MCP results may contain one JSON envelope per content block.
        for block in data:
            yield from _records(block)
    elif isinstance(data, dict):
        detail = data.get("regest")
        if isinstance(detail, dict):
            yield detail, True
            for duplicate in detail.get("duplicates") or []:
                if isinstance(duplicate, dict):
                    yield duplicate, False
        for item in data.get("items") or []:
            if isinstance(item, dict):
                yield item, False
                references = item.get("regesta")
                if isinstance(references, list):
                    for reference in references:
                        if isinstance(reference, dict):
                            yield reference, False


class SourceCollection:
    def __init__(self) -> None:
        self._records: dict[Signature | str, Source] = {}

    def add(self, data: object) -> None:
        for record, detailed in _records(data):
            identifier = record.get("identifier")
            if not isinstance(identifier, str) or not identifier.strip():
                continue

            fields = {
                name: record[name]
                for name in (
                    "urn", "date", "start_date", "end_date", "date_uncertain", "place",
                    "place_original", "place_inferred", "original_date", "archival_history",
                    "verso_note", "footnotes", "entities", "roles",
                )
                if name in record
            }
            url = record.get("url")
            if isinstance(url, str) and _RECORD_URL.fullmatch(url):
                fields["url"] = url
            if "exchangeIdentifier" in record:
                fields["exchange_identifier"] = record["exchangeIdentifier"]
            if detailed:
                # The single-record tool returns the Regest text in its `summary` field.
                fields["text"] = record.get("summary")
                fields["text_truncated"] = record.get("summary_truncated")
                fields["duplicates"] = [
                    duplicate["identifier"]
                    for duplicate in record.get("duplicates") or []
                    if isinstance(duplicate, dict) and isinstance(duplicate.get("identifier"), str)
                ]
            else:
                fields["summary"] = record.get("summary")
                fields["summary_truncated"] = record.get("summary_truncated")

            identifier = " ".join(identifier.split())
            try:
                source = Source(identifier=identifier, **fields)
            except ValidationError:
                logger.warning("Ignoring MCP record with invalid source metadata")
                continue

            key = signature_key(identifier) or identifier
            previous = self._records.get(key)
            if previous is not None:
                updates = {
                    name: getattr(source, name)
                    for name in Source.model_fields
                    if getattr(previous, name) is None
                }
                for name in ("entities", "roles", "duplicates"):
                    items = list(getattr(previous, name))
                    for item in getattr(source, name):
                        if item not in items:
                            items.append(item)
                    updates[name] = items
                source = previous.model_copy(update=updates)
            self._records[key] = source

    def finalize(self, answer: str, *, fallback: str | None = None) -> tuple[str, list[Source]]:
        citations = cited_signatures(answer)
        if citations.difference(self._records):
            answer = REJECTED_ANSWER
            citations.clear()
        elif fallback is not None:
            answer = fallback
            citations.clear()

        return answer, [
            source.model_copy(update={"cited": key in citations})
            for key, source in self._records.items()
        ]
