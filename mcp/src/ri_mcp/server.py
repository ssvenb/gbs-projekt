"""Neo4j-MCP-Server: Registrierung der Tools, zentrale Fehlerabbildung, Start (MCP-001, MCP-002).

Es gibt kein Tool, das Cypher des Aufrufers ausführt (MCP-054).
"""

from __future__ import annotations

import logging
from typing import Any

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import ValidationError

from ri_mcp.config import load_settings
from ri_mcp.errors import INTERNAL_ERROR, ToolFailure, error_result, from_validation_error, unknown_tool
from ri_mcp.tools import (
    co_recipients, count_regesta, find_entity, get_regest, itinerary, legal_acts, person_network,
    regesta_by_entity, search_regesta,
)

log = logging.getLogger(__name__)

HTTP_PATH = "/mcp/"  # MCP_NEO4J_URL im Backend: http://127.0.0.1:8001/mcp/

TOOL_MODULES = [
    search_regesta, get_regest, find_entity, regesta_by_entity, itinerary, count_regesta, co_recipients,
    legal_acts, person_network,
]

TOOL_NAMES = [module.NAME for module in TOOL_MODULES]

INSTRUCTIONS = (
    "Tools für die Regesten Kaiser Friedrichs III. (Regesta Imperii XIII) in Neo4j. Jedes Ergebnis "
    "enthält das Feld query mit den angewandten Parametern; Regesten tragen identifier und url als Beleg."
)


class RiMCPServer(MCPServer):
    """MCPServer, der jeden Tool-Fehler als `isError` mit `{"error": {...}}` meldet (MCP-021)."""

    tool_names: list[str] = TOOL_NAMES

    async def call_tool(self, name: str, arguments: dict[str, Any], context: Any = None) -> Any:
        if name not in self.tool_names:
            return error_result(unknown_tool(name, self.tool_names))
        try:
            return await super().call_tool(name, arguments, context)
        except ToolError as exc:
            cause = exc.__cause__
            if isinstance(cause, ToolFailure):
                return error_result(cause)
            if isinstance(cause, ValidationError):
                return error_result(from_validation_error(cause))
            log.exception("Tool %r ist abgestürzt", name, exc_info=cause)
            return error_result(ToolFailure(INTERNAL_ERROR, "Interner Fehler im MCP-Server."))


def create_server() -> RiMCPServer:
    server = RiMCPServer(name="ri-neo4j", instructions=INSTRUCTIONS)
    for module in TOOL_MODULES:
        server.add_tool(
            getattr(module, module.NAME),
            name=module.NAME,
            description=module.DESCRIPTION,
            annotations=ToolAnnotations(read_only_hint=True, open_world_hint=False),
            structured_output=True,
        )
    return server


mcp = create_server()


def main() -> None:
    settings = load_settings()
    mcp.run(
        "streamable-http",
        host=settings.host,
        port=settings.port,
        streamable_http_path=HTTP_PATH,
    )


if __name__ == "__main__":
    main()
