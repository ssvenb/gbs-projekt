# Mitarbeit – Regesta-Imperii-Chatbot

Regesta-Imperii-Chatbot im Modul **Graphbasierte Systeme**: React-Frontend, FastAPI-Backend mit Agentic Harness, MCP-Server für Neo4j und Wikidata, Datenbasis RI-alles mit Fokus auf RI XIII.

Weiterführend:

- [ARBEITSPLAN.md](ARBEITSPLAN.md) – Meilensteine, Bereiche, Zuständigkeiten
- [Aufgabe 3 – Systemarchitektur](docs/meilenstein1.md#aufgabe-3-systemarchitektur)
- [Aufgabe 1 – Fragen und Tools](docs/meilenstein1.md#aufgabe-1-testfragen-und-regionale-ergänzung), [Aufgabe 2 – Fallstricke](docs/meilenstein1.md#aufgabe-2-fallstricke-des-modells)
- [mcp/README.md](mcp/README.md), [backend/README.md](backend/README.md), [frontend/README.md](frontend/README.md)

## 1. Lokale Umgebung

**Ganzer Stack mit Docker:** Die [Installationsanleitung im README](README.md#installation-mit-docker-compose) beschreibt Voraussetzungen, `.env` für Neo4j/MCP, `backend/.env` für das LLM, Erstimport, Prüfung und Fehlersuche. Compose startet Neo4j, importiert beim ersten Start die RI-Daten und die LLM-Ergänzung (`setup`) und startet danach MCP-Server (http://localhost:8001/mcp/), Wikidata-MCP-Server (http://localhost:8002/mcp/), Backend (http://localhost:8000) und Frontend (http://localhost:5173). Neo4j-Browser: http://localhost:7474 (`neo4j` / Passwort aus `.env`).

**Erster Start mit Dump (#51):** Ist in `docker-compose.yml` ein Dump eingetragen (`DUMP_URL`, `DUMP_SHA256` beim Dienst `fetch-dump`), lädt der erste Start statt des Imports den Dump der geprüften Instanz: RI-alles, LLM-Ergänzung und Korrekturen. Der Download ist 1,45 GB groß. `fetch-dump` prüft die SHA-256, `restore` lädt den Dump mit `neo4j-admin` in den leeren Ordner `db/neo4j-data`, und danach überspringt `setup` den Import. Gemessen unter Windows mit dem Repo auf `C:\`: Download und Prüfung gut 3 Minuten, Laden 16 Minuten, Neo4j danach in knapp 2 Minuten bereit. Ohne verfügbaren Dump oder bei falscher Prüfsumme versucht `setup` den CSV-Import; für eine neue Installation müssen dann CSV und Importskript erreichbar sein. Ablauf und neuen Dump veröffentlichen: [db/README.md, Abschnitt „Dump“](db/README.md#dump-51).

Der erste Import ohne Dump dauert gut 35 Minuten (unter Windows siehe Hinweis unten). `RI_alles.csv` lädt `fetch-script` vorab und geprüft, die übrigen Quellen (Register, Orte) lädt das Importskript live von gitlab.rlp.net.

**Einzelne Dienste für die Entwicklung** (Neo4j weiter über Compose, z. B. `docker compose up -d neo4j setup`):

1. **MCP-Server:** siehe [mcp/README.md](mcp/README.md) (`uv sync`, `.env` aus `.env.example`, `uv run ri-mcp`)
2. **Backend:** siehe [backend/README.md](backend/README.md) (`uv sync`, `.env` aus `.env.example`, `uv run uvicorn backend.main:app --reload`)
3. **Frontend:** siehe [frontend/README.md](frontend/README.md) (`npm install`, `npm run dev`)

Läuft der entsprechende Container schon, vorher stoppen (z. B. `docker compose stop backend`), sonst ist der Port belegt.

### Datenbank und einmaliger Import

- Die Daten liegen im Projektordner unter `db/neo4j-data/` (Bind-Mount, steht in `.gitignore`). Sie bleiben bei `docker compose stop`, `down` und beim Neustart erhalten.
- Der Import läuft nur in eine **leere** Datenbank ([db/import/import-once.sh](db/import/import-once.sh)). Sein Stand steht im Knoten `(:ImportStatus {name: 'ri-import'})`, `status` ist `running`, `failed` oder `complete`. Ein Unique-Constraint auf `ImportStatus.name` verhindert, dass zwei gleichzeitig gestartete `setup` beide importieren.
- Jeder weitere Start (`docker compose up`, Start-Button in Docker Desktop, `docker compose run --rm setup`) sieht `complete`, meldet „Import bereits abgeschlossen …, wird übersprungen.“ und legt nichts an. Dafür braucht es kein Netz: Das atag-Plugin wird nur geladen, wenn es fehlt, und das Importskript wird nur gebraucht, wenn wirklich importiert wird.
- **Unvollständiger Import:** Bricht der Import ab (Netzaussetzer, Container gestoppt), bleibt der Status `running` oder `failed`. `setup` endet dann bei jedem Start mit einem Fehler und importiert nichts, damit keine Dubletten entstehen. Dasselbe gilt, wenn eine Abfrage von `setup` scheitert oder die Datenbank Daten ohne Marker enthält. Prüfen lässt sich der Stand im Browser mit `MATCH (m:ImportStatus) RETURN m`.
- **LLM-Ergänzung (#39):** Nach dem RI-Import importiert `setup` als zweiten Schritt die geprüften Ergebnisse der Extraktion aus [db/import/llm/](db/import/llm/) ([import-llm-once.sh](db/import/import-llm-once.sh), [import-llm.cyp](db/import/import-llm.cyp)). Neo4j liest die CSV-Dateien per `LOAD CSV` aus seinem Import-Ordner (Bind-Mount `/import/llm`).
  - Stand im Knoten `(:ImportStatus {name: 'llm-import'})` mit `status` und `version` (z. B. `v2`). Ist die Version `complete`, wird übersprungen.
  - Der Import ist idempotent (`MERGE` über `importKey`). Bricht er ab, setzt der nächste Start ihn fort.
  - Regesten werden über die deterministische `uuid` gefunden, Entities über die feste Register-ID (`Annotation {type: 'xmlId'}`), nicht über die bei jedem Import neue Entity-uuid.
  - Am Ende zählt er die Zeilen ohne passendes Regest oder ohne Entity, gibt sie aus und speichert sie am Marker (`legalActsWithoutRegesta`, `rolesWithoutRegesta`, `rolesWithoutEntity`), dazu Rollen, deren `xmlId` an mehreren Entities hängt (`rolesWithSeveralEntities`).
  - **Neue Extraktionsversion:** CSV-Dateien mit `extraction.cli export-csv` erzeugen (siehe [extraction/README.md](extraction/README.md)) und `LLM_VERSION` in `import-llm-once.sh` hochsetzen. Beim nächsten Start entfernt `setup` die Annotationen der alten Version und importiert die neue.
  - **Rückgängig machen** (RI-Daten bleiben, nächster Start importiert neu):

    ```cypher
    MATCH (a:Annotation {source: 'llm'}) DETACH DELETE a;
    MATCH (m:ImportStatus) WHERE m.name IN ['llm-import', 'llm-fixes'] DELETE m;
    ```
- **Korrekturen der LLM-Ergänzung (#154):** Als dritten Schritt wendet `setup` Korrekturen auf die Ergänzung an ([fix-llm-once.sh](db/import/fix-llm-once.sh), [fix-llm.cyp](db/import/fix-llm.cyp)), einmal pro Version (`LLM_FIX_VERSION`, z. B. `v2.1`), Stand im Knoten `(:ImportStatus {name: 'llm-fixes'})`. Was korrigiert wird, steht in [db/README.md](db/README.md#korrekturen-v21-154).
  - Die Regeln ändern nur noch nicht korrigierte Annotationen, der Import der nachgeprüften Zahler nutzt `MERGE`. Bricht der Schritt ab, setzt der nächste Start ihn fort.
  - Eine neue Korrekturversion nimmt beim nächsten Start die alte zurück (`status_llm`, `year_ref_llm`) und wendet die neue an.
- **Ausstellungsorte (#25):** Als vierten Schritt berichtigt `setup` bei jedem Start die Koordinaten der Ausstellungsorte in RI XIII ([fix-places.sh](db/import/fix-places.sh), [fix-places.cyp](db/import/fix-places.cyp)). Neue Orte kommen in die Tabelle der `.cyp`-Datei. Test: `bash db/import/test_fix_places.sh`.
- **Bewusst neu importieren:** Zuerst Logs und Import-Marker prüfen. Nur wenn ein neuer Aufbau wirklich nötig ist, die bisherige Datenbank nach dem Stoppen aus dem Projektordner **in ein gesichertes Verzeichnis außerhalb des Repositories verschieben** und erst dann neu starten. Den Sicherungsordner erst nach erfolgreicher Prüfung des Neuimports und einer gesonderten Backup-Entscheidung entfernen.

  ```sh
  docker compose down
  mv db/neo4j-data ../gbs-projekt-neo4j-data-backup-$(date +%Y%m%d-%H%M%S)
  docker compose up -d
  ```

  Unter Windows/macOS den Ordner `db/neo4j-data` entsprechend an einen sicheren Ort außerhalb des Repositories verschieben. Scheitert `mv` wegen Rechten oder weil das Ziel schon existiert, **nicht** mit Löschen oder `sudo rm` fortfahren; erst Rechte und Backup klären.
- **Umstieg von einer älteren Version** (Daten im Docker-Volume `gbs-projekt_data`): Die neue Konfiguration nutzt das Volume nicht mehr. Beim ersten `docker compose up -d` nach dem Update ist `db/neo4j-data` leer, und der Import läuft **einmal neu** (Dauer siehe oben). Danach wird er übersprungen. Das alte Volume bleibt erhalten. Vor einer späteren, bewussten Bereinigung seinen Inhalt, seine Zuordnung und ein Backup prüfen:

  ```sh
  docker volume ls | grep _data       # Name prüfen, meist gbs-projekt_data
  ```

  Ein altes Volume nicht allein aufgrund seines Namens entfernen; es kann die einzige Kopie früherer Daten sein.
- **Windows:** Unter Docker Desktop für Windows kann der Bind-Mount den Import und die Datenbank deutlich verlangsamen, wenn das Repo auf einem Windows-Laufwerk (`C:\…`) liegt. Schneller ist es, das Repo im WSL-2-Dateisystem zu klonen (z. B. `~/gbs-projekt` in Ubuntu) und `docker compose` dort zu starten. Beobachtet (Dezember 2026, Repo auf `C:\`): Allein die HTML-Konvertierung der 1,37 Mio. Texte lief mit etwa 8.700 Texten pro Minute (rund 2,5 Stunden), der ganze Import dauerte mehrere Stunden statt gut 35 Minuten. Einen Vergleichslauf im WSL-2-Dateisystem gibt es noch nicht.
- **Feste Datenfassung:** Der Import lädt `RI_alles.csv` fest in der Fassung vom 2026-12-11 (gitlab-Commit `8ae81a60`, mit RI XIII H. 39/40). Der Dienst `fetch-script` ([db/import/fetch-import-script.sh](db/import/fetch-import-script.sh)) lädt diese Datei (333 MB) selbst mit Wiederholungen ins Volume `ri-data`, prüft ihre SHA-256-Summe und schreibt die URL im RAMEN-Skript auf die lokale Kopie um (`file:///ri/RI_alles-8ae81a60.csv`). Grund: Lud Neo4j die Datei per `LOAD CSV` direkt von gitlab, hielt es einen abgebrochenen Download für das Dateiende und brach den Import ab („null property value for 'uid' … which is the last row in the file“). Eine gültige Kopie in `ri-data` wird wiederverwendet; für einen frischen Download `docker volume rm gbs-projekt_ri-data`. Beim Ändern des Pins URL, Prüfsumme und Dateiname im Skript gemeinsam anpassen. Scheitert ein Download, stimmt die Prüfsumme nicht oder greift der Pin nicht mehr (URL upstream geändert), legt er kein Importskript ab. `setup` meldet den Grund dann nur, wenn ein Import nötig ist. Eine fertige Datenbank startet weiter. Grund für den Pin: Eine neue Fassung kann den Import brechen. So enthielt die Fassung vom 2026-12-10 (`ee185d4d`) Oxygen-Bearbeitungsmarken (`<?oxy_insert_start …?>`, z. B. in RCI Nördlingen n. 2037), an denen `atag.text.import.html` mit `Unknown node type: <!--?oxy_insert_end-->` scheiterte; `8ae81a60` entfernt sie und importiert vollständig (214.290 Regesten). Vorher war `182ce5fc` (Juni 2026, ohne H. 39/40) gepinnt; ältere geprüfte Werte in Aufgabe 1 und den MCP-Tests beziehen sich auf diese Fassung. Für RI XIII H. 33 und 35–40 enthält das Register `RI_013.xml` keine Einträge, diese Regesten haben keine Register-Entities. Die übrigen Quellen (Orte, Register) werden weiter live geladen. Den Pin erst ändern, wenn die neue Fassung nachweislich vollständig importiert.
- **Tests** (brauchen Docker, laufen gegen Wegwerf-Container):
  - `db/import/test_import_once.sh`: Importsteuerung gegen ein Wegwerf-Neo4j, etwa 3 Minuten
  - `db/import/test_fetch_import_script.sh`: Download und Pin mit lokalen Testdateien
  - `db/import/test_import_llm_once.sh`: Import der LLM-Ergänzung mit kleinen CSV-Dateien, etwa 2 Minuten
  - `db/import/test_fetch_dump.sh`: Download des Dumps mit lokaler Testdatei, etwa 1 Minute
  - `db/import/test_restore_once.sh`: kleinen Graphen dumpen, in einen leeren Ordner laden, danach überspringt `import-once.sh`; etwa 3 Minuten
  - Unter Git Bash auf Windows liegt `mktemp` in einem Ordner, den Docker nicht sieht. Dann `TMPDIR` auf einen Ordner unter `C:\Users\…` setzen, z. B. `TMPDIR="$HOME/tmp" MSYS_NO_PATHCONV=1 bash db/import/test_import_llm_once.sh`.

## 2. Issues und Board

- Jedes Arbeitspaket ist ein Issue mit **Bereichs-Label** (`db`, `mcp`, `backend`, `frontend`, `team`) und **Meilenstein** (W1–W6, Abgabe, Unterrichtsstunde).
- Vor dem Start das Issue sich selbst zuweisen; so ist sichtbar, wer woran arbeitet.
- Neue Aufgaben, Fehler oder offene Fragen als Issue anlegen, nicht nur im Chat besprechen.

## 3. Branches

- `main` ist der stabile Stand. **Nie direkt auf `main` pushen.**
- Pro Issue ein Branch von aktuellem `main`:
  - `feature/<issue-nr>-<kurzname>`, z. B. `feature/27-basis-tools`
  - `fix/<issue-nr>-<kurzname>` für Fehlerbehebungen
  - `docs/<kurzname>` für reine Dokumentation
- Kein Force-Push auf Branches, an denen andere mitarbeiten.

## 4. Commits

Format: `typ(bereich): kurze Beschreibung (#issue)`

- **typ:** `feat`, `fix`, `docs`, `refactor`, `test`, `chore`
- **bereich:** `db`, `mcp`, `backend`, `frontend`, `extraktion`
- Eine Zeile, knapp und im Imperativ; Details gehören in den PR.

Beispiele:

```text
feat(mcp): Tool itinerary (#27)
fix(frontend): Karte bei fehlenden Koordinaten (#32)
docs: Schnittstelle MCP-Backend (#22)
```

## 5. Pull Requests

- PR nach `main`, Beschreibung mit:
  - `Closes #<nr>`
  - Was wurde geändert, warum
  - Wie testet man es (Befehle, Beispielfragen)
- **Mindestens ein Review durch eine andere Person** vor dem Merge. Der Autor oder die Autorin mergt nach der Freigabe selbst.
- Merge-Art: **Squash-Merge**, damit pro Issue ein Commit auf `main` landet.
- Branch nach dem Merge löschen.

## 6. Qualität vor dem PR

| Bereich | Prüfen |
|---|---|
| Frontend | `npm run lint` und `npm run build` ohne Fehler |
| Backend | App startet mit `uv run uvicorn backend.main:app`; Tests in `backend/` mit `uv run python -m unittest discover -s tests -v` (siehe [backend/README.md](backend/README.md)); MCP-Tests in `mcp/` mit `uv run pytest` (brauchen die Importdatenbank) |
| DB / MCP | Betroffene Abfragen gegen die lokale Datenbank laufen lassen; die 10 Fragen aus Aufgabe 1 dürfen sich nicht verschlechtern |
| Alle | Keine Secrets, keine Debug-Ausgaben, README aktualisiert, wenn sich Start oder Konfiguration ändert |

Eine CI gibt es noch nicht; die Prüfungen laufen lokal.

## 7. Projektspezifische Regeln

### Datenbank

- Import-Skripte sind **idempotent** (`MERGE` über einen eindeutigen Schlüssel, kein `CREATE` für Bestandsdaten) und enthalten eine **Rückgängig-Abfrage** (für die LLM-Ergänzung siehe Abschnitt 1).
- Eigene Ergänzungen werden nur in die **eigene Instanz** importiert, nicht in fremde Datenbanken.
- Annotationen aus der LLM-Extraktion tragen immer:
  - `source: 'llm'`, `model`, `prompt_version`, `status: 'unreviewed'`
  - `confidence` und `evidence` (wörtliche Belegstelle aus dem Regesttext)
  - einen `importKey` mit Prompt-Version, Heft-Kennung und Regest-uuid, z. B. `llm-v2:H5:<uuid>:A1`
- Das LLM ordnet nur **vorhandenen Register-Entities** Rollen zu und legt keine neuen Entities an. Rollen und Rechtsakte stammen nur aus dem festgelegten Vokabular.
- Änderungen am Vokabular bekommen eine neue `prompt_version`.

### MCP-Server

- Cypher-Abfragen beachten die Fallstricke aus [Aufgabe 2](docs/meilenstein1.md#aufgabe-2-fallstricke-des-modells), u. a. Chmel-Dubletten und mehrfache Registerverknüpfungen.
- Der MCP-Server greift als eigener Benutzer `mcp` auf Neo4j zu (#12). `setup` legt ihn mit `db/import/create-mcp-user.sh` an bzw. setzt sein Passwort (`MCP_NEO4J_PASSWORD` in der lokalen `.env`, Vorlage `.env.example`). Die Community Edition kennt keine Rollen, jeder Benutzer darf schreiben. Lesend bleibt der Zugriff, weil der MCP-Server nur Lesetransaktionen ausführt (`execute_read` mit `READ_ACCESS`); Neo4j weist Schreibabfragen darin ab. Geprüft in `mcp/tests/test_db.py` und `db/import/test_create_mcp_user.sh`.
- Tool-Namen, Parameter und Rückgabeformate sind Schnittstelle zum Backend: Änderungen nur in Absprache und mit Anpassung der Doku.

### Backend und Frontend

- Jede Aussage im Chatbot nennt ihre **Quelle** (Regest-Signatur). Aussagen ohne Beleg werden nicht als Fakt ausgegeben.
- Herkunft bleibt sichtbar: „laut Register“ vs. „vom Sprachmodell erschlossen (ungeprüft)“; Wikidata-Daten sind als **extern** gekennzeichnet.
- Der LLM-Dienst ist über `.env` umschaltbar; keine Zugangsdaten im Code.
- Sitzungsprotokolle (`SESSION_LOG=true`, #116) landen in `logs/sessions/` und gehören nicht ins Repo. Im Unterricht bleibt das Protokoll aus, solange die Speicherung der Schülerfragen nicht geklärt ist.

### Dokumentation

- **Titel:** `# <Thema> – Regesta-Imperii-Chatbot`, z. B. `# Backend – Regesta-Imperii-Chatbot`. Nur die `README.md` im Projekt-Root heißt einfach `# Regesta-Imperii-Chatbot`.
- **Stand:** Dokumente mit Zahlen oder Messwerten haben direkt unter dem Titel die Zeile `**Stand:** TT.MM.JJJJ`. Zusätze wie Datenbankfassung oder Umfang folgen im nächsten Absatz. Wer die Zahlen aktualisiert, setzt das Datum neu.
- **Aufbau der Bereichs-READMEs** (`backend/`, `frontend/`, `mcp/`): Zweck, Voraussetzungen, Konfiguration, Start, Schnittstelle, Tests; danach folgen die Abschnitte, die nur der Bereich braucht.
- **Prüfprotokolle** (Live-Prüfungen, Messungen, Testzahlen eines Laufs) gehören nach [docs/pruefprotokolle.md](docs/pruefprotokolle.md), nicht in die READMEs. Die READMEs beschreiben, wie man prüft.
- **Verweise auf Issues** als `#nr`, z. B. `(#116)`; GitHub verlinkt sie selbst. Verweise auf andere Dokumente als relativer Link.

## 8. Was nicht ins Repo gehört

- `.env` und alle Zugangsdaten, API-Keys, Tokens (nur `.env.example` mit Platzhaltern)
- Datenbank-Dumps, Neo4j-Volumes, große Zwischenergebnisse der Extraktion
- Lokale Verzeichnisse wie `.venv/`, `node_modules/`, `dist/`

## 9. Schnittstellen zwischen den Bereichen

| Schnittstelle | Inhalt | Dokumentation |
|---|---|---|
| DB ↔ MCP | Datenmodell, Abfragen, Read-only-Zugang | [db/README.md](db/README.md), [mcp/ARCHITECTURE.md](mcp/ARCHITECTURE.md) (Cypher steht im Code der Tools) |
| MCP ↔ Backend | Tool-Schemas (Name, Parameter, Rückgabe) | [mcp/REQUIREMENTS.md](mcp/REQUIREMENTS.md), [mcp/README.md](mcp/README.md#schnittstelle); die Schemas liefert der Server über `tools/list` |
| Backend ↔ Frontend | API-Endpunkte, Stream-Events, Datenformat für Quellen, Karte und Zeitleiste | [backend/README.md](backend/README.md#schnittstelle), [frontend/README.md](frontend/README.md#schnittstelle) |

Jeder Eintrag, der für ein Regest steht, enthält `identifier` und Link (`url` aus `Regesta.url`, MCP-008 und MCP-009). Den Überblick über alle Dienste gibt [docs/architektur.md](docs/architektur.md).

Wer eine Schnittstelle ändert, passt die Doku im selben PR an und informiert den betroffenen Bereich.
