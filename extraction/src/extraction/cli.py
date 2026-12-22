"""Kommandozeile: hefte, extract, extract-all, status, validate, analyze, to-cypher, entity-ids, export-csv, vocab-doc."""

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


def _heft_sort(heft: str) -> tuple[int, float, str]:
    if heft == "Chmel":
        return (0, 0, heft)
    if heft.isdigit():
        return (1, int(heft), heft)
    return (2, 0, heft)


def cmd_hefte(args, cfg) -> int:
    import csv

    from extraction.chmel import CHMEL_VOLUME, find_duplicates, per_heft
    from extraction.fetch import list_hefte

    with _driver(cfg) as driver, driver.session() as session:
        hefte = list_hefte(session)
        pairs = find_duplicates(session)
    dup_per_heft = per_heft(pairs)
    chmel_dups = {p["chmel_uuid"] for p in pairs}
    rows = []
    for h in sorted(hefte, key=lambda r: _heft_sort(r["heft"])):
        if h["heft"] == CHMEL_VOLUME:
            dups, extract = len(chmel_dups), h["regesten"] - len(chmel_dups)
        else:
            dups, extract = dup_per_heft.get(h["heft"], 0), h["regesten"]
        rows.append({"heft": h["heft"], "regesten": h["regesten"], "chmel_dubletten": dups, "zu_extrahieren": extract})

    print(f"{'Heft':>10} {'Regesten':>9} {'Chmel-Dubl.':>12} {'zu extrah.':>11}")
    for r in rows:
        print(f"{r['heft']:>10} {r['regesten']:>9} {r['chmel_dubletten']:>12} {r['zu_extrahieren']:>11}")
    print(f"{'Summe':>10} {sum(r['regesten'] for r in rows):>9} {'':>12} {sum(r['zu_extrahieren'] for r in rows):>11}")
    print(f"Chmel-Dubletten: {len(pairs)} Verweise, {len(chmel_dups)} Chmel-Regesten, "
          f"{len({p['heft_uuid'] for p in pairs})} Heft-Regesten")

    if args.write:
        target = Path(args.write)
        target.mkdir(parents=True, exist_ok=True)
        with (target / "hefte_ri13.csv").open("w", encoding="utf-8", newline="") as fh:
            writer = csv.DictWriter(fh, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
        fields = ["chmel", "chmel_uuid", "heft", "heft_regest", "heft_uuid"]
        with (target / "chmel_dubletten.csv").open("w", encoding="utf-8", newline="") as fh:
            writer = csv.DictWriter(fh, fieldnames=fields)
            writer.writeheader()
            writer.writerows(sorted(pairs, key=lambda p: (p["chmel"], p["heft_regest"])))
        print(f"geschrieben: {target / 'hefte_ri13.csv'}, {target / 'chmel_dubletten.csv'}")
    return 0


def _llm_calls(cfg):
    """Ein LLM-Aufruf pro API-Key; run_extraction lässt sie parallel laufen."""
    from openai import OpenAI

    if not cfg.llm_api_keys:
        sys.exit("LLM_API_KEY bzw. LLM_API_KEYS fehlt (extraction/.env)")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    if len(cfg.llm_api_keys) > 1:
        logging.info("%d API-Keys, je %g Anfragen pro Minute", len(cfg.llm_api_keys), cfg.requests_per_minute)

    def make(key):
        # Wiederholungen übernimmt run_extraction; der Client soll nicht zusätzlich minutenlang warten.
        client = OpenAI(base_url=cfg.llm_base_url, api_key=key, timeout=cfg.llm_timeout, max_retries=0)

        def call(messages):
            kwargs = {"response_format": {"type": "json_object"}} if cfg.llm_json_mode else {}
            if cfg.llm_extra_body:
                kwargs["extra_body"] = cfg.llm_extra_body
            response = client.chat.completions.create(
                model=cfg.llm_model, messages=messages, temperature=0, max_tokens=cfg.llm_max_tokens, **kwargs
            )
            return response.choices[0].message.content or ""

        return call

    return [make(key) for key in cfg.llm_api_keys]


def cmd_extract(args, cfg) -> int:
    from extraction.fetch import fetch_regests

    vocab = load_vocab(args.vocab)
    with _driver(cfg) as driver, driver.session() as session:
        regests = fetch_regests(session, args.heft)
    logging.info("Heft %s: %d Regesten mit Summary", args.heft, len(regests))
    if args.sample:
        from extraction.extract import evenly_spaced

        regests = evenly_spaced(regests, args.sample)
        logging.info("Stichprobe: %d Regesten, gleichmäßig verteilt", len(regests))
    if args.dry_run:
        print(f"{len(regests)} Regesten, {sum(r.context is not None for r in regests)} mit Kontext (desgleichen)")
        return 0
    stats = run_extraction(
        regests, _llm_calls(cfg), _out_file(args.heft, ".jsonl"), vocab, cfg.llm_model,
        limit=args.limit, requests_per_minute=cfg.requests_per_minute,
    )
    print(f"bearbeitet {stats['processed']}, fehlgeschlagen {stats['failed']}, übersprungen {stats['skipped']}")
    if stats["aborted"]:
        print("Abgebrochen wegen eines dauerhaften Fehlers (Modell, Key oder Endpunkt prüfen).")
    return 0 if stats["failed"] == 0 and not stats["aborted"] else 1


def cmd_extract_all(args, cfg) -> int:
    from extraction.batch import ORDER_QUERY, order_hefte, run_all
    from extraction.fetch import DEPARTMENT, fetch_regests

    vocab = load_vocab(args.vocab)
    llm = _llm_calls(cfg)
    with _driver(cfg) as driver, driver.session() as session:
        hefte = order_hefte(session.run(ORDER_QUERY, dep=DEPARTMENT).data())
        if args.heft:
            hefte = [h for h in hefte if h in args.heft]
        logging.info("Reihenfolge: %s", ", ".join(hefte))

        def extract(regests, out_path):
            return run_extraction(regests, llm, out_path, vocab, cfg.llm_model,
                                  requests_per_minute=cfg.requests_per_minute)

        reports, aborted = run_all(hefte, lambda h: fetch_regests(session, h), extract,
                          lambda h: _out_file(h, ".jsonl"), vocab, Path(args.protocol))
    print(f"{len(reports)} Hefte protokolliert in {args.protocol}")
    return 1 if aborted else 0


def cmd_status(args, cfg) -> int:
    from extraction.batch import status_rows

    vocab = load_vocab(args.vocab)
    rows = status_rows(Path(args.hefte), lambda h: _out_file(h, ".jsonl"), vocab)
    print(f"{'Heft':>10} {'erledigt':>9} {'Soll':>6} {'%':>6}")
    for r in rows:
        if r["erledigt"] or args.all:
            print(f"{r['heft']:>10} {r['erledigt']:>9} {r['soll']:>6} {100 * r['erledigt'] / r['soll']:>5.0f}%")
    done, total = sum(r["erledigt"] for r in rows), sum(r["soll"] for r in rows)
    keys = max(len(cfg.llm_api_keys), 1)
    rest_h = (total - done) / (cfg.requests_per_minute * keys) / 60
    print(f"{'Summe':>10} {done:>9} {total:>6} {100 * done / total:>5.1f}%  Rest ca. {rest_h:.0f} h "
          f"bei {cfg.requests_per_minute:g}/min" + (f" x {keys} Keys" if keys > 1 else ""))
    return 0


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


def cmd_analyze(args, cfg) -> int:
    from extraction.analyze import analyze, render_markdown

    vocab = load_vocab(args.vocab)
    files = [_out_file(h, ".jsonl") for h in args.heft] if args.heft else sorted(OUT.glob("*.jsonl"))
    records = [r for f in files for r in load_records(f).values() if r.get("prompt_version") == vocab.version]
    text = render_markdown(analyze(records, vocab))
    if args.output:
        Path(args.output).write_text(text, encoding="utf-8")
        print(f"geschrieben: {args.output}")
    else:
        print(text)
    return 0


def cmd_to_cypher(args, cfg) -> int:
    vocab = load_vocab(args.vocab)
    records = load_records(_out_file(args.heft, ".jsonl")).values()
    script, stats = build_cypher(records, vocab)
    target = Path(args.output) if args.output else _out_file(args.heft, ".cypher")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(script, encoding="utf-8")
    print(f"{target}: {stats['legal_acts']} Rechtsakte, {stats['roles']} Rollen, {stats['verworfen']} verworfen")
    return 0


def cmd_entity_ids(args, cfg) -> int:
    from extraction.export_csv import fetch_xml_ids, write_xml_ids

    with _driver(cfg) as driver, driver.session() as session:
        ids = fetch_xml_ids(session)
    write_xml_ids(Path(args.output), ids)
    print(f"{args.output}: {len(ids)} Entities mit xmlId")
    return 0


def cmd_export_csv(args, cfg) -> int:
    from extraction.export_csv import ACT_COLUMNS, ROLE_COLUMNS, build_rows, load_xml_ids, write_csv

    vocab = load_vocab(args.vocab)
    files = sorted(OUT.glob("*.jsonl"), key=lambda f: _heft_sort_key(f.stem))
    records = [r for f in files for r in load_records(f).values()]
    acts, roles, stats = build_rows(records, vocab, load_xml_ids(Path(args.ids)))
    if stats["rollen_ohne_xml_id"]:
        print(f"{stats['rollen_ohne_xml_id']} Rollen ohne xmlId: nichts geschrieben ('entity-ids' neu erzeugen?)")
        return 1
    target = Path(args.output)
    write_csv(target / f"legal_acts_{vocab.version}.csv", acts, ACT_COLUMNS)
    write_csv(target / f"roles_{vocab.version}.csv", roles, ROLE_COLUMNS)
    print(f"{target}: {stats['regesten']} Regesten, {stats['legal_acts']} Rechtsakte, {stats['roles']} Rollen, "
          f"{stats['verworfen']} verworfen, {stats['rollen_ausgelassen']} Rollen aus Suppl. 1 ausgelassen, "
          f"{stats['rollen_ohne_xml_id']} Rollen ohne xmlId")
    return 0


def cmd_verify_payer(args, cfg) -> int:
    from extraction.export_csv import SKIP_ROLES_HEFTE
    from extraction.fetch import DEPARTMENT, fetch_regests
    from extraction.payer import CANDIDATES_QUERY, build_payer_messages, payer_vocab

    vocab = payer_vocab()
    regests = []
    with _driver(cfg) as driver, driver.session() as session:
        candidates: dict[str, set[str]] = {}
        for row in session.run(CANDIDATES_QUERY, dep=DEPARTMENT):
            candidates.setdefault(row["heft"], set()).add(row["uuid"])
        for heft in sorted(candidates, key=_heft_sort):
            if heft in SKIP_ROLES_HEFTE:
                continue
            # ganzes Heft laden, damit „desgleichen“ den richtigen Kontext bekommt
            regests += [r for r in fetch_regests(session, heft) if r.uuid in candidates[heft]]
    logging.info("%d Regesten mit Quittung ohne Zahler in %d Heften", len(regests), len(candidates))
    if args.dry_run:
        print(f"{len(regests)} Regesten, Modell {cfg.llm_model} über {cfg.llm_base_url}")
        return 0
    stats = run_extraction(
        regests, _llm_calls(cfg), Path(args.output), vocab, cfg.llm_model,
        limit=args.limit, requests_per_minute=args.rpm, build=build_payer_messages,
    )
    print(f"bearbeitet {stats['processed']}, fehlgeschlagen {stats['failed']}, übersprungen {stats['skipped']}")
    return 0 if stats["failed"] == 0 and not stats["aborted"] else 1


def cmd_export_payer(args, cfg) -> int:
    from extraction.export_csv import ROLE_COLUMNS, build_rows, load_xml_ids, write_csv
    from extraction.payer import VERSION, as_extraction_records, payer_vocab

    records = list(load_records(Path(args.input)).values())
    _, roles, stats = build_rows(as_extraction_records(records), payer_vocab(), load_xml_ids(Path(args.ids)))
    if stats["rollen_ohne_xml_id"]:
        print(f"{stats['rollen_ohne_xml_id']} Zahler ohne xmlId: nichts geschrieben ('entity-ids' neu erzeugen?)")
        return 1
    target = Path(args.output) / f"roles_{VERSION}.csv"
    write_csv(target, roles, ROLE_COLUMNS)
    print(f"{target}: {stats['regesten']} Regesten, {stats['roles']} Zahler, {stats['verworfen']} verworfen")
    return 0


def cmd_gold_sample(args, cfg) -> int:
    from extraction import gold
    from extraction.fetch import fetch_regests, list_hefte

    out = Path(args.output)
    people = [p.strip() for p in args.person]
    if any(not p.isalnum() or p.lower() == "final" for p in people):
        print("--person: nur Buchstaben und Ziffern, nicht 'final'")
        return 2
    existing = [p for p in out.glob("pruefung_*.csv")] + [p for p in out.glob("fehlend_*.csv")]
    if existing and not args.force:
        print(f"{out} enthält schon Prüflisten ({', '.join(p.name for p in existing)}); "
              "nichts geschrieben. Mit --force überschreiben, dabei gehen Bewertungen verloren.")
        return 1
    with _driver(cfg) as driver, driver.session() as session:
        hefte = gold.pick_hefte([h["heft"] for h in list_hefte(session)], args.extra, args.seed)
        sample = []
        for heft in hefte:
            sample += gold.sample_regests(fetch_regests(session, heft), args.per_heft, args.seed)
        rows = session.run(gold.ANNOTATIONS_QUERY, uuids=[r.uuid for r in sample]).data()
    annotations = gold.annotations_from_rows(rows, sample)
    review = [a.review_row() for r in sample for a in annotations.get(r.uuid, [])]
    gold.write_csv(out / "stichprobe.csv", [{"regest": gold.short_id(r.identifier), "heft": r.heft, "uuid": r.uuid}
                                            for r in sample], gold.SAMPLE_COLUMNS)
    (out / "stichprobe.md").write_text(gold.render_markdown(sample, annotations, args.seed), encoding="utf-8")
    for person in people + ["final"]:
        gold.write_csv(out / f"pruefung_{person}.csv", review, gold.REVIEW_COLUMNS)
        gold.write_csv(out / f"fehlend_{person}.csv", [], gold.MISSING_COLUMNS)
    print(f"{out}: {len(sample)} Regesten aus H. {', '.join(hefte)}, {len(review)} LLM-Annotationen, "
          f"Prüflisten für {', '.join(people)} und final")
    return 0


def cmd_gold_score(args, cfg) -> int:
    from itertools import combinations

    from extraction import gold

    folder = Path(args.dir)
    heft_of = {r["regest"]: r["heft"] for r in gold.read_csv(folder / "stichprobe.csv", gold.SAMPLE_COLUMNS)}
    people = sorted(p.stem.removeprefix("pruefung_") for p in folder.glob("pruefung_*.csv")
                    if p.stem != "pruefung_final")
    target = args.person or "final"
    try:
        reviews = {p: gold.read_csv(folder / f"pruefung_{p}.csv", gold.REVIEW_COLUMNS) for p in people}
        agree = [(f"{a} / {b}", *gold.agreement(reviews[a], reviews[b], (a, b))) for a, b in combinations(people, 2)
                 if not args.person]
        result = gold.score(gold.read_csv(folder / f"pruefung_{target}.csv", gold.REVIEW_COLUMNS),
                            gold.read_csv(folder / f"fehlend_{target}.csv", gold.MISSING_COLUMNS), heft_of, target)
    except (ValueError, FileNotFoundError) as exc:
        print(f"Auswertung nicht möglich: {exc}")
        return 1
    text = gold.render_score(result, agree)
    if args.person:
        print(text)
    else:
        (folder / "auswertung.md").write_text(text, encoding="utf-8")
        print(f"{folder / 'auswertung.md'}: Präzision {gold._pct(result.gesamt.precision)}, "
              f"Trefferquote {gold._pct(result.gesamt.recall)}")
    return 0


def _heft_sort_key(stem: str) -> tuple[int, float, str]:
    """Dateiname (C, H4, S1) in Heftreihenfolge, damit die CSV-Dateien stabil sortiert sind."""
    if stem.startswith("H") and stem[1:].isdigit():
        return (1, int(stem[1:]), stem)
    return (0 if stem == "C" else 2, 0, stem)


def cmd_vocab_doc(args, cfg) -> int:
    from extraction.vocab_doc import count_import, render_markdown, replace_section

    text = render_markdown(load_vocab(args.vocab), count_import(Path(args.acts), Path(args.roles)), args.stand)
    if args.update:
        doc = Path(args.update)
        doc.write_text(replace_section(doc.read_text(encoding="utf-8"), text), encoding="utf-8")
        print(f"aktualisiert: {args.update}")
    else:
        print(text)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="extraction", description="LLM-Extraktion für RI XIII")
    parser.add_argument("--vocab", default="vocab_v2.json", help="Vokabular-Datei im Paket (bestimmt prompt_version)")
    parser.add_argument("-v", "--verbose", action="store_true")
    parser.add_argument("--env-file", help="andere .env statt extraction/.env, z. B. ../backend/.env für GWDG")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("hefte", help="Hefte von RI XIII mit Regestenzahl und Chmel-Dubletten")
    p.add_argument("--write", metavar="ORDNER", help="Listen als CSV in diesen Ordner schreiben")
    p = sub.add_parser("extract", help="Regesten eines Hefts an das LLM geben (wiederaufnehmbar)")
    p.add_argument("--heft", required=True)
    p.add_argument("--limit", type=int, help="höchstens so viele neue Regesten bearbeiten")
    p.add_argument("--sample", type=int, help="nur eine gleichmäßig über das Heft verteilte Stichprobe")
    p.add_argument("--dry-run", action="store_true", help="nur Regesten laden und zählen")
    p = sub.add_parser("extract-all", help="alle Hefte nacheinander, mit Prüfung und Protokoll (wiederaufnehmbar)")
    p.add_argument("--heft", action="append", help="nur diese Hefte (mehrfach möglich), sonst alle")
    p.add_argument("--protocol", default=str(OUT / "protokoll.csv"), help="Protokoll pro Heft (CSV)")
    p = sub.add_parser("status", help="Fortschritt über alle Hefte (ohne Datenbank)")
    p.add_argument("--hefte", default="data/hefte_ri13.csv", help="Heftliste mit Soll (aus 'hefte --write')")
    p.add_argument("--all", action="store_true", help="auch Hefte ohne Ergebnisse zeigen")
    p = sub.add_parser("validate", help="Ergebnisse eines Hefts automatisch prüfen")
    p.add_argument("--heft", required=True)
    p.add_argument("--show", type=int, default=20, help="so viele Fehler anzeigen")
    p = sub.add_parser("analyze", help="Ergebnisse auswerten (Grundlage für ein neues Vokabular)")
    p.add_argument("--heft", action="append", help="Heft (mehrfach möglich); ohne Angabe alle in out/")
    p.add_argument("--output", help="Markdown-Datei statt Ausgabe auf der Konsole")
    p = sub.add_parser("to-cypher", help="Importskript für ein Heft erzeugen")
    p.add_argument("--heft", required=True)
    p.add_argument("--output")
    p = sub.add_parser("entity-ids", help="Zuordnung Entity-uuid -> xmlId aus Neo4j (für export-csv)")
    p.add_argument("--output", default=str(OUT / "entity_ids.csv"))
    p = sub.add_parser("export-csv", help="geprüfte Ergebnisse aller Hefte als CSV für den Import")
    p.add_argument("--output", default="../db/import/llm", help="Zielordner")
    p.add_argument("--ids", default=str(OUT / "entity_ids.csv"), help="Zuordnung Entity-uuid -> xmlId (CSV)")
    p = sub.add_parser("vocab-doc", help="Tabellen zum Vokabular mit Anzahl aus den Import-CSVs (für VOKABULAR.md)")
    p.add_argument("--stand", required=True, help="Datum der Import-CSVs, z. B. 16.12.2026")
    p.add_argument("--acts", default="../db/import/llm/legal_acts_v2.csv")
    p.add_argument("--roles", default="../db/import/llm/roles_v2.csv")
    p.add_argument("--update", metavar="DATEI", help="markierten Abschnitt in dieser Datei ersetzen statt ausgeben")
    p = sub.add_parser("verify-payer", help="Zahler in Quittungen ohne payer nachprüfen (#154, wiederaufnehmbar)")
    p.add_argument("--output", default=str(OUT / "payer_v2.1.jsonl"))
    p.add_argument("--limit", type=int, help="höchstens so viele neue Regesten bearbeiten")
    p.add_argument("--rpm", type=float, default=6, help="Anfragen pro Minute (GWDG: höchstens 400 pro Stunde)")
    p.add_argument("--dry-run", action="store_true", help="nur Kandidaten laden und zählen")
    p = sub.add_parser("gold-sample", help="Stichprobe und Prüflisten für den Goldstandard (#40)")
    p.add_argument("--person", action="append", required=True, help="Kürzel einer bewertenden Person (zweimal)")
    p.add_argument("--extra", type=int, default=4, help="Hefte zusätzlich zu H. 4")
    p.add_argument("--per-heft", type=int, default=30)
    p.add_argument("--seed", type=int, default=40)
    p.add_argument("--output", default="../db/goldstandard")
    p.add_argument("--force", action="store_true", help="vorhandene Prüflisten überschreiben")
    p = sub.add_parser("gold-score", help="Goldstandard auswerten: Übereinstimmung, Präzision, Trefferquote (#40)")
    p.add_argument("--dir", default="../db/goldstandard")
    p.add_argument("--person", help="nur die Liste dieser Person auswerten (Ausgabe auf der Konsole)")
    p = sub.add_parser("export-payer", help="geprüfte Zahler als roles_v2.1.csv für den Import")
    p.add_argument("--input", default=str(OUT / "payer_v2.1.jsonl"))
    p.add_argument("--output", default="../db/import/llm", help="Zielordner")
    p.add_argument("--ids", default=str(OUT / "entity_ids.csv"), help="Zuordnung Entity-uuid -> xmlId (CSV)")

    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO,
                        format="%(asctime)s %(levelname)s %(message)s")
    for noisy in ("neo4j", "httpx", "openai"):
        logging.getLogger(noisy).setLevel(logging.WARNING)
    if args.env_file and not Path(args.env_file).is_file():
        parser.error(f"--env-file {args.env_file} nicht gefunden")
    cfg = settings(Path(args.env_file) if args.env_file else None)
    handler = {"hefte": cmd_hefte, "extract": cmd_extract, "extract-all": cmd_extract_all, "status": cmd_status, "validate": cmd_validate, "analyze": cmd_analyze,
               "to-cypher": cmd_to_cypher, "entity-ids": cmd_entity_ids, "export-csv": cmd_export_csv, "vocab-doc": cmd_vocab_doc,
               "verify-payer": cmd_verify_payer, "export-payer": cmd_export_payer,
               "gold-sample": cmd_gold_sample, "gold-score": cmd_gold_score}
    return handler[args.cmd](args, cfg)


if __name__ == "__main__":
    raise SystemExit(main())
