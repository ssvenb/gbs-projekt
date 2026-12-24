import json
import os
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

with patch.dict(os.environ, {
    "LLM_BASE_URL": "http://llm.test/v1",
    "LLM_API_KEY": "test-key",
    "LLM_MODEL": "test-model",
    "MCP_NEO4J_URL": "http://mcp.test/mcp/",
}):
    from backend.config import settings
    from backend.models import ChatRequest, ChatResponse, ChatTokenUsage, Source
    from backend.session_log import SessionEntry, append_entry, write_session_entry
    from backend.stream_events import ErrorData, SourcesData, TextDelta, VisualizationData, format_sse
    from backend.visualization import Visualization

SESSION = "3f2b8c1e-5d6a-4e7f-9a0b-1c2d3e4f5a6b"
USAGE = ChatTokenUsage(input_tokens=120, output_tokens=30, llm_calls=2)
SOURCE = Source(identifier="[RI XIII] H. 4 n. 41", url="https://www.regesta-imperii.de/id/41", cited=True)
MAP = {"total": 1, "offset": 0, "limit": 25, "truncated": False, "without_place": 0, "items": [],
       "query": {"heft": "4", "date_from": None, "date_to": None, "limit": 25, "offset": 0}}


def entry(question="Was regelte der Landfrieden?"):
    return SessionEntry(SESSION, question, "streaming", "test-model")


class SessionEntryTest(unittest.TestCase):
    def test_collects_tool_calls_with_parsed_or_raw_arguments(self):
        e = entry()
        e.record_tool("get_regest", '{"identifier": "[RI XIII] H. 4 n. 41"}', "success", '{"items": []}')
        e.record_tool("search_regesta", "{kaputt", "error", "Der Tool-Aufruf ist fehlgeschlagen.")

        data = e.to_dict("completed", USAGE)

        self.assertEqual(data["tool_calls"], [
            {"name": "get_regest", "arguments": {"identifier": "[RI XIII] H. 4 n. 41"}, "status": "success",
             "result": {"items": []}},
            {"name": "search_regesta", "arguments": "{kaputt", "status": "error",
             "result": "Der Tool-Aufruf ist fehlgeschlagen."},
        ])

    def test_reads_answer_sources_and_visualization_from_the_stream(self):
        e = entry()
        visualization = Visualization.model_validate({"map": [MAP], "timeline": []})
        for event in (
            format_sse("reasoning_delta", TextDelta(text="Erst suchen, ")),
            format_sse("reasoning_delta", TextDelta(text="dann antworten.")),
            format_sse("answer_delta", TextDelta(text="Siehe ")),
            format_sse("answer_delta", TextDelta(text="[RI XIII] H. 4 n. 41.")),
            format_sse("sources", SourcesData(sources=[SOURCE])),
            format_sse("visualization", VisualizationData(visualization=visualization)),
        ):
            e.observe_event(event)

        data = e.to_dict("completed", USAGE)

        self.assertEqual(data["answer"], "Siehe [RI XIII] H. 4 n. 41.")
        self.assertEqual(data["reasoning"], "Erst suchen, dann antworten.")
        self.assertIsNone(data["error"])
        self.assertEqual(data["sources"], [
            {"identifier": SOURCE.identifier, "url": SOURCE.url, "cited": True},
        ])
        self.assertEqual(data["visualization"], {"map": 1, "timeline": 0, "profile": 0})
        self.assertEqual(data["usage"], {"input_tokens": 120, "output_tokens": 30, "llm_calls": 2})
        self.assertEqual((data["question"], data["mode"], data["model"], data["outcome"]),
                         ("Was regelte der Landfrieden?", "streaming", "test-model", "completed"))
        self.assertGreaterEqual(data["duration_s"], 0)
        self.assertTrue(data["asked_at"].endswith("+00:00"))

    def test_keeps_the_error_message_of_a_failed_stream(self):
        e = entry()
        e.observe_event(format_sse("error", ErrorData(message="Die LLM-Anfrage ist fehlgeschlagen.")))

        data = e.to_dict("failed", USAGE)

        self.assertEqual((data["answer"], data["error"]), (None, "Die LLM-Anfrage ist fehlgeschlagen."))

    def test_an_unreadable_event_is_logged_and_ignored(self):
        e = entry()
        with self.assertLogs("uvicorn.error.session_log", level="WARNING"):
            e.observe_event("event: sources\ndata: {kaputt\n\n")
        e.observe_event(format_sse("answer_delta", TextDelta(text="weiter")))
        self.assertEqual(e.to_dict("completed", USAGE)["answer"], "weiter")

    def test_takes_answer_and_sources_from_a_non_streaming_response(self):
        e = entry()
        e.record_response(ChatResponse(answer="Antwort", sources=[SOURCE], usage=USAGE))

        data = e.to_dict("completed", USAGE)

        self.assertEqual((data["answer"], len(data["sources"])), ("Antwort", 1))


class AppendEntryTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)

    def test_questions_of_a_session_go_to_one_file_in_order(self):
        path = append_entry(self.dir, SESSION, {"question": "eins"}, today=date(2026, 12, 18))
        same = append_entry(self.dir, SESSION, {"question": "zwei"}, today=date(2026, 12, 18))

        self.assertEqual(path, same)
        self.assertEqual(path, self.dir / "2026-12-18" / f"{SESSION}.json")
        data = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(data["session_id"], SESSION)
        self.assertEqual([q["question"] for q in data["questions"]], ["eins", "zwei"])

    def test_a_session_after_midnight_stays_in_its_first_file(self):
        first = append_entry(self.dir, SESSION, {"question": "vorher"}, today=date(2026, 12, 18))
        later = append_entry(self.dir, SESSION, {"question": "nachher"}, today=date(2026, 12, 19))

        self.assertEqual(first, later)
        self.assertEqual(len(json.loads(first.read_text(encoding="utf-8"))["questions"]), 2)


class WriteSessionEntryTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)

    def files(self):
        return list(self.dir.rglob("*.json"))

    def test_writes_nothing_when_disabled(self):
        with patch.object(settings, "session_log", False), patch.object(settings, "session_log_dir", str(self.dir)):
            write_session_entry(entry(), "completed", USAGE)
        self.assertEqual(self.files(), [])

    def test_writes_the_entry_when_enabled(self):
        with patch.object(settings, "session_log", True), patch.object(settings, "session_log_dir", str(self.dir)):
            write_session_entry(entry(), "completed", USAGE)
        self.assertEqual(len(self.files()), 1)

    def test_a_write_error_is_logged_and_not_raised(self):
        blocker = self.dir / "datei"
        blocker.write_text("kein Ordner")
        with patch.object(settings, "session_log", True), patch.object(settings, "session_log_dir", str(blocker)):
            with self.assertLogs("uvicorn.error.session_log", level="WARNING"):
                write_session_entry(entry(), "completed", USAGE)


class ChatRequestTest(unittest.TestCase):
    def test_session_id_is_optional_and_restricted(self):
        self.assertIsNone(ChatRequest(message="Frage").session_id)
        self.assertEqual(ChatRequest(message="Frage", session_id=SESSION).session_id, SESSION)
        for bad in ("../../etc/passwd", "kurz", "a" * 65, "mit leerzeichen 123"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                ChatRequest(message="Frage", session_id=bad)
