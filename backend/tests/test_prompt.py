import unittest

from backend.agent import SYSTEM_PROMPT


class SystemPromptTest(unittest.TestCase):
    def test_does_not_single_out_frankfurt_or_heft_4(self):  # #137
        self.assertNotIn("frankfurt", SYSTEM_PROMPT.lower())
        self.assertNotIn('heft="4"', SYSTEM_PROMPT)
        self.assertNotIn("Heft 4", SYSTEM_PROMPT)

    def test_heft_only_when_the_question_names_one(self):  # #137
        self.assertIn("ganz RI XIII", SYSTEM_PROMPT)
        self.assertIn("find_entity", SYSTEM_PROMPT)

    def test_requests_full_citations_next_to_claims(self):
        self.assertIn("Signatur unmittelbar hinter die historische Aussage", SYSTEM_PROMPT)
        self.assertIn("vollständigen Signatur aus dem Tool-Ergebnis", SYSTEM_PROMPT)
        self.assertIn("... [RI XIII] H. 4 n. 1.", SYSTEM_PROMPT)
        self.assertIn("Hänge keine nackten Regesta-Imperii-URLs an die Antwort an", SYSTEM_PROMPT)
