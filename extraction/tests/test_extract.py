import json
import time
from dataclasses import replace

from extraction.extract import evenly_spaced, load_records, run_extraction
from extraction.model import Vocab


def _regests(regest, n):
    return [replace(regest, uuid=f"r-{i}", nr=str(i), identifier=f"[RI XIII] H. 4 n. {i}") for i in range(1, n + 1)]


class FakeLLM:
    def __init__(self, responses=None):
        self.calls = 0
        self.responses = responses or []

    def __call__(self, messages):
        self.calls += 1
        if self.responses:
            item = self.responses.pop(0)
            if isinstance(item, Exception):
                raise item
            return item
        return json.dumps({"legal_acts": [], "roles": []})


def test_ergebnis_pro_regest_als_jsonl(tmp_path, regest, vocab):
    out = tmp_path / "4.jsonl"
    stats = run_extraction(_regests(regest, 3), FakeLLM(), out, vocab, model="m", sleep=lambda s: None)
    lines = out.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 3
    record = json.loads(lines[0])
    assert record["ok"] is True
    assert record["model"] == "m"
    assert record["prompt_version"] == "v1"
    assert record["regest"]["uuid"] == "r-1"
    assert stats["processed"] == 3


def test_wiederaufnahme_ueberspringt_erledigte(tmp_path, regest, vocab):
    out = tmp_path / "4.jsonl"
    regests = _regests(regest, 5)
    run_extraction(regests, FakeLLM(), out, vocab, model="m", limit=2, sleep=lambda s: None)
    llm = FakeLLM()
    stats = run_extraction(regests, llm, out, vocab, model="m", sleep=lambda s: None)
    assert llm.calls == 3
    assert stats["skipped"] == 2
    assert set(load_records(out)) == {f"r-{i}" for i in range(1, 6)}


def test_fehler_werden_wiederholt_und_protokolliert(tmp_path, regest, vocab):
    out = tmp_path / "4.jsonl"
    llm = FakeLLM([RuntimeError("429"), RuntimeError("429"), RuntimeError("429")])
    stats = run_extraction(_regests(regest, 1), llm, out, vocab, model="m", retries=3, sleep=lambda s: None)
    assert llm.calls == 3
    assert stats["failed"] == 1
    record = load_records(out)["r-1"]
    assert record["ok"] is False and "429" in record["error"]


def test_fehlgeschlagene_werden_beim_neustart_erneut_versucht(tmp_path, regest, vocab):
    out = tmp_path / "4.jsonl"
    run_extraction(_regests(regest, 1), FakeLLM(["kein JSON"] * 3), out, vocab, model="m", retries=3, sleep=lambda s: None)
    llm = FakeLLM()
    run_extraction(_regests(regest, 1), llm, out, vocab, model="m", sleep=lambda s: None)
    assert llm.calls == 1
    assert load_records(out)["r-1"]["ok"] is True


def test_wiederaufnahme_nur_innerhalb_derselben_version(tmp_path, regest, vocab):
    out = tmp_path / "4.jsonl"
    regests = _regests(regest, 2)
    run_extraction(regests, FakeLLM(), out, vocab, model="m", sleep=lambda s: None)
    v2 = Vocab(version="v2", roles=vocab.roles, person_only_roles=vocab.person_only_roles,
               acts=vocab.acts, act_fields=vocab.act_fields)
    llm = FakeLLM()
    stats = run_extraction(regests, llm, out, v2, model="m", sleep=lambda s: None)
    assert llm.calls == 2 and stats["skipped"] == 0
    assert all(r["prompt_version"] == "v2" for r in load_records(out).values())


def test_gleichmaessig_verteilte_stichprobe():
    items = list(range(100))
    assert evenly_spaced(items, 4) == [0, 25, 50, 75]
    assert evenly_spaced(items, 200) == items
    assert evenly_spaced(list(range(10)), 3) == [0, 3, 6]


class HTTPError(Exception):
    def __init__(self, status_code):
        super().__init__(f"Error code: {status_code}")
        self.status_code = status_code


