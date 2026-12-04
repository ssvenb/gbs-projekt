from extraction.validate import validate_output


def test_gueltige_ausgabe_ohne_fehler(regest, vocab, good_output):
    result = validate_output(good_output, regest, vocab)
    assert result.errors == []
    assert len(result.legal_acts) == 1
    assert len(result.roles) == 1
    assert result.roles[0]["entity_uuid"] == "e-snyder"


def test_beleg_muss_woertlich_im_text_stehen(regest, vocab, good_output):
    good_output["legal_acts"][0]["evidence"] = "Kg. F. befiehlt dem Rat"
    result = validate_output(good_output, regest, vocab)
    assert result.legal_acts == []
    assert any("Beleg" in e for e in result.errors)


def test_beleg_mit_abweichenden_leerzeichen_ist_gueltig(regest, vocab, good_output):
    good_output["legal_acts"][0]["evidence"] = "Kg. F.  ersucht\nBürgermeister"
    result = validate_output(good_output, regest, vocab)
    assert result.errors == []


def test_fehlendes_leerzeichen_in_der_quelle(regest, vocab, good_output):
    regest.fields["Summary"] = regest.fields["Summary"].replace("freiwerdende Gotteslehen", "freiwerdendeGotteslehen")
    good_output["legal_acts"][0]["evidence"] = "das erste freiwerdende Gotteslehen"
    result = validate_output(good_output, regest, vocab)
    assert result.errors == []


def test_fussnotenmarken_werden_ignoriert(regest, vocab, good_output):
    regest.fields["Summary"] = regest.fields["Summary"].replace("Gotteslehen", "Gotteslehen[2]")
    good_output["legal_acts"][0]["evidence"] = "das erste freiwerdende Gotteslehen in ihrer Stadt"
    result = validate_output(good_output, regest, vocab)
    assert result.errors == []


def test_auslassungspunkte_sind_ungueltig(regest, vocab, good_output):
    good_output["legal_acts"][0]["evidence"] = "Kg. F. ersucht ... Gotteslehen"
    result = validate_output(good_output, regest, vocab)
    assert result.legal_acts == []


def test_akt_ausserhalb_des_vokabulars(regest, vocab, good_output):
    good_output["legal_acts"][0]["act"] = "donation"
    result = validate_output(good_output, regest, vocab)
    assert result.legal_acts == []
    assert any("donation" in e for e in result.errors)


def test_rolle_ausserhalb_des_vokabulars(regest, vocab, good_output):
    good_output["roles"][0]["role"] = "witness"
    result = validate_output(good_output, regest, vocab)
    assert result.roles == []


def test_entity_muss_zum_regest_gehoeren(regest, vocab, good_output):
    good_output["roles"][0]["entity_id"] = "E9"
    result = validate_output(good_output, regest, vocab)
    assert result.roles == []
    assert any("E9" in e for e in result.errors)


def test_personenrolle_nur_auf_person(regest, vocab, good_output):
    good_output["roles"][0].update(entity_id="E2", role="relator", evidence="Leubing", evidence_field="VersoNote")
    result = validate_output(good_output, regest, vocab)
    assert result.roles == []
    assert any("Person" in e for e in result.errors)


def test_unbekanntes_textfeld(regest, vocab, good_output):
    good_output["legal_acts"][0]["evidence_field"] = "Footnotes"
    result = validate_output(good_output, regest, vocab)
    assert result.legal_acts == []


def test_confidence_ausserhalb_0_bis_1(regest, vocab, good_output):
    good_output["roles"][0]["confidence"] = 1.7
    result = validate_output(good_output, regest, vocab)
    assert result.roles == []


def test_fehlende_listen_gelten_als_leer(regest, vocab):
    result = validate_output({}, regest, vocab)
    assert result.errors == []
    assert result.legal_acts == [] and result.roles == []


def test_keine_liste_ist_fehler(regest, vocab):
    result = validate_output({"legal_acts": "keine"}, regest, vocab)
    assert result.errors
