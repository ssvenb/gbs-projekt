"""Integration: Server über Streamable HTTP unter /mcp/, angesprochen wie vom Backend (MCP-001, MCP-003).

Der Client ist derselbe wie in `backend/src/backend/mcp_client.py` (`streamable_http_client`).
"""

from __future__ import annotations

import json
import socket
import threading
import time

import pytest
import uvicorn
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

from ri_mcp.server import HTTP_PATH, create_server

pytestmark = pytest.mark.anyio


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture
def http_url():
    port = free_port()
    app = create_server().streamable_http_app(streamable_http_path=HTTP_PATH)
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    for _ in range(100):
        if server.started:
            break
        time.sleep(0.05)
    yield f"http://127.0.0.1:{port}{HTTP_PATH}"
    server.should_exit = True
    thread.join(timeout=5)


async def call(url: str, name: str | None, arguments: dict | None = None):
    async with streamable_http_client(url) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            if name is None:
                return (await session.list_tools()).tools
            return await session.call_tool(name, arguments=arguments or {})


async def test_tools_over_http(http_url):  # MCP-001, MCP-002
    tools = await call(http_url, None)
    assert len(tools) == 7


async def test_error_over_http(http_url):  # MCP-016, MCP-021
    result = await call(http_url, "search_regesta", {"limit": 500})
    assert result.is_error
    assert json.loads(result.content[0].text)["error"]["parameter"] == "limit"


async def test_tool_call_over_http(http_url, live_db):  # MCP-003, MCP-005
    result = await call(http_url, "get_regest", {"identifier": "[RI XIII] H. 4 n. 41"})
    assert not result.is_error
    assert result.structured_content == json.loads(result.content[0].text)
    assert result.structured_content["regest"]["identifier"] == "[RI XIII] H. 4 n. 41"
