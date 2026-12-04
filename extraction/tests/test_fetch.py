from extraction.fetch import clean_text, rows_to_regests


def _row(uuid, summary, verso=None):
    texts = [{"field": "Summary", "text": summary}]
    if verso:
        texts.append({"field": "VersoNote", "text": verso})
    return {
        "uuid": uuid, "identifier": f"[RI XIII] H. 21 n. {uuid}", "nr": uuid, "lfd": int(uuid), "texts": texts,
        "entities": [{"uuid": "e1", "label": "Polen, Kgr.", "kind": "Place", "roles": ["empfaenger", None]}],
    }


def test_fussnotenmarken_entfernt():
    assert clean_text("vor dem Tage[2] Gesandte[12] zu schicken.") == "vor dem Tage Gesandte zu schicken."


def test_html_und_leerraum_bereinigt():
    assert clean_text("Kg. F.  <i>bittet</i>\n Polen") == "Kg. F. bittet Polen"


def test_regest_aus_zeilen(tmp_path):
    regests = rows_to_regests([_row("5", "Kg.F. bittet[1] Kg. Wladislaw.", "KVr: A.m.d.r.")], "21")
    r = regests[0]
    assert r.fields == {"Summary": "Kg.F. bittet Kg. Wladislaw.", "VersoNote": "KVr: A.m.d.r."}
    assert r.entities[0].register_roles == ["empfaenger"]
    assert r.heft == "21" and r.context is None


def test_desgleichen_bekommt_vorheriges_regest_als_kontext():
    regests = rows_to_regests([_row("1", "Kg. F. befiehlt der Stadt Köln."),
                               _row("2", "Kg. F. desgleichen an die Stadt Mainz.")], "21")
    assert regests[1].context == "Kg. F. befiehlt der Stadt Köln."
    assert regests[0].context is None
