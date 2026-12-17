"""Aufbereitung der Regest-Einträge (MCP-008 bis MCP-011, MCP-014, MCP-026, MCP-028, MCP-030)."""

import json

from ri_mcp.models import (
    clean_text, date_uncertain, entity_type, item, page_fields, page_rows, place_inferred, ref, shorten,
    url_for,
)

ROW = {
    "uuid": "u1",
    "identifier": "[RI XIII] H. 4 n. 21",
    "exchangeIdentifier": "ri_1442-05-30_000001_000001_013_004_000_009591_0000000021",
    "urn": "1442-05-30_1_0_13_4_0_9591_21",
    "url": "http://www.regesta-imperii.de/id/1442-05-30_1_0_13_4_0_9591_21",
    "date": "1442 Mai 30",
    "start_date": "1442-05-30",
    "end_date": "1442-05-30",
    "sorting": "013_000_004_000021_0000000021",
    "place_original": "Frankfurt",
    "place": "Frankfurt am Main",
    "summary": "Kg. F. quittiert[1] der Stadt Frankfurt.",
}


def test_url_from_database():  # MCP-009
    expected = "https://www.regesta-imperii.de/id/b71affcd-2f60-4bec-8d81-bb12c42e5b7f"
    assert url_for(expected.replace("https", "http")) == expected
    assert url_for(expected) == expected


def test_invalid_url_is_dropped():  # MCP-009
    for url in (
        None, "", "1442-05-30_1_0_13_4_0_9591_21", "http://www.regesta-imperii.de/id/",
        "http://www.regesta-imperii.de/id/a b", "http://example.org/id/1442-05-30_1_0_13_4_0_9591_21",
    ):
        assert url_for(url) is None


def test_ref_without_url_has_no_link():  # MCP-009
    assert ref({**ROW, "url": None}).url is None


def test_footnote_marks_removed():  # MCP-030
    assert clean_text("quittiert[1] der Stadt [12] Frankfurt") == "quittiert der Stadt Frankfurt"
    assert clean_text("im Jahr [1442]") == "im Jahr [1442]"  # Jahreszahlen bleiben
    assert clean_text(None) is None


def test_shorten():  # MCP-014, MCP-015
    assert shorten("abc", 3) == ("abc", False)
    text, cut = shorten("x" * 301, 300)
    assert cut and len(text) == 300 and text.endswith("…")
    assert shorten(None, 300) == (None, False)


def test_date_uncertain():  # MCP-026
    assert not date_uncertain("1442 Mai 30", "1442-05-30", "1442-05-30")
    assert date_uncertain("[1442 Mai 30]", "1442-05-30", "1442-05-30")
    assert date_uncertain("1467", "1467-01-01", "1467-12-31")


def test_place_inferred():  # MCP-028
    assert place_inferred("[Frankfurt]")
    assert place_inferred(" [Graz]<sup>1</sup>")
    assert not place_inferred("Frankfurt")
    assert not place_inferred(None)


def test_item_has_all_fields_and_is_json():  # MCP-006, MCP-008, MCP-010
    data = item(ROW).model_dump()
    assert set(data) == {
        "identifier", "exchangeIdentifier", "urn", "url", "date", "start_date", "end_date",
        "date_uncertain", "place", "place_inferred", "summary", "summary_truncated",
    }
    assert data["url"] == "https://www.regesta-imperii.de/id/1442-05-30_1_0_13_4_0_9591_21"
    assert data["summary"] == "Kg. F. quittiert der Stadt Frankfurt."
    assert json.loads(json.dumps(data)) == data


def test_item_truncates_summary():  # MCP-014
    data = item({**ROW, "summary": "a" * 1000})
    assert len(data.summary) == 300 and data.summary_truncated


def test_page_fields():  # MCP-011
    assert page_fields(19, 0, 25, 19)["truncated"] is False
    assert page_fields(30, 0, 25, 25)["truncated"] is True
    assert page_fields(30, 25, 25, 5)["truncated"] is False
    assert page_fields(0, 0, 25, 0) == {"total": 0, "offset": 0, "limit": 25, "truncated": False}


def test_page_rows_sorts_by_position():
    rows = [{"total": 2, "items": [{"pos": 1, "item": "b"}, {"pos": 0, "item": "a"}]}]
    assert page_rows(rows) == (2, [{"pos": 0, "item": "a"}, {"pos": 1, "item": "b"}])
    assert page_rows([]) == (0, [])


def test_entity_type():
    assert entity_type(["Entity", "Place"]) == "Place"
    assert entity_type(["Entity"]) is None
