# Regesta-Imperii-Chatbot

Projekt im Modul Graphbasierte Systeme. Im Repository liegen ein React-Frontend mit Chat, Karte und Zeitleiste, ein FastAPI-Backend mit LLM-Client, Agent und MCP-Client, ein projektspezifischer MCP-Server mit Tools für die Neo4j-Datenbank sowie eine Docker-Compose-Konfiguration, die den ganzen Stack mit Datenimport startet.

## Projektstruktur

| Ordner | Inhalt |
| --- | --- |
| [`db/`](db/) | Import von RI-alles und der LLM-Ergänzung, Abfragen und Datenqualität; [Übersicht](db/README.md) über alles, was zu RI-alles dazukommt |
| [`mcp/`](mcp/) | Projektspezifischer Neo4j-MCP-Server mit seinen Tools und Wikidata-MCP-Server |
| [`backend/`](backend/) | FastAPI, Agent, LLM-Client und MCP-Client |
| [`frontend/`](frontend/) | React-Chat mit Quellen, Karte der Ausstellungsorte und Zeitleiste |
| [`docs/`](docs/) | Einstieg in die Projektdokumentation, [Architektur der Anwendung](docs/architektur.md), Ergebnisse der Meilensteine |

Weitere Projektdateien liegen in [`extraction/`](extraction/) für die LLM-Extraktionspipeline, [`db/import/llm/`](db/import/llm/) für die geprüften Ergebnisse der Extraktion über ganz RI XIII (Import beim ersten Start), [`ri13_h4_llm_annotationen/`](ri13_h4_llm_annotationen/) für den verworfenen Pilot zu Heft 4 mit der Goldstandard-Prüfliste sowie [`docs/`](docs/) für die Ergebnisse der Meilensteine und die übrige Projektdokumentation. [`docker-compose.yml`](docker-compose.yml) beschreibt Neo4j, den Import der RI-alles-Daten und der LLM-Ergänzung, MCP-Server, Backend und Frontend.

## Start mit Docker

```bash
cp backend/.env.example backend/.env   # LLM_API_KEY aus dem Kurs-Pad eintragen
docker compose up -d --build
```

Das Frontend läuft unter http://localhost:5173, das Backend unter http://localhost:8000, der MCP-Server unter http://localhost:8001/mcp/ und der Wikidata-MCP-Server unter http://localhost:8002/mcp/. Der erste Start importiert einmalig die RI-Daten und danach die LLM-Ergänzung aus [`db/import/llm/`](db/import/llm/). Das dauert gut 35 Minuten, unter Docker Desktop für Windows mit dem Repo auf `C:\` deutlich länger. MCP-Server, Backend und Frontend starten erst nach dem Import. Jeder weitere Start überspringt ihn. Details, Neuimport und Fehlerfälle: [CONTRIBUTING.md](CONTRIBUTING.md#datenbank-und-einmaliger-import).

## Einstieg

- [Anleitung für den Unterricht](docs/anleitung_unterricht.md): Start, Bedienung, Beispielfragen und Datenschutz für Lehrkräfte
- [Arbeitsplan](ARBEITSPLAN.md) mit Meilensteinen und Zuständigkeiten
- [Mitarbeit und lokale Umgebung](CONTRIBUTING.md) mit Branch-, Review- und Startregeln
- [MCP-Server installieren und starten](mcp/README.md)
- [Backend installieren und starten](backend/README.md)
- [Frontend installieren und starten](frontend/README.md)
- [Extraktionspipeline](extraction/README.md)
- [Weitere Dokumentation](docs/README.md)

Für den Chat im Browser werden ein erreichbarer LLM-Dienst, das Backend und das Frontend benötigt. Datenbankgestützte Antworten benötigen zusätzlich Neo4j und einen erreichbaren MCP-Server. Mit Docker Compose läuft all das zusammen. Für die Entwicklung lassen sich die Dienste auch einzeln starten, siehe die verlinkten Anleitungen.
