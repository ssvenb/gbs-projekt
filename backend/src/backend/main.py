from backend.models import ChatRequest, ChatResponse
from fastapi import FastAPI


app = FastAPI(
    title="Regesta Chatbot API",
    version="0.1.0",
)

@app.get("/api/health")
async def health():
    return {"status": "ok"}

@app.post("/api/chat", response_model=ChatResponse)
async def chat(request: ChatRequest):
    return ChatResponse(
        answer=f"Mock response for: {request.message}",
        sources=[],
        visualization=None
    )