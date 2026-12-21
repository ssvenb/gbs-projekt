"""LLM-Aufrufe pro Regest mit Drosselung, Wiederholung und Wiederaufnahme."""

from __future__ import annotations

import json
import logging
import threading
import time
from collections.abc import Callable, Iterable, Sequence
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from extraction.model import Regest, Vocab
from extraction.prompt import build_messages, parse_response

log = logging.getLogger(__name__)

LLMCall = Callable[[list[dict[str, str]]], str]
BuildMessages = Callable[[Regest, Vocab], list[dict[str, str]]]

# HTTP-Status, bei denen Wiederholen nichts bringt (Key ungültig, Modell entfernt, Anfrage fehlerhaft)
PERMANENT_STATUS = {400, 401, 403, 404, 410, 422}


def _is_permanent(exc: Exception) -> bool:
    return getattr(exc, "status_code", None) in PERMANENT_STATUS


def _backoff(exc: Exception, attempt: int) -> float:
    """Wartezeit vor dem nächsten Versuch; beim Rate-Limit (429) deutlich länger."""
    if getattr(exc, "status_code", None) == 429:
        return min(15 * 2 ** (attempt - 1), 120)
    return min(2**attempt, 30)


def evenly_spaced(items: list[Any], n: int) -> list[Any]:
    """Höchstens n Elemente in gleichen Abständen (deterministische Stichprobe über das ganze Heft)."""
    if n >= len(items):
        return list(items)
    step = len(items) / n
    return [items[int(i * step)] for i in range(n)]


def load_records(path: Path) -> dict[str, dict[str, Any]]:
    """Ergebnisse pro Regest-UUID; bei mehreren Zeilen gilt die letzte."""
    records: dict[str, dict[str, Any]] = {}
    if not path.exists():
        return records
    with path.open(encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                record = json.loads(line)
            except json.JSONDecodeError:
                log.warning("Defekte Zeile in %s übersprungen", path)
                continue
            records[record["regest"]["uuid"]] = record
    return records


class _Throttle:
    def __init__(self, requests_per_minute: float | None, sleep: Callable[[float], None], clock: Callable[[], float]):
        self.interval = 60.0 / requests_per_minute if requests_per_minute else 0.0
        self.sleep = sleep
        self.clock = clock
        self.last: float | None = None

    def wait(self) -> None:
        if self.interval and self.last is not None:
            remaining = self.interval - (self.clock() - self.last)
            if remaining > 0:
                self.sleep(remaining)
        self.last = self.clock()


def _ask(llm: LLMCall, regest: Regest, vocab: Vocab, retries: int, throttle: _Throttle,
         sleep: Callable[[float], None], key_label: str,
         build: BuildMessages = build_messages) -> tuple[Any, str | None, str | None, bool]:
    """Ein Regest mit Wiederholungen anfragen. Gibt (output, raw, error, dauerhaft) zurück."""
    messages = build(regest, vocab)
    output, raw, error = None, None, None
    for attempt in range(1, retries + 1):
        throttle.wait()
        try:
            raw = llm(messages)
            return parse_response(raw), raw, None, False
        except Exception as exc:  # Netzwerk, Rate-Limit, ungültiges JSON
            error = f"{type(exc).__name__}: {exc}"
            if _is_permanent(exc):
                log.error("Abbruch bei %s%s: %s (dauerhafter Fehler, Einstellungen prüfen)",
                          regest.identifier, key_label, error)
                return None, raw, error, True
            log.warning("%s%s Versuch %d/%d: %s", regest.identifier, key_label, attempt, retries, error)
            if attempt < retries:
                sleep(_backoff(exc, attempt))
    return output, raw, error, False


def run_extraction(
    regests: Iterable[Regest],
    llm: LLMCall | Sequence[LLMCall],
    out_path: Path,
    vocab: Vocab,
    model: str,
    *,
    limit: int | None = None,
    retries: int = 3,
    requests_per_minute: float | None = None,
    sleep: Callable[[float], None] = time.sleep,
    clock: Callable[[], float] = time.monotonic,
    build: BuildMessages = build_messages,
) -> dict[str, int]:
    """Jedes noch nicht erfolgreich bearbeitete Regest an das LLM geben und als JSONL-Zeile anhängen.

    Mehrere LLM-Aufrufe (ein Client pro API-Key) arbeiten parallel in je einem Thread mit eigener
    Drosselung; requests_per_minute gilt pro Key. `build` erzeugt den Prompt (Standard: Extraktion)."""
    llms = [llm] if callable(llm) else list(llm)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    # erledigt nur, was mit derselben Vokabular-Version erfolgreich war
    done = {uuid for uuid, r in load_records(out_path).items()
            if r.get("ok") and r.get("prompt_version") == vocab.version}
    stats: dict[str, Any] = {"processed": 0, "skipped": 0, "failed": 0, "aborted": False}
    todo = []
    for regest in regests:
        if regest.uuid in done:
            stats["skipped"] += 1
        else:
            todo.append(regest)
    if limit is not None:
        todo = todo[:limit]
    queue = iter(todo)
    lock = threading.Lock()
    stop = threading.Event()
    crashes: list[BaseException] = []

    with out_path.open("a", encoding="utf-8") as fh:

        def take() -> Regest | None:
            with lock:
                return None if stop.is_set() else next(queue, None)

        def worker(index: int, call: LLMCall) -> None:
            throttle = _Throttle(requests_per_minute, sleep, clock)
            key_label = f" (Key {index + 1})" if len(llms) > 1 else ""
            try:
                while (regest := take()) is not None:
                    output, raw, error, permanent = _ask(call, regest, vocab, retries, throttle, sleep, key_label, build)
                    if permanent:
                        with lock:
                            stats["aborted"] = True
                        stop.set()
                        return
                    record = {
                        "regest": regest.to_dict(),
                        "model": model,
                        "prompt_version": vocab.version,
                        "ok": output is not None,
                        "output": output,
                        "error": error,
                        "raw": raw if output is None else None,
                        "created": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                    }
                    with lock:
                        fh.write(json.dumps(record, ensure_ascii=False) + "\n")
                        fh.flush()
                        stats["failed" if output is None else "processed"] += 1
                        total = stats["processed"] + stats["failed"]
                        if total % 25 == 0:
                            log.info("Fortschritt: %d bearbeitet, %d fehlgeschlagen, %d übersprungen",
                                     stats["processed"], stats["failed"], stats["skipped"])
            except BaseException as exc:  # Programmfehler nicht im Thread verschlucken
                crashes.append(exc)
                stop.set()

        threads = [threading.Thread(target=worker, args=(i, call), daemon=True) for i, call in enumerate(llms)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
    if crashes:
        raise crashes[0]
    return stats
