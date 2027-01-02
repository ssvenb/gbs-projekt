from pydantic import BaseModel, Field

from backend.visualization import Visualization


class ChatRequest(BaseModel):
    message: str
    # Chosen by the frontend once per page load; only letters, digits and dashes (file name).
    session_id: str | None = Field(default=None, pattern=r"^[A-Za-z0-9-]{8,64}$")


class SourceText(BaseModel):
    text: str
    truncated: bool


class SourceRole(BaseModel):
    uuid: str | None = None
    label: str | None = None
    type: str | None = None
    role: str | None = None
    source: str


class Source(BaseModel):
    identifier: str
    url: str | None = None
    exchange_identifier: str | None = None
    urn: str | None = None
    date: str | None = None
    start_date: str | None = None
    end_date: str | None = None
    date_uncertain: bool | None = None
    place: str | None = None
    place_original: str | None = None
    place_inferred: bool | None = None
    summary: str | None = None
    summary_truncated: bool | None = None
    text: str | None = None
    text_truncated: bool | None = None
    original_date: SourceText | None = None
    archival_history: SourceText | None = None
    verso_note: SourceText | None = None
    footnotes: SourceText | None = None
    entities: list[SourceRole] = Field(default_factory=list)
    roles: list[SourceRole] = Field(default_factory=list)
    duplicates: list[str] = Field(default_factory=list)
    cited: bool = False


class ChatTokenUsage(BaseModel):
    input_tokens: int | None
    output_tokens: int | None
    llm_calls: int


class ChatResponse(BaseModel):
    answer: str
    sources: list[Source]
    visualization: Visualization = Field(default_factory=Visualization)
    usage: ChatTokenUsage
    model: str | None = None
    duration_seconds: float | None = None
