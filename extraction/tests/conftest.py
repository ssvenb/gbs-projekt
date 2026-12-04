import pytest

from extraction.model import Entity, Regest, load_vocab


@pytest.fixture
def vocab():
    return load_vocab()


@pytest.fixture
def regest():
    return Regest(
        uuid="r-110",
        identifier="[RI XIII] H. 4 n. 110",
        heft="4",
        nr="110",
        fields={
            "Summary": "Kg. F. ersucht Bürgermeister und Rat der Stadt Frankfurt, dem Johannes, "
            "Sohn des Frankfurter Bürgers Wigand Snyder, das erste freiwerdende Gotteslehen "
            "in ihrer Stadt zu verleihen.",
            "VersoNote": "KVr: A.m.d.i. Leubing.",
        },
        entities=[
            Entity("e-snyder", "Snyder, Johannes, Sohn des Wigands", "Person", ["nennung"]),
            Entity("e-ffm", "Frankfurt (Hessen), Stadt", "Place", ["empfaenger"]),
        ],
    )


@pytest.fixture
def good_output():
    return {
        "legal_acts": [
            {
                "act": "request",
                "object": "erstes freiwerdendes Gotteslehen",
                "evidence": "Kg. F. ersucht Bürgermeister und Rat der Stadt Frankfurt",
                "evidence_field": "Summary",
                "confidence": 0.9,
            }
        ],
        "roles": [
            {
                "entity_id": "E1",
                "role": "beneficiary",
                "evidence": "dem Johannes, Sohn des Frankfurter Bürgers Wigand Snyder",
                "evidence_field": "Summary",
                "confidence": 0.85,
            }
        ],
    }
