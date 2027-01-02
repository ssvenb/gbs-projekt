# MCP-Server – Regesta-Imperii-Chatbot

## Zweck

Projektspezifischer MCP-Server für den Regesta-Imperii-Chatbot. Er bietet dem Backend über das
Model Context Protocol (Transport Streamable HTTP) feste Tools zur Abfrage der Neo4j-Datenbank an.
Das LLM schreibt kein Cypher, es wählt nur Tools und Parameter.

- [REQUIREMENTS.md](REQUIREMENTS.md): was der Server leisten muss (MCP-001 bis MCP-061)
- [ARCHITECTURE.md](ARCHITECTURE.md): wie er gebaut ist
- Fachliche Grundlage: [Aufgabe 1](../docs/meilenstein1.md#aufgabe-1-testfragen-und-regionale-ergänzung),
  [Aufgabe 2 – Fallstricke](../docs/meilenstein1.md#aufgabe-2-fallstricke-des-modells)

## Voraussetzungen

- Python 3.12+ und [uv](https://docs.astral.sh/uv/)
- Eine laufende Neo4j mit dem RI-Import (`docker compose up -d` im Repo-Root, siehe
  [CONTRIBUTING.md](../CONTRIBUTING.md))

## Konfiguration

Die Datei `.env` im Verzeichnis `mcp/` aus `.env.example` anlegen und die Zugangsdaten eintragen.
Die `.env` gehört nicht ins Repository.

| Variable | Standard | Bedeutung |
|---|---|---|
| `NEO4J_URI` | `neo4j://localhost:7687` | Adresse der Neo4j-Instanz |
| `NEO4J_USER` | – | Eigener Benutzer `mcp` (#12); Schreibschutz über Lesetransaktionen, da die Community Edition keine Rollen hat |
| `NEO4J_PASSWORD` | – | Passwort, nur in `.env` |
| `MCP_HOST` | `127.0.0.1` | Adresse, auf der der Server lauscht |
| `MCP_PORT` | `8001` | Port; der Pfad ist `/mcp/` |
| `WIKIDATA_MCP_PORT` | `8002` | Port des Wikidata-MCP-Servers; der Pfad ist `/mcp/` |

## Start

Im Verzeichnis `mcp/`:

```bash
uv sync
uv run ri-mcp
```

Der Server ist dann unter `http://127.0.0.1:8001/mcp/` erreichbar. Das ist der Standardwert von
`MCP_NEO4J_URL` im [Backend](../backend/README.md).

## Schnittstelle

| Tool | Zweck |
|---|---|
| `search_regesta` | Regesten nach Text, Heft, Zeitraum und Ausstellungsort filtern; Text auf Wunsch oder ohne Treffer unscharf (#160) |
| `get_regest` | ein Regest vollständig, mit Registereinträgen und Chmel-Dubletten |
| `find_entity` | Registereinträge suchen, mit Zahl der Regesten; auf Wunsch oder ohne Treffer unscharf (#160) |
| `regesta_by_entity` | Regesten zu einem Registereintrag, mit Rollen und Herkunft |
| `itinerary` | Zahl der Regesten je Ausstellungsort, optional nur mit einem Registereintrag in einer Rolle (z. B. Empfänger) |
| `count_regesta` | Zahl der Regesten je Jahr, Jahrzehnt, Ort oder Rolle |
| `co_recipients` | andere Empfänger derselben Regesten |
| `legal_acts` | Regesten nach Rechtsakt aus der LLM-Ergänzung (Privileg, Befehl, Quittung …), mit Beleg; ungeprüft (#43) |
| `person_network` | Personennetzwerk mit PageRank, Degree und Communities (GDS), je Kante bis zu drei Beleg-Regesten und Rollenpaare; Filter `roles`, `min_weight` (#43) |

Parameter, Ergebnisformat und Fehlercodes stehen in [REQUIREMENTS.md](REQUIREMENTS.md); die
Schemas liefert der Server selbst (`tools/list`). Ohne `heft` werten die Tools ganz RI XIII ohne
Chmel-Dubletten aus.

**Chmel-Dubletten:**
- Der Server berechnet die Dubletten beim ersten Tool-Aufruf aus der Datenbank und behält sie bis
  zum Neustart. **Nach einem Neuimport der Datenbank den MCP-Server neu starten.**
- Die Regel in `src/ri_mcp/chmel.py` ist eine Kopie der Regel aus
  `extraction/src/extraction/chmel.py` (getrennte uv-Projekte). Sie muss mit ihr übereinstimmen:
  Wer eine der beiden ändert, ändert die andere mit. `tests/test_chmel_extraction.py` vergleicht
  beide ohne Datenbank, `tests/test_fragen.py` das Ergebnis mit
  `extraction/data/chmel_dubletten.csv`.

## Wikidata-MCP-Server (#44)

Zweiter Server im selben Projekt, eigener Prozess auf Port 8002, ohne Datenbank und ohne Zugangsdaten:

```bash
uv run wikidata-mcp
```

Mit Docker Compose läuft er als Dienst `wikidata` (http://localhost:8002/mcp/).

| Tool | Zweck |
|---|---|
| `search_wikidata` | Kandidaten für eine Person oder einen Ort mit `qid`, Beschreibung und Lebensdaten; Zeitgenossen Friedrichs III. stehen vorn |
| `wikidata_profile` | Steckbrief zu einer `qid`: Lebensdaten, Ämter, Familie bzw. Staat, Verwaltungseinheit, Koordinaten; dazu GND, Bild und Wikipedia-Artikel |

- **Externe Quelle:** Jedes Ergebnis enthält `source` mit `name: "Wikidata"`, `external: true`, Lizenz und Hinweis.
- **Zuordnung:** Die Personen aus dem Register von RI XIII haben keine Wikidata-Nummer. Der Treffer ist ein
  Vorschlag nach dem Namen und muss mit Amt und Daten verglichen werden.
- **Datenschutz:** An Wikidata geht nur der Suchname bzw. die `qid`, nicht die Frage aus dem Chat.
- **Zwischenspeicher:** Die letzten 64 Antworten bleiben bis zum Neustart im Speicher.
- **Anfragegrenze:** Bei zu vielen Anfragen antwortet Wikidata mit 429. Kurze Sperren (bis 5 s) wartet der
  Server ab, bei längeren meldet er `wikidata_unavailable` mit der Wartezeit und fragt so lange nicht weiter.
  Wikimedia lässt mehr Anfragen zu, wenn der User-Agent eine Kontaktadresse nennt; er lässt sich mit
  `WIKIDATA_USER_AGENT` setzen (Standard `ri-chatbot/1.0`).
- Der Chat nutzt den Server über `MCP_WIKIDATA_URL` ([backend/README.md](../backend/README.md#externe-angaben-aus-wikidata-45)).

## Tests

```bash
uv run pytest
```

Die Tests in `tests/test_fragen.py` und ein Teil von `tests/test_http.py` laufen gegen die lokale
Neo4j und prüfen die geprüften Zahlen aus Aufgabe 1 (Fragen 1, 2, 5, 8, 9). Zugang wie oben über
`NEO4J_*`; ohne `NEO4J_USER` nehmen die Tests `neo4j`/`password` aus `docker-compose.yml`. Ist
die Datenbank nicht erreichbar, werden diese Tests übersprungen. Alle übrigen Tests brauchen
keine Datenbank. `test_live` in `tests/test_wikidata.py` fragt die echte Wikidata-API ab und wird ohne Netz
übersprungen.
