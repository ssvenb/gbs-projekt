from dataclasses import replace

from extraction.analyze import analyze, render_markdown


def _rec(regest, output, ok=True):
    return {"regest": regest.to_dict(), "model": "m", "prompt_version": "v1", "ok": ok, "output": output}


def test_auswertung(regest, vocab, good_output):
    other = replace(regest, uuid="r-2", nr="2", identifier="[RI XIII] H. 4 n. 2")
    empty = replace(regest, uuid="r-3", nr="3", identifier="[RI XIII] H. 4 n. 3")
    out_other = {
        "legal_acts": [
            {"act": "other", "object": "Schiedsspruch", "evidence": "Kg. F. ersucht", "evidence_field": "Summary"},
            {"act": "donation", "object": "Schenkung", "evidence": "Kg. F. ersucht", "evidence_field": "Summary"},
        ],
        "roles": [{"entity_id": "E2", "role": "witness", "evidence": "Kg. F.", "evidence_field": "Summary"}],
    }
    report = analyze([_rec(regest, good_output), _rec(other, out_other), _rec(empty, {}), _rec(regest, None, ok=False)], vocab)

    heft = report["hefte"]["4"]
    assert heft["regesten"] == 3  # erfolgreiche, je UUID einmal
    assert heft["ohne_akt"] == 1
    assert report["acts"]["request"] == 1 and report["acts"]["other"] == 1
    assert report["roles"]["beneficiary"] == 1
    assert report["other"] == [{"regest": "[RI XIII] H. 4 n. 2", "object": "Schiedsspruch", "evidence": "Kg. F. ersucht"}]
    assert report["unknown"]["act:donation"] == 1
    assert report["unknown"]["role:witness"] == 1
    assert report["rejections"]["Vokabular"] == 2


def test_markdown_enthaelt_abschnitte(regest, vocab, good_output):
    text = render_markdown(analyze([_rec(regest, good_output)], vocab))
    for heading in ("## Hefte", "## Rechtsakte", "## Rollen", "## Sonstige Rechtsakte (other)",
                    "## Werte außerhalb des Vokabulars", "## Verwerfungsgründe"):
        assert heading in text
