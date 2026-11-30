# Backend – Regesta Chatbot

Python-Backend für den Regesta-Imperii-Chatbot auf Basis von **FastAPI**.

Das Backend verarbeitet Chatnachrichten über einen Agenten, der ein LLM über eine OpenAI-kompatible API anbindet und bei Bedarf MCP-Tools zur Datenabfrage verwendet.

## Voraussetzungen

- Python 3.15+
- [uv](https://docs.astral.sh/uv/)
- Ein erreichbarer LLM-Server mit OpenAI-kompatibler API (z. B. Unsloth Studio)
- Ein erreichbarer MCP-Server mit Streamable-HTTP-Unterstützung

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

Die URLs und Zugangsdaten müssen an die verwendeten Server angepasst werden. Der LLM-Server und der MCP-Server müssen erreichbar sein.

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
| POST | `/api/chat` | Verarbeitet Chatnachrichten über den Agenten mit LLM- und MCP-Anbindung |

Beispielanfrage an `/api/chat`:

```json
{
  "message": "Wie viele Regesten gibt es insgesamt in der Datenbank?"
}
```

Beispielantwort (abhängig von den verfügbaren MCP-Tools und Daten):

```json
{
  "answer": "Die Datenbank enthält insgesamt 212.176 Regesten.",
  "sources": [],
  "visualization": null
}
```

## Projektstruktur

```text
backend/
├── src/backend/
│   ├── __init__.py
│   ├── main.py        # FastAPI-Anwendung und Endpunkte
│   ├── models.py      # Request- und Response-Modelle
│   ├── config.py      # LLM- und MCP-Konfiguration
│   ├── llm_client.py  # Kommunikation mit dem LLM
│   ├── mcp_client.py  # Kommunikation mit dem MCP-Server
│   └── agent.py       # Orchestrierung von LLM und MCP-Tools
├── .env.example       # Beispielkonfiguration
├── pyproject.toml     # Projektkonfiguration und Abhängigkeiten
└── uv.lock            # Fixierte Abhängigkeitsversionen
```

## Aktueller Stand

Bereits implementiert:

- REST-API mit FastAPI
- Konfigurierbarer LLM-Client über eine OpenAI-kompatible API
- MCP-Client auf Basis des offiziellen Python MCP SDK
- Dynamische Erkennung verfügbarer MCP-Tools
- Agent-Orchestrierung mit LLM Tool Calling und MCP-Tool-Ausführung
- Grundlegende Fehlerbehandlung bei MCP-Aufrufen
- JSON-Antworten für das Frontend

Die MCP-Kommunikation wurde mit einem temporären Neo4j-MCP-Server und einer lokalen RI-alles-Datenbank erfolgreich getestet.

**Noch nicht implementiert:**

- Integration der projektspezifischen MCP-Tools des Teams
- Anbindung der Wikidata-Tools
- Quellenvalidierung und strukturierte Quellenangaben
- Aufbereitung von Karten-, Zeitleisten- und Netzwerkdaten
- Erweiterte Tests und Absicherung der Agent-Orchestrierung

Die projektspezifischen Tools werden im MCP-Server bereitgestellt. Das Backend erkennt diese dynamisch und enthält keine eigenen Cypher-Abfragen oder fest definierten MCP-Tools.