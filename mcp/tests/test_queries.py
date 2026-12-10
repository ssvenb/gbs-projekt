"""Die festen Cypher-Texte halten die gemeinsamen Regeln ein (MCP-022, MCP-025, MCP-032, MCP-054)."""

import re

import pytest

from ri_mcp.scope import SCOPE_WHERE
from ri_mcp.server import TOOL_MODULES

WRITE = re.compile(r"\b(CREATE|MERGE|DELETE|DETACH|SET|REMOVE|LOAD\s+CSV|apoc\.cypher)\b", re.IGNORECASE)


def queries():
    for module in TOOL_MODULES:
        for name in ("QUERY", "REFS_QUERY", "TOTAL_QUERY"):
            if hasattr(module, name):
                yield f"{module.NAME}.{name}", getattr(module, name)
        for key, query in getattr(module, "QUERIES", {}).items():
            yield f"{module.NAME}.QUERIES[{key}]", query


@pytest.mark.parametrize(("name", "query"), list(queries()))
def test_role_queries_skip_rejected(name, query):  # MCP-032
    if "ri:appearsIn" in query:
        assert "'rejected'" in query, name


@pytest.mark.parametrize(("name", "query"), list(queries()))
def test_queries_only_read(name, query):  # MCP-054, MCP-056
    assert not WRITE.search(query), name


def test_scope_rules():  # MCP-022, MCP-025
    assert "$chmel_dups" in SCOPE_WHERE and "startDateWrong" in SCOPE_WHERE and "endDateWrong" in SCOPE_WHERE
    assert "r.startDate <= $date_to" in SCOPE_WHERE and "r.endDate >= $date_from" in SCOPE_WHERE
