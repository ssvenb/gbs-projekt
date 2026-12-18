"""Fehlerabbildung der Datenbankschicht (MCP-004, MCP-020, MCP-056)."""

from __future__ import annotations

import pytest
from neo4j import READ_ACCESS
from neo4j.exceptions import Neo4jError, ServiceUnavailable

from ri_mcp import db
from ri_mcp.errors import ToolFailure


class FakeSession:
    def __init__(self, error: Exception | None, seen: dict):
        self.error, self.seen = error, seen

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def execute_read(self, work):
        self.seen["read"] = True
        self.seen["timeout"] = getattr(work, "timeout", None)
        if self.error:
            raise self.error
        return [{"n": 1}]

    def execute_write(self, work):  # pragma: no cover - darf nie aufgerufen werden
        raise AssertionError("Schreibtransaktion")


class FakeDriver:
    def __init__(self, error: Exception | None = None):
        self.error, self.seen = error, {}

    def session(self, **kwargs):
        self.seen["access_mode"] = kwargs.get("default_access_mode")
        return FakeSession(self.error, self.seen)


def test_read_uses_read_transaction_with_timeout(monkeypatch):  # MCP-020, MCP-056
    driver = FakeDriver()
    monkeypatch.setattr(db, "_get_driver", lambda: driver)
    assert db.read("RETURN 1 AS n") == [{"n": 1}]
    assert driver.seen == {"access_mode": READ_ACCESS, "read": True, "timeout": 30.0}


@pytest.mark.parametrize(
    ("error", "code"),
    [
        (Neo4jError._hydrate_neo4j(code="Neo.ClientError.Transaction.TransactionTimedOutClientConfiguration",
                                   message="timeout"), "timeout"),
        (Neo4jError._hydrate_neo4j(code="Neo.ClientError.Transaction.TransactionTimedOut",
                                   message="timeout"), "timeout"),
        (ServiceUnavailable("weg"), "db_unavailable"),
        (Neo4jError._hydrate_neo4j(code="Neo.ClientError.Security.Unauthorized", message="auth"),
         "db_unavailable"),
    ],
)
def test_errors_are_mapped(monkeypatch, error, code):  # MCP-004, MCP-020
    monkeypatch.setattr(db, "_get_driver", lambda: FakeDriver(error))
    with pytest.raises(ToolFailure) as exc:
        db.read("RETURN 1 AS n")
    assert exc.value.code == code


@pytest.mark.usefixtures("live_db")
def test_live_database_rejects_writes():  # #12: Community Edition hat keine Rollen
    with pytest.raises(Neo4jError) as exc:
        db.read("CREATE (:SchreibtestMcp) RETURN 1 AS n")
    assert exc.value.code == "Neo.ClientError.Statement.AccessMode"
    assert db.read("MATCH (n:SchreibtestMcp) RETURN count(n) AS n") == [{"n": 0}]
