import csv
import json
from dataclasses import replace

from extraction.batch import heft_report, order_hefte, read_protocol, run_all, status_rows


def _regests(regest, heft, n):
    return [replace(regest, uuid=f"{heft}-{i}", heft=heft, nr=str(i), identifier=f"H. {heft} n. {i}")
            for i in range(1, n + 1)]


def _record(regest, vocab, ok=True, acts=("request",)):
    output = {"legal_acts": [{"act": a, "evidence": "Kg. F. ersucht", "evidence_field": "Summary", "confidence": 0.9}
                             for a in acts], "roles": []} if ok else None
    return {"regest": regest.to_dict(), "prompt_version": vocab.version, "ok": ok, "output": output}


def test_reihenfolge_frankfurt_dann_groesse_chmel_zuletzt():
    rows = [
        {"heft": "Chmel", "regesten": 9105, "frankfurt": 550},
        {"heft": "32", "regesten": 1178, "frankfurt": 0},
        {"heft": "8", "regesten": 528, "frankfurt": 134},
        {"heft": "4", "regesten": 1054, "frankfurt": 460},
        {"heft": "21", "regesten": 124, "frankfurt": 0},
    ]
    assert order_hefte(rows) == ["4", "8", "32", "21", "Chmel"]


def test_bericht_zaehlt_other_und_fehlerquote(regest, vocab):
    regests = _regests(regest, "4", 4)
    records = {
        "4-1": _record(regests[0], vocab, acts=("request", "other")),
        "4-2": _record(regests[1], vocab, acts=("donation",)),  # nicht im Vokabular -> verworfen
        "4-3": _record(regests[2], vocab, ok=False),
    }
    report = heft_report("4", regests, records, vocab)
    assert report["soll"] == 4
    assert report["erledigt"] == 2
    assert report["offen"] == 2
    assert report["rechtsakte"] == 2
    assert report["other"] == 1
    assert report["anteil_other"] == 0.5
    assert report["verworfen"] == 1
    assert report["fehlerquote"] == round(1 / 3, 3)


def test_bericht_ignoriert_andere_vokabularversion(regest, vocab):
    regests = _regests(regest, "4", 1)
    old = _record(regests[0], vocab)
    old["prompt_version"] = "v0"
    report = heft_report("4", regests, {"4-1": old}, vocab)
    assert report["erledigt"] == 0


class FakeExtract:
    """Ersetzt run_extraction: schreibt pro Aufruf Ergebnisse, erster Durchgang mit einem Fehlschlag."""

    def __init__(self, vocab, fail_first=1, abort_heft=None):
        self.vocab = vocab
        self.fail_first = fail_first
        self.abort_heft = abort_heft
        self.calls = []

    def __call__(self, regests, out_path):
        self.calls.append(out_path.name)
        heft = regests[0].heft
        if heft == self.abort_heft:
            return {"processed": 0, "failed": 0, "skipped": 0, "aborted": True}
        done = set()
        if out_path.exists():
            done = {json.loads(line)["regest"]["uuid"] for line in out_path.read_text(encoding="utf-8").splitlines()
                    if json.loads(line)["ok"]}
        stats = {"processed": 0, "failed": 0, "skipped": len(done), "aborted": False}
        with out_path.open("a", encoding="utf-8") as fh:
            for r in (r for r in regests if r.uuid not in done):
                ok = self.fail_first == 0
                if not ok:
                    self.fail_first -= 1
                fh.write(json.dumps(_record(r, self.vocab, ok=ok)) + "\n")
                stats["processed" if ok else "failed"] += 1
        return stats


def test_lauf_mit_zweitem_durchgang_und_protokoll(tmp_path, regest, vocab):
    data = {"4": _regests(regest, "4", 3), "8": _regests(regest, "8", 2)}
    extract = FakeExtract(vocab, fail_first=1)
    protocol = tmp_path / "protokoll.csv"
    reports, aborted = run_all(["4", "8"], data.__getitem__, extract, lambda h: tmp_path / f"H{h}.jsonl", vocab,
                               protocol)
    assert not aborted
    assert extract.calls == ["H4.jsonl", "H4.jsonl", "H8.jsonl"]  # Fehlschlag in H4 -> zweiter Durchgang
    assert [r["heft"] for r in reports] == ["4", "8"]
    assert reports[0]["erledigt"] == 3 and reports[0]["offen"] == 0
    rows = read_protocol(protocol)
    assert [r["heft"] for r in rows] == ["4", "8"]
    assert rows[0]["anteil_other"] == "0.0"


def test_wiederaufnahme_schreibt_erledigtes_heft_nicht_erneut(tmp_path, regest, vocab):
    data = {"4": _regests(regest, "4", 2)}
    protocol = tmp_path / "protokoll.csv"
    out = lambda h: tmp_path / f"H{h}.jsonl"  # noqa: E731
    run_all(["4"], data.__getitem__, FakeExtract(vocab, fail_first=0), out, vocab, protocol)
    run_all(["4"], data.__getitem__, FakeExtract(vocab, fail_first=0), out, vocab, protocol)
    assert len(read_protocol(protocol)) == 1


def test_abbruch_stoppt_den_lauf(tmp_path, regest, vocab):
    data = {"4": _regests(regest, "4", 1), "8": _regests(regest, "8", 1)}
    extract = FakeExtract(vocab, fail_first=0, abort_heft="4")
    reports, aborted = run_all(["4", "8"], data.__getitem__, extract, lambda h: tmp_path / f"H{h}.jsonl", vocab,
                               tmp_path / "p.csv")
    assert aborted
    assert extract.calls == ["H4.jsonl"]
    assert reports == []


def test_status_aus_csv_und_ausgabedateien(tmp_path, regest, vocab):
    hefte = tmp_path / "hefte.csv"
    with hefte.open("w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["heft", "regesten", "chmel_dubletten", "zu_extrahieren"])
        w.writerows([["Chmel", 10, 4, 6], ["4", 3, 0, 3]])
    lines = [_record(r, vocab) for r in _regests(regest, "4", 2)]
    (tmp_path / "H4.jsonl").write_text("\n".join(json.dumps(x) for x in lines) + "\n", encoding="utf-8")
    rows = status_rows(hefte, lambda h: tmp_path / f"H{'C' if h == 'Chmel' else h}.jsonl", vocab)
    assert rows == [{"heft": "Chmel", "soll": 6, "erledigt": 0}, {"heft": "4", "soll": 3, "erledigt": 2}]
