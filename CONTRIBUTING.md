# Mitarbeit am Projekt

Regesta-Imperii-Chatbot im Modul **Graphbasierte Systeme**: React-Frontend, FastAPI-Backend mit Agentic Harness, MCP-Server für Neo4j und Wikidata, Datenbasis RI-alles mit Fokus auf RI XIII.

Weiterführend:

- [ARBEITSPLAN.md](ARBEITSPLAN.md) – Meilensteine, Bereiche, Zuständigkeiten
- [Aufgabe 3 – Systemarchitektur](aufgaben/Aufgabe3_Systemarchitektur/README.md)
- [Aufgabe 1 – Fragen und Tools](aufgaben/Aufgabe1_Frankfurt_RI_XIII_H4.md), [Aufgabe 2 – Fallstricke](aufgaben/aufgabe2_fallstricke.md)
- [backend/README.md](backend/README.md), [frontend/README.md](frontend/README.md)

## 1. Lokale Umgebung

Reihenfolge beim Start:

1. **Neo4j:** `docker compose up -d` im Repo-Root. Beim ersten Start ist die Datenbank leer, und der `setup`-Container importiert die RI-Daten einmalig. Der Import lädt die Daten live von gitlab.rlp.net und dauert gut 30 Minuten (Fortschritt: `docker compose logs -f setup`). Browser: http://localhost:7474 (`neo4j` / `password`).
2. **MCP-Server** (sobald vorhanden)
3. **Backend:** siehe [backend/README.md](backend/README.md) (`uv sync`, `.env` aus `.env.example`, `uv run uvicorn backend.main:app --reload`)
4. **Frontend:** siehe [frontend/README.md](frontend/README.md) (`npm install`, `npm run dev`)

### Datenbank und einmaliger Import

- Die Daten liegen im Projektordner unter `db/neo4j-data/` (Bind-Mount, steht in `.gitignore`). Sie bleiben bei `docker compose stop`, `down` und beim Neustart erhalten.
- Der Import läuft nur in eine **leere** Datenbank ([db/import/import-once.sh](db/import/import-once.sh)). Sein Stand steht im Knoten `(:ImportStatus {name: 'ri-import'})`, `status` ist `running`, `failed` oder `complete`.
- Jeder weitere Start (`docker compose up`, Start-Button in Docker Desktop, `docker compose run --rm setup`) sieht `complete`, meldet „Import bereits abgeschlossen …, wird übersprungen.“ und legt nichts an.
- **Unvollständiger Import:** Bricht der Import ab (Netzaussetzer, Container gestoppt), bleibt der Status `running` oder `failed`. `setup` endet dann bei jedem Start mit einem Fehler und importiert nichts, damit keine Dubletten entstehen. Prüfen lässt sich der Stand im Browser mit `MATCH (m:ImportStatus) RETURN m`.
- **Sauber neu importieren:**

  ```sh
  docker compose down
  rm -rf db/neo4j-data   # Linux: Ordner gehört dem Neo4j-Benutzer, dann
                         # sudo rm -rf db/neo4j-data
  docker compose up -d
  ```

  Unter Windows/macOS den Ordner `db/neo4j-data` im Explorer bzw. Finder löschen.
- **Feste Datenfassung:** Der Import lädt `RI_alles.csv` fest in der Fassung vom Juni 2026 (gitlab-Commit `182ce5fc`). Der `fetch`-Dienst schreibt die URL im RAMEN-Skript entsprechend um und bricht ab, wenn das nicht mehr greift. Grund: Die Fassung vom 2026-12-10 (`ee185d4d`) enthält Oxygen-Bearbeitungsmarken (`<?oxy_insert_start …?>`, z. B. in RCI Nördlingen n. 2037), an denen `atag.text.import.html` mit `Unknown node type: <!--?oxy_insert_end-->` scheitert. Die übrigen Quellen (Orte, Register) werden weiter live geladen. Den Pin erst ändern, wenn die neue Fassung nachweislich vollständig importiert.
- Der Test für die Importsteuerung läuft gegen ein Wegwerf-Neo4j: `db/import/test_import_once.sh` (braucht Docker, dauert etwa eine Minute).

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
| Backend | App startet mit `uv run uvicorn backend.main:app`; Linter und Tests folgen, sobald festgelegt |
| DB / MCP | Betroffene Abfragen gegen die lokale Datenbank laufen lassen; die 10 Fragen aus Aufgabe 1 dürfen sich nicht verschlechtern |
| Alle | Keine Secrets, keine Debug-Ausgaben, README aktualisiert, wenn sich Start oder Konfiguration ändert |

Eine CI gibt es noch nicht; die Prüfungen laufen lokal.

## 7. Projektspezifische Regeln

### Datenbank

- Import-Skripte sind **idempotent** (`MERGE` über einen eindeutigen Schlüssel, kein `CREATE` für Bestandsdaten) und enthalten eine **Rückgängig-Abfrage**.
- Eigene Ergänzungen werden nur in die **eigene Instanz** importiert, nicht in fremde Datenbanken.
- Annotationen aus der LLM-Extraktion tragen immer:
  - `source: 'llm'`, `model`, `prompt_version`, `status: 'unreviewed'`
  - `confidence` und `evidence` (wörtliche Belegstelle aus dem Regesttext)
  - einen `importKey` mit Prompt-Version und Heft-Kennung, z. B. `llm-v2:H5:…`
- Das LLM ordnet nur **vorhandenen Register-Entities** Rollen zu und legt keine neuen Entities an. Rollen und Rechtsakte stammen nur aus dem festgelegten Vokabular.
- Änderungen am Vokabular bekommen eine neue `prompt_version`.

### MCP-Server

- Cypher-Abfragen beachten die Fallstricke aus [Aufgabe 2](aufgaben/aufgabe2_fallstricke.md), u. a. Chmel-Dubletten und mehrfache Registerverknüpfungen.
- Der MCP-Server greift mit einem **Read-only-Benutzer** auf Neo4j zu.
- Tool-Namen, Parameter und Rückgabeformate sind Schnittstelle zum Backend: Änderungen nur in Absprache und mit Anpassung der Doku.

### Backend und Frontend

- Jede Aussage im Chatbot nennt ihre **Quelle** (Regest-Signatur). Aussagen ohne Beleg werden nicht als Fakt ausgegeben.
- Herkunft bleibt sichtbar: „laut Register“ vs. „vom Sprachmodell erschlossen (ungeprüft)“; Wikidata-Daten sind als **extern** gekennzeichnet.
- Der LLM-Dienst ist über `.env` umschaltbar; keine Zugangsdaten im Code.

## 8. Was nicht ins Repo gehört

- `.env` und alle Zugangsdaten, API-Keys, Tokens (nur `.env.example` mit Platzhaltern)
- Datenbank-Dumps, Neo4j-Volumes, große Zwischenergebnisse der Extraktion
- Lokale Verzeichnisse wie `.venv/`, `node_modules/`, `dist/`

## 9. Schnittstellen zwischen den Bereichen

| Schnittstelle | Inhalt |
|---|---|
| DB ↔ MCP | Datenmodell, Abfragen, Read-only-Zugang |
| MCP ↔ Backend | Tool-Schemas (Name, Parameter, Rückgabe) |
| Backend ↔ Frontend | API-Endpunkte, Stream-Events, Datenformat für Quellen, Karte und Zeitleiste |

Die Dokumentation der Schnittstellen entsteht in #22. Wer eine Schnittstelle ändert, passt die Doku im selben PR an und informiert den betroffenen Bereich.
