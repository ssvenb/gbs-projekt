import unittest

from backend.sources import REJECTED_ANSWER, SourceCollection, cited_signatures, signature_key


class SignatureTests(unittest.TestCase):
    def test_detailed_regest_keeps_the_mcp_truncation_marker(self):
        identifier = "[RI XIII] H. 4 n. 41"
        sources = SourceCollection()
        sources.add({"regest": {
            "identifier": identifier,
            "summary": "Gekürzter Regestentext…",
            "summary_truncated": True,
            "url": "https://www.regesta-imperii.de/id/1442-08-14_1_0_13_4_0_9611_41",
        }})
        _, records = sources.finalize(identifier)
        self.assertEqual(records[0].text, "Gekürzter Regestentext…")
        self.assertTrue(records[0].text_truncated)
        self.assertEqual(records[0].url, "https://www.regesta-imperii.de/id/1442-08-14_1_0_13_4_0_9611_41")
        self.assertTrue(records[0].cited)

    def test_normalizes_explicit_editions_and_markdown(self):
        reference = signature_key("[RI XIII] H. 4 n. 41a")
        for variant in (
            "RI 13, Heft 4, Nr. 41A",
            "RI XIII, 4, Nr. 41a",
            "[ri\u00a0xiii]\u202fH. 4 n. 41a",
            "H. 4 n. 41a",
        ):
            with self.subTest(variant=variant):
                self.assertEqual(signature_key(variant), reference)
        markdown = r"- \[RI XIII\] **H. 4** [n. 41a](https://example.test)"
        self.assertEqual(cited_signatures(markdown), {reference})
        self.assertEqual(cited_signatures("Chmel, Anh. n. CA&#8209;3"), {
            signature_key("Chmel, Anh. n. CA-3"),
        })

    def test_keeps_distinct_records_distinct(self):
        signatures = [
            "[RI XIII] H. 4 n. 41", "[RI XIII] H. 4 n. 411", "[RI XIII] H. 4 n. 41a",
            "[RI XIII] H. 4 n. 41–43", "[RI XIII] H. 4 n. 41/2", "[RI XIII] H. 4 n. 041",
            "[RI XIII] H. 04 n. 41", "[RI XIII] H. 5 n. 41", "[RI XII] H. 4 n. 41",
            "[RI XIII] Suppl. 4 n. 41", "Chmel n. 41", "Chmel, Anh. n. CA-41",
        ]
        keys = [signature_key(signature) for signature in signatures]
        self.assertNotIn(None, keys)
        self.assertEqual(len(set(keys)), len(signatures))
        for signature in signatures:
            with self.subTest(signature=signature):
                self.assertEqual(cited_signatures(f"Siehe {signature}."), {signature_key(signature)})
        self.assertEqual(
            signature_key("[RI XIII] H. 35 n. 117a–c"), signature_key("H. 35 Nr. 117a-c"),
        )
        self.assertEqual(cited_signatures("Chmel n. 558, 559 und 560."), {
            signature_key(f"Chmel n. {number}") for number in (558, 559, 560)
        })
        self.assertEqual(cited_signatures("Am 30. Mai 1442 wurden 41 Regesten gezählt."), set())
        self.assertNotEqual(cited_signatures("Siehe Regest Nr. 41."), set())

    def test_validates_abbreviated_lists_against_retrieved_records(self):
        identifiers = [f"[RI XIII] H. 4 n. {number}" for number in range(41, 47)]
        sources = SourceCollection()
        sources.add({"items": [{"identifier": identifier} for identifier in identifiers]})
        supported = "[RI XIII] H. 4 n. 41, 42 (1442); Nr. 43 sowie n. 44 und 45 Nr. 46."
        self.assertEqual(cited_signatures(supported), {signature_key(ref) for ref in identifiers})
        answer, records = sources.finalize(supported)
        self.assertEqual(answer, supported)
        self.assertTrue(all(record.cited for record in records))

        mixed = "[RI XIII] H. 4 n. 41, 42 (vgl. dort); Nr. 99999 sowie n. 44."
        answer, records = sources.finalize(mixed)
        self.assertEqual(answer, REJECTED_ANSWER)
        self.assertTrue(all(not record.cited for record in records))
        self.assertEqual(cited_signatures("Chmel, Anh. n. CA-3; CA-4 sowie Nr. CA-5."), {
            signature_key(f"Chmel, Anh. n. CA-{number}") for number in (3, 4, 5)
        })

    def test_abbreviated_references_follow_explicit_edition_and_volume_changes(self):
        text = "[RI XII] H. 4 n. 41; H. 5 n. 42 und Nr. 43, [RI XIII] H. 6 n. 44 sowie 45."
        self.assertEqual(cited_signatures(text), {
            signature_key("[RI XII] H. 4 n. 41"),
            signature_key("[RI XII] H. 5 n. 42"),
            signature_key("[RI XII] H. 5 n. 43"),
            signature_key("[RI XIII] H. 6 n. 44"),
            signature_key("[RI XIII] H. 6 n. 45"),
        })
        self.assertEqual(cited_signatures("[RI XII] H. 4 n. 41. H. 5 n. 42."), {
            signature_key("[RI XII] H. 4 n. 41"), signature_key("[RI XIII] H. 5 n. 42"),
        })

    def test_abbreviated_lists_do_not_absorb_dates_or_amounts(self):
        ref = "[RI XIII] H. 4 n. 41"
        for tail in (
            ", 14. August 1442.",
            "; 14. 08. 1442.",
            ", 1442-08-14.",
            " und 1442 (Jahr der Ausstellung).",
            ", 2,5 Mark und 3 Zeugen.",
            " sowie 5 (Anzahl der Zeugen).",
        ):
            with self.subTest(tail=tail):
                self.assertEqual(cited_signatures(ref + tail), {signature_key(ref)})
        self.assertEqual(cited_signatures("Im Jahr 1442 nennt das Regest 3 Zeugen im Haus Nr. 7."), set())

    def test_explicit_number_without_clear_context_is_unverified(self):
        sources = SourceCollection()
        sources.add({"items": [{"identifier": f"[RI XIII] H. 4 n. {n}"} for n in (41, 42)]})
        for draft in (
            "Nr. 42.",
            "[RI XIII] H. 4 n. 41. Siehe Nr. 42.",
            "[RI XIII] H. 4 n. 41; [RI XII] Nr. 42.",
            "[RI XIII] H. 4 n. 41 (vgl. H. 4 n. 42) und Nr. 41.",
        ):
            with self.subTest(draft=draft):
                self.assertEqual(sources.finalize(draft)[0], REJECTED_ANSWER)

    def test_collects_only_structured_record_positions(self):
        signatures = ["[RI XIII] H. 4 n. 41", "Chmel n. 558", "[RI XIII] H. 4 n. 42"]
        sources = SourceCollection()
        sources.add({
            "query": {"identifier": signatures[1]},
            "items": [
                {"identifier": signatures[0], "summary": f"Siehe {signatures[1]}"},
                {"regesta": [{"identifier": signatures[2], "url": "https://example.test/id/42"}]},
            ],
        })
        sources.add(f"Eine erfundene Tool-Beschreibung mit {signatures[1]}")
        answer, records = sources.finalize(" und ".join(signatures))
        self.assertEqual(answer, REJECTED_ANSWER)
        self.assertEqual([record.identifier for record in records], [signatures[0], signatures[2]])
        self.assertTrue(all(not record.cited and record.url is None for record in records))



