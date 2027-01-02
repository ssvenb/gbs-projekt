
from typing import Any, Literal

from pydantic import BaseModel, Field

from backend.models import Source
from backend.visualization import Visualization


class TextDelta(BaseModel):
    text: str


class RoundStart(BaseModel):
    round: int


class ToolStart(BaseModel):
    id: str
    name: str
    arguments: dict[str, Any] = Field(default_factory=dict)


class ToolEnd(BaseModel):
    id: str
    status: Literal["success", "error"]
    summary: dict[str, Any] = Field(default_factory=dict)


class SourcesData(BaseModel):
    sources: list[Source] = Field(default_factory=list)


class VisualizationData(BaseModel):
    visualization: Visualization = Field(default_factory=Visualization)


class ErrorData(BaseModel):
    message: str


class RequestMetadata(BaseModel):
    model: str
    duration_seconds: float


class DoneData(BaseModel):
    pass


StreamEventName = Literal[
    "round_start",
    "reasoning_delta",
    "answer_delta",
    "tool_start",
    "tool_end",
    "sources",
    "visualization",
    "usage",
    "metadata",
    "error",
    "done",
]


def format_sse(
    event: StreamEventName,
    data: BaseModel,
) -> str:
    return (
        f"event: {event}\n"
        f"data: {data.model_dump_json()}\n\n"
    )
