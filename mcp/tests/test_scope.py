"""Datumsparameter (MCP-018, MCP-019)."""

import pytest

from ri_mcp.errors import INVALID_PARAMETER, ToolFailure
from ri_mcp.scope import date_range, none_if_blank, parse_date, place_stem


def test_year_means_first_or_last_day():
    assert parse_date("1442", "date_from", end=False) == "1442-01-01"
    assert parse_date("1442", "date_to", end=True) == "1442-12-31"
    assert parse_date(" 1442-05-30 ", "date_from", end=False) == "1442-05-30"
    assert parse_date(None, "date_from", end=False) is None


@pytest.mark.parametrize("value", ["1442-02-30", "Mai 1442", "14420", "1442-5-3"])
def test_invalid_dates(value):
    with pytest.raises(ToolFailure) as exc:
        parse_date(value, "date_to", end=True)
    assert exc.value.code == INVALID_PARAMETER and exc.value.parameter == "date_to"
    assert "JJJJ" in exc.value.message


def test_date_from_after_date_to():
    with pytest.raises(ToolFailure) as exc:
        date_range("1443", "1442")
    assert exc.value.parameter == "date_from"
    assert date_range("1442", "1442") == ("1442-01-01", "1442-12-31")


def test_none_if_blank():
    assert none_if_blank("  ") is None and none_if_blank("x") == "x" and none_if_blank(None) is None


@pytest.mark.parametrize(
    ("place", "stem"),
    [
        ("Erfurt (Thüringen), Stadt", "Erfurt"),
        ("Frankfurt am Main", "Frankfurt am Main"),
        ("Köln, Stadt", "Köln"),
        (" Wien ", "Wien"),
        ("(Wien)", "(Wien)"),
    ],
)
def test_place_stem(place, stem):
    assert place_stem(place) == stem
