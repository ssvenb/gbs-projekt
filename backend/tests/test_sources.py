import unittest

from backend.sources import REJECTED_ANSWER, SourceCollection, cited_signatures, signature_key


class SignatureTests(unittest.TestCase):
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

