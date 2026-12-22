# Architektur des MCP-Servers – Regesta-Imperii-Chatbot

Wie der Server gebaut ist. Was er leisten muss, steht in [REQUIREMENTS.md](REQUIREMENTS.md).
Einordnung in das Gesamtsystem: [Architektur der Anwendung](../docs/architektur.md).

## Einordnung

```
Backend (Agentic Harness, mcp_client.py)
   │  MCP, Streamable HTTP  (MCP_NEO4J_URL, Standard http://127.0.0.1:8001/mcp/)
   ▼
Neo4j-MCP-Server (mcp/)
   │  Bolt, Lesetransaktionen, Read-only-Benutzer
   ▼
Neo4j (RI-alles + LLM-Ergänzung)
```

Das LLM sieht nur die Tool-Beschreibungen und -Ergebnisse. Es schreibt kein Cypher. Der
MCP-Server ist die einzige Komponente des Chatbots, die Neo4j abfragt.

## Bausteine

- **Python MCP SDK** (`FastMCP`) mit Transport Streamable HTTP, Projekt mit `uv` wie Backend und
  Extraktion.
- **Neo4j-Python-Treiber**, eine Treiberinstanz pro Prozess, jede Abfrage als Lesetransaktion
  mit Abfrageparametern und Zeitlimit.
- **Rückgabetypen als Pydantic-Modelle** je Tool. Das SDK erzeugt daraus das Ausgabeschema und
  `structuredContent`. Damit sind die Ergebnisse JSON und landen vollständig im Trace des Backends.

Gliederung (umgesetzt):

```
mcp/
  pyproject.toml
  src/ri_mcp/
    server.py      # MCPServer-Instanz (früher FastMCP), Registrierung der Tools, Fehlerabbildung, Start
    config.py      # Umgebungsvariablen
    db.py          # Treiber, Lesetransaktion mit Zeitlimit, Fehler der Datenbank
    errors.py      # Fehlercodes, Fehlerobjekt {"error": {...}}
    scope.py       # gemeinsame Cypher-Bausteine: Heft/RI XIII, Datum, Ort, Teilbaum, Seite
    chmel.py       # Chmel-Dubletten (Regel wie in extraction/)
    models.py      # Pydantic-Modelle der Ergebnisse (Regest-Eintrag, Liste)
    tools/         # ein Modul je Tool, mit seiner Abfrage aus den Bausteinen von scope.py
    wikidata/      # zweiter Server: client.py (API), tools.py, server.py (Start: wikidata-mcp)
  tests/
```

**Entscheidung: keine `queries/*.cypher` (10.12.2026).** Vorgeschlagen war ein Ordner `queries/`
mit einer Cypher-Datei je Tool. Umgesetzt ist stattdessen: Jedes Tool setzt seine Abfrage aus
festen Bausteinen in `scope.py` zusammen (`SCOPE`, `SCOPE_WHERE`, `IN_RI13`, `ITEM_MAP`, `PAGE`,
`SUBTREE` …). Grund: Umfang, Heft, Chmel-Dubletten, Datum, Ort und Teilbaum kommen in fast jeder
Abfrage vor. In Einzeldateien müsste jede Datei diese Regeln wiederholen, und eine Korrektur an
einer Regel müsste in sieben Dateien nachgezogen werden. Die Bausteine sind feste Texte ohne Werte
des Aufrufers; alle Werte gehen als Abfrageparameter an Neo4j (MCP-055). Ein Test prüft, dass keine
Abfrage schreibt und jede Rollenabfrage `rejected` ausfiltert. **Offen:** mit dem Bereich DB (#24)
abzustimmen, der die Abfragen mitpflegen soll. Falls DB eigene Dateien braucht, lassen sich die
zusammengesetzten Abfragen aus den Tool-Modulen erzeugen.

**Entscheidung: eigener Wikidata-MCP-Server (22.12.2026, #44).** Er läuft als eigener Prozess, damit
externe Angaben nie neben Regesten im selben Server stehen und der Neo4j-Server ohne Internet auskommt.
Paket und Docker-Image teilen sich beide, ebenso die Fehlerabbildung (`RiMCPServer`, `errors.py`). Der
offizielle Server `wd-mcp.wmcloud.org` wurde geprüft und nicht genommen: Er liefert nur Text ohne
Kennzeichnung und bietet dem LLM freie SPARQL-Abfragen an. Abgefragt wird die Wikidata-API mit der
Standardbibliothek, ohne neue Abhängigkeit.

## Konfiguration

| Variable | Standard | Bedeutung |
|---|---|---|
| `NEO4J_URI` | `neo4j://localhost:7687` | Adresse der Instanz |
| `NEO4J_USER` | – | Benutzer mit Leserechten (#12) |
| `NEO4J_PASSWORD` | – | Passwort, nur in `.env` (nicht im Repo) |
| `MCP_HOST` | `127.0.0.1` | Adresse, auf der der Server lauscht |
| `MCP_PORT` | `8001` | Port; Pfad ist `/mcp/` |
| `WIKIDATA_MCP_PORT` | `8002` | Port des Wikidata-MCP-Servers |

## Gemeinsame Regeln an einer Stelle

Die Regeln gegen die Fallstricke (REQUIREMENTS.md, Abschnitt 4) stehen nicht in jedem Tool neu,
sondern als gemeinsame Bausteine in `scope.py` (und `chmel.py`):

- **Umfang:** Einstieg immer über `(:Department {label:'RI13'})<-[:PART_OF]-(:Volume)<-[:PART_OF]-(r:Regesta)`,
  mit `heft` zusätzlich `Volume.label`.
- **Chmel-Dubletten:** Chmel-Regesten, auf die ein Heft-Regest im `Reg.:`-Teil von
  `archivalHistory` verweist, fallen ohne `heft` heraus. Grundlage ist dieselbe Regel wie in
  `extraction/src/extraction/chmel.py` (Liste: `extraction/data/chmel_dubletten.csv`). Umgesetzt
  in `chmel.py` als Kopie der Regel (getrennte uv-Projekte); die Paare werden beim ersten
  Tool-Aufruf aus der Datenbank berechnet (unter 1 s) und bis zum Neustart behalten. Tests prüfen,
  dass die Regel gleich der in `extraction/` ist und das Ergebnis der Liste entspricht.
- **Datum:** Überlappung von `startDate`/`endDate` mit dem angefragten Zeitraum, ohne
  `startDateWrong`/`endDateWrong`.
- **Ort:** `ri:placeOfIssue`, Platzhalter-Ort „-“ wird `null` bzw. „ohne Ort“, immer
  `count(DISTINCT r)`.
- **Teilbaum:** `ri:isSubOf` rückwärts in beliebiger Tiefe, wenn `include_subentries` gesetzt ist.
- **Link:** `url` wird zentral im Regest-Modell aus `Regesta.url` gelesen.

## Fehler

Tool-Fehler werden im Tool als eigene Ausnahme mit Code (`invalid_parameter`, `db_unavailable`,
`timeout`, `wikidata_unavailable`) ausgelöst und zentral in ein Ergebnis mit `isError: true` und
`{"error": {"code", "message", "parameter"}}` umgesetzt. Kein Treffer ist kein Fehler.

## Tests

`pytest` mit Tests gegen die lokale Neo4j aus `docker-compose.yml`. Sie werden übersprungen, wenn
die Datenbank nicht erreichbar ist. Prüfwerte sind die geprüften Zahlen aus Aufgabe 1.
