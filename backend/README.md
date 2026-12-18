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
LLM_BASE_URL=http://framework.mni.thm.de:9960/v1
LLM_MODEL=qwen4-35B-UD-Q8
LLM_API_KEY=<Token aus dem Kurs-Pad>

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
| POST | `/api/timeline/regesta` | Liefert eine Seite mit Regesten zu einer ausgewählten Zeitgruppe |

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

event: sources
data: {"sources":[]}

event: visualization
data: {"visualization":{"map":[],"timeline":[]}}

event: usage
data: {"input_tokens":null,"output_tokens":null,"llm_calls":1}

event: done
data: {}
```

Tool-Aktivitäten und vom LLM bereitgestellte Reasoning-Texte werden während der Verarbeitung übertragen. Die vollständige Antwort wird vor der Übertragung geprüft.

Weitere unterstützte Events:

| Event | Beschreibung |
|---|---|
| `tool_start` | Beginn eines MCP-Tool-Aufrufs |
| `tool_end` | Erfolgreicher oder fehlgeschlagener Tool-Aufruf |
| `sources` | Strukturierte Regestendaten und Kennzeichnung zitierter Quellen |
| `visualization` | Strukturierte Visualisierungsdaten |
| `usage` | Token-Summen und logische LLM-Aufrufe der Anfrage |
| `error` | Fehler während der Verarbeitung |

`/api/chat` liefert `answer`, `sources`, `visualization` und das additive Objekt `usage`. Im Stream folgen `sources` und `visualization` im selben Datenformat auf den geprüften Antworttext; anschließend steht `usage` unmittelbar vor `done`. Beide Endpunkte sammeln Regesten aus erfolgreichen MCP-Abfragen der jeweiligen Anfrage. Eine Quelle enthält `identifier`, `url`, vorhandene Metadaten und `cited`. `cited` gibt an, ob die ausgegebene Antwort die Signatur nennt. Fehlende Angaben sind `null` oder leere Listen.

### Kartendaten und Zeitreihen

`visualization` hat die Form `{"map": [], "timeline": []}` mit einer Liste von Ergebnissen je Ansicht. Jedes Ergebnis entspricht einer nutzbaren Seite eines erfolgreichen Tool-Aufrufs. Werkzeugreihenfolge, Zeilenreihenfolge, Filter in `query` sowie `total`, `limit`, `offset` und `truncated` bleiben erhalten. Unbrauchbare oder fehlgeschlagene Ergebnisse liefern keine Seite. Bei einer verworfenen Antwort oder vorzeitigem Abbruch bleiben beide Listen leer.

| Feld | Inhalt |
| --- | --- |
| `map` | Ergebnisse von `itinerary`. `total` ist die Anzahl benannter Ausstellungsorte in der Abfrage. `without_place` zählt Regesten ohne Ort. `items` enthält `place`, `regesta`, `inferred`, `first_date`, `last_date`, `latitude` und `longitude`. Koordinaten und Datumsgrenzen können `null` sein. Die Reihenfolge ist die vom MCP-Server gelieferte Häufigkeitsreihenfolge. |
| `timeline` | Ergebnisse von `count_regesta` mit `query.group_by` gleich `year` oder `decade`. `total` zählt Gruppen und `total_regesta` zählt alle Treffer der Abfrage. `items` enthält das Werkzeuglabel `group`, den Gruppenwert `regesta`, `source` sowie `start_year`, `end_year` und `uncertain`. Die Jahresgrenzen sind inklusiv und stammen aus dem Werkzeuglabel. Das Jahrzehnt `1440er` umfasst `1440` bis `1449`. Bei unbekannten Labels bleiben die zusätzlichen Felder `null`. Ein positiver Gesamtwert bleibt auch ohne zeitliche Gruppen verfügbar. |

Die Gesamtsumme kann von der Summe der gesendeten Gruppen abweichen, etwa durch fehlende Datierungen oder Paginierung. Links zu abgerufenen Regesten stehen in `sources`. Links zu den Regesten einer ausgewählten Zeitgruppe stehen in `items` der Detailabfrage.

### Regesten zu einer Zeitgruppe

`POST /api/timeline/regesta` übernimmt `query` und die ausgewählte Gruppe aus einem `timeline`-Ergebnis. Das Backend ermittelt die Treffer deterministisch über `search_regesta`. Die Abfrage läuft ohne LLM und liefert Regestendaten ohne Zitatkennzeichnung.

| Feld der Anfrage | Inhalt |
| --- | --- |
| `query` | Originalabfrage von `count_regesta` mit `group_by` (`year` oder `decade`), `heft`, `place`, `date_from`, `date_to`, `entity_uuid`, `role`, `include_subentries` und der Aggregatpaginierung `offset` und `limit`. Datumsfilter stehen im Format `JJJJ-MM-TT` oder sind `null`. |
| `bucket` | Zeitgruppe mit `group`, erwartetem Trefferwert `regesta`, inklusiven Grenzen `start_year` und `end_year`, booleschem `uncertain` und `source: null`. |
| `offset`, `limit` | Paginierung der Regestenliste. `offset` beginnt bei 0. `limit` erlaubt 1 bis 100 Treffer und ist standardmäßig 25. Die Oberfläche fordert zehn Treffer je Seite an. |

Die Detailabfrage unterstützt Abfragen ohne Registerfilter mit `entity_uuid: null`. In diesem Fall hat `include_subentries` keine Auswirkung auf die Suche. Heft, Ausstellungsort und ursprüngliche Datumsgrenzen werden unverändert an `search_regesta` weitergegeben. Dazu gehören offene Datumsgrenzen mit `null`, damit die Regeln zur Berücksichtigung fehlerhafter Datumsangaben gleich bleiben.

Das Backend liest die ersten vier Zeichen von Anfangs- und Enddatum als Jahre. Ein Regest gehört genau dann zur ausgewählten Gruppe, wenn **beide** Gruppenschlüssel übereinstimmen. Bei `year` sind die Schlüssel die beiden Jahre. Bei `decade` sind es jeweils die Anfangsjahre der Jahrzehnte. Für `unsicher 1440er–1450er` werden beispielsweise die Schlüssel `(1440, 1450)` mit der inklusiven Grenze `end_year: 1459` übertragen. Unterschiedliche Schlüssel ergeben eine eigene unsichere Gruppe. Unsichere Datierungen innerhalb derselben Gruppe werden in dieser Gruppe gezählt. Regesten ohne zwei auswertbare Datumsgrenzen gehören keiner Zeitgruppe an.

Die Treffer behalten die Reihenfolge der MCP-Suche. Erst nach der vollständigen Zuordnung wird die Trefferzahl mit `bucket.regesta` verglichen und die gewünschte Seite ausgewählt. Die Antwort enthält `query`, `bucket`, die exakte Trefferzahl `total`, `offset`, `limit`, `truncated` für weitere Treffer und `items`. Jedes Element enthält `identifier`, `exchange_identifier`, `urn`, `url`, `date`, `start_date`, `end_date`, `date_uncertain`, `place`, `place_inferred`, `summary` und `summary_truncated`. Fehlende Metadaten und Links stehen als `null` im Ergebnis.

Mit laufendem Backend und dem geprüften RI-XIII-Datenbestand lässt sich die erste Seite für Heft 4 im Jahr 1442 so abrufen.

```bash
curl -fsS http://127.0.0.1:8000/api/timeline/regesta \
  -H 'Content-Type: application/json' --data-binary @- <<'JSON'
{
  "query": {
    "group_by": "year", "heft": "4", "date_from": null, "date_to": null,
    "place": null, "entity_uuid": null, "include_subentries": true,
    "offset": 0, "limit": 100
  },
  "bucket": {
    "group": "1442", "regesta": 39, "source": null,
    "start_year": 1442, "end_year": 1442, "uncertain": false
  },
  "offset": 0, "limit": 10
}
JSON
```

Antwortauszug mit dem ersten Treffer. Die vollständige Antwort enthält zusätzlich die unveränderten Objekte `query` und `bucket` sowie die übrigen Treffer der Seite.

```json
{
  "total": 39,
  "offset": 0,
  "limit": 10,
  "truncated": true,
  "items": [
    {
      "identifier": "[RI XIII] H. 4 n. 43",
      "date": "[Vor 1442 Herbst]",
      "start_date": "1442-01-01",
      "end_date": "1442-12-31",
      "date_uncertain": true,
      "place": null,
      "url": "https://www.regesta-imperii.de/id/1442-00-00_1_0_13_4_0_9613_43"
    }
  ]
}
```

Für die zweite Regestenseite das äußere `offset` auf `10` setzen. `query.offset` gehört zur Aggregation und wird unverändert übernommen.

| HTTP-Status | Bedeutung |
| --- | --- |
| `409` | `count_mismatch`. Die ermittelte Trefferzahl weicht von `bucket.regesta` ab. `detail` enthält `expected` und `actual`. |
| `422` | Ungültige Anfrage, Registerfilter (`unsupported_entity_scope`) oder zu großer Kandidatenbereich (`candidate_limit_exceeded`). |
| `502` | Fehlgeschlagene MCP-Suche (`mcp_search_failed`) oder widersprüchliche Ergebnisseiten (`inconsistent_candidate_pages`). |
| `504` | Zeitüberschreitung der Regestensuche (`lookup_timeout`). |

Fachliche Fehler liefern `detail.code` und `detail.message`. Bei ungültigen Eingabefeldern enthält `detail` die FastAPI-Validierungsfehler.

Pro Abfrage gelten höchstens **2.000 Kandidaten**, **100 Kandidaten je MCP-Seite** und **30 Sekunden** Zeitlimit. Für jede Regestenseite wird der ursprüngliche Kandidatenbereich erneut durchsucht. Ein eigenes MCP-Werkzeug für Zeitgruppen könnte die exakte Auswahl und Paginierung auf Datenbankseite durchführen und zusätzliche Filter wie Registereinträge und Unterlemmata unterstützen.

### Quellenprüfung

Die Prüfung vergleicht Signaturen aus der sichtbaren Markdown-Antwort mit den Signaturen der abgerufenen Regesten. Bei einer unbelegten Signatur wird die gesamte Antwort verworfen. Abgerufene Regesten bleiben ohne Zitatkennzeichnung verfügbar. Eine Antwort ohne Regest-Signaturen wird durch diese Prüfung akzeptiert.

- Unterstützt werden RI-XIII-Hefte wie `[RI XIII] H. 4 n. 41` und das Supplement wie `[RI XIII] Suppl. 1 n. 147a`. Varianten sind etwa `RI 13, Heft 4, Nr. 41`, `RI XIII, 4, Nr. 41` und `H. 4 n. 41`. Bei einer Heftangabe ohne Reihe gilt RI XIII.
- Chmel-Hauptteil und -Anhang bleiben getrennt, etwa `Chmel n. 558` und `Chmel, Anh. n. CA-3`. Großschreibung, Leerraum und Strichvarianten dürfen abweichen. Führende Nullen, Buchstabenzusätze, Reihe und Band bleiben für den Vergleich erhalten.
- In zusammenhängenden Listen übernehmen verkürzte Angaben Reihe und Band der vorigen Signatur, etwa `Chmel n. 558, 559 und 560` oder `H. 4 n. 41; Nr. 42 sowie 43 (vgl. dort)`. Kommas, Semikola, `und`, `oder`, `sowie` und wiederholte Nummernpräfixe trennen Einträge. Ein neuer Band übernimmt die Reihe derselben Liste. Eine ausdrückliche Reihenangabe mit Band beginnt einen neuen Bezug.
- Unmarkierte Folgeeinträge brauchen eine erkennbare Listengrenze. Datums- und Mengenangaben mit erkennbarer Schreibweise werden ausgelassen. Satzgrenzen, freie Prosa und Klammerzusätze mit eigenen Regestverweisen unterbrechen die Vererbung. Angaben wie `Regest Nr. 41` oder ein erkennbares `Nr. 41` ohne eindeutigen Bezug werden als mehrdeutig verworfen.
- Die Signatur `H. 35 n. 117a–c` kennzeichnet einen einzelnen Datensatz. Andere Bereiche werden nur akzeptiert, wenn sie als eigene vollständige Signatur im Ergebnis vorkommen. Lose Zahlen außerhalb einer erkannten Liste, frei formulierte Siglen und reine URLs oder URNs dienen nicht als Signaturbeleg. Die Prüfung kontrolliert Signaturen, keine einzelnen historischen Aussagen.

## Sitzungsprotokoll

Mit `SESSION_LOG=true` in `backend/.env` schreibt das Backend jede Chat-Sitzung in eine JSON-Datei (#116). Das Frontend erzeugt beim Laden der Seite eine Sitzungs-ID und schickt sie als `session_id` mit jeder Frage an `/api/chat` und `/api/chat/stream`. Anfragen ohne `session_id` werden nicht protokolliert, eine ungültige ID (erlaubt: Buchstaben, Ziffern, `-`, 8–64 Zeichen) beantwortet das Backend mit 422.

Die Datei liegt unter `logs/sessions/<datum>/<sitzungs-id>.json` (Verzeichnis über `SESSION_LOG_DIR`, in Docker als Volume `./logs/sessions` im Projektordner). Sie enthält alle Fragen der Sitzung in Reihenfolge, jeweils mit Zeitpunkt, Dauer, Modus, Modell, Frage, Antwort bzw. Fehlermeldung, Reasoning des Modells (sofern es `reasoning_content` oder `reasoning` liefert, sonst `null`), Ausgang (`completed`, `rejected`, `round_limit`, `failed`, `cancelled`), Tool-Aufrufen mit Argumenten, Status und Rückgabe (so, wie das Modell sie bekommen hat), Quellen (Signatur, Link, zitiert), Zahl der Karten und Zeitleisten und Tokenverbrauch. Zugangsdaten stehen nicht darin. Kann die Datei nicht geschrieben werden, steht eine Warnung im Log, die Antwort bleibt unberührt.

Standard ist `SESSION_LOG=false`. In der Unterrichtsstunde bleibt das Protokoll aus, solange nicht mit Lehrkraft bzw. Schule geklärt ist, ob die Fragen der Schüler gespeichert werden dürfen.

## Token-Verbrauch im Chat

Das Backend erfasst für `/api/chat` und `/api/chat/stream` die vom LLM-Dienst gemeldeten `prompt_tokens` und `completion_tokens`. Pro Chat-Anfrage summiert es die Werte aller LLM-Aufrufe, einschließlich der Tool-Runden und des Aufrufs für die abschließende Antwort. Eine Runde kann mehrere MCP-Tool-Aufrufe enthalten. Der Zähler erhöht sich beim nächsten Modellaufruf.

Die Eingabe umfasst in jeder Runde den Systemprompt, die MCP-Tool-Definitionen und den bis dahin an das Modell gesendeten Verlauf mit Tool-Ergebnissen. Je nach Anbieter können zu den Ausgabe-Tokens auch Reasoning-Tokens gehören. Die gemeldeten Felder beschreiben den gesamten Aufruf. Eine Aufschlüsselung nach Bestandteilen würde eine separate Messung erfordern.

- `llm_usage` enthält die Anfrage-ID, Rundennummer, den Modus, das Modell und die Eingabe-, Ausgabe- und Gesamttokens eines LLM-Aufrufs.
- `chat_usage` verwendet dieselbe Anfrage-ID und enthält die Summen, bekannte Teilsummen, die Anzahl logischer LLM-Aufrufe (`llm_calls`) und den Ausgang der Anfrage. Eine Anfrage ohne LLM-Aufrufe hat null Tokens.
- `unknown` steht für fehlende oder ungültige Werte, etwa Zeichenketten, boolesche Werte oder negative Zahlen. Eine gemeldete `0` zählt als bekannter Wert. Eingabe und Ausgabe werden getrennt bewertet. Fehlt für eine Seite ein gültiger Wert in einer Runde, bleibt die vollständige Summe dieser Seite unbekannt. Liegen einzelne gültige Werte vor, zeigt das Log deren Summe als bekannte Teilsumme. `total_tokens` ergibt sich aus Eingabe plus Ausgabe, sobald beide vollständig vorliegen.

Beim Streaming bittet der Client mit `stream_options={"include_usage": true}` um Token-Angaben. Der Anbieter kann sie in einem abschließenden Chunk mit leerer `choices`-Liste liefern. Wiederholte Angaben im Stream werden pro Aufruf nur einmal erfasst. Lehnt ein Anbieter die Option beim Start des Streams mit HTTP 400 oder 422 ausdrücklich ab, versucht der Client denselben logischen Aufruf einmal ohne die Option. `http_attempts` zeigt die dabei beobachtbaren HTTP-Versuche. Bei Aufrufen ohne Streaming ist die Versuchszahl des SDK für die Protokollierung unbekannt (`unknown`).

Die Token-Erfassung erfolgt serverseitig und bleibt unabhängig von der Frontend-Einstellung **Token-Verbrauch anzeigen** aktiv. Die INFO-Protokolle lassen sich bei laufendem Stack aus dem Projekt-Root verfolgen.

```bash
docker compose logs -f backend
```

### Token-Angaben in JSON und SSE

`POST /api/chat` liefert zusätzlich zu den bisherigen Feldern das Objekt `usage`. Schema und Formatbeispiel:

```json
{
  "input_tokens": 25461,
  "output_tokens": 1464,
  "llm_calls": 3
}
```

`input_tokens` und `output_tokens` sind jeweils eine nichtnegative Ganzzahl oder `null`. `null` bedeutet eine unvollständige oder fehlende Anbieterangabe für diese Summe; es bedeutet weder null Tokens noch eine Schätzung. `llm_calls` zählt jeden logischen Modellaufruf, auch bei fehlenden Angaben. Eine Anfrage ohne Modellaufrufe hat die Werte `0`, `0` und `0`. Die öffentliche Darstellung enthält weder Gesamttokens noch Rundendetails, bekannte Teilsummen oder HTTP-Versuche.

Bei einer ausgegebenen Antwort sendet `/api/chat/stream` dieselben Felder direkt als Daten des Events `usage`, nach `visualization` und unmittelbar vor `done`. Das ist die Zusammenfassung der gesamten Chat-Anfrage und nicht der letzte einzelne Anbieter-Chunk. Die Erfassung und Summierung bleiben an die jeweilige Anfrage gebunden, auch beim gemeinsam genutzten Agenten.

Normale Fallback-Antworten können `usage` enthalten. Fehlerpfade ohne abgeschlossene Antwort und abgebrochene Streams garantieren kein `usage`-Event; die Backend-Protokollierung hält den jeweiligen Ausgang und verfügbare Werte trotzdem fest. Clients müssen fehlende Angaben tolerieren. Das Frontend behandelt das Objekt optional, um auch mit älteren Backend-Versionen zu funktionieren.

Die [Frontend-Einstellung](../frontend/README.md#token-verbrauch-anzeigen) ist standardmäßig aus und wird lokal gespeichert. Sie steuert ausschließlich die Zeile unter abgeschlossenen Assistentenantworten. Die Backend-Anfragen, Zählung und INFO-Logs ändern sich beim Umschalten nicht. Die Oberfläche schreibt unbekannte Token-Summen als **Unbekannt** und formatiert bekannte Werte nach deutschem Zahlenformat.

### Live-Prüfung mit Unsloth Studio

Im Docker-Stack beantwortete `unsloth/Qwen3-8B-GGUF` die Frage „Wie viele Regesten enthält Heft 4?“ im Streaming mit **1.054 Regesten**. Die Werte stammen aus den INFO-Protokollen des Backends.

| LLM-Runde | Eingabe-Tokens | Ausgabe-Tokens | Gesamttokens | HTTP-Versuche |
| --- | ---: | ---: | ---: | ---: |
| 1 | 8.236 | 6.143 | 14.379 | 1 |
| 2 | 8.904 | 642 | 9.546 | 1 |
| **Anfrage** | **17.140** | **6.785** | **23.925** | **2** |

Die Rundensummen und die Anfragezusammenfassung stimmten überein. `llm_calls` war `2`, der Ausgang war `completed` und beide Runden wurden mit dem ersten HTTP-Versuch angenommen.

### Live-Prüfung mit dem THM-LLM-Dienst

Im laufenden Docker-Stack wurde das konfigurierte Modell `Qwen3.6-35B-A3B-GGUF-UD-Q8_K_XL` geprüft. Auf zwei direkte Minimalanfragen antwortete THM jeweils mit HTTP 200.

| Direkter Aufruf | `prompt_tokens` | `completion_tokens` | `total_tokens` |
| --- | ---: | ---: | ---: |
| Ohne Streaming | 17 | 213 | 230 |
| Mit Streaming und `include_usage` | 17 | 168 | 185 |

THM akzeptierte `include_usage` und lieferte `usage` im letzten SSE-Datenchunk mit `choices: []`, direkt vor `[DONE]`. Die Beobachtung gilt für den getesteten Dienst und das konfigurierte Modell.

Für die Frage „Wie viele Regesten enthält Heft 4?“ lieferten `/api/chat` und `/api/chat/stream` jeweils **1.054 Regesten**. Beim Streaming waren die MCP-Aufrufe `count_regesta` und `search_regesta` erfolgreich. Die Werte stammen aus den INFO-Protokollen beider Chat-Anfragen.

| Chat-Endpunkt | LLM-Runde | Eingabe-Tokens | Ausgabe-Tokens | Gesamttokens | HTTP-Versuche |
| --- | --- | ---: | ---: | ---: | ---: |
| `/api/chat` | 1 | 7.856 | 598 | 8.454 | `unknown` |
| `/api/chat` | 2 | 41.867 | 177 | 42.044 | `unknown` |
| **`/api/chat`** | **Anfrage** | **49.723** | **775** | **50.498** | **`unknown`** |
| `/api/chat/stream` | 1 | 7.856 | 1.165 | 9.021 | 1 |
| `/api/chat/stream` | 2 | 8.560 | 207 | 8.767 | 1 |
| `/api/chat/stream` | 3 | 9.045 | 92 | 9.137 | 1 |
| **`/api/chat/stream`** | **Anfrage** | **25.461** | **1.464** | **26.925** | **3** |

Die Eingabe- und Ausgabesummen aus den Rundeneinträgen stimmen in beiden Modi mit der jeweiligen Anfragezusammenfassung überein. Beide Anfragen endeten mit `completed`. Für den Stream reichte in jeder Runde der erste HTTP-Versuch.

### Prüfung der Token-Anzeige (Stufe 3, 17.12.2026)

Backend und Frontend wurden mit `docker compose up -d --no-deps --build backend frontend` neu gebaut und erstellt, weil die laufenden Images noch nicht die neuen API-Felder und die Anzeige enthielten. Neo4j und MCP wurden dabei nicht neu gestartet; es wurde kein Datenimport ausgeführt und keine Anbieterdatei geändert.

Dabei wurde ein Konfigurationsunterschied sichtbar: Der vorherige Backend-Container verwendete THM, die aktive `backend/.env` wählte jedoch inzwischen `unsloth/Qwen3-8B-GGUF`. Nach der Neuerstellung verwendete das Backend diese aktive Unsloth-Konfiguration. Der folgende Aufruf ist daher **keine THM-Messung**.

Die Frage „Wie viele Regesten enthält Heft 4?“ wurde über den laufenden Frontend-Proxy an `POST /api/chat/stream` gesendet. Die erste Runde und `search_regesta` waren erfolgreich. Die zweite LLM-Runde scheiterte mit HTTP 400: **43.144 Eingabe-Tokens überschritten das konfigurierte Kontextfenster von 16.384 Tokens**. Modellparameter und Systemprompt blieben unverändert. Der HTTP-Stream hatte Status 200, lieferte jedoch ein `error`-Event und endete mit `visualization`, `done`; ein `usage`-Event fehlte wie für diesen Fehlerpfad vorgesehen. HTTP 200 allein bestätigt daher keinen erfolgreichen Chat.

Für die Anfrage `5e5975ff345f43018a87c2fb9e3e58a6` protokollierte das Backend:

| Eintrag | Eingabe-Tokens | Ausgabe-Tokens | LLM-Aufrufe / Runde |
| --- | ---: | ---: | ---: |
| `llm_usage`, Runde 1 | 8.236 | 711 | 1 |
| `llm_usage`, Runde 2 | `unknown` | `unknown` | 2 |
| `chat_usage`, vollständige Summen | `unknown` | `unknown` | 2 |
| `chat_usage`, bekannte Teilsummen | 8.236 | 711 | 2 |

`outcome=failed`; die bekannten Teilsummen stammen ausschließlich aus der ersten Runde. Es wurde kein erfolgreicher aktueller Unsloth-Smoke-Test erreicht. Die frühere erfolgreiche Unsloth-Messung oben bleibt ein historischer, gesonderter Nachweis.

Stufe 3 ist damit **teilweise verifiziert**. Eine erneute THM-Prüfung steht wegen der abweichenden aktiven Konfiguration noch aus; die Anbieter-Konfiguration wurde nicht umgeschaltet. Die oben dokumentierte THM-Prüfung stammt aus der vorherigen Backend-Verifikation. Eine zusätzliche erfolgreiche Live-Anfrage mit Quellenlinks und Visualisierung wurde in dieser Stufe nicht durchgeführt. Die [Browserprüfung](../frontend/README.md#verifikation-der-token-anzeige-stufe-3-17122026) ist wegen fehlenden Browserzugriffs offen; aktuell sichtbare Frontend-Werte und Screenshots wurden nicht verifiziert.

## Tests

Im Verzeichnis `backend/` ausführen:

```bash
uv run python -m unittest discover -s tests -v
```

Die Tests prüfen beide Chat-Endpunkte mit simulierten LLM- und MCP-Antworten sowie die Zuordnung und Paginierung der Regesten im Zeitraum-Endpunkt. Für die MCP-Tests mit verfügbarer Importdatenbank im Verzeichnis `mcp/` `uv run pytest` ausführen. [MCP-Startanleitung](../mcp/README.md#start)

Für die Token-Erfassung in #94 bestanden 68 Backend-Tests. Dazu gehören die Summierung über mehrere Runden, fehlende oder ungültige Angaben, parallele Anfragen, der Streaming-Fallback und die Protokollierung bei Abbrüchen.

Nach Ergänzung der öffentlichen Token-Angaben bestanden bei der Anzeige-Verifikation **69 Backend-Tests**. Die Frontend-Verifikation bestand mit **44 Tests**, Lint und Produktionsbuild einschließlich TypeScript-Prüfung. Das Backend wurde mit unveränderter Testinfrastruktur geprüft; `git diff --check` bestand.

### Verifikation von Heft 4

- **Live-Neo4j über MCP:** Heft 4 enthielt **1.054 Regesten**. Die vollständigen Aggregationen ergaben **54 Jahresgruppen** und **6 Jahrzehntgruppen**. Beide Gruppensummen betrugen **1.054**. Für **1442** wurden **39 von 39** und für **1490er** **44 von 44** erwarteten Regesten gefunden. Alle **83** Treffer passten mit beiden Datumsgrenzen exakt in ihre Zeitgruppe. Die geprüften Seiten enthielten keine Dubletten oder Auslassungen und blieben bei Wiederholung stabil.
- **Lokale Messung:** Pro Regestenseite wurden **1.054 Kandidaten** über **11 MCP-Aufrufe** geprüft. Die gemessenen Antwortzeiten lagen bei **401,0 bis 593,5 ms**.
- **Chat-Integration mit geskripteten LLM-Antworten:** `/api/chat` und `/api/chat/stream` lieferten dieselben Zeitgruppen, typisierten Grenzen, Originalfilter und Regestenzahlen aus der Live-Datenbank. Damit wurde der Zeitreihenanteil von #30 geprüft.
- **Headless Chrome mit Live-Daten:** Jahres- und Jahrzehntbalken für Heft 4 wurden dargestellt. Periodenauswahl, Trefferliste, Seitenwechsel, Originalquellenlinks, erneutes Öffnen einer früheren Zeitleiste und der Wechsel zwischen Karte, Zeitleiste und Quellenansicht wurden geprüft. Damit wurden beide Abnahmekriterien von #33 erfüllt.
- **Testfixtures:** In Heft 4 lagen bei der Live-Prüfung keine unsicheren Gruppen über mehrere Jahre oder Jahrzehnte vor. Die Zuordnung, Darstellung und Auswahl solcher Gruppen wurden mit Testfixtures geprüft.

In Stufe 6 bestanden **33 Backend-Tests**, **120 MCP-Tests mit Live-Neo4j** und **36 Frontend-Tests**. In den abschließenden Läufen gab es keine fehlgeschlagenen oder übersprungenen Tests. Frontend-Lint, Produktionsbuild und `git diff --check` bestanden. Vite meldete weiterhin die Warnung zur Größe des Hauptbundles.

## Projektstruktur

```text
backend/
├── src/backend/
│   ├── __init__.py
│   ├── main.py           # FastAPI-Anwendung und Endpunkte
│   ├── models.py         # Request- und Response-Modelle
│   ├── config.py         # LLM- und MCP-Konfiguration
│   ├── llm_client.py     # LLM-Kommunikation und Streaming
│   ├── token_usage.py    # Token-Angaben und Summierung pro Chat-Anfrage
│   ├── chat_usage.py     # Token-Logs pro LLM-Aufruf und Chat-Anfrage
│   ├── mcp_client.py     # Kommunikation mit dem MCP-Server
│   ├── agent.py          # Agent-Orchestrierung und Tool Calling
│   ├── sources.py        # Regestendaten und Signaturprüfung
│   ├── visualization.py  # Kartendaten und Zeitreihen aus MCP-Ergebnissen
│   ├── timeline_lookup.py # Regesten zu einer Zeitgruppe ermitteln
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
- Strukturierte Quellen und deterministische Signaturprüfung für beide Chat-Endpunkte
- Kartendaten und Zeitreihen aus MCP-Ergebnissen in JSON und SSE
- Paginierte Regestenliste für eine gewählte Zeitgruppe
- Token-Verbrauch in den Backend-Protokollen pro LLM-Aufruf und Chat-Anfrage

Beide Chat-Endpunkte wurden mit simulierten Modellantworten gegen den projektspezifischen MCP-Server und eine lokale RI-alles-Datenbank geprüft.

**Noch ausstehend:**

- Anbindung der Wikidata-Tools
- Aufbereitung von Steckbrief- und Netzwerkdaten
- Erweiterte Tests und Absicherung der Agent-Orchestrierung
- Unterstützung weiterer modellabhängiger Reasoning-Formate

Die projektspezifischen Tools und ihre Cypher-Abfragen liegen im MCP-Server. Der Chat-Agent erkennt die Tools dynamisch. Die Detailabfrage für Zeitgruppen ruft gezielt `search_regesta` über den MCP-Client auf.
