"""Konfiguration aus der Umgebung (MCP-001, MCP-057, MCP-058)."""

from ri_mcp.config import load_settings


def test_defaults(tmp_path):
    s = load_settings(env={}, env_file=tmp_path / "missing")
    assert (s.neo4j_uri, s.host, s.port) == ("neo4j://localhost:7687", "127.0.0.1", 8001)
    assert s.neo4j_user is None and s.neo4j_password is None


def test_env_file_and_environment(tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text("NEO4J_USER=reader\nNEO4J_PASSWORD='geheim'\nMCP_PORT=9000\n# Kommentar\n")
    s = load_settings(env={"MCP_PORT": "9100", "NEO4J_URI": "bolt://db:7687"}, env_file=env_file)
    assert (s.neo4j_user, s.neo4j_password) == ("reader", "geheim")
    assert s.port == 9100 and s.neo4j_uri == "bolt://db:7687"


def test_wikidata_port():
    assert load_settings({}, None).wikidata_port == 8002
    assert load_settings({"WIKIDATA_MCP_PORT": "9002"}, None).wikidata_port == 9002
