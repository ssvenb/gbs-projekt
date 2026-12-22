from typing import Any

from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
from mcp.types import CallToolResult, Tool

from backend.config import settings


class MCPClient:
    def __init__(self, server_url: str | None = None):
        self.server_url = server_url or settings.mcp_neo4j_url

    async def list_tools(self) -> list[Tool]:
        async with streamable_http_client(self.server_url) as (
            read,
            write,
        ):
            async with ClientSession(read, write) as session:
                await session.initialize()
                result = await session.list_tools()
                return result.tools

    async def call_tool(
        self,
        name: str,
        arguments: dict[str, Any],
    ) -> CallToolResult:
        async with streamable_http_client(self.server_url) as (
            read,
            write,
        ):
            async with ClientSession(read, write) as session:
                await session.initialize()
                return await session.call_tool(
                    name,
                    arguments=arguments,
                )
