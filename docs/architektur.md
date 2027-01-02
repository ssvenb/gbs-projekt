# Architektur der Anwendung – Regesta-Imperii-Chatbot

**Stand:** 02.01.2027

Beschreibt das System, wie es heute auf `main` läuft. Der Entwurf aus Meilenstein 1 steht in [Aufgabe 3](meilenstein1.md#aufgabe-3-systemarchitektur). Einzelheiten stehen in den Dokus der Bereiche, auf die jeder Abschnitt verweist.

## Dienste

Alle Dienste außer dem LLM-Dienst startet [`docker-compose.yml`](../docker-compose.yml).

```mermaid
flowchart LR
    user([Browser]) -->|HTTP :5173| frontend
    subgraph compose[docker compose]
        frontend["frontend<br/>React, Vite"] -->|"/api, HTTP :8000<br/>JSON und SSE"| backend
        backend["backend<br/>FastAPI, Agent"] -->|"MCP, Streamable HTTP<br/>:8001/mcp/"| mcp
        mcp["mcp<br/>Neo4j-MCP-Server"] -->|"Bolt :7687<br/>Benutzer mcp, nur Lesen"| neo4j[("neo4j<br/>RI-alles + LLM-Ergänzung")]
        backend -->|"MCP<br/>:8002/mcp/"| wikidata["wikidata<br/>Wikidata-MCP-Server"]
        setup["setup<br/>einmaliger Import"] -->|Bolt| neo4j
        fetch["fetch<br/>atag-Plugin"] -.-> neo4j
        fetchscript["fetch-script<br/>Importskript, RI_alles.csv"] -.-> setup
    end
    wikidata -->|"HTTPS, nur Lesen"| wdapi["Wikidata-API<br/>externe Quelle"]
    backend -->|"OpenAI-kompatible API<br/>LLM_BASE_URL"| llm["LLM-Dienst<br/>z. B. THM-Server, Qwen"]
```

| Dienst | Aufgabe | Doku |
|---|---|---|
| `fetch`, `fetch-script` | laden das atag-Plugin, das RAMEN-Importskript und `RI_alles.csv` in feste Volumes; laufen kurz und enden | [CONTRIBUTING.md](../CONTRIBUTING.md#datenbank-und-einmaliger-import) |
| `neo4j` | Neo4j 5.26 mit RI-alles und der LLM-Ergänzung, Daten in `db/neo4j-data/` | [db/README.md](../db/README.md) |
| `setup` | importiert RI-alles und die LLM-Ergänzung genau einmal und legt den Benutzer `mcp` an; startet danach nichts mehr | [db/README.md](../db/README.md#ablauf-beim-ersten-start) |
| `mcp` | bietet sieben feste Tools über MCP an; einzige Komponente, die Neo4j abfragt | [mcp/README.md](../mcp/README.md#schnittstelle), [mcp/ARCHITECTURE.md](../mcp/ARCHITECTURE.md) |
| `wikidata` | zweiter MCP-Server mit externen Angaben zu Personen und Orten aus Wikidata (#44, #45); fällt er aus, läuft der Chat ohne ihn | [mcp/README.md](../mcp/README.md#wikidata-mcp-server-44) |
| `backend` | Agent mit Tool-Schleife, LLM-Client, MCP-Client, Quellenprüfung, Sitzungsprotokoll | [backend/README.md](../backend/README.md) |
| `frontend` | Chat, Quellen, Karte, Zeitleiste, Token-Anzeige; leitet `/api` an das Backend weiter | [frontend/README.md](../frontend/README.md) |
| LLM-Dienst | außerhalb von Docker, über `LLM_BASE_URL`, `LLM_MODEL` und `LLM_API_KEY` in `backend/.env` austauschbar | [backend/README.md](../backend/README.md#konfiguration) |

Startreihenfolge: `fetch` → `neo4j` → `setup` (nach `fetch-script`) → `mcp` → `backend` → `frontend`.

## Weg einer Frage

```mermaid
sequenceDiagram
    autonumber
    participant F as Frontend
    participant B as Backend (Agent)
    participant L as LLM-Dienst
    participant M as MCP-Server
    participant N as Neo4j
    F->>B: POST /api/chat/stream {message, session_id}
    B->>M: tools/list
    loop höchstens 8 Tool-Runden
        B->>L: Systemprompt, Frage, bisherige Tool-Ergebnisse, Tool-Schemas
        L-->>B: Tool-Aufrufe (Name, Parameter)
        B-->>F: tool_start
        B->>M: tools/call
        M->>N: Lesetransaktion mit Parametern
        N-->>M: Treffer
        M-->>B: JSON-Ergebnis mit Signatur und Link je Regest
        B-->>F: tool_end
    end
    L-->>B: Antwortentwurf ohne Tool-Aufruf
    B->>B: Signaturprüfung (bei Fehlern eine Korrekturrunde mit dem LLM)
    B->>M: Regesten zu Karte und Zeitleiste nachladen (bis 100)
    B-->>F: answer_delta, sources, visualization, usage, done
```

1. Das Frontend schickt die Frage mit einer Sitzungs-ID an `/api/chat/stream`. Reasoning und Tool-Aktivität kommen sofort als SSE-Ereignisse zurück.
2. Der Agent gibt dem LLM die Tool-Schemas des MCP-Servers. Das LLM wählt Tools und Parameter, der Agent führt die Aufrufe aus und gibt die Ergebnisse zurück. Eine Runde kann mehrere Tool-Aufrufe enthalten.
3. Antwortet das LLM ohne Tool-Aufruf, prüft der Agent den Entwurf: Jede genannte Regestensignatur muss in einem Tool-Ergebnis dieser Anfrage stehen. Fehlt eine, bekommt das LLM einen Korrekturauftrag. Besteht auch die Korrektur nicht, wird die ganze Antwort verworfen.
4. Erst die geprüfte Antwort geht an das Frontend, danach Quellen, Daten für Karte und Zeitleiste und der Token-Verbrauch. Ist `SESSION_LOG=true`, schreibt das Backend die Frage mit Tool-Aufrufen und Antwort in eine JSON-Datei.

SSE-Ereignisse und JSON-Format: [backend/README.md, Schnittstelle](../backend/README.md#schnittstelle). Darstellung im Browser: [frontend/README.md, Schnittstelle](../frontend/README.md#schnittstelle).

## Welche Tools welche Ansicht füllen

| Ansicht | Quelle | Hinweis |
|---|---|---|
| Antworttext | alle sieben Tools | `search_regesta`, `get_regest`, `find_entity`, `regesta_by_entity`, `itinerary`, `count_regesta`, `co_recipients` |
| Quellenliste | Regesten aus allen erfolgreichen Tool-Ergebnissen der Anfrage | `cited` markiert die Regesten, die die Antwort nennt |
| Karte | nur `itinerary` | Ausstellungsorte mit Anzahl, Koordinaten aus RI-Places, für RI XIII berichtigt und ergänzt (#25); Regesten ohne Ort werden gezählt, nicht gezeichnet |
| Zeitleiste | nur `count_regesta` mit `group_by` `year` oder `decade` | ein Klick auf einen Balken lädt die Regesten über `POST /api/timeline/regesta`, ohne LLM, über `search_regesta` |
| zusätzliche Quellen zu Karte und Zeitleiste | `search_regesta` mit den Filtern der Abfrage, vom Backend selbst aufgerufen | bis zu 100 Regesten (größte Seite des MCP-Servers); sie gehen nicht an das LLM und belegen keine Zitate (#110) |
| Steckbrief (externer Teil) | `wikidata_profile` | externe Quelle, jeder Eintrag mit `source.external: true`; kein Beleg für Regesten |
| Token-Anzeige | Antworten des LLM-Dienstes | Summen je Anfrage im Ereignis `usage` |

Das Personennetzwerk kommt aus `person_network`. Der Steckbrief zeigt getrennt davon die Regesten der Antwort, die im Netzwerk gewählte Person und die Angaben aus Wikidata. Rechtsakte aus der LLM-Ergänzung liefert `legal_acts` (#43).

## Grenzen und Schutzmaßnahmen

| Grenze | Umsetzung | Doku |
|---|---|---|
| Das LLM schreibt kein Cypher | Es wählt nur Tools und Parameter. Jede Abfrage ist im MCP-Server fest aus Bausteinen gebaut, alle Werte gehen als Parameter an Neo4j. | [mcp/ARCHITECTURE.md](../mcp/ARCHITECTURE.md#gemeinsame-regeln-an-einer-stelle) |
| Nur lesen | Der MCP-Server führt nur Lesetransaktionen aus und meldet sich als `mcp` an, nicht als Administrator. Die Community Edition kennt keine Rollen, Neo4j lehnt Schreiben in Lesetransaktionen ab. | [db/README.md](../db/README.md#benutzer-mcp) |
| Fallstricke der Daten | Umfang RI XIII, Chmel-Dubletten, Datumsspannen, Schein-Ort „-“ und Registerhierarchie regeln die Tools, nicht das LLM. | [Aufgabe 2](meilenstein1.md#aufgabe-2-fallstricke-des-modells), [mcp/REQUIREMENTS.md](../mcp/REQUIREMENTS.md) |
| Keine erfundenen Quellen | Signaturprüfung im Backend mit einer Korrekturrunde, sonst wird die Antwort verworfen. Links kommen nur aus `Regesta.url`. | [backend/README.md](../backend/README.md#quellenprüfung) |
| Keine Antwort ohne Beleg | Der Systemprompt erlaubt Sachaussagen nur aus Tool-Ergebnissen dieser Anfrage; fehlt ein Beleg, sagt der Chatbot das. Tool-Ergebnisse gelten als Daten, nicht als Anweisungen. | [backend/src/backend/agent.py](../backend/src/backend/agent.py) |
| Rundenlimit | Höchstens 8 Tool-Runden, danach eine Runde ohne Tools für die Antwort. Reicht das nicht, kommt eine feste Meldung. | [backend/README.md](../backend/README.md) |
| Tool-Fehler | Der MCP-Server meldet Fehler mit Code (`invalid_parameter`, `db_unavailable`, `timeout`). Das LLM erfährt nur, dass der Aufruf keinen Beleg liefert. | [mcp/ARCHITECTURE.md](../mcp/ARCHITECTURE.md#fehler) |
| Verworfene LLM-Angaben | Annotationen mit `status: 'rejected'` gibt kein Tool aus. | [db/README.md](../db/README.md#herkunft-und-prüfstatus) |
| Keine Zugangsdaten im Protokoll | Das Sitzungsprotokoll enthält Fragen, Antworten, Reasoning und Tool-Aufrufe mit Rückgaben, aber keine Schlüssel. | [backend/README.md](../backend/README.md#sitzungsprotokoll) |
