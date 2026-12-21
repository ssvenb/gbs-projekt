import json

from extraction.export_csv import ROLE_COLUMNS, build_rows
from extraction.extract import load_records, run_extraction
from extraction.model import Entity, Regest
from extraction.payer import VERSION, as_extraction_records, build_payer_messages, payer_vocab

IDS = {"e-ffm": "Y-FFM", "e-weinsberg": "Y-WEINSBERG"}


def receipt() -> Regest:
    return Regest(
        uuid="r-997",
        identifier="[RI XIII] H. 4 n. 997",
        heft="4",
        nr="997",
        fields={"Summary": "K. F. quittiert Bürgermeistern und Rat der Stadt Frankfurt die Bezahlung der "
                           "Stadtsteuer, die Konrad von Weinsberg entgegennahm."},
        entities=[
            Entity("e-ffm", "Frankfurt (Hessen), Stadt", "Place", ["empfaenger"]),
            Entity("e-weinsberg", "Weinsberg, Konrad von", "Person", ["nennung"]),
        ],
    )


def record(output, version=VERSION):
    return {"regest": receipt().to_dict(), "model": "test-model", "prompt_version": version, "ok": True,
            "output": output}


def test_vocab_is_v2_with_fix_version():
    vocab = payer_vocab()
    assert vocab.version == "v2.1"
    assert "payer" in vocab.roles


def test_prompt_asks_only_for_the_payer_with_entities_and_text():
    system, user = build_payer_messages(receipt(), payer_vocab())
    assert "Zahler" in system["content"] and '"payers"' in system["content"]
    assert "Rechtsakte (act)" not in system["content"]
    assert "[Summary]\nK. F. quittiert" in user["content"]
    assert "E1 | Place | Frankfurt (Hessen), Stadt | empfaenger" in user["content"]
    assert "E2 | Person | Weinsberg, Konrad von | nennung" in user["content"]


def test_valid_payer_becomes_role_row():
    output = {"payers": [{"entity_id": "E1", "evidence": "Bürgermeistern und Rat der Stadt Frankfurt",
                          "evidence_field": "Summary", "confidence": 0.9}]}
    acts, roles, stats = build_rows(as_extraction_records([record(output)]), payer_vocab(), IDS)
    assert acts == []
    assert roles == [{
        "importKey": "llm-v2.1:H4:r-997:R1", "regest_uuid": "r-997", "entity_xmlId": "Y-FFM", "role": "payer",
        "register_role": "empfaenger", "evidence": "Bürgermeistern und Rat der Stadt Frankfurt",
        "evidence_field": "Summary", "confidence": 0.9, "model": "test-model",
    }]
    assert list(roles[0]) == ROLE_COLUMNS


def test_invalid_answers_are_dropped():
    output = {"payers": [
        {"entity_id": "E2", "evidence": "Konrad zahlte", "evidence_field": "Summary", "confidence": 0.5},  # nicht wörtlich
        {"entity_id": "E9", "evidence": "Stadt Frankfurt", "evidence_field": "Summary", "confidence": 0.5},  # fremd
        {"entity_id": "E1", "evidence": "Stadt Frankfurt", "evidence_field": "Summary", "confidence": 2},  # Unsinn
    ]}
    _, roles, stats = build_rows(as_extraction_records([record(output)]), payer_vocab(), IDS)
    assert roles == [] and stats["verworfen"] == 3


def test_no_payer_and_other_versions_give_no_rows():
    records = [record({"payers": []}), record({"payers": [{"entity_id": "E1", "evidence": "Stadt Frankfurt",
                                                           "evidence_field": "Summary", "confidence": 0.9}]}, "v2")]
    _, roles, stats = build_rows(as_extraction_records(records), payer_vocab(), IDS)
    assert roles == [] and stats["regesten"] == 1


def test_malformed_answer_is_counted_not_crashing():
    _, roles, stats = build_rows(as_extraction_records([record({"payers": "E1"})]), payer_vocab(), IDS)
    assert roles == [] and stats["verworfen"] == 1


def test_run_uses_payer_prompt_and_fix_version(tmp_path):
    seen = []

    def llm(messages):
        seen.append(messages)
        return json.dumps({"payers": [{"entity_id": "E1", "evidence": "Stadt Frankfurt",
                                       "evidence_field": "Summary", "confidence": 0.8}]})

    out = tmp_path / "payer.jsonl"
    stats = run_extraction([receipt()], llm, out, payer_vocab(), "test-model", build=build_payer_messages)
    assert stats["processed"] == 1
    assert "Zahler" in seen[0][0]["content"]
    rec = load_records(out)["r-997"]
    assert rec["prompt_version"] == "v2.1" and rec["ok"]
    # erledigt bleibt erledigt
    assert run_extraction([receipt()], llm, out, payer_vocab(), "test-model", build=build_payer_messages)["skipped"] == 1
