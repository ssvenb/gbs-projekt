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

## Installation mit Docker Compose

Diese Anleitung gilt für eine **neue Installation**. Für eine vorhandene Instanz zuerst den Abschnitt [Daten erhalten und aktualisieren](#daten-erhalten-und-aktualisieren) lesen. Für den Chat wird zusätzlich ein eigener Zugang zu einem der unten genannten LLM-Dienste benötigt. Die Datenbank selbst wird beim ersten Start aus einer geprüften öffentlichen Release-Datei oder, falls diese nicht verfügbar ist, aus dem festgelegten RI-alles-CSV aufgebaut. Es werden keine privaten Dumps vorausgesetzt.

### 1. Voraussetzungen und Repository

- Git, Docker Engine mit Docker-Compose-Plugin (`docker compose`) oder Docker Desktop installieren und starten. `docker compose version` und `docker info` müssen ohne Fehler funktionieren.
- Freie Ports **5173, 8000, 8001, 8002, 7474 und 7687** sowie ausreichend Speicherplatz bereitstellen: Der geprüfte Dump ist etwa 1,45 GB groß, die Import-CSV etwa 333 MB; die laufende Datenbank braucht zusätzlich mehrere GB. Für Docker Desktop genügend Arbeitsspeicher und Festplattenplatz freigeben. Der Erstaufbau kann deutlich länger dauern als spätere Starts.
- Eine Internetverbindung für Images, Plugins, Daten und bei einem entfernten LLM für dessen API. Für den THM-Dienst ist THM-Netz/VPN nötig. Bei Windows liegt das Repository für bessere Datenbankleistung idealerweise im WSL-2-Dateisystem.

Im Terminal:

```bash
git clone https://github.com/ssvenb/gbs-projekt.git
cd gbs-projekt
docker compose version
docker info
```

Wenn eine bestimmte Projektversion vorgegeben wurde, vor der Konfiguration auf deren Branch/Tag wechseln. Alle folgenden Befehle im Repository-Hauptverzeichnis ausführen.

### 2. Zugangsdaten und LLM einrichten

```bash
cp .env.example .env
cp backend/.env.example backend/.env
```

In `.env` **vor dem ersten Start einer neuen Datenbank** zwei unterschiedliche, selbst gewählte Passwörter mit mindestens acht Zeichen für `NEO4J_PASSWORD` (Administrator) und `MCP_NEO4J_PASSWORD` (Datenbankzugang des MCP-Servers) statt der `replace-...`-Werte eintragen. In `backend/.env` `LLM_BASE_URL`, `LLM_MODEL` und `LLM_API_KEY` für einen verfügbaren Dienst eintragen; die Vorlage enthält nur Platzhalter, keinen gültigen Schlüssel. Beide `.env`-Dateien sind ignoriert und dürfen nicht ins Git-Repository gelangen. `mcp/.env` wird für Compose **nicht** benötigt: Compose setzt den Datenbankzugang für den MCP-Container selbst.

Vorhandene Datenbank? Dann **die Befehle zum Kopieren der Vorlagen nicht blind ausführen** und eine vorhandene `backend/.env` nicht überschreiben. Wenn bisher keine Root-`.env` existiert und die bisherigen Standardpasswörter noch gelten, die Datei weiterhin weglassen; Compose behält diese Werte bei. Bei abweichenden Zugangsdaten müssen `NEO4J_PASSWORD` und `MCP_NEO4J_PASSWORD` in einer lokalen `.env` zu den bisherigen Werten passen. Das Setzen von `NEO4J_PASSWORD` ändert ein bestehendes Datenbankpasswort nicht. `setup` kann dagegen das MCP-Benutzerpasswort auf `MCP_NEO4J_PASSWORD` setzen. Bei unbekanntem Admin-Passwort zuerst den Betreiber fragen; die Datenbank nicht löschen.

### 3. Datenbank initialisieren und Dienste starten

```bash
docker compose config --quiet
docker compose up -d --build
docker compose ps --all
docker compose logs -f fetch-dump restore neo4j fetch-script setup
```

Die Log-Anzeige mit `Ctrl+C` verlassen; die Container laufen weiter. `fetch-dump` lädt nur bei noch fehlender Datenbank den in `docker-compose.yml` bereits eingetragenen öffentlichen Release-Dump und prüft dessen SHA-256. `restore` lädt ihn nur in eine leere Datenbank. `fetch-script` bereitet unabhängig davon das fest gepinnte `RI_alles.csv` (mit Prüfsumme) und das RAMEN-Importskript als Rückfallweg vor. Wenn kein Dump geladen wurde, importiert `setup` RI-alles genau einmal; danach ergänzt es die geprüften LLM-Daten aus `db/import/llm/`. Der CSV-Import kann lange dauern. **Erst wenn `setup` mit Exit-Code 0 beendet ist**, starten der Neo4j-MCP-Server, Backend und Frontend. Der Wikidata-MCP-Server startet unabhängig. Wenn ein Download oder Import scheitert, siehe [Fehlersuche](#protokolle-und-fehlersuche), nicht die Datenbank entfernen.

Die Datenbank liegt dauerhaft in `db/neo4j-data/` (Git-ignoriert). `plugins`, `scripts`, `ri-data` und `dump` sind benannte Docker-Volumes. Beim nächsten Start verwendet Compose die vorhandene Datenbank; die Import-Marker verhindern einen zweiten RI-Import. Der Dump- und Importablauf ist in [db/README.md](db/README.md#ablauf-beim-ersten-start) beschrieben.

### 4. Installation prüfen

```bash
docker compose ps --all
curl -f http://localhost:8000/api/health
curl -f http://localhost:5173/api/health
```

Beide `curl`-Aufrufe sollen `{"status":"ok"}` liefern: der zweite prüft zusätzlich den Frontend-Proxy zum Backend. `neo4j`, `mcp`, `backend`, `frontend` und `wikidata` sollen in `docker compose ps` **healthy** sein, `fetch`, `fetch-dump`, `restore`, `fetch-script` und `setup` **Exited (0)**. Im Browser `http://localhost:5173` öffnen. Die Neo4j-Oberfläche liegt auf `http://localhost:7474` (Benutzer `neo4j`, Passwort aus `.env`). Im Neo4j-Browser kann `MATCH (m:ImportStatus) RETURN m.name, m.status` den Importstatus zeigen; `ri-import` muss `complete` sein. Ein erfolgreicher Healthcheck bestätigt nur den jeweiligen Dienst, nicht die Erreichbarkeit des LLM oder die Richtigkeit jeder Antwort. Eine Chatfrage testet zusätzlich den externen LLM-Zugang und den MCP-Datenpfad.

| Dienst | Adresse vom Host | Adresse innerhalb von Compose |
| --- | --- | --- |
| Oberfläche | http://localhost:5173 | `http://frontend:5173` |
| Backend | http://localhost:8000 | `http://backend:8000` |
| Neo4j-MCP | http://localhost:8001/mcp/ | `http://mcp:8001/mcp/` |
| Wikidata-MCP | http://localhost:8002/mcp/ | `http://wikidata:8002/mcp/` |
| Neo4j Browser/Bolt | http://localhost:7474 / `localhost:7687` | `neo4j:7474` / `neo4j:7687` |

`/mcp/` ist ein Protokollendpunkt, keine Webseite; ein bloßer Browseraufruf oder `curl` ohne MCP-Header kann HTTP 400 liefern. Das ist kein Chat-Test. Die Compose-Ports sind standardmäßig auch über die Netzwerkschnittstellen des Hosts erreichbar; bei öffentlich erreichbaren Rechnern vor dem Start durch Firewall oder angepasste Port-Bindings schützen.

### LLM-Dienst wechseln

Das Backend verwendet eine OpenAI-kompatible API und **genau einen** Dienst zugleich. In `backend/.env` die drei aktiven Werte `LLM_BASE_URL`, `LLM_MODEL` und `LLM_API_KEY` gemeinsam ändern, speichern und dann ausführen:

```bash
docker compose up -d --force-recreate backend
docker compose logs --tail=80 backend
curl -f http://localhost:8000/api/model
```

`/api/model` zeigt die geladene Modellkennung, prüft aber weder Schlüssel noch Netzverbindung. Bei einer Änderung des Backend-Images stattdessen `docker compose up -d --build backend` verwenden. Die Vorlage [`backend/.env.example`](backend/.env.example) zeigt die bestehenden Optionen:

| Dienst | `LLM_BASE_URL` | `LLM_MODEL` (Beispiel) | `LLM_API_KEY` |
| --- | --- | --- | --- |
| THM-Framework | `http://framework.mni.thm.de:9960/v1` | `Qwen3.6-35B-A3B-GGUF-UD-Q8_K_XL` | eigener Token aus dem Kurs-Pad; THM-Netz/VPN nötig |
| GWDG Chat AI (SAIA) | `https://chat-ai.academiccloud.de/v1` | `deepseek-v4.1-flash-1017` | eigener Schlüssel von `https://saia.gwdg.de/keys`; aktuelle Modellkennung beim Dienst prüfen |
| Bereits vorhandener lokaler OpenAI-kompatibler Dienst | `http://host.docker.internal:<port>/v1` | dessen angebotene Modellkennung | dessen API-Schlüssel, falls verlangt; sonst der vom Dienst akzeptierte Wert |

Für einen LLM-Server **auf dem Docker-Host** im Container `host.docker.internal` statt `localhost` verwenden; der Backend-Dienst hat dafür `extra_hosts: host-gateway`. Der lokale Server muss auf einer vom Container erreichbaren Adresse lauschen, nicht ausschließlich auf `127.0.0.1`. Unter Docker Desktop und Linux können sich Host-Firewall und Bind-Adresse unterscheiden. Bei einem anderen Container im selben Compose-Netz dessen Dienstnamen verwenden. Das ist nur URL-Konfiguration, keine zusätzliche Anbieter-Integration. Weitere Hinweise: [backend/README.md](backend/README.md#llm-dienst-wechseln).

### Daten erhalten und aktualisieren

```bash
docker compose stop
docker compose start
```

Für ein Update (vorher Daten sichern):

```bash
docker compose down
git pull
docker compose up -d --build
```

`stop`/`start` pausiert und startet; `down` erhält `db/neo4j-data/` und die benannten Volumes. Vor einem Update eine separate Sicherung des Datenordners bzw. einen konsistenten Datenbank-Dump planen, besonders vor Änderungen am Datenbankschema. **Nicht** `docker compose down -v`, `docker volume prune` oder den Ordner `db/neo4j-data/` als normale Aufräumaktion löschen. Das würde Importdaten beziehungsweise zwischengespeicherte Downloads entfernen. Alte Volumes nur nach Prüfung und Sicherung gezielt löschen. Details zu einem bewusst gewünschten Neuimport stehen in [CONTRIBUTING.md](CONTRIBUTING.md#datenbank-und-einmaliger-import).

### Protokolle und Fehlersuche

```bash
docker compose ps --all
docker compose logs --tail=100 setup
docker compose logs --tail=100 fetch-dump restore fetch-script neo4j
docker compose logs --tail=100 mcp wikidata backend frontend
```

- **Port belegt / Docker-Daemon nicht erreichbar:** Docker starten; belegten Host-Port freigeben oder die Port-Zuordnung in Compose anpassen. `docker compose config --quiet` prüft die Syntax, ohne Container zu starten.
- **`setup` beendet sich mit Fehler:** In `fetch-script`, `restore` und `setup` nach Download-, Prüfsummen- oder Importfehlern suchen. Ein Status `running`/`failed` oder Daten ohne `ri-import`-Marker stoppen den Import absichtlich gegen Dubletten. Daten sichern und den Zustand prüfen; keinen erneuten Import in dieselbe Datenbank erzwingen.
- **Neo4j unhealthy:** Admin-Passwort in `.env` mit dem tatsächlich eingerichteten Passwort vergleichen; Logs, freien Speicher und Rechte auf `db/neo4j-data/` prüfen. Eine Änderung der `.env` ersetzt kein bestehendes Datenbankpasswort.
- **MCP oder Backend unhealthy:** Zuerst `setup` und die Logs der abhängigen Dienste prüfen. Der Backend-Healthcheck prüft seine HTTP-Antwort; LLM-Fehler erscheinen erst bei einer Chat-Anfrage. Für THM VPN/Netzzugang, für SAIA Modellkennung und Schlüssel prüfen.
- **Frontend geladen, Chat ohne Antwort:** `curl -f http://localhost:5173/api/health`, Backend-Logs, LLM-URL/-Schlüssel und MCP-Logs prüfen. Für einen lokalen LLM-Server `host.docker.internal` und dessen Bind-Adresse kontrollieren.
- **Download blockiert:** Ein vorhandener, geprüfter Datenbankstand startet ohne erneuten Import. Für eine neue Installation müssen mindestens der geprüfte Dump **oder** die fest gepinnte Import-CSV mit Skript und Plugins erreichbar sein. Keine private Datei wird automatisch vorausgesetzt.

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
