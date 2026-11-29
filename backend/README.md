# Backend – Regesta Chatbot

Python-Backend für den Regesta-Imperii-Chatbot auf Basis von **FastAPI**.

## Voraussetzungen

- Python 3.15+
- [uv](https://docs.astral.sh/uv/)

## Installation und Start

Im Verzeichnis `backend/` ausführen:

```bash
uv sync
uv run uvicorn backend.main:app --reload
```

Die API ist anschließend unter `http://127.0.0.1:8000` erreichbar.

Die interaktive API-Dokumentation befindet sich unter http://127.0.0.1:8000/docs.

## API-Endpunkte

| Methode | Endpunkt | Beschreibung |
|---|---|---|
| GET | `/api/health` | Prüft, ob das Backend erreichbar ist |
| POST | `/api/chat` | Nimmt eine Chatnachricht entgegen und liefert eine Testantwort |

Beispielanfrage an `/api/chat`:

```json
{
  "message": "Wo war Friedrich III. im Jahr 1470 aktiv?"
}
```

Beispielantwort:

```json
{
  "answer": "Mock response for: Wo war Friedrich III. im Jahr 1470 aktiv?",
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
│   └── models.py      # Datenmodelle für Requests und Responses
├── pyproject.toml     # Projektkonfiguration und Abhängigkeiten
└── uv.lock            # Fixierte Abhängigkeitsversionen
```

## Aktueller Stand

Das Backend stellt derzeit eine grundlegende REST-API mit einer simulierten Chatantwort bereit.

**Noch nicht implementiert:**

- LLM-Anbindung und Agentic Harness
- MCP-Client und MCP-Server-Anbindung
- Zugriff auf RI-alles und Wikidata
- Quellenvalidierung und Aufbereitung von Visualisierungsdaten

Diese Komponenten werden in den nächsten Entwicklungsschritten ergänzt.