import json
from unittest import result

from openai.types.chat import (
    ChatCompletionMessageParam,
    ChatCompletionToolParam,
)

from backend.llm_client import LLMClient
from backend.mcp_client import MCPClient

# TODO: Das SYSTEM_PROMT sind nur Beispielregeln. Wir müssen noch die genauen Regeln für den historischen Assistenten definieren.
SYSTEM_PROMPT = """
Du bise ein historischer Assistent für die Regesta Imperii.

Deine Aufgabe ist es, historische Fragen zu beantworten.

Regeln:
- Antworte auf Deutch.
- Erfinde keine historischen Fakten. 
- Erfinde keine Quellen oder Regestennummern.
- Wenn dir keineverifizierten Quellen vorliegen, sage deutlich, dass die Antwort nicht durch Quellen belegt ist.
- Für präzise Fragen zu Regesten benotigst du Zugriff auf die Datenbank.
- Wenn du die Antwort nicht weißt, sage "Ich weiß es nicht."
"""

COUNT_QUERY = "MATCH (r:Regesta) RETURN count(r) AS totalRegesta"

TOOLS: list[ChatCompletionToolParam] = [
    {
        "type": "function",
        "function": {
            "name": "count_regesta",
            "description": (
                "Returns the total number of Regesta "
                "in the Neo4j database."
            ),
            "parameters": {
                "type": "object",
                "properties": {},
                "additionalProperties": False,
            },
        },
    }
]


class RegestaAgent:
    def __init__(self):
        self.llm = LLMClient()
        self.mcp = MCPClient()

    async def chat(self, question: str) -> str:
        messages: list[ChatCompletionMessageParam] = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": question},
        ]

        response = await self.llm.complete(messages, tools=TOOLS)

        print("DEBUG - Tool calls:", response.tool_calls)

        if not response.tool_calls:
            return response.content or "Keine Antwort verfügbar."

        messages.append({
            "role": "assistant",
            "content": response.content,
            "tool_calls": [
                tool_call.model_dump()
                for tool_call in response.tool_calls
            ],
        })

        successful_tool_call = False

        for tool_call in response.tool_calls:
            if (
                tool_call.type == "function"
                and tool_call.function.name == "count_regesta"
            ):
                try:
                    arguments = json.loads(
                        tool_call.function.arguments
                    )

                    if arguments != {}:
                        raise ValueError("Unexpected tool arguments")

                    result = await self.mcp.call_tool(
                        "read_neo4j_cypher",
                        {"query": COUNT_QUERY},
                    )

                    print("DEBUG - MCP error:", result.is_error)
                    print("DEBUG - MCP content:", result.content)

                    if result.is_error:
                        raise RuntimeError("MCP tool returned an error")

                    content = "\n".join(
                        item.text
                        for item in result.content
                        if item.type == "text"
                    )

                    if not content:
                        raise ValueError("Empty MCP response")

                    successful_tool_call = True

                except (ValueError, RuntimeError) as error:
                    content = f"Tool error: {error}"
            else:
                content = "Tool not allowed"

            messages.append({
                "role": "tool",
                "tool_call_id": tool_call.id,
                "content": content,
            })

        if not successful_tool_call:
            return (
                "Die Datenbankabfrage konnte nicht "
                "erfolgreich ausgeführt werden."
            )

        final_response = await self.llm.complete(messages)
        return final_response.content or "Keine Antwort verfügbar."