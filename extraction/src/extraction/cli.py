"""Kommandozeile: hefte, extract, validate, to-cypher."""

from __future__ import annotations

import argparse
import logging
import sys
from collections import Counter
from pathlib import Path

from extraction.config import settings
from extraction.extract import load_records, run_extraction
from extraction.model import Regest, load_vocab
from extraction.to_cypher import build_cypher, heft_key
from extraction.validate import validate_output

OUT = Path("out")


def _out_file(heft: str, suffix: str) -> Path:
    return OUT / f"{heft_key(heft)}{suffix}"


def _driver(cfg):
    from neo4j import GraphDatabase

    return GraphDatabase.driver(cfg.neo4j_uri, auth=(cfg.neo4j_user, cfg.neo4j_password))


def cmd_hefte(args, cfg) -> int:
    from extraction.fetch import list_hefte

    with _driver(cfg) as driver, driver.session() as session:
        for row in list_hefte(session):
            print(f"{row['heft']:>10}  {row['regesten']:>6}")
    return 0


def _llm_call(cfg):
    from openai import OpenAI

    if not cfg.llm_api_key:
        sys.exit("LLM_API_KEY fehlt (extraction/.env)")
    # Wiederholungen übernimmt run_extraction; der Client soll nicht zusätzlich minutenlang warten.
    client = OpenAI(base_url=cfg.llm_base_url, api_key=cfg.llm_api_key, timeout=cfg.llm_timeout, max_retries=0)
    logging.getLogger("httpx").setLevel(logging.WARNING)

    def call(messages):
        kwargs = {"response_format": {"type": "json_object"}} if cfg.llm_json_mode else {}
        if cfg.llm_extra_body:
            kwargs["extra_body"] = cfg.llm_extra_body
        response = client.chat.completions.create(
            model=cfg.llm_model, messages=messages, temperature=0, max_tokens=cfg.llm_max_tokens, **kwargs
        )
        return response.choices[0].message.content or ""

    return call


def cmd_extract(args, cfg) -> int:
    from extraction.fetch import fetch_regests

    vocab = load_vocab(args.vocab)
    with _driver(cfg) as driver, driver.session() as session:
        regests = fetch_regests(session, args.heft)
    logging.info("Heft %s: %d Regesten mit Summary", args.heft, len(regests))
    if args.dry_run:
        print(f"{len(regests)} Regesten, {sum(r.context is not None for r in regests)} mit Kontext (desgleichen)")
        return 0
    stats = run_extraction(
        regests, _llm_call(cfg), _out_file(args.heft, ".jsonl"), vocab, cfg.llm_model,
        limit=args.limit, requests_per_minute=cfg.requests_per_minute,
    )
    print(f"bearbeitet {stats['processed']}, fehlgeschlagen {stats['failed']}, übersprungen {stats['skipped']}")
    if stats["aborted"]:
        print("Abgebrochen wegen eines dauerhaften Fehlers (Modell, Key oder Endpunkt prüfen).")
    return 0 if stats["failed"] == 0 and not stats["aborted"] else 1


def cmd_validate(args, cfg) -> int:
    vocab = load_vocab(args.vocab)
    records = load_records(_out_file(args.heft, ".jsonl"))
    failed = [r for r in records.values() if not r.get("ok")]
    acts = roles = 0
    errors: list[str] = []
    counts: Counter[str] = Counter()
    for record in records.values():
        if not record.get("ok"):
            continue
        result = validate_output(record["output"], Regest.from_dict(record["regest"]), vocab)
        acts += len(result.legal_acts)
        roles += len(result.roles)
        errors += result.errors
        counts.update(a["act"] for a in result.legal_acts)
        counts.update(f"role:{r['role']}" for r in result.roles)
    print(f"Regesten: {len(records)} (LLM-Fehler: {len(failed)})")
    print(f"gültig: {acts} Rechtsakte, {roles} Rollen | verworfen: {len(errors)}")
    for key, n in counts.most_common():
        print(f"  {key}: {n}")
    for line in errors[: args.show]:
        print(f"  ! {line}")
    return 0 if not errors and not failed else 1


def cmd_to_cypher(args, cfg) -> int:
    vocab = load_vocab(args.vocab)
    records = load_records(_out_file(args.heft, ".jsonl")).values()
    script, stats = build_cypher(records, vocab)
    target = Path(args.output) if args.output else _out_file(args.heft, ".cypher")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(script, encoding="utf-8")
    print(f"{target}: {stats['legal_acts']} Rechtsakte, {stats['roles']} Rollen, {stats['verworfen']} verworfen")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="extraction", description="LLM-Extraktion für RI XIII")
    parser.add_argument("--vocab", default="vocab_v1.json", help="Vokabular-Datei im Paket (bestimmt prompt_version)")
    parser.add_argument("-v", "--verbose", action="store_true")
    sub = parser.add_subparsers(dest="cmd", required=True)

    sub.add_parser("hefte", help="Hefte von RI XIII mit Regestenzahl")
    p = sub.add_parser("extract", help="Regesten eines Hefts an das LLM geben (wiederaufnehmbar)")
    p.add_argument("--heft", required=True)
    p.add_argument("--limit", type=int, help="höchstens so viele neue Regesten bearbeiten")
    p.add_argument("--dry-run", action="store_true", help="nur Regesten laden und zählen")
    p = sub.add_parser("validate", help="Ergebnisse eines Hefts automatisch prüfen")
    p.add_argument("--heft", required=True)
    p.add_argument("--show", type=int, default=20, help="so viele Fehler anzeigen")
    p = sub.add_parser("to-cypher", help="Importskript für ein Heft erzeugen")
    p.add_argument("--heft", required=True)
    p.add_argument("--output")

    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO,
                        format="%(asctime)s %(levelname)s %(message)s")
    for noisy in ("neo4j", "httpx", "openai"):
        logging.getLogger(noisy).setLevel(logging.WARNING)
    cfg = settings()
    handler = {"hefte": cmd_hefte, "extract": cmd_extract, "validate": cmd_validate, "to-cypher": cmd_to_cypher}
    return handler[args.cmd](args, cfg)


if __name__ == "__main__":
    raise SystemExit(main())
