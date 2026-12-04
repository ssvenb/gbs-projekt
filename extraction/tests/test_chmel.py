from extraction.chmel import chmel_refs, reg_section
from extraction.to_cypher import heft_key

LINKED = (
    "Org. im StadtA Frankfurt/M. Vgl. zur Sache <link http://opac?kurztitel=heinig>Heinig</link>, S. 73f.  "
    "Reg.: <link http://opac?kurztitel=chmel>Chmel</link> n. "
    "<link riregesten:ri_1442-05-30_000001_000001_013_000_000_000558_0000000558>558</link>; "
    "{ <link http://opac?kurztitel=rta_16>RTA 16</link> S. 630 Anm. 3}."
)


def test_reg_teil():
    assert reg_section("Org. … Reg.: Chmel n. 5.").startswith("Reg.:")
    assert reg_section("Org. im StadtA, vgl. Chmel n. 5.") == ""


def test_link_und_nummer():
    links, numbers = chmel_refs(LINKED)
    assert links == {"ri_1442-05-30_000001_000001_013_000_000_000558_0000000558"}
    assert numbers == {"Chmel n. 558"}


def test_mehrere_nummern_nur_erste_verlinkt():
    _, numbers = chmel_refs("Reg.: <link x>Chmel</link> n. <link riregesten:a>2</link>, 9.")
    assert numbers == {"Chmel n. 2", "Chmel n. 9"}


def test_ohne_link_und_mit_nbsp():
    _, numbers = chmel_refs("Kop. … Reg.: Chmel n.&nbsp;1234 (nach HHStA Wien, RR O fol. 12).")
    assert numbers == {"Chmel n. 1234"}


def test_anhang():
    _, numbers = chmel_refs("Reg.: Chmel, Anh. n. CA-17.")
    assert numbers == {"Chmel, Anh. n. CA-17"}


def test_grossschreibung_und_doppelte_leerzeichen():
    _, numbers = chmel_refs("Reg.: CHMEL  n. 1871; LICHNOWSKY (-BIRK) 6 n. 1144.")
    assert numbers == {"Chmel n. 1871"}


def test_lit_teil_gehoert_nicht_zum_reg_teil():
    _, numbers = chmel_refs("Reg.: QGStW I/2 n. 12. Lit.: CHMEL n. 99.")
    assert numbers == set()
    assert reg_section("Reg.: A n. 1. Lit.: B") == "Reg.: A n. 1. "


def test_chmel_ausserhalb_reg_ist_keine_dublette():
    links, numbers = chmel_refs("Org. … Vgl. Chmel n. 12. Reg.: Lichnowsky 6 n. 3.")
    assert links == set() and numbers == set()


def test_heft_key_chmel():
    assert heft_key("Chmel") == "C"
