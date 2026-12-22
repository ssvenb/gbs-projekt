"""Konfiguration aus Umgebungsvariablen (MCP-001, MCP-057, MCP-058).

Eine `.env` im Verzeichnis `mcp/` wird gelesen, falls vorhanden; Werte aus der Umgebung haben
Vorrang. Im Repository steht kein Passwort.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

ENV_FILE = Path(__file__).resolve().parents[2] / ".env"


def _read_env_file(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    if not path.is_file():
        return values
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip().strip("'\"")
    return values


@dataclass(frozen=True)
class Settings:
    neo4j_uri: str
    neo4j_user: str | None
    neo4j_password: str | None
    host: str
    port: int
    wikidata_port: int = 8002


def load_settings(env: dict[str, str] | None = None, env_file: Path | None = ENV_FILE) -> Settings:
    values = _read_env_file(env_file) if env_file else {}
    values.update(os.environ if env is None else env)
    return Settings(
        neo4j_uri=values.get("NEO4J_URI") or "neo4j://localhost:7687",
        neo4j_user=values.get("NEO4J_USER") or None,
        neo4j_password=values.get("NEO4J_PASSWORD") or None,
        host=values.get("MCP_HOST") or "127.0.0.1",
        port=int(values.get("MCP_PORT") or 8001),
        wikidata_port=int(values.get("WIKIDATA_MCP_PORT") or 8002),
    )
