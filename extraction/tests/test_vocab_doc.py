import pytest

from extraction.model import Vocab
from extraction.vocab_doc import END, START, count_import, render_markdown, replace_section

VOCAB = Vocab(
    version="v2",
    roles={"beneficiary": "Begünstigter", "relator": "Relator"},
    person_only_roles=["relator"],
    acts={"receipt": "Quittung (quittiert)", "communication": "Mitteilung | Brief"},
    act_fields={"object": ["receipt"], "year_ref": ["receipt"], "amount": ["receipt"]},
)

ACTS = """importKey,regest_uuid,act,object,year_ref,amount,evidence,evidence_field,confidence,model
llm-v2:H4:u1:A1,u1,receipt,Steuer,1442,"100 fl., gezahlt",quittiert,Summary,0.9,m
llm-v2:H4:u2:A1,u2,communication,,,,teilt mit,Summary,0.9,m
llm-v2:C:u3:A1,u3,receipt,,,,quittiert,Summary,0.9,m
"""

ROLES = """importKey,regest_uuid,entity_xmlId,role,register_role,evidence,evidence_field,confidence,model
llm-v2:H4:u1:R1,u1,K1,beneficiary,empfaenger,Frankfurt,Summary,0.9,m
llm-v2:H7:u4:R1,u4,K2,beneficiary,"empfaenger,nennung",Mainz,Summary,0.9,m
llm-v2:H4:u2:R2,u2,K3,relator,,Hans,VersoNote,0.9,m
"""


@pytest.fixture
def counts(tmp_path):
    acts = tmp_path / "legal_acts_v2.csv"
    roles = tmp_path / "roles_v2.csv"
    acts.write_text(ACTS, encoding="utf-8")
    roles.write_text(ROLES, encoding="utf-8")
    return count_import(acts, roles)


def test_zaehlt_gesamt_und_heft_4(counts):
    assert counts["acts"]["receipt"] == 2 and counts["acts_h4"]["receipt"] == 1
    assert counts["acts"]["communication"] == 1
    assert counts["roles"]["beneficiary"] == 2 and counts["roles_h4"]["beneficiary"] == 1
    # mehrere Register-Rollen werden einzeln gezählt, fehlende als „–“
    assert counts["register"][("beneficiary", "empfaenger")] == 2
    assert counts["register"][("beneficiary", "nennung")] == 1
    assert counts["register"][("relator", "–")] == 1


def test_tabellen(counts):
    text = render_markdown(VOCAB, counts, stand="16.12.2026")
    assert "Stand 16.12.2026" in text
    assert "| `receipt` | Quittung (quittiert) | `object`, `year_ref`, `amount` | 2 | 1 |" in text
    # Pipe in der Bedeutung bricht die Tabelle nicht
    assert "| `communication` | Mitteilung \\| Brief | – | 1 | 1 |" in text
    assert "| `relator` | Relator | ja | 1 | 1 |" in text
    assert "| `beneficiary` | Begünstigter | nein | 2 | 1 |" in text
    assert "| **Summe** | | | **3** | **2** |" in text
    # Register-Rolle: empfaenger, nennung, andere, ohne
    assert "| `beneficiary` | 2 | 1 | 0 | 0 |" in text
    assert "| `relator` | 0 | 0 | 0 | 1 |" in text


def test_ersetzt_nur_den_markierten_teil():
    doc = f"vorher\n{START}\nalt\n{END}\nnachher\n"
    assert replace_section(doc, "neu") == f"vorher\n{START}\nneu\n{END}\nnachher\n"


def test_ohne_markierung_fehler():
    with pytest.raises(ValueError):
        replace_section("kein Abschnitt", "neu")


def test_cli_aktualisiert_datei(tmp_path):
    from extraction.cli import main

    (tmp_path / "a.csv").write_text(ACTS, encoding="utf-8")
    (tmp_path / "r.csv").write_text(ROLES, encoding="utf-8")
    doc = tmp_path / "VOKABULAR.md"
    doc.write_text(f"# Titel\n{START}\nalt\n{END}\n", encoding="utf-8")
    rc = main(["vocab-doc", "--stand", "16.12.2026", "--acts", str(tmp_path / "a.csv"),
               "--roles", str(tmp_path / "r.csv"), "--update", str(doc)])
    text = doc.read_text(encoding="utf-8")
    assert rc == 0
    assert text.startswith(f"# Titel\n{START}\n") and text.endswith(f"{END}\n")
    assert "alt" not in text and "| `receipt` |" in text  # vocab_v2 als Standard
