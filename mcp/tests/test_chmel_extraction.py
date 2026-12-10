"""Die Dublettenregel in mcp/ ist dieselbe wie in extraction/ (ohne Datenbank).

`ri_mcp/chmel.py` kopiert die Regel aus `extraction/src/extraction/chmel.py`, weil beide
Komponenten getrennte uv-Projekte sind. Dieser Test bricht, sobald eine Seite sich ändert.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

from ri_mcp import chmel

EXTRACTION = Path(__file__).resolve().parents[2] / "extraction" / "src" / "extraction" / "chmel.py"

SAMPLES = [
    "Org. Reg.: <link riregesten:1442-05-30_1_0_13_0_0_558_558>Chmel n. 558</link>; Chmel n. 2, 9. Lit.: Chmel n. 7",
    "Kop. … Chmel n. 558 (nur Querverweis)",
    "Reg.: Chmel, Anh. n. CA-3, CA-4; RTA 16",
    "Reg.: Chmel n.&nbsp;12a; <b>Chmel n. 13</b>",
    "",
]


@pytest.fixture(scope="module")
def extraction_chmel():
    if not EXTRACTION.is_file():
        pytest.skip("extraction/ nicht im Checkout")
    spec = importlib.util.spec_from_file_location("extraction_chmel", EXTRACTION)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_same_patterns(extraction_chmel):
    for name in ("_LINK", "_TAG", "_WS", "_REF", "_SECTION_END", "_NUM"):
        ours, theirs = getattr(chmel, name), getattr(extraction_chmel, name)
        assert (ours.pattern, ours.flags) == (theirs.pattern, theirs.flags), name
    assert list(extraction_chmel.CHMEL_BANDPK) == chmel.CHMEL_BANDPK
    assert extraction_chmel.CHMEL_VOLUME == chmel.CHMEL_VOLUME


@pytest.mark.parametrize("text", SAMPLES)
def test_same_results(extraction_chmel, text):
    assert chmel.reg_section(text) == extraction_chmel.reg_section(text)
    assert chmel.chmel_refs(text) == extraction_chmel.chmel_refs(text)
