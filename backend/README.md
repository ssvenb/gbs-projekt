# Backend – Regesta Chatbot

Python-Backend für den Regesta-Imperii-Chatbot auf Basis von **FastAPI**.

Das Backend verarbeitet Chatnachrichten über einen Agenten, der ein LLM über eine OpenAI-kompatible API anbindet und bei Bedarf MCP-Tools zur Datenabfrage verwendet. Antworten und Agent-Aktivitäten können über Server-Sent Events (SSE) in Echtzeit übertragen werden.

## Voraussetzungen

- Python 3.15+
- [uv](https://docs.astral.sh/uv/)
- Ein erreichbarer LLM-Server mit OpenAI-kompatibler API (z. B. Unsloth Studio)
- Ein MCP-Server mit Streamable-HTTP-Unterstützung für belegte historische Antworten

## Installation und Start

Im Verzeichnis `backend/` ausführen:

```bash
uv sync
```

Die Datei `.env` im Verzeichnis `backend/` erstellen und die Verbindungsdaten eintragen:

```dotenv
LLM_BASE_URL=http://127.0.0.1:8888/v1
LLM_MODEL=your-model-id
LLM_API_KEY=your-api-key

MCP_NEO4J_URL=http://127.0.0.1:8001/mcp/
```

Die URLs und Zugangsdaten müssen an die verwendeten Server angepasst werden. Der LLM-Server muss erreichbar sein. Beide Chat-Endpunkte geben bei fehlenden MCP-Tools oder fehlenden Belegen an, dass sich die Angaben anhand der verfügbaren Quellen nicht belegen lassen.

Anschließend das Backend starten:

```bash
uv run uvicorn backend.main:app --reload
```

Die API ist unter `http://127.0.0.1:8000` erreichbar.

Die interaktive API-Dokumentation befindet sich unter http://127.0.0.1:8000/docs.

## API-Endpunkte

| Methode | Endpunkt | Beschreibung |
|---|---|---|
| GET | `/api/health` | Prüft, ob das Backend erreichbar ist |
| POST | `/api/chat` | Verarbeitet Chatnachrichten und liefert eine JSON-Antwort |
| POST | `/api/chat/stream` | Überträgt Antworten, Reasoning und Agent-Aktivitäten über SSE |

Beispielanfrage an `/api/chat/stream`:

```bash
curl -N -X POST http://127.0.0.1:8000/api/chat/stream \
  -H "Content-Type: application/json" \
  -d '{"message":"Welche Regesten erwähnen Frankfurt am Main?"}'
```

Beispiel für SSE-Events:

```text
event: reasoning_delta
data: {"text":"..."}

event: answer_delta
data: {"text":"Das lässt sich anhand der verfügbaren Quellen nicht belegen."}

event: sources
data: {"sources":[]}

event: visualization
data: {"visualization":{"map":[],"timeline":[]}}

event: done
data: {}
```

Tool-Aktivitäten und vom LLM bereitgestellte Reasoning-Texte werden während der Verarbeitung übertragen. Die vollständige Antwort wird vor der Übertragung geprüft.

Weitere unterstützte Events:

| Event | Beschreibung |
|---|---|
| `tool_start` | Beginn eines MCP-Tool-Aufrufs |
| `tool_end` | Erfolgreicher oder fehlgeschlagener Tool-Aufruf |
| `sources` | Strukturierte Regestendaten und Kennzeichnung zitierter Quellen |
| `visualization` | Strukturierte Visualisierungsdaten |
| `error` | Fehler während der Verarbeitung |

`/api/chat` liefert `answer`, `sources` und `visualization`. Im Stream folgen `sources` und `visualization` im selben Datenformat auf den geprüften Antworttext. Beide Endpunkte sammeln Regesten aus erfolgreichen MCP-Abfragen der jeweiligen Anfrage. Eine Quelle enthält `identifier`, `url`, vorhandene Metadaten und `cited`. `cited` gibt an, ob die ausgegebene Antwort die Signatur nennt. Fehlende Angaben sind `null` oder leere Listen.

### Kartendaten und Zeitreihen

`visualization` hat die Form `{"map": [], "timeline": []}` mit einer Liste von Ergebnissen je Ansicht. Jedes Ergebnis entspricht einer nutzbaren Seite eines erfolgreichen Tool-Aufrufs. Werkzeugreihenfolge, Zeilenreihenfolge, Filter in `query` sowie `total`, `limit`, `offset` und `truncated` bleiben erhalten. Unbrauchbare oder fehlgeschlagene Ergebnisse liefern keine Seite. Bei einer verworfenen Antwort oder vorzeitigem Abbruch bleiben beide Listen leer.

| Feld | Inhalt |
| --- | --- |
| `map` | Ergebnisse von `itinerary`. `total` ist die Anzahl benannter Ausstellungsorte in der Abfrage. `without_place` zählt Regesten ohne Ort. `items` enthält `place`, `regesta`, `inferred`, `first_date`, `last_date`, `latitude` und `longitude`. Koordinaten und Datumsgrenzen können `null` sein. Die Reihenfolge ist die vom MCP-Server gelieferte Häufigkeitsreihenfolge. |
| `timeline` | Ergebnisse von `count_regesta` mit `query.group_by` gleich `year` oder `decade`. `total` zählt Gruppen und `total_regesta` zählt alle Treffer der Abfrage. `items` enthält das Werkzeuglabel `group`, den Gruppenwert `regesta`, `source` sowie `start_year`, `end_year` und `uncertain`. Die Jahresgrenzen sind inklusiv und stammen aus dem Werkzeuglabel. Das Jahrzehnt `1440er` umfasst `1440` bis `1449`. Bei unbekannten Labels bleiben die zusätzlichen Felder `null`. Ein positiver Gesamtwert bleibt auch ohne zeitliche Gruppen verfügbar. |

Die Gesamtsumme kann von der Summe der gesendeten Gruppen abweichen, etwa durch fehlende Datierungen oder Paginierung. Die Aggregatwerkzeuge liefern keine einzelnen Regest-Links. Diese stehen nach einer Regestabfrage in `sources`.

### Quellenprüfung

Die Prüfung vergleicht Signaturen aus der sichtbaren Markdown-Antwort mit den Signaturen der abgerufenen Regesten. Bei einer unbelegten Signatur wird die gesamte Antwort verworfen. Abgerufene Regesten bleiben ohne Zitatkennzeichnung verfügbar. Eine Antwort ohne Regest-Signaturen wird durch diese Prüfung akzeptiert.

- Unterstützt werden RI-XIII-Hefte wie `[RI XIII] H. 4 n. 41` und das Supplement wie `[RI XIII] Suppl. 1 n. 147a`. Varianten sind etwa `RI 13, Heft 4, Nr. 41`, `RI XIII, 4, Nr. 41` und `H. 4 n. 41`. Bei einer Heftangabe ohne Reihe gilt RI XIII.
- Chmel-Hauptteil und -Anhang bleiben getrennt, etwa `Chmel n. 558` und `Chmel, Anh. n. CA-3`. Großschreibung, Leerraum und Strichvarianten dürfen abweichen. Führende Nullen, Buchstabenzusätze, Reihe und Band bleiben für den Vergleich erhalten.
- In zusammenhängenden Listen übernehmen verkürzte Angaben Reihe und Band der vorigen Signatur, etwa `Chmel n. 558, 559 und 560` oder `H. 4 n. 41; Nr. 42 sowie 43 (vgl. dort)`. Kommas, Semikola, `und`, `oder`, `sowie` und wiederholte Nummernpräfixe trennen Einträge. Ein neuer Band übernimmt die Reihe derselben Liste. Eine ausdrückliche Reihenangabe mit Band beginnt einen neuen Bezug.
- Unmarkierte Folgeeinträge brauchen eine erkennbare Listengrenze. Datums- und Mengenangaben mit erkennbarer Schreibweise werden ausgelassen. Satzgrenzen, freie Prosa und Klammerzusätze mit eigenen Regestverweisen unterbrechen die Vererbung. Angaben wie `Regest Nr. 41` oder ein erkennbares `Nr. 41` ohne eindeutigen Bezug werden als mehrdeutig verworfen.
- Die Signatur `H. 35 n. 117a–c` kennzeichnet einen einzelnen Datensatz. Andere Bereiche werden nur akzeptiert, wenn sie als eigene vollständige Signatur im Ergebnis vorkommen. Lose Zahlen außerhalb einer erkannten Liste, frei formulierte Siglen und reine URLs oder URNs dienen nicht als Signaturbeleg. Die Prüfung kontrolliert Signaturen, keine einzelnen historischen Aussagen.

## Tests

Im Verzeichnis `backend/` ausführen:

```bash
uv run python -m unittest discover -s tests -v
```

Die Tests prüfen beide Chat-Endpunkte mit simulierten LLM- und MCP-Antworten.

## Projektstruktur

```text
backend/
├── src/backend/
│   ├── __init__.py
│   ├── main.py           # FastAPI-Anwendung und Endpunkte
│   ├── models.py         # Request- und Response-Modelle
│   ├── config.py         # LLM- und MCP-Konfiguration
│   ├── llm_client.py     # LLM-Kommunikation und Streaming
│   ├── mcp_client.py     # Kommunikation mit dem MCP-Server
│   ├── agent.py          # Agent-Orchestrierung und Tool Calling
│   ├── sources.py        # Regestendaten und Signaturprüfung
│   ├── visualization.py  # Kartendaten und Zeitreihen aus MCP-Ergebnissen
│   └── stream_events.py  # SSE-Event-Modelle und Formatierung
├── .env.example          # Beispielkonfiguration
├── pyproject.toml        # Projektkonfiguration und Abhängigkeiten
└── uv.lock               # Fixierte Abhängigkeitsversionen
```

## Aktueller Stand

Bereits implementiert:

- REST-API mit FastAPI
- Konfigurierbarer LLM-Client über eine OpenAI-kompatible API
- Streaming von LLM-Antworten über SSE
- Übertragung von Reasoning-Texten, sofern vom Modell bereitgestellt
- MCP-Client auf Basis des offiziellen Python MCP SDK
- Dynamische Erkennung verfügbarer MCP-Tools
- Agent-Orchestrierung mit Tool Calling
- SSE-Events für MCP-Tool-Aufrufe und deren Ausführungsstatus
- Grundlegende Fehlerbehandlung
- JSON-Antworten und Streaming-Endpunkt für das Frontend
- Strukturierte Quellen und deterministische Signaturprüfung für beide Chat-Endpunkte
- Kartendaten und Zeitreihen aus MCP-Ergebnissen in JSON und SSE

Beide Chat-Endpunkte wurden mit simulierten Modellantworten gegen den projektspezifischen MCP-Server und eine lokale RI-alles-Datenbank geprüft.

**Noch ausstehend:**

- End-to-End-Test der Tool-Schleife mit einem lokalen LLM
- Anbindung der Wikidata-Tools
- Aufbereitung von Steckbrief- und Netzwerkdaten
- Erweiterte Tests und Absicherung der Agent-Orchestrierung
- Unterstützung weiterer modellabhängiger Reasoning-Formate

Die projektspezifischen Tools werden im MCP-Server bereitgestellt. Das Backend erkennt sie dynamisch und enthält keine eigenen Cypher-Abfragen oder fest definierten MCP-Tools.