def test_dauerhafter_fehler_bricht_den_lauf_ab(tmp_path, regest, vocab):
    out = tmp_path / "4.jsonl"
    llm = FakeLLM([HTTPError(410)] * 10)
    stats = run_extraction(_regests(regest, 5), llm, out, vocab, model="m", retries=3, sleep=lambda s: None)
    assert llm.calls == 1
    assert stats["aborted"] is True
    assert load_records(out) == {}  # nichts als erledigt oder fehlgeschlagen vermerkt


def test_rate_limit_wird_wiederholt(tmp_path, regest, vocab):
    llm = FakeLLM([HTTPError(429)])
    stats = run_extraction(_regests(regest, 1), llm, tmp_path / "4.jsonl", vocab, model="m", sleep=lambda s: None)
    assert llm.calls == 2
    assert stats["processed"] == 1 and stats["aborted"] is False


def test_bei_rate_limit_laenger_warten(tmp_path, regest, vocab):
    pauses = []
    llm = FakeLLM([HTTPError(429), HTTPError(429)])
    stats = run_extraction(_regests(regest, 1), llm, tmp_path / "4.jsonl", vocab, model="m",
                           retries=3, sleep=pauses.append)
    assert stats["processed"] == 1
    assert pauses[0] >= 15 and pauses[1] > pauses[0]


def test_drosselung_nach_anfragen_pro_minute(tmp_path, regest, vocab):
    pauses = []
    run_extraction(_regests(regest, 3), FakeLLM(), tmp_path / "4.jsonl", vocab, model="m",
                   requests_per_minute=30, sleep=pauses.append, clock=lambda: 0.0)
    assert pauses and max(pauses) <= 2.0
    assert sum(pauses) >= 3.9  # zwei Pausen à 2 s zwischen drei Aufrufen


class SlowLLM(FakeLLM):
    def __call__(self, messages):
        time.sleep(0.01)
        return super().__call__(messages)


def test_mehrere_keys_teilen_sich_die_regesten(tmp_path, regest, vocab):
    out = tmp_path / "4.jsonl"
    llms = [FakeLLM(), FakeLLM()]
    stats = run_extraction(_regests(regest, 6), llms, out, vocab, model="m", sleep=lambda s: None)
    assert stats["processed"] == 6
    assert sum(llm.calls for llm in llms) == 6  # kein Regest doppelt
    assert sorted(load_records(out)) == [f"r-{i}" for i in range(1, 7)]


def test_dauerhafter_fehler_eines_keys_stoppt_alle(tmp_path, regest, vocab):
    out = tmp_path / "4.jsonl"
    bad = FakeLLM([HTTPError(401)] * 10)
    good = SlowLLM()
    stats = run_extraction(_regests(regest, 50), [bad, good], out, vocab, model="m", sleep=lambda s: None)
    assert stats["aborted"] is True
    assert bad.calls == 1
    assert stats["processed"] < 50


def test_drosselung_gilt_pro_key(tmp_path, regest, vocab):
    pauses = []
    llms = [FakeLLM(), FakeLLM()]
    run_extraction(_regests(regest, 4), llms, tmp_path / "4.jsonl", vocab, model="m",
                   requests_per_minute=30, sleep=pauses.append, clock=lambda: 0.0)
    used = sum(llm.calls > 0 for llm in llms)
    assert len(pauses) == 4 - used  # Pause nur zwischen Aufrufen desselben Keys
    assert max(pauses) <= 2.0


def test_mehrere_keys_mit_limit_und_wiederaufnahme(tmp_path, regest, vocab):
    out = tmp_path / "4.jsonl"
    regests = _regests(regest, 5)
    run_extraction(regests, [FakeLLM(), FakeLLM()], out, vocab, model="m", limit=3, sleep=lambda s: None)
    assert len(load_records(out)) == 3
    llms = [FakeLLM(), FakeLLM()]
    stats = run_extraction(regests, llms, out, vocab, model="m", sleep=lambda s: None)
    assert stats["skipped"] == 3 and stats["processed"] == 2
    assert sum(llm.calls for llm in llms) == 2
