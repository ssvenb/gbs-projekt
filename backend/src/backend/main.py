from backend.models import ChatRequest, ChatResponse
from backend.agent import RegestaAgent
from fastapi import FastAPI
from fastapi.responses import StreamingResponse


app = FastAPI(
    title="Regesta Chatbot API",
    version="0.1.0",
)

agent = RegestaAgent()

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
