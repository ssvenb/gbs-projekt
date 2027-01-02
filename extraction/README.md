# Extraktion – Regesta-Imperii-Chatbot

**Stand:** 21.12.2026

Pipeline, die pro Heft von RI XIII die Regesten an ein Sprachmodell gibt und daraus **Rechtsakte** (`ri:legalAct`) und **zusätzliche Rollen** der Register-Entities (`ri:appearsIn`) erschließt. Das Modell und die Herkunftskennzeichnung sind in [Aufgabe 1](../docs/meilenstein1.md#aufgabe-1-testfragen-und-regionale-ergänzung) (Abschnitt 5) beschrieben, das Vokabular in [VOKABULAR.md](VOKABULAR.md).

## Voraussetzungen

- [uv](https://docs.astral.sh/uv/)
- laufende Neo4j mit RI-alles (`docker compose up -d` im Repo-Root)
- API-Key für [NVIDIA NIM](https://build.nvidia.com) (kostenloser Zugang über das NVIDIA Developer Program)

## Einrichtung

Im Verzeichnis `extraction/`:

```bash
uv sync
cp .env.example .env   # LLM_API_KEY eintragen, ggf. LLM_MODEL anpassen
```

| Variable | Bedeutung |
|---|---|
| `LLM_BASE_URL` | OpenAI-kompatibler Endpunkt, Standard NVIDIA NIM |
| `LLM_MODEL` | Modell-ID, derzeit `nvidia/nemotron-3-ultra-550b-a55b` (Auswahl in #16) |
| `LLM_API_KEY` | API-Key (nie committen) |
| `LLM_API_KEYS` | optional: mehrere Keys durch Komma getrennt, z. B. von verschiedenen Teammitgliedern; dann arbeitet pro Key ein Worker parallel, und `LLM_API_KEY` wird ignoriert |
| `REQUESTS_PER_MINUTE` | Drosselung pro Key; mit echten Regesten kommen auf Dauer ca. 3 pro Minute und Modell durch (Standard 3, siehe Laufzeit) |
| `LLM_JSON_MODE` | `true`, wenn das Modell `response_format: json_object` unterstützt |
| `LLM_MAX_TOKENS` | maximale Antwortlänge (Standard 4000; lange Regesten werden sonst abgeschnitten) |
| `LLM_TIMEOUT` | Sekunden pro Anfrage, danach Abbruch und Wiederholung (Standard 90) |
| `LLM_EXTRA_BODY` | zusätzliche Request-Parameter als JSON, z. B. `{"chat_template_kwargs": {"enable_thinking": false}}` |

### Modellwahl (Stand 04.12.2026)

Welche Modelle der Free Tier anbietet, ändert sich laufend. Verfügbare Modelle abfragen:

```bash
uv run python -c "from openai import OpenAI; from extraction.config import settings; c=settings(); print(*sorted(m.id for m in OpenAI(base_url=c.llm_base_url, api_key=c.llm_api_key).models.list().data), sep='\n')"
```

Test mit Heft 21:

| Modell | Ergebnis |
|---|---|
| `nvidia/nemotron-3-ultra-550b-a55b` | **ok**. Mit abgeschaltetem Reasoning (`LLM_EXTRA_BODY` wie oben) etwa 6–11 s pro Regest. Mit Reasoning 60–70 s, dazu leere oder abgeschnittene Antworten. |
| `mistralai/mistral-large-4-1t-a52b`, `z-ai/glm-5.3-flash`, `minimaxai/minimax-m3.1-flash` | Timeouts nach 90 s |
| `moonshotai/kimi-k3.1-pro` | 503 (überlastet) |
| `mistralai/mistral-nemotron` | 410 (entfernt) |

Bei dauerhaften Fehlern (400, 401, 403, 404, 410, 422) bricht `extract` sofort ab, statt jedes Regest zu wiederholen.
| `NEO4J_URI`, `NEO4J_USER`, `NEO4J_PASSWORD` | Zugang zur Datenbank |

## Ablauf pro Heft

```bash
uv run python -m extraction.cli hefte                        # Hefte mit Regestenzahl
uv run python -m extraction.cli extract --heft 21 --dry-run  # nur laden und zählen
uv run python -m extraction.cli extract --heft 21 --sample 30 # Stichprobe, gleichmäßig verteilt
uv run python -m extraction.cli extract --heft 21 --limit 30  # die nächsten 30 offenen Regesten
uv run python -m extraction.cli extract --heft 21            # ganzes Heft
uv run python -m extraction.cli validate --heft 21           # automatische Prüfung
uv run python -m extraction.cli to-cypher --heft 21          # out/H21.cypher
```

(`uv run extraction …` geht ebenfalls, sofern die Ausführung von `.exe`-Startern erlaubt ist.)

1. **extract** liest die Regesten des Hefts mit `Summary`, `VersoNote` und den Register-Entities samt Rollen. Fußnotenmarken (`[2]`) und HTML werden aus dem Text entfernt. Bei „desgleichen“-Regesten geht das vorhergehende Regest als Kontext mit. Pro Regest gibt es einen LLM-Aufruf. Das Ergebnis wird als Zeile an `out/H<heft>.jsonl` angehängt.
   - **Wiederaufnahme:** Nach einem Abbruch denselben Befehl erneut starten. Erfolgreich bearbeitete Regesten werden übersprungen, fehlgeschlagene erneut versucht.
   - Fehler (Rate-Limit, Netzwerk, ungültiges JSON) werden bis zu dreimal wiederholt und im Log gemeldet. Bei `429` wartet die Pipeline 15, dann 30 Sekunden.
2. **validate** prüft jede Angabe:
   - Der Beleg steht wörtlich im angegebenen Textfeld.
   - `act` und `role` stammen aus dem Vokabular.
   - Die Entity gehört zum Regest.
   - `relator`, `registrator` und `chancery` stehen nur auf `Person`.
   - `confidence` liegt zwischen 0 und 1.
3. **to-cypher** (Einzelheft, zum Ausprobieren; für den Import aller Hefte siehe `export-csv` unten) schreibt nur die gültigen Angaben in ein idempotentes Importskript (`MERGE` über `importKey`):
   - Format des `importKey`: `llm-<version>:H<heft>:<nr>:A<i>` (Rechtsakt) bzw. `:R<i>` (Rolle). „Suppl. 1“ wird zu `S1`, „Chmel“ zu `C`.
   - Jede Annotation trägt `source: 'llm'`, `model`, `prompt_version`, `status: 'unreviewed'`, `evidence`, `evidence_field` und `confidence`.
   - Die Rückgängig-Abfrage steht im Kopf des Skripts.

Import:

```bash
docker cp out/H21.cypher gbs-projekt-neo4j-1:/tmp/H21.cypher
docker exec gbs-projekt-neo4j-1 cypher-shell -u neo4j -p password -f /tmp/H21.cypher
```

## Lauf über alle Hefte (#26)

```bash
uv run python -m extraction.cli extract-all              # alle Hefte, wiederaufnehmbar
uv run python -m extraction.cli extract-all --heft 4     # nur bestimmte Hefte (mehrfach möglich)
uv run python -m extraction.cli status                   # Fortschritt, ohne Datenbank
```

- **Reihenfolge:** Wegen des Frankfurt-Fokus gehen die Hefte mit den meisten Regesten mit Frankfurt-Bezug im Register vor (H4, H8, H10, H15 …). Bei Gleichstand kommt das größere Heft zuerst. Chmel kommt zuletzt.
- **Ablauf je Heft:** Zuerst wird extrahiert. Regesten, die dabei scheitern, kommen in einem zweiten Durchgang noch einmal dran. Danach prüft der Lauf die Ergebnisse automatisch (`validate_output`) und schreibt eine Zeile in `out/protokoll.csv` mit diesen Spalten:
  - Soll, erledigt, offen
  - Rechtsakte, Rollen
  - `other` und Anteil `other` an den Rechtsakten
  - verworfene Angaben und Fehlerquote: verworfen / (Rechtsakte + Rollen + verworfen)
  - Dauer und Zeitpunkt
- **Wiederaufnahme:** Ein Abbruch per Strg+C, Neustart oder Netzausfall ist unproblematisch, der Lauf wird einfach neu gestartet. Erfolgreich bearbeitete Regesten der aktuellen Vokabular-Version werden übersprungen. Hefte, die schon vollständig im Protokoll stehen, bekommen keine neue Zeile.
- **Mehrere Keys:** Mit `LLM_API_KEYS=key1,key2,key3` holt sich pro Key ein Worker die nächsten Regesten aus einer gemeinsamen Warteschlange und schreibt in dieselbe Datei. Die Drosselung gilt pro Key, mit drei Keys also etwa dreimal so schnell. Das gilt nur für Keys verschiedener NVIDIA-Konten; Keys desselben Kontos teilen sich vermutlich das Limit. Die Zeilen in `out/H<heft>.jsonl` stehen dann nicht mehr in Regest-Reihenfolge, für Auswertung und Import spielt das keine Rolle.
- **Dauerhafte Fehler** (ungültiger Key, Modell entfernt): Der Lauf stoppt mit Exit-Code 1. Bei mehreren Keys stoppen alle Worker, das Log nennt die Nummer des Keys.
- **Offene Regesten:** Bleiben nach beiden Durchgängen Regesten offen (`offen` > 0), holt sie ein späterer Aufruf nach.
- **Import:** Er ist nicht Teil des Laufs. Die Ergebnisse aller Hefte gehen über `export-csv` in den Import beim ersten Start (siehe unten).

## Export für den Import (#39)

```bash
uv run python -m extraction.cli entity-ids   # out/entity_ids.csv: Entity-uuid -> xmlId aus der lokalen Neo4j
uv run python -m extraction.cli export-csv   # ../db/import/llm/legal_acts_v2.csv, roles_v2.csv
```

- `entity-ids` braucht die Instanz, aus der extrahiert wurde: Die Entity-uuids in `out/*.jsonl` entstehen bei jedem Import neu, die Register-ID (`xmlId`) bleibt.
- `export-csv` nimmt pro Regest das letzte Ergebnis der aktuellen Vokabular-Version, prüft es mit `validate_output` und schreibt nur gültige Angaben. Rollen aus Suppl. 1 lässt es aus (im RAMEN-Import hängen dort die Register-Entities von Heft 1). Fehlt einer Rolle die `xmlId`, schreibt es nichts und endet mit Exit-Code 1.
- Format des `importKey`: `llm-<version>:<heft>:<regest-uuid>:A<i>` bzw. `:R<i>`. Die Regestnummer taugt nicht als Schlüssel: Bei vielen Regesten fehlt sie, einige kommen in einem Heft doppelt vor.
- Stand 16.12.2026 (v2): 24.624 Regesten, 33.306 Rechtsakte, 52.390 Rollen, 8.247 verworfene Angaben, 33 Rollen aus Suppl. 1 ausgelassen.
- Nach einem neuen Export die Tabellen in [VOKABULAR.md](VOKABULAR.md#vokabular-v2-vollständig) neu erzeugen: `uv run python -m extraction.cli vocab-doc --stand <datum> --update VOKABULAR.md` (Anzahl je Rechtsakt und Rolle aus den CSVs).
- Den Import übernimmt `setup` in `docker-compose.yml` (siehe [CONTRIBUTING.md](../CONTRIBUTING.md), Abschnitt 1).

## Goldstandard (#40)

```bash
uv run python -m extraction.cli gold-sample --person A --person B   # Stichprobe und Prüflisten nach ../db/goldstandard/
uv run python -m extraction.cli gold-score                          # Übereinstimmung, Präzision, Trefferquote
```

- Stichprobe: H. 4 und 4 weitere Hefte (`--extra`), je 30 Regesten (`--per-heft`), Zufall mit festem Seed (`--seed 40`), ohne Chmel und Suppl. 1. Bewertet wird der Stand in Neo4j einschließlich der Korrekturen `v2.1`.
- `gold-sample` überschreibt vorhandene Prüflisten nur mit `--force`.
- Ablauf, Bewertungsregeln und Kennzahlen: [db/goldstandard/README.md](../db/goldstandard/README.md); Code in [`gold.py`](src/extraction/gold.py).

## Nachprüfung der Zahler (#154)

In 323 von 776 Regesten mit Quittung hatte `v2` keinen Zahler (`payer`). Ein kurzer Prompt fragt nur nach dem Zahler unter den Registereinträgen ([`payer.py`](src/extraction/payer.py)); die Antwort durchläuft dieselbe Prüfung wie die Extraktion (Beleg wörtlich, Eintrag gehört zum Regest).

```bash
uv run python -m extraction.cli --env-file ../backend/.env verify-payer --dry-run   # Kandidaten zählen
uv run python -m extraction.cli --env-file ../backend/.env verify-payer             # out/payer_v2.1.jsonl, wiederaufnehmbar
uv run python -m extraction.cli entity-ids
uv run python -m extraction.cli export-payer                                        # ../db/import/llm/roles_v2.1.csv
```

- `--env-file` liest Modell, Endpunkt und Key aus einer anderen `.env` und überschreibt die Umgebung, hier die GWDG-Einstellungen des Backends.
- `--rpm` (Standard 6) hält das GWDG-Limit von 400 Anfragen pro Stunde ein.
- Lauf 21.12.2026 mit `deepseek-v4.1-flash-1017` über die GWDG: 322 Regesten in ca. 60 min, ein Regest im zweiten Anlauf. Das Modell nannte in 242 Regesten einen Zahler, 80-mal keinen (meist zahlt der König selbst). Export: 240 Zahler, 10 Angaben verworfen (Beleg nicht wörtlich oder Eintrag fremd).
- Den Import übernimmt `setup` mit den übrigen Korrekturen `v2.1` ([db/README.md](../db/README.md#korrekturen-v21-154)).

## Hefte und Chmel-Dubletten

```bash
uv run python -m extraction.cli hefte --write data
```

Dieser Befehl zeigt alle Hefte von RI XIII mit Regestenzahl und schreibt zwei Listen:

- [`data/hefte_ri13.csv`](data/hefte_ri13.csv): Heft, Regesten, Chmel-Dubletten, zu extrahieren
- [`data/chmel_dubletten.csv`](data/chmel_dubletten.csv): je Zeile ein Chmel-Regest und das Heft-Regest, das es neu bearbeitet

**Regel** (Aufgabe 2, Fallstrick 1): Eine Dublette ist ein Verweis auf Chmel im `Reg.:`-Teil von `archivalHistory`, also bis `Lit.:`. Erkannt wird sie auf zwei Wegen:
- über `riregesten:`-Links
- über Chmel-Nummern im Text, auch in der Schreibung `CHMEL  n.`. Spätere Hefte haben keine Links, und bei „Chmel n. 2, 9“ ist nur die erste Nummer verlinkt.

**Extraktion:** Nur die Heftfassung wird extrahiert. `extract --heft Chmel` überspringt alle Chmel-Regesten, die in einem Heft neu bearbeitet sind (importKey-Kennung `C`).

**Stand 04.12.2026:**

| | Anzahl |
|---|---|
| Hefte | 39 mit 16.962 Regesten |
| Chmel | 9.105 Regesten einschließlich Anhang |
| Verweise | 2.777, von 2.755 Heft-Regesten auf 2.204 Chmel-Regesten |
| zu extrahieren | **23.863 Regesten** (Hefte 16.962 + Chmel 6.901) |

- **Kontrolle:** Heft 4 hat 100 Regesten mit Chmel-Dublette, wie in Aufgabe 2. Bei 87 % der Paare stimmt das Datum, bei 99 % das Jahr.
- **Grenzen:**
  - Verweise auf andere Hefte im `Reg.:`-Teil werden nicht als Dublette behandelt.
  - Ein falsch verlinktes Chmel-Regest im Quelltext wird übernommen (z. B. H. 4 n. 1 → Chmel n. 2).

## Laufzeit, Rate-Limit und Kosten (#16, Stand 04.12.2026)

**Modell:** `nvidia/nemotron-3-ultra-550b-a55b` mit abgeschaltetem Reasoning (`LLM_EXTRA_BODY`). Es ist das einzige Modell im Free Tier, das zuverlässig und schnell genug antwortet (siehe Modellwahl oben). Alle Hefte laufen mit diesem Modell, damit die Ergebnisse vergleichbar bleiben.

**Rate-Limit (gemessen):**

| Messung | Ergebnis |
|---|---|
| kurze Testanfragen, 1–16 gleichzeitig | pro Schub gehen 8–13 durch, danach `429` |
| kurze Testanfragen, 2 min gleichmäßig mit 20/30/40 pro min | jeweils nur ca. **6 pro Minute** erfolgreich |
| Limit pro Modell oder pro Key? | **pro Modell**: Nach dem Limit bei nemotron gingen Anfragen an ein anderes Modell sofort durch |
| echte Regesten mit `REQUESTS_PER_MINUTE=6` (H. 4, 100 Regesten) | 97 ok, 3 fehlgeschlagen, 35 × `429`, **33 min** (ca. 3 pro Minute) |
| echte Regesten mit `REQUESTS_PER_MINUTE=5` (H. 4, 30 Regesten) | 29 ok, 1 fehlgeschlagen, 20 × `429`, **9 min** (ca. 3,2 pro Minute) |

Mit echten Prompts (2.000–4.000 Tokens) kommen auf Dauer nur etwa **3 Regesten pro Minute** durch. Offenbar begrenzt NIM auch die Tokens, nicht nur die Anzahl der Anfragen. **Parallele Aufrufe mit demselben Key bringen daher nichts.** Schneller wird es nur mit mehreren Keys (`LLM_API_KEYS`, siehe oben). Der Standard `REQUESTS_PER_MINUTE=3` vermeidet die Pausen nach `429`.

**Hochrechnung:**

| Umfang | Regesten | Laufzeit bei 3/min |
|---|---|---|
| Heft 4 (Frankfurt) | 1.054 | ca. 6 h |
| alle Hefte | 16.962 | ca. 94 h (knapp 4 Tage) |
| Chmel ohne Dubletten | 6.901 | ca. 38 h (1,6 Tage) |
| **gesamt** | **23.863** | **ca. 133 h (5,5 Tage Dauerlauf)** |

- **Kosten:** keine. Der Free Tier von NIM hat kein Guthaben, sondern ein Rate-Limit.
- **Ausfälle:** Etwa 3 % der Regesten scheitern auch nach drei Versuchen. Ein zweiter Durchlauf desselben Befehls holt sie nach.
- **Empfehlung für #26:**
  - Früh starten, damit der Lauf vor der Weihnachtspause (19.12.–03.01., 16 Tage) sicher fertig wird.
  - Reihenfolge: zuerst Heft 4 (Frankfurt), dann die Hefte mit den meisten Frankfurt-Bezügen (H. 3, 8, 5, 25 …), danach die übrigen Hefte, zuletzt Chmel.
  - Heft für Heft wiederaufnehmbar laufen lassen. Am Ende jedes Hefts `validate` ausführen und fehlgeschlagene Regesten mit einem zweiten Durchlauf nachholen.

## Abgrenzung

- **Vokabular:** Standard ist `src/extraction/vocab_v2.json`. `vocab_v1.json` (Pilot, H. 4) lässt sich mit `--vocab vocab_v1.json` wählen. Die Datei bestimmt `prompt_version` und enthält auch zusätzliche Prompt-Regeln. Herleitung und Änderungen: [VOKABULAR.md](VOKABULAR.md). Die Wiederaufnahme zählt nur Ergebnisse derselben Version als erledigt.
- **Auswertung:** `analyze` fasst die Ergebnisse in `out/` zusammen (Rechtsakte, Rollen, `other`, Werte außerhalb des Vokabulars, Verwerfungsgründe).
- **Ergebnisse:** `out/` ist nicht im Repo. Welche Ergebnisse versioniert werden, wird in #39 geklärt.

## Tests

```bash
uv run python -m pytest
```

Die Tests laufen ohne LLM und ohne Datenbank.
