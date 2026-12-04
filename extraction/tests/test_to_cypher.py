from extraction.to_cypher import build_cypher, heft_key


def _record(regest, output, ok=True):
    return {"regest": regest.to_dict(), "model": "test-model", "prompt_version": "v1", "ok": ok, "output": output}


def test_heft_key():
    assert heft_key("4") == "H4"
    assert heft_key("32") == "H32"
    assert heft_key("Suppl. 1") == "S1"


def test_import_key_und_merge(regest, vocab, good_output):
    script, stats = build_cypher([_record(regest, good_output)], vocab)
    assert '"llm-v1:H4:110:A1"' in script
    assert '"llm-v1:H4:110:R1"' in script
    assert "MERGE (a:Annotation {importKey: row.k})" in script
    assert "CREATE (" not in script.replace("CREATE INDEX", "")
    assert stats == {"regesten": 1, "legal_acts": 1, "roles": 1, "verworfen": 0}


def test_herkunftsfelder(regest, vocab, good_output):
    script, _ = build_cypher([_record(regest, good_output)], vocab)
    for snippet in ("a.source = 'llm'", "a.status = 'unreviewed'", "a.prompt_version = row.pv",
                    "a.model = row.m", "a.confidence = row.c", '"test-model"'):
        assert snippet in script


def test_rueckgaengig_abfrage_pro_heft(regest, vocab, good_output):
    script, _ = build_cypher([_record(regest, good_output)], vocab)
    assert "STARTS WITH 'llm-v1:H4:' DETACH DELETE a" in script


def test_ungueltige_eintraege_werden_verworfen(regest, vocab, good_output):
    good_output["roles"][0]["entity_id"] = "E9"
    script, stats = build_cypher([_record(regest, good_output)], vocab)
    assert stats["roles"] == 0 and stats["verworfen"] == 1
    assert "R1" not in script


def test_fehlgeschlagene_regesten_werden_ignoriert(regest, vocab):
    _, stats = build_cypher([_record(regest, None, ok=False)], vocab)
    assert stats["regesten"] == 0


def test_strings_werden_maskiert(regest, vocab, good_output):
    good_output["legal_acts"][0]["object"] = 'Zoll "am Main" \\ Brücke'
    script, _ = build_cypher([_record(regest, good_output)], vocab)
    assert '"Zoll \\"am Main\\" \\\\ Brücke"' in script
