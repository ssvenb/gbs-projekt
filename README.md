# Regesta-Imperii-Chatbot

Projekt im Modul Graphbasierte Systeme. Im Repository liegen ein React-Frontend, ein FastAPI-Backend mit LLM-Client, Agent und MCP-Client sowie eine Docker-Compose-Konfiguration für Neo4j. Der projektspezifische MCP-Server und die Visualisierungskomponenten werden noch entwickelt.

## Projektstruktur

| Ordner | Inhalt |
| --- | --- |
| [`db/`](db/) | Analysen zur Neo4j-Datenqualität und Datenbankarbeiten |
| [`mcp/`](mcp/) | Bereich für den projektspezifischen Neo4j-MCP-Server und seine Tools |
| [`backend/`](backend/) | FastAPI, Agent, LLM-Client und MCP-Client |
| [`frontend/`](frontend/) | React-Chat und Datenstrukturen für die geplanten Visualisierungen |
| [`docs/`](docs/) | Einstieg in die Projektdokumentation |

Weitere Projektdateien liegen in [`extraction/`](extraction/) für die LLM-Extraktionspipeline, [`db/import/llm/`](db/import/llm/) für die geprüften Ergebnisse der Extraktion über ganz RI XIII (Import beim ersten Start), [`ri13_h4_llm_annotationen/`](ri13_h4_llm_annotationen/) für die Beschreibung des Pilots zu Heft 4 und die Goldstandard-Prüfliste sowie [`aufgaben/`](aufgaben/) für Aufgaben und Architekturmaterial. [`docker-compose.yml`](docker-compose.yml) beschreibt Neo4j, den Import der RI-alles-Daten und der LLM-Ergänzung, MCP-Server, Backend und Frontend.

## Start mit Docker

```bash
cp backend/.env.example backend/.env   # LLM_API_KEY aus dem Kurs-Pad eintragen
docker compose up -d --build
```

Das Frontend läuft unter http://localhost:5173, das Backend unter http://localhost:8000 und der MCP-Server unter http://localhost:8001/mcp/. Der erste Start importiert die RI-Daten und dauert deshalb einige Minuten.

## Einstieg

- [Arbeitsplan](ARBEITSPLAN.md) mit Meilensteinen und Zuständigkeiten
- [Mitarbeit und lokale Umgebung](CONTRIBUTING.md) mit Branch-, Review- und Startregeln
- [Backend installieren und starten](backend/README.md)
- [Frontend installieren und starten](frontend/README.md)
- [Extraktionspipeline](extraction/README.md)
- [Weitere Dokumentation](docs/README.md)

Für den Chat im Browser werden ein erreichbarer LLM-Dienst, das Backend und das Frontend benötigt. Datenbankgestützte Antworten benötigen zusätzlich Neo4j und einen erreichbaren MCP-Server. Die Startschritte und der Hinweis zum einmaligen Datenimport stehen in den verlinkten Anleitungen.
