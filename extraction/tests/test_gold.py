import pytest

from extraction.gold import (
    MISSING_COLUMNS, REVIEW_COLUMNS, agreement, annotations_from_rows, pick_hefte, read_csv, render_markdown,
    render_score, sample_regests, score, short_id, write_csv,
)
from extraction.model import Regest


def regests(heft, n):
    return [Regest(uuid=f"{heft}-{i}", identifier=f"[RI XIII] H. {heft} n. {i}", heft=heft, nr=str(i),
                   fields={"Summary": f"Text {i}"}) for i in range(1, n + 1)]


def review(*urteile, regest="H. 4 n. 1", art="Rolle", kategorie="payer"):
    return [{"id": f"k{i}", "regest": regest, "art": art, "kategorie": kategorie, "urteil": u}
            for i, u in enumerate(urteile)]


def test_short_id():
    assert short_id("[RI XIII] H. 4 n. 35") == "H. 4 n. 35"


def test_hefte_always_include_h4_and_are_reproducible():
    available = [str(n) for n in range(1, 41)] + ["Chmel", "Suppl. 1"]
    first = pick_hefte(available, 4, seed=40)
    assert first[0] == "4" and len(first) == 5 and len(set(first)) == 5
    assert "Chmel" not in first and "Suppl. 1" not in first
    assert first == pick_hefte(available, 4, seed=40)
    assert first[1:] == sorted(first[1:], key=int)


def test_hefte_errors():
    with pytest.raises(ValueError, match="Heft 4"):
        pick_hefte(["1", "2"], 1, seed=1)
    with pytest.raises(ValueError, match="nur 1"):
        pick_hefte(["4", "5"], 2, seed=1)


def test_sample_is_reproducible_in_heft_order_and_capped():
    heft = regests("7", 100)
    a = sample_regests(heft, 30, seed=40)
    assert len(a) == 30 and a == sample_regests(heft, 30, seed=40)
    assert [int(r.nr) for r in a] == sorted(int(r.nr) for r in a)
    assert a != sample_regests(regests("8", 100), 30, seed=40)  # anderer Seed je Heft
    assert len(sample_regests(regests("9", 5), 30, seed=40)) == 5
    assert sample_regests([], 30, seed=40) == []


def test_annotations_and_markdown():
    sample = regests("4", 2)
    rows = [
        {"uuid": "4-1", "art": "Rechtsakt", "kategorie": "receipt", "object": "Stadtsteuer", "year_ref": "1442",
         "amount": "400 fl.", "evidence": "quittiert", "evidence_field": "Summary", "key": "llm-v2:H4:4-1:A1"},
        {"uuid": "4-1", "art": "Rolle", "kategorie": "payer", "entity": "Frankfurt | Stadt", "register_role": "empfaenger",
         "evidence": "Stadt", "evidence_field": "Summary", "key": "llm-v2.1:H4:4-1:R1"},
    ]
    anns = annotations_from_rows(rows, sample)
    act, role = anns["4-1"]
    assert act.angabe == "Stadtsteuer · Jahr 1442 · 400 fl." and act.regest == "H. 4 n. 1"
    assert role.review_row()["id"] == "llm-v2.1:H4:4-1:R1" and role.review_row()["urteil"] == ""
    assert list(role.review_row()) == REVIEW_COLUMNS
    md = render_markdown(sample, anns, seed=40)
    assert "## H. 4 n. 1" in md and "Frankfurt \\| Stadt" in md
    assert "## H. 4 n. 2" in md and "*Keine LLM-Annotation.*" in md


def test_csv_roundtrip_excel_format(tmp_path):
    path = tmp_path / "p.csv"
    write_csv(path, [{"regest": "H. 4 n. 1", "art": "Rolle", "kategorie": "payer", "entity": "Ä; B",
                      "beleg": "x", "anmerkung": ""}], MISSING_COLUMNS)
    raw = path.read_bytes()
    assert raw.startswith(b"\xef\xbb\xbf") and b"regest;art;" in raw
    assert read_csv(path, MISSING_COLUMNS)[0]["entity"] == "Ä; B"


