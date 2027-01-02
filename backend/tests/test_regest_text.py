import json
import os
import unittest
from unittest.mock import AsyncMock, patch

import httpx
from mcp.types import CallToolResult, TextContent

with patch.dict(os.environ, {
    "LLM_BASE_URL": "http://llm.test/v1",
    "LLM_MODEL": "test-model",
    "MCP_NEO4J_URL": "http://mcp.test/mcp/",
}):
    from backend.main import app
    from backend.mcp_client import MCPClient


class RegestTextTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.mcp = AsyncMock(spec=MCPClient)
        self.enterContext(patch("backend.main.source_mcp", self.mcp))
        self.http = await self.enterAsyncContext(httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://backend.test",
        ))

    async def test_requests_only_selected_regest_full_text(self):
        identifier = "[RI XIII] H. 4 n. 41"
        self.mcp.call_tool.return_value = CallToolResult(
            content=[], structured_content={"regest": {"summary": "Ganzer Regestentext"}},
        )
        response = await self.http.get("/api/sources/regest", params={"identifier": identifier})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"text": "Ganzer Regestentext"})
        self.mcp.call_tool.assert_awaited_once_with(
            "get_regest", {"identifier": identifier, "full_text": True},
        )

    async def test_missing_text_and_text_only_mcp_result(self):
        self.mcp.call_tool.return_value = CallToolResult(
            content=[TextContent(type="text", text=json.dumps({"regest": None}))],
        )
        response = await self.http.get("/api/sources/regest", params={"identifier": "Chmel n. 558"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"text": None})

    async def test_tool_error_is_reported(self):
        self.mcp.call_tool.return_value = CallToolResult(content=[], is_error=True)
        response = await self.http.get("/api/sources/regest", params={"identifier": "Chmel n. 558"})
        self.assertEqual(response.status_code, 502)
