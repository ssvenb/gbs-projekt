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

event: done
data: {}
```

Tool-Aktivitäten und vom LLM bereitgestellte Reasoning-Texte werden während der Verarbeitung übertragen. Der Antworttext folgt, sobald der Agent die letzte Modellrunde ohne weitere Tool-Aufrufe abgeschlossen hat.

Weitere unterstützte Events:

| Event | Beschreibung |
|---|---|
| `tool_start` | Beginn eines MCP-Tool-Aufrufs |
| `tool_end` | Erfolgreicher oder fehlgeschlagener Tool-Aufruf |
| `sources` | Quellenlinks |
| `visualization` | Strukturierte Visualisierungsdaten |
| `error` | Fehler während der Verarbeitung |

Die Events `sources` und `visualization` sind bereits im Datenvertrag vorgesehen, werden aber noch nicht mit realen historischen Daten befüllt.

Der bisherige Endpunkt `/api/chat` bleibt verfügbar und liefert weiterhin eine JSON-Antwort mit `answer`, `sources` und `visualization`.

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

Beide Chat-Endpunkte wurden mit simulierten Modellantworten gegen den projektspezifischen MCP-Server und eine lokale RI-alles-Datenbank geprüft.

**Noch ausstehend:**

- End-to-End-Test der Tool-Schleife mit einem lokalen LLM
- Anbindung der Wikidata-Tools
- Quellenvalidierung und strukturierte Quellenangaben
- Aufbereitung von Karten-, Zeitleisten-, Steckbrief- und Netzwerkdaten
- Erweiterte Tests und Absicherung der Agent-Orchestrierung
- Unterstützung weiterer modellabhängiger Reasoning-Formate

Die projektspezifischen Tools werden im MCP-Server bereitgestellt. Das Backend erkennt sie dynamisch und enthält keine eigenen Cypher-Abfragen oder fest definierten MCP-Tools.
