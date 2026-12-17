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
_MONTH = (
    r"jan(?:uar)?|jänner|feb(?:ruar)?|märz|mrz|apr(?:il)?|mai|jun(?:i)?|jul(?:i)?|"
    r"aug(?:ust)?|sep(?:t(?:ember)?)?|okt(?:ober)?|nov(?:ember)?|dez(?:ember)?"
)
# A dash can also separate the number from a date such as "1442 Mai 30", "30. Mai 1442" or "30.05.1442".
_DATE = (
    rf"(?:[0-9]{{4}}\s+(?:{_MONTH})\b|[0-9]{{1,2}}\.?\s*(?:{_MONTH})\b"
    r"|[0-9]{1,2}\.\s*[0-9]{1,2}\.\s*[0-9]{2,4}\b)"
)
_NUMBER = (
    r"(?:ca\s*-\s*)?[0-9]+[a-z]*(?:[./][0-9]+[a-z]*"
    rf"|\s*-\s*(?!{_DATE})(?:[0-9]+[a-z]*|[a-z](?!\w)))?"
)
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
_LIST_WORD = r"\b(?:und|oder|sowie)\b"
_UNQUALIFIED = re.compile(
    rf"(?:\bregest(?:en)?\s+{_NUMBER_MARKER}|\bregestennummern?\s+"
    rf"|(?:\[\s*ri\s+[a-z0-9]+\s*\]|\bri\s+[a-z0-9]+\b)\s*,?\s*{_NUMBER_MARKER}"
    rf"|(?:^|(?<=[.!?;,)]))\s*(?:(?:siehe|vgl\.?|{_LIST_WORD})\s+)?{_NUMBER_MARKER})"
    rf"(?P<number>{_NUMBER}){_NUMBER_END}"
)
_LIST_SEPARATOR = re.compile(rf"(?:\s*[,;]\s*(?:{_LIST_WORD}\s+)?|\s+{_LIST_WORD}\s+)")
_LIST_ENTRY = re.compile(
    rf"(?:{_LIST_SEPARATOR.pattern}|\s+(?={_NUMBER_MARKER}{_NUMBER}))"
    rf"(?P<marker>{_NUMBER_MARKER})?(?P<number>{_NUMBER}){_NUMBER_END}"
)
_LIST_BOUNDARY = re.compile(rf"\s*(?:[,;:.!?()\[\]]|$|{_LIST_WORD}|{_NUMBER_MARKER}{_NUMBER})")
_LIST_QUALIFIER = re.compile(r"\s*\((?P<note>[^()]*)\)")
_MARKED_NUMBER = re.compile(rf"\b{_NUMBER_MARKER}{_NUMBER}{_NUMBER_END}")
_DATE_OR_QUANTITY = re.compile(
    rf"(?:[0-9]{{1,2}}\.\s*(?:{_MONTH})\b"
    r"|[0-9]{1,2}\.\s*[0-9]{1,2}\.\s*[0-9]{2,4}\b"
    r"|[0-9]{4}-[0-9]{1,2}-[0-9]{1,2}\b"
    rf"|[0-9]+(?:\.[0-9]{{3}})*,[0-9]+(?:\s+(?!{_LIST_WORD})[^\W\d_]+|\s*[%‰])"
    r"|[0-9]+\s*\(\s*(?:jahr(?:e|gang|eszahl)?|anzahl|menge|summe)\b)"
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


def _signature_text(signature: Signature) -> str:
    series, volume, part, number = signature
    if series == "unqualified":
        return number.strip()
    if series == "chmel":
        return f"Chmel{', Anh.' if volume == 'appendix' else ''} n. {number}"
    return f"[RI {series.upper()}] {'Suppl.' if volume == 'supplement' else 'H.'} {part} n. {number}"


_COMBINED_NUMBER = re.compile(r"([0-9]{1,6})([-/])([0-9]{1,6})")


def _combined_signatures(signature: Signature, limit: int) -> list[Signature]:
    """Einzelne Signaturen zu „21-23“ oder „22/30“, höchstens limit, sonst leer."""
    match = _COMBINED_NUMBER.fullmatch(signature[3])
    if match is None or signature[0] == "unqualified":
        return []
    first, last = int(match[1]), int(match[3])
    if match[2] == "/":
        numbers = [first, last]
    else:
        numbers = range(first, last + 1) if 0 < last - first < limit else []
    return [(*signature[:3], str(number)) for number in numbers]


def _after_list_qualifier(text: str, position: int) -> int:
    while qualifier := _LIST_QUALIFIER.match(text, position):
        # A parenthetical citation can refer to a different edition or volume.
        note = qualifier["note"]
        if _SIGNATURE.search(note) or _MARKED_NUMBER.search(note):
            break
        position = qualifier.end()
    return position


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
        resolved_numbers: set[int] = set()
        context: Signature | None = None
        end = 0
        for match in _SIGNATURE.finditer(text):
            signature = _signature(match)
            if (
                context is not None
                and context[0] != "chmel"
                and match["part"] is not None
                and not (match["bracket_series"] or match["series"])
                and _LIST_SEPARATOR.fullmatch(text, end, match.start())
            ):
                signature = (context[0], *signature[1:])
            signatures.add(signature)
            resolved_numbers.add(match.start("number"))
            context = signature
            end = _after_list_qualifier(text, match.end())
            while entry := _LIST_ENTRY.match(text, end):
                number_start = entry.start("number")
                if entry["marker"] is None and (
                    _DATE_OR_QUANTITY.match(text, number_start)
                    or not _LIST_BOUNDARY.match(text, entry.end())
                ):
                    break
                number = re.sub(r"\s+", "", entry["number"])
                signatures.add((*signature[:3], number))
                resolved_numbers.add(number_start)
                end = _after_list_qualifier(text, entry.end())
        # A numbered Regest with no resolvable series or volume cannot identify a record.
        signatures.update(
            ("unqualified", "", "", match[0])
            for match in _UNQUALIFIED.finditer(text)
            if match.start("number") not in resolved_numbers
        )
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

    def unsupported(self, answer: str) -> list[str]:
        """Zitierte Signaturen, zu denen kein Tool-Ergebnis vorliegt, in lesbarer Form."""
        return sorted(map(_signature_text, self._citations(answer).difference(self._records)))

    def _citations(self, answer: str) -> set[Signature]:
        citations: set[Signature] = set()
        for signature in cited_signatures(answer):
            combined = [] if signature in self._records else _combined_signatures(signature, len(self._records))
            # A range is supported only if every record in it was retrieved.
            if combined and all(key in self._records for key in combined):
                citations.update(combined)
            else:
                citations.add(signature)
        return citations

    def finalize(self, answer: str, *, fallback: str | None = None) -> tuple[str, list[Source]]:
        citations = self._citations(answer)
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