class RangeTests(unittest.TestCase):
    def test_accepts_ranges_only_when_every_record_was_retrieved(self):
        identifiers = [f"[RI XIII] H. 4 n. {number}" for number in (21, 22, 23, 30)]
        sources = SourceCollection()
        sources.add({"items": [{"identifier": identifier} for identifier in identifiers]})
        for answer, cited in (
            ("[RI XIII] H. 4 n. 21-23", [True, True, True, False]),
            ("[RI XIII] H. 4 n. 21–23.", [True, True, True, False]),
            ("[RI XIII] H. 4 n. 22/30", [False, True, False, True]),
        ):
            with self.subTest(answer=answer):
                self.assertEqual(sources.unsupported(answer), [])
                text, records = sources.finalize(answer)
                self.assertEqual(text, answer)
                self.assertEqual([record.cited for record in records], cited)
        for answer in (
            "[RI XIII] H. 4 n. 21-24", "[RI XIII] H. 4 n. 23-21", "[RI XIII] H. 4 n. 22/31",
            "[RI XIII] H. 4 n. 1-99999999",
        ):
            with self.subTest(answer=answer):
                self.assertTrue(sources.unsupported(answer))
                self.assertEqual(sources.finalize(answer)[0], REJECTED_ANSWER)

    def test_prefers_a_record_whose_own_number_is_a_range(self):
        sources = SourceCollection()
        sources.add({"items": [{"identifier": f"Chmel n. {number}"} for number in ("5-6", "5", "6")]})
        _, records = sources.finalize("Chmel n. 5-6")
        self.assertEqual([record.cited for record in records], [True, False, False])

    def test_date_after_a_dash_is_not_a_range(self):
        for answer in (
            "[RI XIII] H. 4 n. 21 – 1442 Mai 30: Quittung",
            "[RI XIII] H. 4 n. 21 - 1442 Juni 4",
            "[RI XIII] H. 4 n. 21 – 30. Mai 1442: Quittung",
            "[RI XIII] H. 4 n. 21 - 4 Juni 1442",
            "[RI XIII] H. 4 n. 21 – 30.05.1442",
            "[RI XIII] H. 4 n. 21 – 1442-05-30",
        ):
            with self.subTest(answer=answer):
                self.assertEqual(cited_signatures(answer), {signature_key("[RI XIII] H. 4 n. 21")})
