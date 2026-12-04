# Extraktion – Rechtsakte und Rollen für RI XIII

Pipeline, die pro Heft von RI XIII die Regesten an ein Sprachmodell gibt und daraus **Rechtsakte** (`ri:legalAct`) und **zusätzliche Rollen** der Register-Entities (`ri:appearsIn`) erschließt. Das Modell und die Herkunftskennzeichnung sind in [neu_Aufgabe1_Frankfurt_RI_XIII_H4.md](../ri13_h4_llm_annotationen/neu_Aufgabe1_Frankfurt_RI_XIII_H4.md) (Abschnitt 5) beschrieben.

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
| `REQUESTS_PER_MINUTE` | Drosselung; der Free Tier erlaubt ca. 40 Anfragen pro Minute |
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
3. **to-cypher** schreibt nur die gültigen Angaben in ein idempotentes Importskript (`MERGE` über `importKey`):
   - Format des `importKey`: `llm-<version>:H<heft>:<nr>:A<i>` (Rechtsakt) bzw. `:R<i>` (Rolle). „Suppl. 1“ wird zu `S1`, „Chmel“ zu `C`.
   - Jede Annotation trägt `source: 'llm'`, `model`, `prompt_version`, `status: 'unreviewed'`, `evidence`, `evidence_field` und `confidence`.
   - Die Rückgängig-Abfrage steht im Kopf des Skripts.

Import:

```bash
docker cp out/H21.cypher gbs-projekt-neo4j-1:/tmp/H21.cypher
docker exec gbs-projekt-neo4j-1 cypher-shell -u neo4j -p password -f /tmp/H21.cypher
```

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

## Abgrenzung

- **Vokabular:** Standard ist `src/extraction/vocab_v2.json`. `vocab_v1.json` (Pilot, H. 4) lässt sich mit `--vocab vocab_v1.json` wählen. Die Datei bestimmt `prompt_version` und enthält auch zusätzliche Prompt-Regeln. Herleitung und Änderungen: [VOKABULAR.md](VOKABULAR.md). Die Wiederaufnahme zählt nur Ergebnisse derselben Version als erledigt.
- **Auswertung:** `analyze` fasst die Ergebnisse in `out/` zusammen (Rechtsakte, Rollen, `other`, Werte außerhalb des Vokabulars, Verwerfungsgründe).
- **Ergebnisse:** `out/` ist nicht im Repo. Welche Ergebnisse versioniert werden, wird in #39 geklärt.

## Tests

```bash
uv run python -m pytest
```

Die Tests laufen ohne LLM und ohne Datenbank.
