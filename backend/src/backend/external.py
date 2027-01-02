"""Externe Angaben aus Wikidata für den Steckbrief (#45).

Sie sind kein Beleg für Regesten und erscheinen nie in den Quellen einer Antwort.
"""

import json
import logging
from typing import Literal

from pydantic import BaseModel, Field, FiniteFloat, ValidationError

logger = logging.getLogger(__name__)

# Only these tools of the Wikidata MCP server are offered to the LLM.
EXTERNAL_TOOLS = frozenset({"search_wikidata", "wikidata_profile"})

EXTERNAL_ONLY_NOTE = (
    "**Externe Quelle:** Diese Antwort stützt sich nur auf Wikidata, nicht auf die Regesta Imperii.\n\n"
)

EXTERNAL_FAILURE = json.dumps({"error": {
    "code": "wikidata_unavailable", "message": "Wikidata ist gerade nicht erreichbar.", "parameter": None,
}}, ensure_ascii=False)

WIKIDATA_PROMPT = """
Externe Quelle Wikidata:
- search_wikidata und wikidata_profile liefern Angaben aus Wikidata, nicht aus den Regesta Imperii.
  Nutze sie nur, wenn die Frage nach einer Person oder einem Ort selbst fragt (z. B. „Wer war …?“,
  „Wo liegt …?“, Lebensdaten, Familie), nicht für Fragen nach Urkunden, Empfängern oder Zahlen.
- Suche auch dann zuerst mit find_entity in den Regesta Imperii. Rufe danach einen Steckbrief ab, bei
  einem Vergleich höchstens zwei.
- Prüfe vor wikidata_profile, ob Name, Amt und Lebensdaten des Kandidaten zur gesuchten Person passen.
  Ist die Zuordnung unsicher, sage das.
- Schreibe Angaben aus Wikidata in einen eigenen Absatz, der mit „Externe Quelle: Wikidata“ beginnt, und
  nenne den Link url aus dem Steckbrief. Vermische sie nicht mit Aussagen aus Regesten und belege sie nicht
  mit einer Regestensignatur.
- Schlägt ein Aufruf fehl, wiederhole ihn nicht. Beantworte die Frage aus den
  Regesten und sage, dass Wikidata gerade nicht erreichbar ist.
"""

_ITEM_URL = r"^https://www\.wikidata\.org/wiki/Q[0-9]+$"


class ExternalSource(BaseModel):
    name: Literal["Wikidata"]
    external: Literal[True]
    url: str = Field(pattern=r"^https://www\.wikidata\.org/$")
    license: str
    note: str


class ProfileLink(BaseModel):
    qid: str
    label: str | None
    url: str = Field(pattern=_ITEM_URL)


class ProfilePosition(ProfileLink):
    start: str | None
    end: str | None


class ProfileData(BaseModel):
    qid: str
    kind: Literal["person", "place", "other"]
    label: str | None
    description: str | None
    url: str = Field(pattern=_ITEM_URL)
    wikipedia: str | None = Field(pattern=r"^https://de\.wikipedia\.org/wiki/\S+$")
    image: str | None = Field(pattern=r"^https://commons\.wikimedia\.org/wiki/File:\S+$")
    gnd: str | None
    birth: str | None
    death: str | None
    birth_place: list[ProfileLink]
    death_place: list[ProfileLink]
    positions: list[ProfilePosition]
    occupations: list[ProfileLink]
    father: list[ProfileLink]
    mother: list[ProfileLink]
    spouses: list[ProfileLink]
    children: list[ProfileLink]
    country: list[ProfileLink]
    located_in: list[ProfileLink]
    latitude: FiniteFloat | None
    longitude: FiniteFloat | None


class ExternalProfile(BaseModel):
    source: ExternalSource
    profile: ProfileData


def collect_profile(profiles: list[ExternalProfile], data: object) -> None:
    # Text-only MCP results may supply one JSON object per content block.
    for payload in data if isinstance(data, list) else [data]:
        try:
            result = ExternalProfile.model_validate(payload, strict=True)
        except ValidationError:
            logger.warning("Ignoring malformed profile from wikidata_profile")
            continue
        if all(known.profile.qid != result.profile.qid for known in profiles):
            profiles.append(result)
