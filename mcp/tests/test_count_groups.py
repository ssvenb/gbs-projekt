"""Gruppen je Jahr und Jahrzehnt (MCP-047, MCP-048)."""

from ri_mcp.tools.count_regesta import date_groups

ROWS = [
    {"from_year": 1442, "to_year": 1442, "regesta": 19},
    {"from_year": 1449, "to_year": 1450, "regesta": 1},
    {"from_year": 1445, "to_year": 1445, "regesta": 2},
    {"from_year": None, "to_year": None, "regesta": 5},
]


def test_decades_with_uncertain_group():
    groups = [(g.group, g.regesta) for g in date_groups(ROWS, "decade")]
    assert groups == [("1440er", 21), ("unsicher 1440er–1450er", 1)]


def test_years():
    groups = [(g.group, g.regesta) for g in date_groups(ROWS, "year")]
    assert groups == [("1442", 19), ("1445", 2), ("unsicher 1449–1450", 1)]
