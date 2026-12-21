"""Abfragen auf die LLM-Ergänzung für Fragen 3, 4, 6, 7 und 10 aus Aufgabe 1 (#42, #35).

Läuft gegen die lokale Neo4j mit importierter Ergänzung v2. Bekannte Lücken der Extraktion
sind als xfail markiert und gehen in die Goldstandard-Auswertung (#40); die Erwartung wird
nicht an die Daten angepasst.
"""

from __future__ import annotations

import pytest

from ri_mcp import chmel, db
from ri_mcp.errors import ToolFailure
from ri_mcp.legal_acts import LEGAL_ACT_NAMES, LegalActsPage, legal_acts
from ri_mcp.tools.find_entity import find_entity

pytestmark = [pytest.mark.anyio]

PRIVILEGES = ["privilege_confirmation", "privilege_grant"]
ORDERS = ["mandate", "summons", "ban_enforcement", "prohibition"]
FRANKFURT = "Frankfurt (Hessen), Stadt"


async def all_pages(**args) -> list:
    items, offset = [], 0
    while True:
        page: LegalActsPage = await legal_acts(**args, limit=100, offset=offset)
        items += page.items
        offset += len(page.items)
        if not page.truncated or not page.items:
            return items


def by_number(items: list, heft: str, number: str):
    hits = [x for x in items if x.identifier == f"[RI XIII] H. {heft} n. {number}"]
    assert len(hits) <= 1
    return hits[0] if hits else None


async def frankfurt_uuid() -> str:
    rows = await db.aread("MATCH (e:Entity {label: $label}) RETURN e.uuid AS uuid", label=FRANKFURT)
    assert len(rows) == 1
    return rows[0]["uuid"]


def test_vocabulary_matches_extraction_v2():
    assert len(LEGAL_ACT_NAMES) == 23
    assert {"privilege_confirmation", "mandate", "treaty", "ennoblement", "other"} <= set(LEGAL_ACT_NAMES)


async def test_unknown_act_is_rejected():
    with pytest.raises(ToolFailure) as exc:
        await legal_acts(acts=["privileg"])
    assert exc.value.parameter == "act"


@pytest.mark.usefixtures("live_db")
class TestFrage3Privilegien:
    async def test_heft_4_contains_fair_confirmation_n_31(self):
        items = await all_pages(acts=PRIVILEGES, heft="4")
        assert len(items) == 49
        n31 = by_number(items, "4", "31")
        assert n31 is not None and n31.url and n31.url.startswith("https://www.regesta-imperii.de/id/")
        assert [a.act for a in n31.acts] == ["privilege_confirmation"]  # mandate von n. 31 gefiltert
        act = n31.acts[0]
        assert "Messe" in (act.object or "") + (act.evidence or "")
        assert (act.source, act.prompt_version, act.status) == ("llm", "v2", "unreviewed")
        assert 0 < act.confidence <= 1

    async def test_every_item_only_has_requested_acts_and_appears_once(self):
        items = await all_pages(acts=PRIVILEGES, heft="4")
        assert len({x.identifier for x in items}) == len(items)
        assert all(a.act in PRIVILEGES for x in items for a in x.acts)

    async def test_works_for_heft_7(self):
        page = await legal_acts(acts=PRIVILEGES, heft="7", limit=5)
        assert page.total == 59
        assert all(x.identifier.startswith("[RI XIII] H. 7 n. ") for x in page.items)

    async def test_entity_filter_keeps_only_regesta_for_frankfurt(self):
        uuid = await frankfurt_uuid()
        page = await legal_acts(acts=PRIVILEGES, heft="4", entity_uuid=uuid, role="empfaenger", limit=100)
        assert 0 < page.total < 49


@pytest.mark.usefixtures("live_db")
class TestFrage4Steuern:
    """Referenz (#34): Stadtsteuer zum Martinstag, 1114 Pfund Heller bzw. 928 Gulden, n. 21, 25, 215, 226."""

    @staticmethod
    async def receipts() -> list:
        return await all_pages(acts=["receipt"], heft="4", entity_uuid=await frankfurt_uuid(), role="empfaenger")

    @staticmethod
    def receipt(regest):
        acts = [a for a in regest.acts if a.act == "receipt"]
        assert len(acts) == 1, regest.identifier
        return acts[0]

    async def test_heft_4_frankfurt_receipts(self):
        items = await self.receipts()
        assert len(items) == 73
        for number in ("21", "25", "215", "226"):
            assert by_number(items, "4", number) is not None, number

    async def test_tax_year_separate_from_issue_year(self):
        items = await self.receipts()
        for number, tax_year in (("21", "1437"), ("22", "1439"), ("24", "1441")):
            regest = by_number(items, "4", number)
            assert regest.start_date.startswith("1442"), number
            act = self.receipt(regest)
            assert act.year_ref == tax_year, number
            assert "steuer" in (act.object or "").lower(), number

    async def test_amounts_in_pound_and_gulden(self):
        items = await self.receipts()
        assert "1114 Pf." in (self.receipt(by_number(items, "4", "22")).amount or "")
        for number in ("25", "215", "226"):
            assert "928 fl." in (self.receipt(by_number(items, "4", number)).amount or ""), number

    @pytest.mark.xfail(reason="Extraktion v2: year_ref erfunden, wo das Regest kein Steuerjahr nennt "
                       "(n. 565, 770: 1442; n. 858: 1458; n. 997: 1493) (#40)", strict=True)
    async def test_no_invented_tax_year(self):
        items = await self.receipts()
        for number in ("565", "770", "858", "997"):
            regest = by_number(items, "4", number)
            year = int(regest.start_date[:4])
            assert self.receipt(regest).year_ref in (None, str(year), str(year - 1)), number


