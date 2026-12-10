# Architektur des Neo4j-MCP-Servers

> Architektur des Neo4j-MCP-Servers; Zielort ist `mcp/`, die Datei wird bei der Umsetzung dorthin verschoben.

Wie der Server gebaut ist. Was er leisten muss, steht in [REQUIREMENTS.md](REQUIREMENTS.md).
Einordnung in das Gesamtsystem: [Systemarchitektur](aufgaben/Aufgabe3_Systemarchitektur/README.md).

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

Vorgeschlagene Gliederung:

```
mcp/
  pyproject.toml
  src/ri_mcp/
    server.py      # FastMCP-Instanz, Registrierung der Tools, Start
    config.py      # Umgebungsvariablen
    db.py          # Treiber, Lesetransaktion mit Zeitlimit, Fehlerabbildung
    scope.py       # gemeinsame Filter: Heft/RI XIII, Chmel-Dubletten, Datum
    models.py      # Pydantic-Modelle der Ergebnisse (Regest-Eintrag, Liste, Fehler)
    tools/         # ein Modul je Tool
    queries/       # Cypher je Tool (*.cypher), gemeinsam mit dem Bereich DB (#24)
  tests/
```

## Konfiguration

| Variable | Standard | Bedeutung |
|---|---|---|
| `NEO4J_URI` | `neo4j://localhost:7687` | Adresse der Instanz |
| `NEO4J_USER` | – | Benutzer mit Leserechten (#12) |
| `NEO4J_PASSWORD` | – | Passwort, nur in `.env` (nicht im Repo) |
| `MCP_HOST` | `127.0.0.1` | Adresse, auf der der Server lauscht |
| `MCP_PORT` | `8001` | Port; Pfad ist `/mcp/` |

## Gemeinsame Regeln an einer Stelle

Die Regeln gegen die Fallstricke (REQUIREMENTS.md, Abschnitt 4) stehen nicht in jedem Tool neu,
sondern als gemeinsame Bausteine in `scope.py` und den Cypher-Dateien:

- **Umfang:** Einstieg immer über `(:Department {label:'RI13'})<-[:PART_OF]-(:Volume)<-[:PART_OF]-(r:Regesta)`,
  mit `heft` zusätzlich `Volume.label`.
- **Chmel-Dubletten:** Chmel-Regesten, auf die ein Heft-Regest im `Reg.:`-Teil von
  `archivalHistory` verweist, fallen ohne `heft` heraus. Grundlage ist dieselbe Regel wie in
  `extraction/src/extraction/chmel.py` (Liste: `extraction/data/chmel_dubletten.csv`). Ob die
  Liste bei jeder Abfrage berechnet oder einmal beim Start geladen wird, entscheidet die
  Umsetzung nach Laufzeit.
- **Datum:** Überlappung von `startDate`/`endDate` mit dem angefragten Zeitraum, ohne
  `startDateWrong`/`endDateWrong`.
- **Ort:** `ri:placeOfIssue`, Platzhalter-Ort „-“ wird `null` bzw. „ohne Ort“, immer
  `count(DISTINCT r)`.
- **Teilbaum:** `ri:isSubOf` rückwärts in beliebiger Tiefe, wenn `include_subentries` gesetzt ist.
- **Link:** `url` wird zentral im Regest-Modell aus `exchangeIdentifier` gebildet.

## Fehler

Tool-Fehler werden im Tool als eigene Ausnahme mit Code (`invalid_parameter`, `db_unavailable`,
`timeout`) ausgelöst und zentral in ein Ergebnis mit `isError: true` und
`{"error": {"code", "message", "parameter"}}` umgesetzt. Kein Treffer ist kein Fehler.

## Tests

`pytest` mit Tests gegen die lokale Neo4j aus `docker-compose.yml`. Sie werden übersprungen, wenn
die Datenbank nicht erreichbar ist. Prüfwerte sind die geprüften Zahlen aus Aufgabe 1.
