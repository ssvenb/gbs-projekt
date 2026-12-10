"""Regel für Chmel-Dubletten (MCP-022, MCP-038)."""

from ri_mcp.chmel import chmel_refs, find_pairs, reg_section

TEXT = (
    "Org. im StadtA Frankfurt. Reg.: <link riregesten:1442-05-30_1_0_13_0_0_558_558>Chmel n. 558</link>, "
    "Chmel n. 559, 560; Chmel, Anh. n. CA-3. Lit.: Chmel n. 999"
)


def test_reg_section_stops_at_lit():
    assert reg_section(TEXT).startswith("Reg.:")
    assert "999" not in reg_section(TEXT)
    assert reg_section("Org. … Chmel n. 5") == ""


def test_chmel_refs():
    links, numbers = chmel_refs(TEXT)
    assert links == {"1442-05-30_1_0_13_0_0_558_558"}
    assert numbers == {"Chmel n. 558", "Chmel n. 559", "Chmel n. 560", "Chmel, Anh. n. CA-3"}
    assert chmel_refs(None) == (set(), set())


def test_find_pairs_and_partners():
    heft = [
        {"uuid": "h21", "text": TEXT},
        {"uuid": "h22", "text": "Reg.: Chmel n. 558"},
        {"uuid": "h23", "text": "Kop. … Chmel n. 558"},  # nur Querverweis
    ]
    chmel = [
        {"uuid": "c558", "identifier": "Chmel n. 558", "exchange": "1442-05-30_1_0_13_0_0_558_558"},
        {"uuid": "c559", "identifier": "Chmel n. 559", "exchange": None},
        {"uuid": "ca3", "identifier": "Chmel, Anh. n. CA-3", "exchange": "x"},
    ]
    dups = find_pairs(heft, chmel)
    assert dups.chmel_uuids == ["c558", "c559", "ca3"]
    assert dups.partners("h21") == ["c558", "c559", "ca3"]
    assert dups.partners("c558") == ["h21", "h22"]
    assert dups.partners("h23") == []
