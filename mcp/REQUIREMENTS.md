# Anforderungen an den MCP-Server – Regesta-Imperii-Chatbot

**Stand:** 10.12.2026

**Bereich:** MCP · **Umfang:** Meilensteine W1/W2 (Basis-Tools)

Dieser Text legt fest, was der Neo4j-MCP-Server leisten muss. Wie er gebaut ist, steht in
[ARCHITECTURE.md](ARCHITECTURE.md). Fachliche Grundlage: [Aufgabe 1, Abschnitt 2.1](../docs/meilenstein1.md#aufgabe-1-testfragen-und-regionale-ergänzung)
(Tools, Fragen, geprüfte Zahlen) und [Aufgabe 2](../docs/meilenstein1.md#aufgabe-2-fallstricke-des-modells) (Fallstricke).
Wo diese Unterlagen und die Anforderungen hier voneinander abweichen, gelten die Anforderungen.

Jede Anforderung hat eine feste ID (`MCP-nnn`). Eine ID wird nie neu vergeben, auch wenn die
Anforderung entfällt. „Muss“ ist verbindlich. „Heft 4“ steht für RI XIII H. 4 (Frankfurt am Main).

| Issue | Anforderungen |
|---|---|
| #17 Server und erste Tools | MCP-001–MCP-012, MCP-034–MCP-041 |
| #18 Tool-Schemas | MCP-002, MCP-005–MCP-012, MCP-052–MCP-053, Abschnitt 10 |
| #27 restliche Basis-Tools | MCP-042–MCP-053 |
| #22 Schnittstelle MCP ↔ Backend | Abschnitte 2–3 |
| #24 Regeln gegen die Fallstricke | Abschnitt 4 |
| #12 Read-only-Benutzer, Sicherheit | MCP-054–MCP-058 |
| #43 `legal_acts` und `person_network` | MCP-064–MCP-067, MCP-072–MCP-073 |
| #44 Wikidata-MCP-Server | MCP-068–MCP-071 |
| Transparenz-Trace (Vorgabe vom 11.12.) | MCP-005–MCP-007 |

---

## 1. Server und Anbindung

- **MCP-001** Der MCP-Server muss seine Tools über das Model Context Protocol mit dem Transport
  Streamable HTTP anbieten, standardmäßig unter `http://127.0.0.1:8001/mcp/` (der Wert von
  `MCP_NEO4J_URL` im Backend-README), wobei Host und Port per Umgebungsvariable einstellbar sind.
- **MCP-002** Wenn ein MCP-Client die Tool-Liste abfragt, muss der MCP-Server die Tools
  `search_regesta`, `get_regest`, `find_entity`, `regesta_by_entity`, `itinerary`,
  `count_regesta` und `co_recipients` jeweils mit Namen, Beschreibung und JSON-Schema der
  Parameter melden.
- **MCP-003** Wenn der MCP-Client des Backends (`backend/src/backend/mcp_client.py`) eines der
  Tools aus MCP-002 mit gültigen Parametern aufruft, muss der MCP-Server ein Ergebnis aus der
  konfigurierten Neo4j-Instanz zurückgeben.
- **MCP-004** Falls Neo4j bei einem Tool-Aufruf nicht erreichbar ist, dann muss das Tool mit
  `isError: true` und dem Fehlercode `db_unavailable` antworten (Format nach MCP-021).

## 2. Ergebnisformat (Schnittstelle zum Backend und Trace)

- **MCP-005** Jedes Tool muss sein Ergebnis als JSON-Objekt in `structuredContent` zurückgeben,
  zusätzlich als inhaltsgleichen JSON-Text in `content`.
- **MCP-006** Jedes Tool-Ergebnis muss ausschließlich aus JSON-Werten bestehen (Objekt, Liste,
  Zeichenkette, Zahl, Boolean, `null`), mit Datumsangaben als Zeichenkette `JJJJ-MM-TT`: Ein
  `json.loads(json.dumps(ergebnis))` liefert das unveränderte Ergebnis.
- **MCP-007** Jedes Tool-Ergebnis muss ein Feld `query` mit allen tatsächlich angewandten
  Parametern enthalten, auch mit den Standardwerten, die der Aufruf nicht angegeben hat (z. B.
  `heft: null`, `include_subentries: true`, `limit: 25`).
- **MCP-008** Jeder Eintrag, der für ein Regest steht, muss die Felder `identifier`,
  `exchangeIdentifier`, `urn` und `url` enthalten.
- **MCP-009** Der MCP-Server muss `url` aus `Regesta.url` lesen und als `https` ausgeben. Er darf den
  Link nicht aus `exchangeIdentifier` oder `urn` bilden. Fehlt ein gültiger Link
  (`www.regesta-imperii.de/id/…`), muss `url` `null` sein.
- **MCP-010** Jeder Regest-Eintrag in einer Trefferliste muss außerdem die Felder `date`
  (Datierung im Original), `start_date`, `end_date`, `date_uncertain`, `place`, `place_inferred`
  und `summary` enthalten.
- **MCP-011** Jedes Tool, das eine Trefferliste liefert, muss die Felder `total` (Zahl aller
  Treffer ohne `limit`), `offset`, `limit`, `truncated` (`true`, wenn `total` größer ist als
  `offset` plus Zahl der gelieferten Einträge) und `items` liefern.
- **MCP-012** Der MCP-Server muss Regesten in Trefferlisten aufsteigend nach `start_date` ordnen,
  bei gleichem Datum nach der Eigenschaft `sorting` des Regests.

## 3. Grenzen und Fehlerverhalten

- **MCP-013** Der MCP-Server muss bei Tools mit Trefferliste die Parameter `limit` (Standard 25,
  erlaubt 1–100) und `offset` (Standard 0, erlaubt ab 0) anbieten.
- **MCP-014** Der MCP-Server muss `summary` in Trefferlisten auf höchstens 300 Zeichen kürzen und
  gekürzte Einträge mit `summary_truncated: true` kennzeichnen.
- **MCP-015** Der MCP-Server muss in `get_regest` jedes Textfeld auf höchstens 4.000 Zeichen kürzen
  und gekürzte Felder mit `truncated: true` kennzeichnen.
- **MCP-016** Falls ein Parameter fehlt, der verlangt ist, oder einen falschen Typ, ein falsches
  Format oder einen nicht erlaubten Wert hat, dann muss das Tool mit `isError: true` und dem
  Fehlercode `invalid_parameter` antworten.
- **MCP-017** Falls ein Tool keine Treffer findet, dann muss es ein normales Ergebnis
  (`isError: false`) zurückgeben, in Trefferlisten mit `total: 0` und `items: []`.
- **MCP-018** Der MCP-Server muss `date_from` und `date_to` in den Formaten `JJJJ` und `JJJJ-MM-TT`
  annehmen, wobei `JJJJ` bei `date_from` als 1. Januar und bei `date_to` als 31. Dezember gilt.
- **MCP-019** Falls `date_from` nach `date_to` liegt, dann muss das Tool mit dem Fehlercode
  `invalid_parameter` antworten.
- **MCP-020** Falls eine Datenbankabfrage länger als 30 Sekunden dauert, dann muss der MCP-Server
  sie abbrechen und mit `isError: true` und dem Fehlercode `timeout` antworten.
- **MCP-021** Jede Fehlerantwort muss das JSON-Objekt `{"error": {"code", "message", "parameter"}}`
  enthalten, mit einer deutschen `message`, die den Fehler benennt, und bei `invalid_parameter`
  dem Namen des Parameters und seinen erlaubten Werten oder dem erlaubten Format.

## 4. Datenumfang und Regeln gegen die Fallstricke

- **MCP-022** Wo ein Tool den Parameter `heft` anbietet und der Aufruf ihn nicht angibt, muss das
  Tool alle Regesten der Abteilung RI XIII auswerten (alle Hefte, `Suppl. 1` und Chmel), ohne die
  Chmel-Regesten, auf die ein Heft-Regest im `Reg.:`-Teil von `archivalHistory` verweist
  (Fallstricke I und 1).
- **MCP-023** Wenn ein Aufruf `heft` angibt, muss das Tool nur die Regesten des Hefts mit diesem
  `Volume`-Label in der Abteilung RI XIII auswerten.
- **MCP-024** Falls `heft` einen anderen Wert hat als `Chmel`, `1` bis `38` oder `Suppl. 1`, dann
  muss das Tool mit dem Fehlercode `invalid_parameter` antworten.
- **MCP-025** Wenn ein Aufruf `date_from` oder `date_to` angibt, muss das Tool genau die Regesten
  auswerten, deren Zeitraum den angefragten überlappt (`start_date <= date_to` und
  `end_date >= date_from`), ohne Regesten mit `startDateWrong` oder `endDateWrong` (Fallstricke 2
  und L).
- **MCP-026** Der MCP-Server muss `date_uncertain` genau dann auf `true` setzen, wenn
  `startDate` und `endDate` verschieden sind oder `date` eine eckige Klammer enthält.
- **MCP-027** Der MCP-Server muss als `place` die Bezeichnung des normierten Ausstellungsorts
  (`ri:placeOfIssue`) ausgeben und `null`, wenn das Regest keinen Ausstellungsort hat oder auf den
  Platzhalter-Ort „-“ verweist (Fallstricke 3 und A).
- **MCP-028** Der MCP-Server muss `place_inferred` genau dann auf `true` setzen, wenn die
  Ortsangabe im Original mit „[“ beginnt.
- **MCP-029** Der MCP-Server muss jedes Regest in jeder Zahl und jeder Gruppe höchstens einmal
  zählen (in Heft 4: Linz an der Donau 46 statt 89, Fallstrick A).
- **MCP-030** Der MCP-Server muss Regestentexte aus `text` lesen (nicht aus `origText`) und
  Fußnotenziffern der Form `[1]` vor der Ausgabe entfernen (Fallstrick F).
- **MCP-031** Wo ein Tool den Parameter `include_subentries` anbietet (Standard `true`), muss es
  bei `true` die Entity zusammen mit allen Registereinträgen auswerten, die über `ri:isSubOf` in
  beliebiger Tiefe unter ihr stehen (Fallstrick C).
- **MCP-032** Der MCP-Server muss Annotationen mit `status: 'rejected'` in keinem Tool-Ergebnis
  ausgeben.
- **MCP-033** Der MCP-Server muss an jeder ausgegebenen Rolle die Herkunft `source` angeben
  (`register`, `llm` oder `manual`; `register`, wenn die Annotation keine `source` hat).

## 5. Tools

### `search_regesta`

- **MCP-034** Das Tool `search_regesta` muss die Regesten liefern, die alle angegebenen Filter
  `text`, `heft`, `date_from`, `date_to` und `place` erfüllen. Alle Filter sind optional.
- **MCP-035** Wenn `search_regesta` mit `text` aufgerufen wird, muss es die Regesten liefern, deren
  Regestentext (`Summary`) `text` als Teilzeichenkette enthält, ohne Rücksicht auf Groß- und
  Kleinschreibung.
- **MCP-036** Wenn `search_regesta` mit `place` aufgerufen wird, muss es die Regesten liefern, deren
  normierter Ausstellungsort genau `place` heißt, ohne Rücksicht auf Groß- und Kleinschreibung
  (Frage 1: `place: "Frankfurt am Main"`, `heft: "4"`, `date_from/date_to: 1442` ergibt
  `total: 19`).
- **MCP-062** Wenn `search_regesta` mit `fuzzy: true` aufgerufen wird, muss es zusätzlich zu den
  Treffern nach MCP-035 die Regesten liefern, deren Regestentext oder Kommentar `text` unscharf
  enthält: Jedes Wort ab 4 Zeichen darf um 1 (bis 6 Zeichen) bzw. 2 Zeichen abweichen, Umlaute
  sind gefaltet (Volltextindex `regesta_text_de`, #160). Bei `any_text` gilt das für jede
  Alternative. Findet die Textsuche ohne `fuzzy` nichts, muss das Tool unscharf weitersuchen und
  `fuzzy_fallback: true` setzen. Heft, Zeitraum, Ort und Chmel-Dubletten wirken wie ohne
  `fuzzy`. Lucene-Syntax in der Eingabe gilt als Text (MCP-055). „Nurenberg“ findet Regesten zu
  Nürnberg, „Franckfurth“ in Heft 4 `[RI XIII] H. 4 n. 1`.

### `get_regest`

- **MCP-037** Das Tool `get_regest` muss zu einem `identifier` (z. B. `[RI XIII] H. 4 n. 41`)
  das Regest liefern, mit den Feldern aus MCP-008 und MCP-010 (ungekürztes `summary` nach
  MCP-015), der Ortsangabe im Original, den vorhandenen Textfeldern `OriginalDate`, `VersoNote`,
  `ArchivalHistory` und `Footnotes` sowie allen Registereinträgen mit `uuid`, `label`, Typ,
  `role` und `source`.
- **MCP-038** Das Tool `get_regest` muss im Feld `duplicates` die Regesten (mit den Feldern aus
  MCP-008) nennen, die nach der Regel aus MCP-022 Dublette des gelieferten Regests sind oder deren
  Dublette es ist.
- **MCP-039** Falls es zum `identifier` kein Regest gibt, dann muss `get_regest` ein normales
  Ergebnis mit `regest: null` zurückgeben.

### `find_entity`

- **MCP-040** Das Tool `find_entity` muss die Registereinträge liefern, deren `label` `name` als
  Teilzeichenkette enthält, ohne Rücksicht auf Groß- und Kleinschreibung, jeweils mit `uuid`,
  `label`, Typ (`Person`, `Place`, `Thing`, `Event`) und der Zahl der Regesten im Umfang nach
  MCP-022, absteigend nach dieser Zahl geordnet (Frage 9: `name: "Frankfurt"`, `type: "Place"`
  liefert unter anderem „Frankfurt (Hessen), Stadt“).
- **MCP-041** Falls `type` einen anderen Wert hat als `Person`, `Place`, `Thing` oder `Event`, dann
  muss `find_entity` mit dem Fehlercode `invalid_parameter` antworten.
- **MCP-063** Für `find_entity` gilt MCP-062 entsprechend mit dem Parameter `fuzzy`, dem Label der
  Registereinträge und dem Volltextindex `entity_label_de`: „Franckfurth“ findet „Frankfurt
  (Hessen), Stadt“, „Kanzlr“ in Heft 4 „Weltzli // Ulrich …“.

### `regesta_by_entity`

- **MCP-042** Das Tool `regesta_by_entity` muss zu einer `entity_uuid` die Regesten liefern, in
  denen die Entity vorkommt (bei `include_subentries` mit ihrem Teilbaum nach MCP-031), jeweils
  mit allen Rollen, in denen sie dort vorkommt, und deren `source`, eingeschränkt durch die
  optionalen Filter `role`, `heft` und `source`.
- **MCP-043** Falls `role` einen anderen Wert hat als `nennung`, `empfaenger`, `austOrt`, `zeuge`,
  `datOrt`, `p_tot`, `p_komment`, `notar`, `adressat`, `aussteller`, `beneficiary`,
  `commissioned`, `affected`, `petitioner`, `payer`, `relator` oder `registrator`, dann muss
  `regesta_by_entity` mit dem Fehlercode `invalid_parameter` antworten.
- **MCP-044** Der MCP-Server muss den Filter `source` von `regesta_by_entity` als Liste aus
  `register`, `llm` und `manual` annehmen, mit allen drei Werten als Standard.

### `itinerary`

- **MCP-045** Das Tool `itinerary` muss für die Regesten, die die optionalen Filter `heft`,
  `date_from` und `date_to` erfüllen, je normiertem Ausstellungsort die Zahl der Regesten, davon
  die Zahl mit erschlossenem Ort, das früheste `start_date`, das späteste `end_date` und die
  Koordinaten des Orts (oder `null`; zuerst die häufigste Koordinate der Regesten, sonst die des
  Registerorts, #25) liefern, absteigend nach Zahl geordnet (Frage 2, Heft 4:
  Wiener Neustadt 132, Graz 110, Wien 100, Linz an der Donau 46, Frankfurt am Main 41).
- **MCP-046** Das Tool `itinerary` muss im Feld `without_place` die Zahl der ausgewerteten
  Regesten ohne Ausstellungsort nach MCP-027 liefern (Heft 4: 442).
- **MCP-061** Das Tool `itinerary` muss optional nur die Regesten auswerten, in denen der
  Registereintrag `entity_uuid` (wahlweise mit Unterlemmata, `include_subentries`) in der Rolle
  `role` vorkommt, mit denselben Regeln wie `count_regesta` (MCP-031, MCP-032). `role` ohne
  `entity_uuid` ist ein ungültiger Parameter. Die Ortszahlen stimmen mit `count_regesta`
  (`group_by="place"`) bei denselben Filtern überein. Damit beantwortet das Tool „Von wo aus schrieb
  Friedrich an X?“ mit Karte. *Ergänzt 21.12.2026, #108.*

### `count_regesta`

- **MCP-047** Das Tool `count_regesta` muss die Zahl der Regesten je Gruppe nach `group_by`
  (`year`, `decade`, `place` oder `role`) liefern, für die Regesten, die die optionalen Filter
  `heft`, `date_from`, `date_to`, `place` und `entity_uuid` (mit `role` nur Regesten, in denen der
  Registereintrag diese Rolle hat) erfüllen (Frage 8, Heft 4, `decade`:
  1440er 171, 1450er 124, 1460er 198, 1470er 328, 1480er 189, 1490er 44).
- **MCP-048** Wenn `group_by` `year` oder `decade` ist und `start_date` und `end_date` eines
  Regests in verschiedene Gruppen fallen, muss `count_regesta` es in der Gruppe
  `unsicher <von>–<bis>` zählen statt in einer der beiden.
- **MCP-049** Wenn `group_by` `place` ist, muss `count_regesta` die Regesten ohne Ausstellungsort
  nach MCP-027 in der Gruppe `ohne Ort` zählen.
- **MCP-050** Falls `group_by` einen anderen Wert hat als `year`, `decade`, `place` oder `role` oder
  `group_by: role` oder `role` ohne `entity_uuid` aufgerufen wird, dann muss `count_regesta` mit dem
  Fehlercode `invalid_parameter` antworten.

### `co_recipients`

- **MCP-051** Das Tool `co_recipients` muss zu einer `entity_uuid` die anderen Entities liefern, die
  in denselben Regesten die Rolle `empfaenger` haben wie die Entity (bei `include_subentries` mit
  ihrem Teilbaum nach MCP-031, dessen Einträge nicht selbst als Mit-Empfänger erscheinen), jeweils
  mit `uuid`, `label`, der Zahl gemeinsamer Regesten und deren Liste mit den Feldern aus MCP-008,
  absteigend nach Zahl geordnet, eingeschränkt durch den optionalen Filter `heft` (Frage 9, Heft 4,
  „Frankfurt (Hessen), Stadt“, `include_subentries: false`, pro Registereintrag: Eppstein //
  Herren von Eppstein-Königstein // Eberhard III. 8, Worms 7, danach sieben Einträge mit 6, u. a.
  Mainz // Erzbischof und Kurfürst // Dietrich und Isenburg // … // Diether I.).
  *Änderung 10.12.2026:* Prüfwert korrigiert, bisher „Herren von Eppstein 8, Grafen von Isenburg 8,
  Erzbischof von Mainz 8, Worms 7“ (auf Registerebene 2 zusammengefasst); Entscheidung des Teams,
  siehe [Aufgabe 1, Frage 9](../docs/meilenstein1.md#aufgabe-1-testfragen-und-regionale-ergänzung).

### `legal_acts`

- **MCP-064** Das Tool `legal_acts` muss die Regesten liefern, die mindestens einen Rechtsakt aus
  `act` (Liste, Werte aus dem Vokabular v2, ohne Angabe alle) aus der LLM-Ergänzung haben,
  eingeschränkt durch die optionalen Filter `heft`, `date_from`, `date_to`, `place` (wie MCP-036)
  und `entity_uuid` mit `role` und `include_subentries` (wie MCP-031). Jeder Treffer hat die Felder
  aus MCP-010, die passenden Rechtsakte mit `act`, `object`, `year_ref`, `amount`, `evidence`,
  `confidence`, `source`, `prompt_version`, `status` und die Rollen aus der Ergänzung, jedes Regest
  einmal. Ohne `heft` gilt ganz RI XIII ohne Chmel-Dubletten (Frage 3: Heft 4, Frankfurt als
  Empfänger, `privilege_confirmation`/`privilege_grant` enthält n. 31; Frage 4: `receipt` in n. 21
  mit `year_ref` 1437; Frage 7: `mandate` enthält n. 35 und n. 107).
- **MCP-065** Jedes Ergebnis von `legal_acts` muss im Feld `note` sagen, dass Rechtsakte und Rollen
  von einem Sprachmodell stammen und ungeprüft sind. Ein unbekannter Wert in `act` oder eine leere
  Liste ergibt `invalid_parameter`; trifft `place` nichts, gibt es `place_suggestions` wie bei
  `search_regesta`.

### `person_network`

- **MCP-066** Das Tool `person_network` muss das Netz der Personen liefern, die gemeinsam in Regesten
  im Umfang (`heft`, `date_from`, `date_to`, optional nur Regesten mit `entity_uuid` samt Teilbaum)
  vorkommen: die `limit` Personen (Standard 30, höchstens 100) mit dem höchsten PageRank, jeweils
  mit `degree` und `community` (Louvain), die Kanten zwischen ihnen mit der Zahl gemeinsamer
  Regesten (`weight`), die Communities mit Größe und wichtigsten Mitgliedern und Kennzahlen des
  ganzen Netzes (`stats`). Abgelehnte Rollen zählen nicht (MCP-032). Eine unbekannte `entity_uuid`
  oder ein Filter, der nichts übrig lässt (MCP-073), ergibt ein leeres Netz. Für PageRank und Louvain
  zählt jedes gemeinsame Regest 1/(n-1) statt 1, wobei n die Zahl der verschiedenen Personen ist, die
  darin zählen (ohne abgelehnte Annotationen, nach dem Filter `roles`): damit Regesten mit langen
  Namenslisten Rangfolge und Communities nicht bestimmen. `weight` und `min_weight` bleiben bei der
  Zahl der Regesten. *Gewichtung ergänzt 24.12.2026, #43, für #48.*
- **MCP-067** Jede Kante von `person_network` muss bis zu drei gemeinsame Regesten mit den Feldern
  aus MCP-008 (`identifier`, `url`) als Beleg nennen, früheste zuerst. Gleiche Aufrufe beantwortet
  der Server aus dem Speicher (die letzten 16 Netze); die Reihenfolge in `roles` spielt dabei keine
  Rolle.
- **MCP-072** Jede Kante von `person_network` muss im Feld `roles` ihre bis zu drei häufigsten
  Rollenpaare nennen: `source_role` und `target_role` (Rolle der Person `source` bzw. `target`),
  `source_origin` und `target_origin` (Herkunft der Rolle, `llm` oder `register`) und `count`, die Zahl
  der gemeinsamen Regesten mit diesem Paar. Je Person und Regest gelten die Rollen der
  LLM-Ergänzung, nur ohne solche die des Registers. Paare mit gleichen Rollen, aber anderer Herkunft
  zählen getrennt. Jedes Paar zählt je Regest höchstens einmal; hat eine Person in einem Regest
  mehrere Rollen, zählt es für mehrere Paare, die Summe der `count` kann also größer als `weight`
  sein. Sortiert ist nach `count` absteigend, bei Gleichstand alphabetisch nach `source_role`,
  `source_origin`, `target_role`, `target_origin`. *Ergänzt 24.12.2026, #43, für #48.*
- **MCP-073** `person_network` muss zwei optionale Filter anbieten, die ohne Angabe nichts ändern und
  in `query` stehen. Mit `roles` (nicht leere Liste; Werte wie `role` der anderen Tools, dazu
  `chancery`) zählen nur Annotationen mit einer dieser Rollen, für Gewicht, Kennzahlen, Rollenpaare
  und Belege; der Filter gilt vor dem Vorrang der LLM-Rollen (MCP-072). `entity_uuid` wählt die
  Regesten weiter in jeder Rolle aus. Mit `min_weight` (ganze Zahl ab 1, Standard 1) fallen Paare mit
  weniger gemeinsamen Regesten weg, bevor PageRank, `degree`, Louvain und `stats` berechnet werden.
  *Ergänzt 24.12.2026, #43, für #48.*

### Für alle Tools

- **MCP-052** Die Beschreibung jedes Tools muss auf Deutsch in höchstens 600 Zeichen sagen, was das
  Tool liefert und für welche Art von Frage es gedacht ist, und mindestens einen Beispielaufruf
  mit Parametern enthalten, eingeleitet mit „Beispiel:“: damit auch kleine Modelle das richtige
  Tool wählen.
- **MCP-053** Das JSON-Schema jedes Tools muss für jeden Parameter eine Beschreibung enthalten und
  für Parameter mit fester Werteliste (`heft`, `type`, `role`, `roles`, `source`, `group_by`) diese Liste
  als `enum`.

## 5a. Wikidata-MCP-Server (#44)

- **MCP-068** Der Wikidata-MCP-Server muss als eigener Dienst (Standard `http://127.0.0.1:8002/mcp/`) die
  Tools `search_wikidata` und `wikidata_profile` anbieten. Jedes Ergebnis muss ein Feld `source` mit
  `name: "Wikidata"`, `external: true`, Lizenz und Hinweis auf die externe Quelle enthalten.
- **MCP-069** Das Tool `search_wikidata` muss zu einem Namen Personen (`kind: person`) oder Orte
  (`kind: place`) mit `qid`, Beschreibung und Link liefern, bei Personen auch die Lebensdaten. Personen, die
  zwischen 1440 und 1493 gelebt haben, müssen vor Personen ohne Lebensdaten und vor allen anderen stehen.
- **MCP-070** Das Tool `wikidata_profile` muss zu einer `qid` die Angaben für den Steckbrief liefern.
  Zeitangaben dürfen nicht genauer sein als in Wikidata. Gibt es den Eintrag nicht, muss `profile` `null` sein.
- **MCP-071** Falls Wikidata nicht antwortet oder die Anfrage ablehnt, dann muss das Tool mit `isError: true`
  und dem Fehlercode `wikidata_unavailable` antworten (Format nach MCP-021).

## 6. Sicherheit

- **MCP-054** Der MCP-Server darf kein Tool anbieten, das vom Aufrufer übergebenes Cypher ausführt.
- **MCP-055** Der MCP-Server muss alle Tool-Parameter als Abfrageparameter an Neo4j übergeben, nie
  als Teil des Cypher-Texts (ein Aufruf mit `text: "') RETURN 1 //"` liefert ein normales Ergebnis
  ohne Fehler).
- **MCP-056** Der MCP-Server muss jede Datenbankabfrage als Lesetransaktion ausführen, sodass alle
  Tools mit einem Neo4j-Benutzer mit reinen Leserechten (#12) laufen.
- **MCP-057** Der MCP-Server muss Adresse, Benutzer und Passwort der Neo4j-Instanz aus
  Umgebungsvariablen lesen, und kein Passwort darf im Repository stehen.
- **MCP-058** Der MCP-Server muss standardmäßig nur auf `127.0.0.1` lauschen.

## 7. Tests

- **MCP-059** Die automatischen Tests des MCP-Servers (`pytest`) müssen gegen die lokale
  Neo4j-Instanz die geprüften Werte aus MCP-036 (Frage 1), MCP-045 und MCP-046 (Frage 2),
  MCP-047 (Frage 8) und MCP-051 (Frage 9) sowie für Frage 5 ein nicht leeres `summary` von
  `[RI XIII] H. 4 n. 41` nachweisen.
- **MCP-060** Falls Neo4j nicht erreichbar ist, dann müssen die Tests, die die Datenbank brauchen,
  als übersprungen gemeldet werden, nicht als fehlgeschlagen.

---

## 8. Offene Fragen

- ~~**Linkform:**~~ **Beantwortet.** Vor dem Merge an 2–3 Regesten im Browser prüfen, ob
  der Link aus `Regesta.url` auf das richtige Regest führt (MCP-009, #100). *Änderung 18.12.2026:*
  Die Links kommen aus der Datenbank und wurden im Browser geprüft (#100, PR #101).
- ~~**Teilbaum-Zahlen:**~~ **Beantwortet.** Die Zahlen zu Frage 9 und „Frankfurt (Hessen), Stadt“
  (460 Regesten) waren nur ohne bzw. bis zur zweiten Ebene geprüft. *Änderung 10.12.2026:* In
  beliebiger Tiefe ermittelt (Juni-Fassung `182ce5fc`): Heft 4, „Frankfurt (Hessen), Stadt“ 460
  Regesten mit `include_subentries: true`, 389 ohne Unterlemmata; die Tiefe über Ebene 2 hinaus
  ändert die Zahl nicht. Als Testwerte in `tests/test_fragen.py` ergänzt (MCP-031).
- **Belege bei Aggregaten (Abweichung von #27):** Vereinbart ist, dass `itinerary` und
  `count_regesta` nur Zahlen liefern, ohne Regesten. Belege holt das LLM mit `search_regesta` bzw.
  `regesta_by_entity` und denselben Filtern. Das Akzeptanzkriterium aus #27 („Ergebnisse mit
  `identifier` und Link“) gilt deshalb nur für `regesta_by_entity` und `co_recipients`. #27 ist
  entsprechend anzupassen.
- **Fehler an das LLM (Backend):** Teilweise gelöst. Die Antwort bricht nicht mehr ab, das LLM erhält bei
  `isError` aber nur „Der Tool-Aufruf ist fehlgeschlagen und liefert keinen Beleg.“, ohne Fehlercode und
  Hinweis aus `{"error": {...}}` (Stand 18.12.2026, `backend/src/backend/agent.py`). Damit das LLM einen
  Fehlaufruf korrigieren kann, sollte das Backend die Fehlermeldung des Tools weitergeben (Bereich Backend,
  nicht Teil dieser Anforderungen).
- **Neustadt / Wiener Neustadt (Fallstrick H):** Chmel und Hefte hängen an verschiedenen
  Ortsknoten. `itinerary` und `place` gleichen das nicht aus.
- **Frage 6 (Kanzleibeamte):** Kein Tool filtert Personen nach Amt im Registereintrag
  (`count_regesta` kennt kein `group_by: entity`). Offen bis zur Ergänzung (Rolle `relator`).
- ~~**Docker:**~~ **Erledigt.** Der MCP-Server läuft als Dienst `mcp` in `docker-compose.yml`, mit eigenem
  Datenbankbenutzer `mcp` (#12).

## 9. Reihenfolge

| Meilenstein | Tools |
|---|---|
| W1 | `search_regesta`, `get_regest`, `find_entity` |
| W2 (bis 11.12.2026) | `regesta_by_entity`, `itinerary`, `count_regesta`, `co_recipients` |

## 10. Ausblick (keine Anforderungen für W1/W2)

Diese Tools sind als Schema vorgemerkt und werden erst in W4 als Anforderungen ausgearbeitet:

| Tool | Parameter | Zweck |
|---|---|---|
| `legal_acts`, `person_network` | – | in W4 umgesetzt, siehe MCP-064 bis MCP-067, MCP-072 und MCP-073 (#43) |
| Wikidata-MCP-Server | – | in W4 umgesetzt, siehe MCP-068 bis MCP-071 (#44) |
