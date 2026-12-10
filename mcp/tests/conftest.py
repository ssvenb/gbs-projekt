"""Gemeinsame Fixtures.

Tests mit dem Marker `db` laufen gegen die lokale Neo4j aus `docker-compose.yml` (Zugang aus
der Umgebung bzw. `mcp/.env`, Standard `neo4j`/`password` wie im Compose-File). Ist sie nicht
erreichbar, werden sie übersprungen (MCP-060).
"""

from __future__ import annotations

import os

import pytest

from ri_mcp import chmel, db
from ri_mcp.config import Settings, load_settings


@pytest.fixture
def anyio_backend():
    return "asyncio"


def db_settings() -> Settings:
    s = load_settings()
    if s.neo4j_user is None:
        s = Settings(s.neo4j_uri, "neo4j", os.environ.get("NEO4J_PASSWORD", "password"), s.host, s.port)
    return s


_reachable: bool | None = None


def _db_reachable() -> bool:
    global _reachable
    if _reachable is None:
        db.configure(db_settings())
        try:
            rows = db.read(
                "MATCH (:Department {label: 'RI13'})<-[:PART_OF]-(v:Volume {label: '4'}) RETURN count(v) AS n"
            )
            _reachable = bool(rows and rows[0]["n"])
        except Exception:
            _reachable = False
    return _reachable


@pytest.fixture
def live_db():
    """Echte Datenbank; überspringt den Test, wenn sie nicht erreichbar ist (MCP-060)."""
    if not _db_reachable():
        pytest.skip("Neo4j mit RI-Import nicht erreichbar")
    db.configure(db_settings())
    yield
    db.configure(None)


@pytest.fixture(autouse=True)
def _fresh_state():
    chmel.reset_cache()
    yield
    chmel.reset_cache()
