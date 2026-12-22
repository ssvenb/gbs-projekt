# Prüfprotokolle – Regesta-Imperii-Chatbot

**Stand:** 21.12.2026

Messungen und Live-Prüfungen von Backend und Frontend, aus deren READMEs hierher verschoben (#122). Jedes Protokoll gibt den Stand am Tag der Prüfung wieder. Testzahlen, Modelle und Konfiguration haben sich seither geändert; wie man die Tests heute ausführt, steht in den READMEs von [Backend](../backend/README.md#tests) und [Frontend](../frontend/README.md#tests).

Weitere Protokolle: [Testprotokoll mit zehn Fragen und vier Sprachmodellen](meilenstein2.md#testprotokoll-zehn-fragen-mit-vier-sprachmodellen-34), Prüfungen der Datenqualität unter [db/datenqualitaet/](../db/datenqualitaet/).

## Token-Erfassung im Backend (#94)

Für die Token-Erfassung in #94 bestanden 68 Backend-Tests. Dazu gehören die Summierung über mehrere Runden, fehlende oder ungültige Angaben, parallele Anfragen, der Streaming-Fallback und die Protokollierung bei Abbrüchen.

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

## Token-Anzeige (Stufe 3, 17.12.2026)

Nach Ergänzung der öffentlichen Token-Angaben bestanden bei der Anzeige-Verifikation **69 Backend-Tests**. Die Frontend-Verifikation bestand mit **44 Tests**, Lint und Produktionsbuild einschließlich TypeScript-Prüfung. Das Backend wurde mit unveränderter Testinfrastruktur geprüft; `git diff --check` bestand.

### Backend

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

`outcome=failed`; die bekannten Teilsummen stammen ausschließlich aus der ersten Runde. Es wurde kein erfolgreicher aktueller Unsloth-Smoke-Test erreicht. Die frühere erfolgreiche [Unsloth-Messung](#live-prüfung-mit-unsloth-studio) bleibt ein historischer, gesonderter Nachweis.

Stufe 3 ist damit **teilweise verifiziert**. Eine erneute THM-Prüfung steht wegen der abweichenden aktiven Konfiguration noch aus; die Anbieter-Konfiguration wurde nicht umgeschaltet. Die [THM-Prüfung](#live-prüfung-mit-dem-thm-llm-dienst) stammt aus der vorherigen Backend-Verifikation. Eine zusätzliche erfolgreiche Live-Anfrage mit Quellenlinks und Visualisierung wurde in dieser Stufe nicht durchgeführt. Die [Browserprüfung](#frontend) ist wegen fehlenden Browserzugriffs offen; aktuell sichtbare Frontend-Werte und Screenshots wurden nicht verifiziert.

### Frontend

Stufe 3 ist **teilweise verifiziert**. In den bereits ausgeführten Läufen bestanden **44 Frontend-Tests** und **69 Backend-Tests**. `npm run lint`, `npm run build` einschließlich TypeScript-Prüfung und `git diff --check` bestanden ebenfalls. Die bisherige localStorage-Warnung ließ sich auf den Zugriff des neuen Einstellungslesers auf Nodes Web-Storage in älteren App-Tests zurückführen. Der bereits vorhandene In-Memory-Speicher wird nun vor jedem App-Test eingerichtet; der anschließende vollständige Testlauf blieb ohne diese Warnung. Vite meldete weiterhin die bekannte Warnung zur Hauptbundle-Größe.

Die Frontend-Tests prüfen die Zuordnung mehrerer Antworten, den Erhalt der Metadaten nach `done`, das standardmäßige Ausblenden, sofortiges Umschalten ohne zusätzliche Anfrage, das Wiederherstellen der Einstellung bei erneutem Mounten und den Umgang mit nicht verfügbarem Speicher. Außerdem prüfen sie fehlende und fehlerhafte Metadaten, unabhängig unbekannte Eingabe-/Ausgabewerte, echte Nullen, deutsche Zahlenformate, Singular/Plural sowie das Ausblenden bei Fehlern und simulierten Abbrüchen. Die bestehenden Quellen-, Karten- und Zeitleistentests bestanden unverändert.

**Browserprüfung offen:** Der Browserzugriff meldete „The browser access host is unavailable“; der Zugriff auf Chrome über Computer Use meldete „Computer Use permissions are not granted“. Daher wurden in dieser Stufe keine echten Browser-Screenshots erstellt. Desktop- und Schmalbildschirmdarstellung, tatsächlicher Zeilenumbruch und horizontaler Überlauf, Tastaturfokus, Scrollverhalten, Persistenz bei einer echten Seitenneuladung sowie die sichtbaren Token-Werte gegen Backend-Logs sind noch manuell zu prüfen. Die automatisierten DOM-Tests ersetzen diese visuellen Prüfungen nicht. Es gibt derzeit kein separates dunkles Theme.

Nach Freigabe des Browserzugriffs:

1. Mit fehlendem Eintrag `regesta-chatbot.show-token-usage` starten und die ausgeschaltete Option prüfen. „Wie viele Regesten enthält Heft 4?“ fragen und auf den Abschluss warten.
2. **Einstellungen** mit der Tastatur öffnen, **Token-Verbrauch anzeigen** fokussieren und mit der Leertaste umschalten. Prüfen, dass dieselbe Antwort ihre Metadaten ohne weiteren Chat-POST ein- und ausblendet.
3. Nach Jahrzehnten und konkreten Regesten aus Heft 4 fragen. Quellenlinks und **Zeitleiste anzeigen** prüfen; die Token-Zeile muss darunter stehen. Beide Antworten müssen ihre eigenen Werte behalten. Im Netzwerk-Panel muss `usage` unmittelbar vor `done` stehen. Mit dem jeweiligen `chat_usage`-Log vergleichen.
4. Die aktivierte Einstellung durch Neuladen prüfen. Der Chatverlauf wird dabei nicht gespeichert. Desktop und beispielsweise 375 Pixel Breite prüfen, Quellenansicht, Karte und Zeitleiste wechseln und beide Scrollbereiche kontrollieren. Screenshots mit aktivierter Anzeige aufnehmen.

Live-API-Messungen und Anbietergrenzen stehen oben unter [Backend](#backend).

## Zeitleiste für Heft 4 (Stufe 6)

- **Live-Neo4j über MCP:** Heft 4 enthielt **1.054 Regesten**. Die vollständigen Aggregationen ergaben **54 Jahresgruppen** und **6 Jahrzehntgruppen**. Beide Gruppensummen betrugen **1.054**. Für **1442** wurden **39 von 39** und für **1490er** **44 von 44** erwarteten Regesten gefunden. Alle **83** Treffer passten mit beiden Datumsgrenzen exakt in ihre Zeitgruppe. Die geprüften Seiten enthielten keine Dubletten oder Auslassungen und blieben bei Wiederholung stabil.
- **Lokale Messung:** Pro Regestenseite wurden **1.054 Kandidaten** über **11 MCP-Aufrufe** geprüft. Die gemessenen Antwortzeiten lagen bei **401,0 bis 593,5 ms**.
- **Chat-Integration mit geskripteten LLM-Antworten:** `/api/chat` und `/api/chat/stream` lieferten dieselben Zeitgruppen, typisierten Grenzen, Originalfilter und Regestenzahlen aus der Live-Datenbank. Damit wurde der Zeitreihenanteil von #30 geprüft.
- **Headless Chrome mit Live-Daten:** Jahres- und Jahrzehntbalken für Heft 4 wurden dargestellt. Periodenauswahl, Trefferliste, Seitenwechsel, Originalquellenlinks, erneutes Öffnen einer früheren Zeitleiste und der Wechsel zwischen Karte, Zeitleiste und Quellenansicht wurden geprüft. Damit wurden beide Abnahmekriterien von #33 erfüllt.
- **Testfixtures:** In Heft 4 lagen bei der Live-Prüfung keine unsicheren Gruppen über mehrere Jahre oder Jahrzehnte vor. Die Zuordnung, Darstellung und Auswahl solcher Gruppen wurden mit Testfixtures geprüft.

In Stufe 6 bestanden **33 Backend-Tests**, **120 MCP-Tests mit Live-Neo4j** und **36 Frontend-Tests**. In den abschließenden Läufen gab es keine fehlgeschlagenen oder übersprungenen Tests. Frontend-Lint, Produktionsbuild und `git diff --check` bestanden. Vite meldete weiterhin die Warnung zur Größe des Hauptbundles.

## Neutraler Systemprompt (#137)

21.12.2026, Stand des Branches `feature/137-ohne-frankfurt` (baut auf #108 auf). Modell GWDG `deepseek-v4.1-flash-1017`, weil der THM-Server ohne VPN nicht erreichbar war. Je Frage ein Lauf über `/api/chat`, Tool-Aufrufe aus dem Sitzungsprotokoll.

Systemprompt und Tool-Beschreibungen nennen Frankfurt und Heft 4 nicht mehr. `heft` wird nur gesetzt, wenn die Frage ein Heft nennt. In keinem Lauf setzte das Modell `heft`; jede Antwort nannte „ganz RI XIII“ als ausgewerteten Bereich.

| Frage (Aufgabe 1) | Tool-Aufrufe | Ergebnis | Abweichung zum Testprotokoll #34 (Heft 4) |
|---|---|---|---|
| 1: Welche Urkunden stellte Friedrich III. 1442 in Frankfurt aus? | `search_regesta` und `count_regesta` mit `place`, `itinerary`, `get_regest` | 676 Regesten, Auswahl mit 28 Signaturen aus 12 Heften; Karte | Heft 4 hatte 19 Regesten; jetzt alle Hefte |
| 2: Von wo aus schrieb Friedrich an Frankfurt? | `find_entity`, `itinerary` mit `entity_uuid` und `role="empfaenger"` | Karte mit 43 Orten (Wiener Neustadt 98, Wien 76, Graz 71), 72 ohne Ort | Heft 4 hatte alle 1.054 Regesten des Hefts gezählt; jetzt nur Schreiben an Frankfurt, über alle Hefte |
| 3: Welche Privilegien bestätigte oder verlieh Friedrich der Stadt Frankfurt? | `find_entity`, `regesta_by_entity` (Empfänger), mehrfach `search_regesta` mit `any_text`, `get_regest` | Auswahl mit 30 Signaturen aus 9 Heften, als unvollständig gekennzeichnet | Mehr Treffer, Auswahl statt vollständiger Liste |
| 5: Was regelte der Frankfurter Landfrieden von 1442? | `search_regesta` (`landfried`), `find_entity`, `regesta_by_entity`, `get_regest` | Zusammenfassung mit H. 4 n. 41 und 8 weiteren Regesten | Keine wesentliche |
| 8: Wie entwickelte sich der Kontakt Friedrichs zu Frankfurt über die Jahrzehnte? | `find_entity`, `count_regesta` mit `entity_uuid` (`decade`, `role`) | Zeitleiste (3 Zählungen), 1.826 Regesten mit Frankfurt, nach Rollen aufgeschlüsselt | Heft 4 zählte das ganze Heft; jetzt die Regesten mit dem Registereintrag Frankfurt, über alle Hefte |

Fragen 3 und 8 wurden für den Lauf um den Bezug ergänzt („der Stadt Frankfurt“, „zu Frankfurt“), weil jede Frage einzeln beantwortet wird.

## Fragen 4 und 6 mit der Ergänzung (#35)

21.12.2026, LLM-Ergänzung `v2`, Heft 4, direkt gegen Neo4j über die Abfragen der MCP-Tools (`legal_acts`, `find_entity`), ohne Sprachmodell. Referenz ist das [Testprotokoll #34](meilenstein2.md#testprotokoll-zehn-fragen-mit-vier-sprachmodellen-34). Tests: `mcp/tests/test_legal_acts.py`, Klassen `TestFrage4Steuern` und `TestFrage6Kanzlei`.

| Frage | Abfrage | Ergebnis | Vergleich mit der Referenz |
|---|---|---|---|
| 4: Welche Steuern zahlte Frankfurt an den König? | `legal_acts(acts=["receipt"], heft="4", entity_uuid=<Frankfurt>, role="empfaenger")` | 73 Quittungen; Gegenstand (`object`), Betrag (`amount`) und Steuerjahr (`year_ref`) je Regest | n. 21, 25, 215, 226 enthalten. Steuerjahr getrennt vom Ausstellungsjahr: n. 21 Steuer 1437, n. 22 1439, n. 24 1441, alle ausgestellt 1442. Beträge 1114 Pf. (Hl.) (n. 22) und 928 fl. (n. 25, 215, 226) |
| 6: Welche Kanzleibeamten wirkten an den Frankfurter Urkunden mit? | `find_entity(type="Person", role="relator" bzw. "registrator", heft="4")` | 18 Relatoren in 39 Regesten, 25 Registratoren in 107 Regesten | Stimmt mit der Referenz überein: Ungnad 8, Rot 7, Zeidler 4, Pfullendorf 4; Widerl 18, Pernwert 16, Snitzer 11, Geisler 8, Hecht 8, Wurm 7, Kolbeck 7 |

Gegenüber dem Register allein: Für Frage 4 fand die Volltextsuche 68 Regesten mit „quittiert“ ohne Steuerjahr und Betrag. Für Frage 6 traf das Muster auf den Registereintrag auch Fürsten mit Kanzleiamt (z. B. den Mainzer Erzkanzler, 39) und sagte nicht, wer die Urkunde bearbeitet hat.

**Fehler der Extraktion (gehen in den Goldstandard #40; den ersten und dritten Punkt behebt seit #154 die Korrektur `v2.1`, seither 17 Relatoren):**
- Frage 4: Nennt das Regest kein Steuerjahr, setzt die Extraktion trotzdem eins, z. B. n. 565 und 770 „1442“, n. 858 „1458“, n. 997 „1493“. Richtig wäre leer oder das Jahr des letzten Martinstags.
- Frage 4: Frankfurt ist nur in 25 der 73 Quittungen als `payer` erfasst. Die Abfrage nutzt deshalb die Registerrolle `empfaenger`.
- Frage 6: In n. 315 ist Friedrich III. aus dem Summary („K. F. schreibt an …“) als Relator erfasst; alle übrigen 145 Kanzleirollen stammen aus dem Kanzleivermerk (`VersoNote`).

## Korrekturen v2.1 der LLM-Ergänzung (#154)

21.12.2026, ganz RI XIII, Zählung mit Cypher vor und nach `fix-llm-once.sh`. Einzelheiten in [db/README.md](../db/README.md#korrekturen-v21-154).

| Prüfung | `v2` | nach `v2.1` |
|---|---|---|
| Kanzleirollen nicht aus dem Kanzleivermerk | 128 von 3.495 | 0 (verworfen) |
| Steuerjahre nicht in Regest oder Kanzleivermerk belegt | 89 von 244 | 0 (geleert) |
| Regesten mit Quittung und Zahler | 453 von 776 | 685 von 776 |
| H. 4: Relatoren | 18 | 17 |

Stichprobe der neuen Zahler: H. 1 n. 106 und 113 Lindau, H. 4 n. 740 Frankfurt, H. 28 n. 67 Nürnberg, H. 31 n. 82 Lübeck, Chmel n. 404 Rothenburg ob der Tauber – jeweils die Stadt, die die Steuer zahlt. Tests: `db/import/test_fix_llm_once.sh` (Regeln, Import, Wiederaufnahme, Versionswechsel), `extraction/tests/test_payer.py`, `mcp/tests/test_legal_acts.py`.
