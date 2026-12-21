"""Neo4j-Zugriff: eine Treiberinstanz pro Prozess, nur Lesetransaktionen mit Zeitlimit.

MCP-004 (db_unavailable), MCP-020 (timeout), MCP-055 (nur Abfrageparameter), MCP-056 (Lesetransaktion).
"""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable
from typing import Any, LiteralString, TypeVar

import anyio.to_thread
from neo4j import READ_ACCESS, Driver, GraphDatabase, NotificationMinimumSeverity, unit_of_work
from neo4j import exceptions as neo4j_errors

from ri_mcp.config import Settings, load_settings
from ri_mcp.errors import DB_UNAVAILABLE, TIMEOUT, ToolFailure

log = logging.getLogger(__name__)

QUERY_TIMEOUT_S = 30.0

T = TypeVar("T")

_driver: Driver | None = None
_settings: Settings | None = None
_lock = threading.Lock()


def configure(settings: Settings | None) -> None:
    """Setzt die Konfiguration (Tests) und schließt einen bestehenden Treiber."""
    global _driver, _settings
    with _lock:
        if _driver is not None:
            _driver.close()
        _driver = None
        _settings = settings


def _get_driver() -> Driver:
    global _driver, _settings
    with _lock:
        if _driver is None:
            if _settings is None:
                _settings = load_settings()
            s = _settings
            auth = (s.neo4j_user, s.neo4j_password) if s.neo4j_user else None
            _driver = GraphDatabase.driver(
                s.neo4j_uri,
                auth=auth,
                connection_timeout=5.0,
                connection_acquisition_timeout=10.0,
                max_transaction_retry_time=5.0,
                notifications_min_severity=NotificationMinimumSeverity.OFF,
            )
        return _driver


def _is_timeout(exc: neo4j_errors.Neo4jError) -> bool:
    code = exc.code or ""
    return "TransactionTimedOut" in code or "Terminated" in code


def read(query: LiteralString, **params: Any) -> list[dict[str, Any]]:
    """Führt `query` als Lesetransaktion aus; Parameter gehen nur als Abfrageparameter an Neo4j."""
    return read_tx(lambda tx: tx.run(query, params).data())


def read_tx(work: Callable[[Any], T]) -> T:
    """Führt `work(tx)` als eine Lesetransaktion mit Zeitlimit aus, für mehrere Abfragen nacheinander."""
    timed = unit_of_work(timeout=QUERY_TIMEOUT_S)(work)
    try:
        with _get_driver().session(default_access_mode=READ_ACCESS) as session:
            return session.execute_read(timed)
    except neo4j_errors.Neo4jError as exc:
        if _is_timeout(exc):
            raise ToolFailure(
                TIMEOUT,
                f"Die Datenbankabfrage hat länger als {QUERY_TIMEOUT_S:.0f} Sekunden gedauert und "
                "wurde abgebrochen. Bitte die Anfrage mit Filtern (heft, Datum) eingrenzen.",
            ) from exc
        if isinstance(exc, (neo4j_errors.AuthError, neo4j_errors.DatabaseUnavailable)):
            raise _unavailable() from exc
        raise
    except (neo4j_errors.DriverError, OSError) as exc:
        raise _unavailable() from exc


def _unavailable() -> ToolFailure:
    return ToolFailure(DB_UNAVAILABLE, "Die Neo4j-Datenbank ist nicht erreichbar.")


async def aread(query: LiteralString, **params: Any) -> list[dict[str, Any]]:
    """`read` in einem Worker-Thread, damit der Event-Loop des Servers nicht blockiert."""
    return await anyio.to_thread.run_sync(lambda: read(query, **params))
