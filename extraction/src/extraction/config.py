"""Einstellungen aus Umgebungsvariablen bzw. extraction/.env."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path


def load_dotenv(path: Path, override: bool = False) -> None:
    """Einfache .env-Datei lesen; bereits gesetzte Umgebungsvariablen haben Vorrang, außer mit override."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        value = value.strip().strip('"').strip("'")
        if override:
            os.environ[key.strip()] = value
        else:
            os.environ.setdefault(key.strip(), value)


def _json_dict(name: str, raw: str) -> dict:
    """Zusätzliche Request-Parameter als JSON-Objekt, z. B. um das Reasoning abzuschalten."""
    if not raw.strip():
        return {}
    try:
        value = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ValueError(f"{name} ist kein gültiges JSON: {exc}") from exc
    if not isinstance(value, dict):
        raise ValueError(f"{name} muss ein JSON-Objekt sein")
    return value


def _api_keys(many: str, single: str) -> list[str]:
    """LLM_API_KEYS (durch Komma getrennt) für parallele Worker, sonst LLM_API_KEY."""
    keys = [k.strip() for k in many.split(",") if k.strip()]
    return keys or ([single.strip()] if single.strip() else [])


@dataclass
class Settings:
    llm_base_url: str
    llm_model: str
    llm_api_keys: list[str]
    llm_json_mode: bool
    llm_timeout: float
    llm_max_tokens: int
    llm_extra_body: dict
    requests_per_minute: float
    neo4j_uri: str
    neo4j_user: str
    neo4j_password: str


def settings(env_file: Path | None = None) -> Settings:
    """Einstellungen aus .env; eine ausdrücklich angegebene Datei überschreibt die Umgebung."""
    load_dotenv(env_file or Path.cwd() / ".env", override=env_file is not None)
    env = os.environ.get
    return Settings(
        llm_base_url=env("LLM_BASE_URL", "https://integrate.api.nvidia.com/v1"),
        llm_model=env("LLM_MODEL", "nvidia/nemotron-3-ultra-550b-a55b"),
        llm_api_keys=_api_keys(env("LLM_API_KEYS", ""), env("LLM_API_KEY", "")),
        llm_json_mode=env("LLM_JSON_MODE", "false").lower() == "true",
        llm_timeout=float(env("LLM_TIMEOUT", "90")),
        llm_max_tokens=int(env("LLM_MAX_TOKENS", "4000")),
        llm_extra_body=_json_dict("LLM_EXTRA_BODY", env("LLM_EXTRA_BODY", "")),
        requests_per_minute=float(env("REQUESTS_PER_MINUTE", "3")),
        neo4j_uri=env("NEO4J_URI", "bolt://localhost:7687"),
        neo4j_user=env("NEO4J_USER", "neo4j"),
        neo4j_password=env("NEO4J_PASSWORD", "password"),
    )
