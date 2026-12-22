"""Wikidata-MCP-Server: eigener Prozess neben dem Neo4j-Server (MCP-068). Start: `wikidata-mcp`."""

from __future__ import annotations

from mcp.types import ToolAnnotations

from ri_mcp.config import load_settings
from ri_mcp.server import HTTP_PATH, RiMCPServer
from ri_mcp.wikidata import tools

TOOLS = {
    "search_wikidata": (tools.search_wikidata, tools.SEARCH_DESCRIPTION),
    "wikidata_profile": (tools.wikidata_profile, tools.PROFILE_DESCRIPTION),
}

INSTRUCTIONS = (
    "Externe Angaben aus Wikidata zu Personen und Orten. Jedes Ergebnis trägt source.external = true und ist "
    "kein Beleg für ein Regest."
)


def create_server() -> RiMCPServer:
    server = RiMCPServer(name="wikidata", instructions=INSTRUCTIONS)
    server.tool_names = list(TOOLS)
    for name, (function, description) in TOOLS.items():
        server.add_tool(
            function,
            name=name,
            description=description,
            annotations=ToolAnnotations(read_only_hint=True, open_world_hint=True),
            structured_output=True,
        )
    return server


def main() -> None:
    settings = load_settings()
    create_server().run(
        "streamable-http", host=settings.host, port=settings.wikidata_port, streamable_http_path=HTTP_PATH,
    )


if __name__ == "__main__":
    main()
