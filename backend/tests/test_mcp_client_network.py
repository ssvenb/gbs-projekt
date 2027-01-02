import unittest
from contextlib import asynccontextmanager
from unittest.mock import AsyncMock, MagicMock, patch

from backend.mcp_client import MCPClient, NETWORK_MAX_SSE_EVENT_SIZE


class MCPNetworkTransportTests(unittest.IsolatedAsyncioTestCase):
    async def test_only_person_network_gets_the_larger_bounded_event_limit(self):
        @asynccontextmanager
        async def transport(*_args, **_kwargs):
            yield (object(), object())

        session = MagicMock()
        session.__aenter__ = AsyncMock(return_value=session)
        session.__aexit__ = AsyncMock(return_value=None)
        session.initialize = AsyncMock()
        session.call_tool = AsyncMock(return_value=object())
        session.list_tools = AsyncMock(return_value=MagicMock(tools=[]))

        with patch("backend.mcp_client.streamable_http_client", side_effect=transport) as connection, \
             patch("backend.mcp_client.ClientSession", return_value=session):
            client = MCPClient()
            await client.call_tool("person_network", {"limit": 30})
            connection.assert_called_with(client.server_url, max_sse_event_size=NETWORK_MAX_SSE_EVENT_SIZE)
            await client.call_tool("find_entity", {"name": "Friedrich"})
            connection.assert_called_with(client.server_url)
            await client.list_tools()
            connection.assert_called_with(client.server_url)
