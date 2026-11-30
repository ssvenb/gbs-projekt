# Backend – Regesta Chatbot

Python-Backend für den Regesta-Imperii-Chatbot auf Basis von **FastAPI**.

Das Backend verarbeitet Chatnachrichten und verwendet einen LLM-Client mit OpenAI-kompatibler API. Ein einfacher Agent übernimmt die Verarbeitung der Anfragen.

## Voraussetzungen

- Python 3.15+
- [uv](https://docs.astral.sh/uv/)
- Ein erreichbarer LLM-Server mit OpenAI-kompatibler API (z. B. Unsloth Studio)

## Installation und Start

Im Verzeichnis `backend/` ausführen:

```bash
uv sync
```

Die Datei `.env` im Verzeichnis `backend/` erstellen und die Zugangsdaten des LLM-Servers eintragen:

```dotenv
LLM_BASE_URL=http://127.0.0.1:8888/v1
LLM_MODEL=your-model-id
LLM_API_KEY=your-api-key
```

Die URL ist ein Beispiel und muss gegebenenfalls angepasst werden. Der konfigurierte LLM-Server muss gestartet und das Modell verfügbar sein.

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
| POST | `/api/chat` | Verarbeitet eine Chatnachricht über den Agenten und das konfigurierte LLM |

Beispielanfrage an `/api/chat`:

```json
{
  "message": "Wie viele Regesten Friedrichs III. stammen aus dem Jahr 1470?"
}
```

Beispielantwort (inhaltlich abhängig vom Modell):

```json
{
  "answer": "Die genaue Anzahl kann ohne Zugriff auf die Regesta-Datenbank nicht verifiziert werden.",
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
│   ├── config.py      # LLM-Konfiguration
│   ├── llm_client.py  # Kommunikation mit dem LLM
│   └── agent.py       # Einfache Agent-Orchestrierung
├── .env.example       # Beispielkonfiguration
├── pyproject.toml     # Projektkonfiguration und Abhängigkeiten
└── uv.lock            # Fixierte Abhängigkeitsversionen
```

## Aktueller Stand

Bereits implementiert:

- REST-API mit FastAPI
- Konfigurierbarer LLM-Client über eine OpenAI-kompatible API
- Einfacher Agent mit System-Prompt
- Verarbeitung von Chatnachrichten über das LLM
- JSON-Antworten für das Frontend

**Noch nicht implementiert:**

- MCP-Client und Anbindung an MCP-Server
- Tool Calling und erweiterte Agent-Orchestrierung
- Zugriff auf RI-alles und Wikidata
- Quellenvalidierung und Aufbereitung von Visualisierungsdaten

Diese Komponenten werden in den nächsten Entwicklungsschritten ergänzt.