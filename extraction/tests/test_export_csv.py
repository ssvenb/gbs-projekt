import csv

import pytest

from extraction.export_csv import ACT_COLUMNS, ROLE_COLUMNS, build_rows, load_xml_ids, write_csv
from extraction.model import Regest

IDS = {"e-snyder": "Y00000001", "e-ffm": "Y00000002"}


def _record(regest, output, ok=True, version="v1"):
    return {"regest": regest.to_dict(), "model": "test-model", "prompt_version": version, "ok": ok, "output": output}


def test_zeilen_mit_import_key_und_spalten(regest, vocab, good_output):
    acts, roles, stats = build_rows([_record(regest, good_output)], vocab, IDS)
    assert acts == [{
        "importKey": "llm-v1:H4:r-110:A1", "regest_uuid": "r-110", "act": "request",
        "object": "erstes freiwerdendes Gotteslehen", "year_ref": None, "amount": None,
        "evidence": "Kg. F. ersucht Bürgermeister und Rat der Stadt Frankfurt", "evidence_field": "Summary",
        "confidence": 0.9, "model": "test-model",
    }]
    assert roles == [{
        "importKey": "llm-v1:H4:r-110:R1", "regest_uuid": "r-110", "entity_xmlId": "Y00000001",
        "role": "beneficiary", "register_role": "nennung",
        "evidence": "dem Johannes, Sohn des Frankfurter Bürgers Wigand Snyder", "evidence_field": "Summary",
        "confidence": 0.85, "model": "test-model",
    }]
    assert list(acts[0]) == ACT_COLUMNS and list(roles[0]) == ROLE_COLUMNS
    assert stats["regesten"] == 1 and stats["legal_acts"] == 1 and stats["roles"] == 1


def test_nur_geprueftes_wird_exportiert(regest, vocab, good_output):
    good_output["roles"][0]["entity_id"] = "E9"
    good_output["legal_acts"][0]["act"] = "erfunden"
    acts, roles, stats = build_rows([_record(regest, good_output)], vocab, IDS)
    assert acts == [] and roles == []
    assert stats["verworfen"] == 2


def test_fehlgeschlagene_und_fremde_versionen_werden_ignoriert(regest, vocab, good_output):
    records = [_record(regest, None, ok=False), _record(regest, good_output, version="v0")]
    acts, roles, stats = build_rows(records, vocab, IDS)
    assert acts == [] and roles == [] and stats["regesten"] == 0


def test_rolle_ohne_xml_id_wird_gezaehlt_nicht_exportiert(regest, vocab, good_output):
    _, roles, stats = build_rows([_record(regest, good_output)], vocab, {"e-ffm": "Y00000002"})
    assert roles == [] and stats["rollen_ohne_xml_id"] == 1


def test_rollen_aus_suppl_1_werden_ausgelassen(vocab, good_output, regest):
    data = regest.to_dict() | {"uuid": "r-s1", "identifier": "[RI XIII] Suppl. 1 n. 110", "heft": "Suppl. 1"}
    acts, roles, stats = build_rows([_record(Regest.from_dict(data), good_output)], vocab, IDS)
    assert [a["importKey"] for a in acts] == ["llm-v1:S1:r-s1:A1"]
    assert roles == [] and stats["rollen_ausgelassen"] == 1


def test_csv_wird_geschrieben_und_wieder_gelesen(tmp_path, regest, vocab, good_output):
    good_output["legal_acts"][0]["object"] = 'Zoll "am Main", Brücke'
    acts, _, _ = build_rows([_record(regest, good_output)], vocab, IDS)
    path = tmp_path / "legal_acts.csv"
    write_csv(path, acts, ACT_COLUMNS)
    rows = list(csv.DictReader(path.open(encoding="utf-8", newline="")))
    assert rows[0]["object"] == 'Zoll "am Main", Brücke'
    assert rows[0]["year_ref"] == "" and rows[0]["confidence"] == "0.9"
    assert b"\r\n" not in path.read_bytes()


def test_backslash_wird_abgelehnt(tmp_path, regest, vocab, good_output):
    # LOAD CSV liest \" als maskiertes Anführungszeichen, das würde Felder verschieben
    good_output["legal_acts"][0]["object"] = 'a\\"b'
    acts, _, _ = build_rows([_record(regest, good_output)], vocab, IDS)
    with pytest.raises(ValueError, match="Backslash"):
        write_csv(tmp_path / "x.csv", acts, ACT_COLUMNS)


def test_xml_ids_laden(tmp_path):
    path = tmp_path / "ids.csv"
    path.write_text("uuid,xmlId\ne-1,Y1\ne-2,\n", encoding="utf-8")
    assert load_xml_ids(path) == {"e-1": "Y1"}


class _Session:
    def __init__(self, rows):
        self.rows = rows
        self.queries = []

    def run(self, query, **params):
        self.queries.append(query)
        return self.rows


def test_xml_ids_aus_der_datenbank(tmp_path):
    from extraction.export_csv import fetch_xml_ids, write_xml_ids

    session = _Session([{"uuid": "e-2", "xmlId": "Y2"}, {"uuid": "e-1", "xmlId": "Y1"}])
    ids = fetch_xml_ids(session)
    assert ids == {"e-1": "Y1", "e-2": "Y2"}
    assert "type: 'xmlId'" in session.queries[0]
    path = tmp_path / "ids.csv"
    write_xml_ids(path, ids)
    assert path.read_text(encoding="utf-8") == "uuid,xmlId\ne-1,Y1\ne-2,Y2\n"
    assert load_xml_ids(path) == ids


def test_import_key_eindeutig_bei_fehlender_oder_doppelter_nummer(regest, vocab, good_output):
    a = regest.to_dict() | {"uuid": "r-a", "nr": None}
    b = regest.to_dict() | {"uuid": "r-b", "nr": None}
    records = [_record(Regest.from_dict(x), good_output) for x in (a, b)]
    acts, roles, _ = build_rows(records, vocab, IDS)
    assert len({r["importKey"] for r in acts + roles}) == 4
