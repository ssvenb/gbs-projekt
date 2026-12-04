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
uv run python -m extraction.cli extract --heft 21 --limit 30 # Stichprobe
uv run python -m extraction.cli extract --heft 21            # ganzes Heft
uv run python -m extraction.cli validate --heft 21           # automatische Prüfung
uv run python -m extraction.cli to-cypher --heft 21          # out/H21.cypher
```

(`uv run extraction …` geht ebenfalls, sofern die Ausführung von `.exe`-Startern erlaubt ist.)

1. **extract** liest die Regesten des Hefts mit `Summary`, `VersoNote` und den Register-Entities samt Rollen. Fußnotenmarken (`[2]`) und HTML werden aus dem Text entfernt. Bei „desgleichen“-Regesten geht das vorhergehende Regest als Kontext mit. Pro Regest gibt es einen LLM-Aufruf. Das Ergebnis wird als Zeile an `out/H<heft>.jsonl` angehängt.
   - **Wiederaufnahme:** Nach einem Abbruch denselben Befehl erneut starten. Erfolgreich bearbeitete Regesten werden übersprungen, fehlgeschlagene erneut versucht.
   - Fehler (Rate-Limit, Netzwerk, ungültiges JSON) werden bis zu dreimal wiederholt und im Log gemeldet.
2. **validate** prüft jede Angabe:
   - Der Beleg steht wörtlich im angegebenen Textfeld.
   - `act` und `role` stammen aus dem Vokabular.
   - Die Entity gehört zum Regest.
   - `relator`, `registrator` und `chancery` stehen nur auf `Person`.
   - `confidence` liegt zwischen 0 und 1.
3. **to-cypher** schreibt nur die gültigen Angaben in ein idempotentes Importskript (`MERGE` über `importKey`):
   - Format des `importKey`: `llm-<version>:H<heft>:<nr>:A<i>` (Rechtsakt) bzw. `:R<i>` (Rolle). „Suppl. 1“ wird zu `S1`.
   - Jede Annotation trägt `source: 'llm'`, `model`, `prompt_version`, `status: 'unreviewed'`, `evidence`, `evidence_field` und `confidence`.
   - Die Rückgängig-Abfrage steht im Kopf des Skripts.

Import:

```bash
docker cp out/H21.cypher gbs-projekt-neo4j-1:/tmp/H21.cypher
docker exec gbs-projekt-neo4j-1 cypher-shell -u neo4j -p password -f /tmp/H21.cypher
```

## Abgrenzung

- **Chmel:** Der Chmel-Band wird nicht extrahiert, nur die Heftfassungen. Die genaue Dublettenliste kommt aus #14.
- **Vokabular:** `src/extraction/vocab_v1.json` stammt aus dem Pilot (H. 4). Eine neue Fassung wird als eigene Datei abgelegt (z. B. `vocab_v2.json`, #15) und mit `--vocab vocab_v2.json` gewählt. Sie bestimmt `prompt_version`.
- **Ergebnisse:** `out/` ist nicht im Repo. Welche Ergebnisse versioniert werden, wird in #39 geklärt.

## Tests

```bash
uv run python -m pytest
```

Die Tests laufen ohne LLM und ohne Datenbank.