@pytest.mark.usefixtures("live_db")
class TestFrage6Kanzlei:
    """Referenz (#34): 18 Relatoren (Ungnad 8, Rot 7, Zeidler 4, Pfullendorf 4), 25 Registratoren
    (Widerl 18, Pernwert 16, Snitzer 11, Geisler 8, Hecht 8, Wurm 7, Kolbeck 7)."""

    @staticmethod
    async def counts(role: str) -> tuple[int, dict[str, int]]:
        result = await find_entity(type="Person", role=role, heft="4", limit=100)
        assert not result.truncated
        return result.total, {(h.label or "").split(",")[0].split(" (")[0]: h.regesta for h in result.items}

    async def test_relators_in_heft_4(self):
        total, counts = await self.counts("relator")
        assert total == 18
        assert {k: counts[k] for k in ("Ungnad", "Rot", "Zeidler", "Pfullendorf")} == {
            "Ungnad": 8, "Rot": 7, "Zeidler": 4, "Pfullendorf": 4,
        }

    async def test_registrators_in_heft_4(self):
        total, counts = await self.counts("registrator")
        assert total == 25
        expected = {"Widerl": 18, "Pernwert": 16, "Snitzer": 11, "Geisler": 8, "Hecht": 8, "Wurm": 7, "Kolbeck": 7}
        assert {k: counts[k] for k in expected} == expected

    @pytest.mark.xfail(reason="Extraktion v2: n. 315 nennt Friedrich III. aus dem Summary als Relator (#40)",
                       strict=True)
    async def test_chancery_roles_come_from_verso_note(self):
        rows = await db.aread(
            """
MATCH (:Department {label: 'RI13'})<-[:PART_OF]-(:Volume {label: '4'})<-[:PART_OF]-(r:Regesta)
      <-[:REFERS_TO]-(a:Annotation {type: 'ri:appearsIn'})
WHERE a.role IN ['relator', 'registrator'] AND coalesce(a.status, '') <> 'rejected'
RETURN collect(DISTINCT a.evidence_field) AS fields
"""
        )
        assert rows[0]["fields"] == ["VersoNote"]


@pytest.mark.usefixtures("live_db")
class TestFrage7Befehle:
    async def test_heft_4_counts_and_affected_konrad_von_steeg_in_n_107(self):
        items = await all_pages(acts=ORDERS, heft="4")
        assert len(items) == 623
        n107 = by_number(items, "4", "107")
        assert n107 is not None and [a.act for a in n107.acts] == ["mandate"]
        affected = [r.label for r in n107.roles if r.role == "affected"]
        assert any("Konrad von ~" in (label or "") for label in affected)
        assert all(r.source in ("llm", "manual") for r in n107.roles)

    @pytest.mark.xfail(reason="Extraktion v2: n. 35 nennt Frankfurt als betroffen statt Lüttich, Huy u. a. (#40)",
                       strict=True)
    async def test_heft_4_affected_cities_in_n_35(self):
        items = await all_pages(acts=ORDERS, heft="4")
        n35 = by_number(items, "4", "35")
        affected = " ".join(r.label or "" for r in n35.roles if r.role == "affected")
        assert "Lüttich" in affected

    async def test_works_for_heft_7(self):
        page = await legal_acts(acts=ORDERS, heft="7", limit=5)
        assert page.total == 586


@pytest.mark.usefixtures("live_db")
class TestFrage10Beguenstigte:
    @staticmethod
    async def beneficiaries(heft: str) -> list[str]:
        result = await find_entity(type="Person", role="beneficiary", heft=heft, limit=100)
        labels, offset = [h.label or "" for h in result.items], len(result.items)
        while result.truncated:
            result = await find_entity(type="Person", role="beneficiary", heft=heft, limit=100, offset=offset)
            labels += [h.label or "" for h in result.items]
            offset += len(result.items)
        return labels

    async def test_heft_4_contains_johannes_snyder(self):
        labels = await self.beneficiaries("4")
        assert any(label.startswith("Snyder, Johannes") for label in labels)

    @pytest.mark.xfail(reason="Extraktion v2: Katharina von Ingelheim (n. 32) und Konrad von Steeg (n. 107) "
                       "nicht als beneficiary erfasst (#40)", strict=True)
    async def test_heft_4_katharina_in_n_32_and_konrad_in_n_107(self):
        items = await all_pages(acts=["mandate"], heft="4")  # beide Regesten sind Befehle
        for number, name in (("32", "Katharina"), ("107", "Konrad von ~")):
            regest = by_number(items, "4", number)
            beneficiaries = " ".join(r.label or "" for r in regest.roles if r.role == "beneficiary")
            assert name in beneficiaries, number

    async def test_works_for_heft_7(self):
        assert await self.beneficiaries("7")


@pytest.mark.usefixtures("live_db")
class TestFallstricke:
    async def test_without_heft_no_chmel_duplicates_and_each_regest_once(self):
        items = await all_pages(acts=PRIVILEGES, date_from="1442", date_to="1442")
        rows = await db.aread(
            "MATCH (r:Regesta) WHERE r.uuid IN $uuids RETURN r.identifier AS identifier",
            uuids=(await chmel.duplicates()).chmel_uuids,
        )
        dups = {row["identifier"] for row in rows}
        assert items and dups and not {x.identifier for x in items} & dups
        assert len({x.identifier for x in items}) == len(items)
        assert all(x.start_date <= "1442-12-31" and x.end_date >= "1442-01-01" for x in items)

    async def test_unknown_entity_gives_empty_page(self):
        page = await legal_acts(acts=PRIVILEGES, heft="4", entity_uuid="keine-uuid")
        assert (page.total, page.items) == (0, [])
