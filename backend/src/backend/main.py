from collections.abc import AsyncGenerator
from contextlib import aclosing
import json

from pydantic import BaseModel

from backend.models import ChatRequest, ChatResponse
from backend.agent import RegestaAgent, MCPUnavailableError, MCP_FAILURE_MESSAGE
from backend.chat_usage import ChatUsage
from backend.mcp_client import MCPClient
from backend.timeline_lookup import TimelineLookupRequest, TimelineLookupResponse, lookup_timeline
from backend.llm_errors import LLMUnavailableError, LLM_FAILURE_MESSAGE
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import StreamingResponse
from starlette.types import Receive, Scope, Send


app = FastAPI(
    title="Regesta Chatbot API",
    version="0.1.0",
)

agent = RegestaAgent()
timeline_mcp = MCPClient()
source_mcp = MCPClient()


class RegestText(BaseModel):
    text: str | None


@app.get("/api/sources/regest", response_model=RegestText)
async def regest_text(identifier: str = Query(min_length=1, max_length=256)):
    try:
        result = await source_mcp.call_tool("get_regest", {"identifier": identifier, "full_text": True})
        if result.is_error:
            raise ValueError("get_regest returned a tool error")
        if result.structured_content is not None:
            data = result.structured_content
        else:
            text, = (item.text for item in result.content if item.type == "text")
            data = json.loads(text)
        regest = data.get("regest")
        return RegestText(text=regest.get("summary") if isinstance(regest, dict) else None)
    except Exception:
        raise HTTPException(status_code=502, detail="Der Regestentext konnte nicht abgerufen werden.") from None


class ChatStreamingResponse(StreamingResponse):
    def __init__(self, events: AsyncGenerator[str], usage: ChatUsage) -> None:
        super().__init__(
            events,
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "X-Accel-Buffering": "no",
            },
        )
        self._events = events
        self._usage = usage

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        try:
            # A disconnect can leave the generator suspended while ASGI sends an event.
            async with aclosing(self._events):
                await super().__call__(scope, receive, send)
        finally:
            # Also cover a disconnect before the generator starts.
            self._usage.finish("cancelled")


@app.get("/api/health")
async def health():
    return {"status": "ok"}


@app.get("/api/model")
async def active_model():
    return {"model": agent.llm.model}

@app.post("/api/chat", response_model=ChatResponse)
async def chat(request: ChatRequest):
    try:
        return await agent.chat_response(request.message, session_id=request.session_id)
    except MCPUnavailableError:
        raise HTTPException(status_code=503, detail=MCP_FAILURE_MESSAGE) from None
    except LLMUnavailableError:
        raise HTTPException(status_code=503, detail=LLM_FAILURE_MESSAGE) from None

@app.post("/api/chat/stream")
async def chat_stream(request: ChatRequest):
    usage = ChatUsage(
        "streaming", getattr(agent.llm, "model", None), session_id=request.session_id, question=request.message,
    )
    return ChatStreamingResponse(agent.stream_chat(request.message, usage=usage), usage)

@app.post("/api/timeline/regesta", response_model=TimelineLookupResponse)
async def timeline_regesta(request: TimelineLookupRequest):
    return await lookup_timeline(request, timeline_mcp)
