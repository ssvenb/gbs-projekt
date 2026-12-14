from backend.models import ChatRequest, ChatResponse
from backend.agent import RegestaAgent
from backend.mcp_client import MCPClient
from backend.timeline_lookup import TimelineLookupRequest, TimelineLookupResponse, lookup_timeline
from fastapi import FastAPI
from fastapi.responses import StreamingResponse


app = FastAPI(
    title="Regesta Chatbot API",
    version="0.1.0",
)

agent = RegestaAgent()
timeline_mcp = MCPClient()

@app.get("/api/health")
async def health():
    return {"status": "ok"}

@app.post("/api/chat", response_model=ChatResponse)
async def chat(request: ChatRequest):
    return await agent.chat_response(request.message)

@app.post("/api/chat/stream")
async def chat_stream(request: ChatRequest):
    return StreamingResponse(
        agent.stream_chat(request.message),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )

@app.post("/api/timeline/regesta", response_model=TimelineLookupResponse)
async def timeline_regesta(request: TimelineLookupRequest):
    return await lookup_timeline(request, timeline_mcp)
