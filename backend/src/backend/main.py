from backend.models import ChatRequest, ChatResponse
from backend.agent import RegestaAgent
from fastapi import FastAPI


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
    answer = await agent.chat(request.message)

    return ChatResponse(
        answer=answer,
        sources=[],  # TODO: Implement source retrieval
        visualization=None,  # TODO: Implement visualization if needed
    )