def test_csv_from_excel_cp1252_and_blank_lines(tmp_path):
    path = tmp_path / "p.csv"
    path.write_bytes("regest;art;kategorie;entity;beleg;anmerkung\r\nH. 4 n. 1;Rolle;payer;Bürger;;\r\n;;;;;\r\n"
                     .encode("cp1252"))
    rows = read_csv(path, MISSING_COLUMNS)
    assert rows == [{"regest": "H. 4 n. 1", "art": "Rolle", "kategorie": "payer", "entity": "Bürger",
                     "beleg": "", "anmerkung": ""}]


def test_csv_with_wrong_delimiter_is_rejected(tmp_path):
    path = tmp_path / "p.csv"
    path.write_text("regest,art,kategorie,entity,beleg,anmerkung\n", encoding="utf-8")
    with pytest.raises(ValueError, match="Trenner"):
        read_csv(path, MISSING_COLUMNS)


def test_precision_recall_f1_per_heft_and_category():
    heft_of = {"H. 4 n. 1": "4", "H. 7 n. 2": "7"}
    rows = review("richtig", "richtig", "richtig", "falsch") + review("falsch", regest="H. 7 n. 2", art="Rechtsakt",
                                                                     kategorie="receipt")
    rows[-1]["id"] = "k9"
    missing = [{"regest": "H. 4 n. 1", "art": "Rolle", "kategorie": "payer"}]
    result = score(rows, missing, heft_of)
    h4 = result.je_heft["4"]
    assert (h4.richtig, h4.falsch, h4.fehlend) == (3, 1, 1)
    assert h4.precision == 0.75 and h4.recall == 0.75 and h4.f1 == 0.75
    assert result.je_heft["7"].precision == 0.0 and result.je_heft["7"].recall is None
    assert result.gesamt.bewertet == 5 and result.je_kategorie[("Rechtsakt", "receipt")].falsch == 1
    text = render_score(result, [("A / B", 5, 0.8, 0.5)])
    assert "| H. 4 | 4 | 3 | 1 | 1 | 75 % | 75 % | 75 % |" in text
    assert "| H. 7 | 1 | 0 | 1 | 0 | 0 % | – | – |" in text
    assert "| A / B | 5 | 80 % | 0.50 |" in text


def test_score_rejects_unrated_unknown_and_invalid_rows():
    heft_of = {"H. 4 n. 1": "4"}
    with pytest.raises(ValueError, match="pruefung_final: Urteil ''"):
        score(review("richtig", ""), [], heft_of)
    with pytest.raises(ValueError, match="doppelt"):
        score(review("richtig") + review("falsch"), [], heft_of)
    with pytest.raises(ValueError, match="nicht zur Stichprobe"):
        score([], [{"regest": "H. 9 n. 1", "art": "Rolle", "kategorie": "payer"}], heft_of)
    with pytest.raises(ValueError, match="Art muss"):
        score([], [{"regest": "H. 4 n. 1", "art": "Person", "kategorie": "payer"}], heft_of)


def test_agreement_and_kappa():
    a = review("richtig", "richtig", "falsch", "falsch")
    b = review("richtig", "falsch", "falsch", "falsch")
    n, observed, kappa = agreement(a, b)
    # p_o = 0,75; p_e = 0,5·0,25 + 0,5·0,75 = 0,5 → κ = 0,5
    assert n == 4 and observed == 0.75 and kappa == pytest.approx(0.5)
    assert agreement(review("richtig"), review("RICHTIG"))[1:] == (1.0, None)  # nur eine Kategorie
    with pytest.raises(ValueError, match="passen nicht"):
        agreement(review("richtig"), review("richtig", "falsch"))
