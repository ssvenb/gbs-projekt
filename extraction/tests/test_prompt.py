import pytest

from extraction.prompt import build_messages, parse_response


def test_prompt_enthaelt_text_entities_und_vokabular(regest, vocab):
    messages = build_messages(regest, vocab)
    text = "\n".join(m["content"] for m in messages)
    assert "Gotteslehen" in text
    assert "E1" in text and "Snyder, Johannes" in text
    assert "beneficiary" in text and "privilege_grant" in text
    assert "e-snyder" not in text  # keine UUIDs im Prompt


def test_kontext_bei_desgleichen(regest, vocab):
    regest.context = "Kg. F. befiehlt der Stadt Köln ..."
    text = "\n".join(m["content"] for m in build_messages(regest, vocab))
    assert "Stadt Köln" in text


def test_parse_reines_json():
    assert parse_response('{"legal_acts": [], "roles": []}') == {"legal_acts": [], "roles": []}


def test_parse_json_im_codeblock():
    raw = 'Hier das Ergebnis:\n```json\n{"legal_acts": [], "roles": []}\n```'
    assert parse_response(raw) == {"legal_acts": [], "roles": []}


def test_parse_ungueltig():
    with pytest.raises(ValueError):
        parse_response("kein JSON")
