"""Lucene-Abfrage der unscharfen Suche (#160, MCP-062, MCP-063), ohne Datenbank."""

from ri_mcp import fuzzy


def test_escape_masks_lucene_syntax():
    assert fuzzy.escape('a+b:(c)"~*?\\/') == 'a\\+b\\:\\(c\\)\\"\\~\\*\\?\\\\\\/'
    assert fuzzy.escape("x&&y||!z") == "x\\&\\&y\\|\\|\\!z"


def test_phrase_fuzzy_words_from_four_characters():
    assert fuzzy.phrase("Nurenberg") == "nurenberg~2"
    assert fuzzy.phrase("Zinss") == "zinss~1"  # bis 6 Zeichen eine Änderung
    assert fuzzy.phrase("Kg. F. Nurenberg") == "nurenberg~2"  # kurze Wörter fallen weg
    assert fuzzy.phrase("Wiener Neustat") == "(wiener~1 AND neustat~2)"
    assert fuzzy.phrase("der Kg.") is None
    assert fuzzy.phrase("„Franckfurth“,") == "franckfurth~2"  # Satzzeichen am Rand


def test_phrase_keeps_injection_as_text():
    assert fuzzy.phrase("') RETURN 1 //") == "return~1"
    assert fuzzy.phrase('a+b:(c"~*') is None


def test_any_of_joins_alternatives():
    assert fuzzy.any_of(["Lantfride", "zinss"]) == "lantfride~2 OR zinss~1"
    assert fuzzy.any_of(["Kg.", "zinss"]) == "zinss~1"
    assert fuzzy.any_of(["Kg."]) is None
