from openai import AsyncOpenAI

from backend.config import settings

class LLMClient:
    def __init__(self):
        self.client = AsyncOpenAI(
            base_url=settings.llm_base_url,
            api_key=settings.llm_api_key,
        )
        self.model = settings.llm_model

    async def generate(self, message: str) -> str:
        response = await self.client.chat.completions.create(
            model=self.model,
            messages=[
                {
                    "role": "system",
                    "content": "Du bist ein hilfreicher Assistent, der auf Fragen antwortet und relevante Quellen bereitstellt."
                },
                {
                    "role": "user", 
                    "content": message
                }
            ],
        )
        return response.choices[0].message.content or ""