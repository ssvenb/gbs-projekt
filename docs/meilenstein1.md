# Meilenstein 1: Fragen, Fallstricke und Architektur – Regesta-Imperii-Chatbot

**Stand:** 25.11.2026

Ergebnisse der Gruppe 2 (Frankfurt am Main, RI XIII H. 4) zu Meilenstein 1. Die drei Aufgaben lagen bis #130 als einzelne Dateien unter `aufgaben/`.

- [Aufgabe 1: Testfragen und regionale Ergänzung](#aufgabe-1-testfragen-und-regionale-ergänzung): Modell erkunden, zehn Fragen einer Lehrkraft, Abbildung auf die MCP-Tools, Modell der LLM-Ergänzung
- [Aufgabe 2: Fallstricke des Modells](#aufgabe-2-fallstricke-des-modells): drei bekannte und 15 weitere Probleme der Datenbank mit Regeln für die Abfragen
- [Aufgabe 3: Systemarchitektur](#aufgabe-3-systemarchitektur): Entwurf der App (Frontend, Backend, LLM, MCP)

---

## Aufgabe 1: Testfragen und regionale Ergänzung
**Region:** Frankfurt am Main · **Heft:** RI XIII H. 4 – *Regesten Kaiser Friedrichs III. (1440–1493), Heft 4: Die Urkunden und Briefe aus dem Stadtarchiv Frankfurt am Main*, bearb. von Paul-Joachim Heinig (1986)

> **Datengrundlage:** Alle Angaben zum Schema und alle Zahlen stammen aus Abfragen gegen die vollständig importierte lokale Kopie von RI-alles (Neo4j im Docker-Container, 25.11.2026). Die Cypher-Abfragen der Fragen 1, 2, 5, 6, 8 und 9 sowie die Grundlagen der übrigen Fragen wurden dort ausgeführt; Abfragen auf die geplante Ergänzung (Fragen 3, 7, 10 und Teile von 4, 6) sind Entwürfe.
>
> **Nachtrag 19.12.2026:** Die Ergänzung liegt seit 16.12.2026 für ganz RI XIII vor (Vokabular v2, alle Angaben `unreviewed`). Umgesetzte Abfragen und Zahlen pro Heft stehen in [`db/abfragen_ergaenzung.md`](../db/abfragen_ergaenzung.md). Dieses Kapitel ist die einzige gültige Fassung von Aufgabe 1; die Fassung mit den Zahlen aus dem verworfenen Pilot zu Heft 4 (`ri13_h4_llm_annotationen/neu_Aufgabe1_…`) wurde mit #123 entfernt, ihre weiter gültigen Befunde stehen hier.

---

### Schritt 1: Das Modell erkunden

#### 1.1 Aufbau von RI-alles

RI-alles ist ein Text-als-Graph-Modell mit **Standoff-Annotationen**: Beziehungen zwischen Regesten, Entities und Textfeldern werden als eigene `Annotation`-Knoten modelliert. Deren Eigenschaft `type` sagt, was sie bedeuten. Es gibt nur drei Beziehungstypen: `PART_OF`, `HAS_ANNOTATION`, `REFERS_TO`.

```
// Gliederung
(:Collection:Regesta) -[:PART_OF]-> (:Volume) -[:PART_OF]-> (:Collection:Department)
(:Content:Text:<Feld>) -[:PART_OF]-> (:Collection:Regesta)

// Register: Entity kommt in Regest vor, mit Rolle
(:Entity) -[:HAS_ANNOTATION]-> (:Annotation {type:'ri:appearsIn', role, sourceType}) -[:REFERS_TO]-> (:Regesta)

// Normierter Ausstellungsort
(:Regesta) -[:HAS_ANNOTATION]-> (:Annotation {type:'ri:placeOfIssue', original}) -[:REFERS_TO]-> (:Entity:Place)

// Registerhierarchie (Untereinträge)
(:Entity) -[:HAS_ANNOTATION]-> (:Annotation {type:'ri:isSubOf'}) -[:REFERS_TO]-> (:Entity)

// Reihenfolge der Textfelder
(:Content) -[:HAS_ANNOTATION]-> (:Annotation:Next {type:'next'}) -[:REFERS_TO]-> (:Content)
```

**Knoten und Eigenschaften**

| Knoten | wichtige Eigenschaften | Bedeutung |
|---|---|---|
| `Collection:Regesta` | `identifier` („[RI XIII] H. 4 n. 21“), `regestennummernorm` („21“), `bandpk` (`13004000`), `date` (Originalangabe), `startDate`/`endDate` (ISO-Text), `origPlaceOfIssue`, `archivalHistory`, `exchangeIdentifier`, `laufendenummer`, `urn` | ein Regest |
| `Volume` | `label` („4“), `type` („volume“) | Heft/Band |
| `Collection:Department` | `label` („RI13“) | Abteilung der RI |
| `Entity` mit Unterlabel `Person`, `Place`, `Thing`, `Event` | `label` (vollständiger Registereintrag, Untereinträge mit „ // “), `uuid`, `pathLength`, `numberOfChilds` | Registereintrag |
| `Annotation` | `type`, `label`, `uuid`; bei `ri:appearsIn` zusätzlich `role`, `sourceType`, `regestaNumber`, `importKey`; bei `ri:placeOfIssue` zusätzlich `original` | Verbindung mit Bedeutung |
| `Content:Text:<Feld>` | `text` (HTML), `origText` | Textfeld: `Summary`, `Date`, `PlaceOfIssue`, `VersoNote`, `ArchivalHistory`, `OriginalDate`, `Footnotes` … |

Weitere `Annotation.type`-Werte sind Textauszeichnungen aus dem HTML (`a`, `em`, `sup`, `spaced`, `smallcaps` …). Für den Chatbot sind sie nicht relevant.

**Werte von `role` bei `ri:appearsIn`** (gesamt; häufigste): `nennung` (genannt), `empfaenger` (Empfänger), `austOrt` (Ausstellungsort laut Register), `zeuge`, `datOrt`, `p_tot`, `p_komment`, `notar`, `adressat`, `aussteller`.
`sourceType` ist bei einem Teil gesetzt (`U`, `H`, `Dep`); die genaue Bedeutung bitte bei den Betreuenden erfragen.

#### 1.2 Heft 4 im Modell

```cypher
MATCH (:Department {label:'RI13'})<-[:PART_OF]-(v:Volume {label:'4'})<-[:PART_OF]-(r:Regesta)
RETURN count(r);   // 1054
```
`Volume.label` allein ist nicht eindeutig (jede Abteilung hat ein Heft „4“), daher immer zusammen mit `Department` filtern. Gleichwertig: `r.bandpk = '13004000'`.

| Merkmal | Wert |
|---|---|
| Regesten | **1054**, 1440-02-22 bis 1493-06-03 |
| Rollen in Heft 4 | `nennung` (Personen 2274 / Orte 881 / Ereignisse 119 / Sachen 72), `empfaenger` (Orte 798 / Personen 789), `austOrt` (490), vereinzelt `p_tot`, `p_komment`. **Nicht** vorhanden: `zeuge`, `adressat`, `aussteller`, `notar` |
| `ri:placeOfIssue` | 1053 Regesten, davon **441 auf den Platzhalter-Ort „-“** (Original „[-]“, „o. O.“) |
| Ausstellungsorte | Wiener Neustadt 132 · Graz 110 · Wien 100 · Linz an der Donau 46 · **Frankfurt am Main 41** · Nürnberg 27 · Köln 23 · Andernach 22 · Augsburg 14 |
| Datum erschlossen („[…]“) | 483 · echte Spannen (`startDate ≠ endDate`): 41 |
| Chmel-Dubletten | 124 Regesten ↔ 136 Chmel-Regesten (Chmel: `bandpk = '13000000'`) |
| pro Jahrzehnt | 1440er 171 · 1450er 124 · 1460er 198 · **1470er 328** · 1480er 189 · 1490er 44 |

**Zwei Ortssysteme:** `ri:placeOfIssue` verweist auf normierte Orte („Frankfurt am Main“), die Register-Rolle `austOrt` auf Registereinträge („Frankfurt (Hessen), Stadt // AO“). Für Fragen nach dem Ausstellungsort nehmen wir `ri:placeOfIssue` (fast vollständig), für Empfänger und Nennungen das Register.

#### 1.3 Beispiel: H. 4 n. 21

| Bestandteil | Inhalt |
|---|---|
| `Regesta` | identifier „[RI XIII] H. 4 n. 21“, date „1442 Mai 30“, startDate = endDate „1442-05-30“ |
| `ri:placeOfIssue` | original „Frankfurt“ → Place „Frankfurt am Main“ |
| `ri:appearsIn` | `austOrt`: Frankfurt (Hessen), Stadt // AO · `empfaenger`: Frankfurt (Hessen), Stadt · `nennung`: Heinrich Leubing (Protonotar), Jakob Widerl (Registrator), Kg. Sigmund u. a. |
| `Summary` | Kg. F. quittiert Bürgermeistern, Schöffen und Rat der Stadt Frankfurt die Bezahlung der Stadtsteuer des Jahres 1437 … |
| `VersoNote` | KVr: *A. rel. m(a)g(ist)ri camere Heinric(us) Leubing doctor prothon(otarius).* – KVv: *Rta Jacobus Widerl* |
| `ArchivalHistory` | Org. im StadtA Frankfurt/M. … · Verweis auf Chmel n. 558 |

```cypher
// Regest mit allen Registereinträgen und Rollen
MATCH (r:Regesta {identifier:'[RI XIII] H. 4 n. 21'})<-[:REFERS_TO]-(a:Annotation {type:'ri:appearsIn'})
      <-[:HAS_ANNOTATION]-(e:Entity)
RETURN a.role, [l IN labels(e) WHERE l <> 'Entity'][0] AS art, e.label;
```

#### 1.4 Was dem Register fehlt (Ansatzpunkte für die Ergänzung)

Die Prüfung an Beispielregesten zeigt, dass das Register nur grob zwischen „Empfänger“ und „genannt“ unterscheidet:

| Regest | Inhalt | Register sagt | eigentlich |
|---|---|---|---|
| n. 110 | Bitte an den Rat, Johannes Snyder ein Gotteslehen zu geben | Snyder: `nennung`, Frankfurt: `empfaenger` | Snyder ist **Begünstigter** |
| n. 32 | Befehl an den Schultheißen Hermann von Hoch-Weisel, Katharina von Ingelheim zu schützen | Hoch-Weisel: `empfaenger`, Katharina: `nennung` | Katharina ist **Begünstigte**, Hoch-Weisel **Beauftragter** |
| n. 35 | Gebot, die Acht gegen Lüttich, Huy, St. Truiden, Maastricht, Tongern u. a. zu vollziehen | Städte: `nennung` | Städte sind **Betroffene** |
| n. 21 | Quittung; Kanzleivermerk mit Heinrich Leubing | Leubing: `nennung` | Leubing ist **Relator/Protonotar** der Urkunde |

Außerdem gibt es **keine Rechtsakte** (Quittung, Privileg, Befehl …) im Modell.

---

### Schritte 2–4: Zehn Fragen, Abbildung aufs Modell, Lücken

#### 2.1 Die MCP-Tools des Chatbots

Der Chatbot schreibt kein freies Cypher, sondern ruft feste Tools auf. Alle Tools filtern Chmel-Dubletten, schließen den Platzhalter-Ort „-“ aus und behandeln Datumsangaben nach den Regeln aus Aufgabe 2. Jedes Ergebnis enthält `identifier` und `urn` als Beleg.

| Tool | Parameter | Zweck |
|---|---|---|
| `search_regesta` | `text?`, `heft?` (z. B. „RI XIII H. 4“), `date_from?`, `date_to?`, `place?` | Regesten filtern |
| `get_regest` | `identifier` | ein Regest mit Feldern, Ort und allen Registereinträgen samt Rollen |
| `find_entity` | `name`, `type?` (`Person`/`Place`/`Thing`/`Event`) | Registereintrag suchen (Volltext auf `Entity.label`), Kandidaten zur Auswahl |
| `regesta_by_entity` | `entity_uuid`, `role?`, `heft?`, `source?` | Regesten zu einer Entity, optional nach Rolle |
| `itinerary` | `heft?`, `date_from?`, `date_to?` | Ausstellungsorte (`ri:placeOfIssue`) mit Anzahl |
| `count_regesta` | `group_by` (`year`/`decade`/`place`/`role`), Filter | Zählungen |
| `co_recipients` | `entity_uuid`, `heft?` | weitere Empfänger derselben Regesten |
| `legal_acts` *(Ergänzung)* | `act?`, `heft?`, `date_from?`, `date_to?`, `source?` | Regesten mit bestimmtem Rechtsakt |

#### 2.2 Übersicht

| # | Frage der Lehrkraft | Knoten, Annotationen, Rollen | Tool(s) | Status |
|---|---|---|---|---|
| 1 | Welche Urkunden stellte Friedrich III. 1442 in Frankfurt aus? | Regesta, Volume, `ri:placeOfIssue` → Place | `search_regesta` | Basis |
| 2 | Von wo aus schrieb Friedrich an Frankfurt? | Regesta, Volume, `ri:placeOfIssue` → Place | `itinerary` | Basis |
| 3 | Welche Privilegien bestätigte oder verlieh Friedrich der Stadt? | Regesta + **LegalAct** | `legal_acts` | **Ergänzung** |
| 4 | Welche Steuern zahlte Frankfurt an den König? | Regesta, `Summary`; + **LegalAct** `receipt` | `search_regesta`, `legal_acts` | Basis, genauer mit Ergänzung |
| 5 | Was regelte der Frankfurter Landfrieden von 1442? | Regesta n. 41, `Summary`, `ri:appearsIn` | `get_regest` | Basis |
| 6 | Welche Kanzleibeamten wirkten an den Frankfurter Urkunden mit? | Person, `ri:appearsIn {role:'nennung'}`; + **Rolle `relator`** | `regesta_by_entity` | Basis, genauer mit Ergänzung |
| 7 | Welche Befehle erteilte der König dem Rat, und gegen wen richteten sie sich? | Regesta + **LegalAct** + **Rolle `affected`** | `legal_acts`, `regesta_by_entity` | **Ergänzung** |
| 8 | Wie entwickelte sich der Kontakt über die Jahrzehnte? | Regesta (`startDate`/`endDate`), Volume | `count_regesta(decade)` | Basis |
| 9 | Welche anderen Städte und Herren wurden zusammen mit Frankfurt angeschrieben? | Place/Person, `ri:appearsIn {role:'empfaenger'}` | `find_entity`, `co_recipients` | Basis |
| 10 | Welche einzelnen Personen begünstigte der König in Frankfurt? | Person + **Rolle `beneficiary`** + LegalAct | `regesta_by_entity(role:'beneficiary')` | **Ergänzung** |

**Bilanz:** 5 Fragen gehen mit dem Basismodell (1, 2, 5, 8, 9), 2 werden mit der Ergänzung genauer (4, 6), 3 brauchen sie (3, 7, 10).

#### 2.3 Die Fragen im Einzelnen

##### Frage 1: Welche Urkunden stellte Friedrich III. 1442 in Frankfurt aus?
- **Modell:** Regesta → Volume „4“ → Department „RI13“; `ri:placeOfIssue` → Place „Frankfurt am Main“; Datum
- **Tool:** `search_regesta(place:"Frankfurt am Main", heft:"RI XIII H. 4", date_from:"1442-01-01", date_to:"1442-12-31")`
- **Cypher:**
  ```cypher
  MATCH (:Department {label:'RI13'})<-[:PART_OF]-(:Volume {label:'4'})<-[:PART_OF]-(r:Regesta)
        -[:HAS_ANNOTATION]->(a:Annotation {type:'ri:placeOfIssue'})-[:REFERS_TO]->(:Place {label:'Frankfurt am Main'})
  WHERE r.startDate <= '1442-12-31' AND r.endDate >= '1442-01-01'
  MATCH (r)<-[:PART_OF]-(s:Summary)
  RETURN r.identifier, r.date, a.original AS ortImOriginal,
         apoc.text.regreplace(s.text, '<[^>]+>', '') AS text
  ORDER BY r.startDate;
  ```
- **Ergebnis (geprüft):** **19 Regesten** (30. Mai – 14. August 1442), davon 2 mit erschlossenem Ort („[Frankfurt]“). Darunter n. 21 (Quittung Stadtsteuer 1437), n. 31 (Bestätigung der beiden Messen und der Privilegien), n. 32 (Schutzbefehl), n. 35 (Gebot zum Achtvollzug), n. 41 (Landfrieden).
- **Variante:** Über alle Jahre: 1442: 19 · 1474: 2 · 1485: 3 · **1486: 17** (Aufenthalt zur Königswahl Maximilians).

##### Frage 2: Von wo aus schrieb Friedrich an Frankfurt?
- **Modell:** Regesta, Volume, `ri:placeOfIssue` → Place
- **Tool:** `itinerary(heft:"RI XIII H. 4")`
- **Cypher:**
  ```cypher
  MATCH (:Department {label:'RI13'})<-[:PART_OF]-(:Volume {label:'4'})<-[:PART_OF]-(r:Regesta)
        -[:HAS_ANNOTATION]->(a:Annotation {type:'ri:placeOfIssue'})-[:REFERS_TO]->(p:Place)
  RETURN CASE p.label WHEN '-' THEN '[ohne Ort]' ELSE p.label END AS ort,
         count(DISTINCT r) AS anzahl,
         count(DISTINCT CASE WHEN a.original STARTS WITH '[' AND p.label <> '-' THEN r END) AS erschlossen,
         min(r.startDate) AS von, max(r.endDate) AS bis
  ORDER BY anzahl DESC;
  ```
- **Ergebnis (geprüft):** ohne Ort 441 · Wiener Neustadt 132 · Graz 110 · Wien 100 · Linz an der Donau 46 · Frankfurt am Main 41 · Nürnberg 27 · Köln 23 · Andernach 22 · Augsburg 14
- **Fallstrick:** Der Platzhalter-Ort „-“ darf nicht als Ort ausgegeben werden. Die Antwort nennt die Lücke (42 %) ausdrücklich.

##### Frage 3: Welche Privilegien bestätigte oder verlieh Friedrich der Stadt? *(Ergänzung)*
- **Basismodell:** nur Volltext auf `Summary` („bestätigt“, „Privileg“). Das ist unzuverlässig, weil „bestätigt“ auch bei Belehnungen u. a. steht.
- **Mit Ergänzung:** `(:Regesta)-[:HAS_ANNOTATION]->(:Annotation {type:'ri:legalAct', act:'privilege_confirmation' | 'privilege_grant'})` (Modell in 5.2)
- **Tool:** `legal_acts(act:["privilege_confirmation","privilege_grant"], heft:"RI XIII H. 4")`
- **Cypher:**
  ```cypher
  MATCH (:Department {label:'RI13'})<-[:PART_OF]-(:Volume {label:'4'})<-[:PART_OF]-(r:Regesta)
        -[:HAS_ANNOTATION]->(a:Annotation {type:'ri:legalAct'})
  WHERE a.act IN ['privilege_confirmation','privilege_grant']
  RETURN r.identifier, r.date, a.act, a.object, a.source, a.status
  ORDER BY r.startDate;
  ```
- **Erwartung:** u. a. n. 31 (15. Juli 1442: Bestätigung der beiden Frankfurter Messen und aller Privilegien der Vorgänger)
- **Ergebnis (Ergänzung v2, ungeprüft):** 49 Regesten in Heft 4, davon 19 mit Frankfurt als Empfänger (Details in [`db/abfragen_ergaenzung.md`](../db/abfragen_ergaenzung.md))
- **Hinweis:** Steht die Stadt schon als `empfaenger` im Register, setzt das LLM die Rolle `beneficiary` nicht immer zusätzlich (im Pilot z. B. n. 31, 37). „Der Stadt verliehen“ lässt sich deshalb nur über beide Rollen abfragen; dabei kommen auch Regesten dazu, in denen Frankfurt nur Empfänger des Schreibens ist und ein anderer begünstigt wird.

##### Frage 4: Welche Steuern zahlte Frankfurt an den König? *(Basis, genauer mit Ergänzung)*
- **Basismodell:** Volltext auf das Verb am Anfang des Regests: **68 Regesten** mit „quittiert“ in Heft 4. Frankfurt ist dort meist `empfaenger`.
- **Cypher:**
  ```cypher
  MATCH (:Department {label:'RI13'})<-[:PART_OF]-(:Volume {label:'4'})<-[:PART_OF]-(r:Regesta)<-[:PART_OF]-(s:Summary)
  WITH r, apoc.text.regreplace(s.text,'<[^>]+>','') AS t
  WHERE t =~ '^(Kg\\.|K\\.) F\\. quittiert.*'
  RETURN r.identifier, r.date, left(t, 200) AS text ORDER BY r.startDate;
  ```
- **Erwartung:** n. 21 (Stadtsteuer 1437, ausgestellt 1442), n. 101 (Stadtsteuer 1446, „[1446 etwa Juli 30]“, ohne Ort)
- **Mit Ergänzung:** `ri:legalAct {act:'receipt', object:'Stadtsteuer', year_ref:1437}`, damit Steuerjahr und Ausstellungsjahr getrennt abfragbar sind.

##### Frage 5: Was regelte der Frankfurter Landfrieden von 1442?
- **Modell:** einzelnes Regest; `Summary`, `Footnotes`; Registereinträge über `ri:appearsIn`
- **Tool:** `get_regest("[RI XIII] H. 4 n. 41")`
- **Cypher:**
  ```cypher
  MATCH (r:Regesta {identifier:'[RI XIII] H. 4 n. 41'})<-[:PART_OF]-(c:Content)
  RETURN [l IN labels(c) WHERE NOT l IN ['Content','Text']][0] AS feld,
         apoc.text.regreplace(c.text,'<[^>]+>','') AS text;
  ```
- **Antwort:** Zusammenfassung des langen Regesttextes (Schutz der Bauern während der Ernte, von Geistlichen, Pilgern, Kaufleuten, Fuhrleuten, Kirchen; Verbot unrechtmäßiger Pfändung …) mit Verweis auf n. 41
- **Zweck im Testsatz:** prüft, ob der Chatbot lange Texte korrekt zusammenfasst, ohne etwas zu erfinden.

##### Frage 6: Welche Kanzleibeamten wirkten an den Frankfurter Urkunden mit? *(Basis, genauer mit Ergänzung)*
- **Basismodell:** Personen mit `nennung`, deren Registereintrag ein Kanzleiamt nennt
- **Tool:** `regesta_by_entity` / `count_regesta(group_by:'entity')` mit Filter auf das Amt
- **Cypher:**
  ```cypher
  MATCH (:Department {label:'RI13'})<-[:PART_OF]-(:Volume {label:'4'})<-[:PART_OF]-(r:Regesta)
        <-[:REFERS_TO]-(a:Annotation {type:'ri:appearsIn'})<-[:HAS_ANNOTATION]-(e:Person)
  WHERE e.label =~ '(?i).*(kanzlei|protonotar|kammermeister|registrator|sekretär).*'
  RETURN e.label, count(DISTINCT r) AS anzahl ORDER BY anzahl DESC LIMIT 15;
  ```
- **Ergebnis (geprüft, Auszug):** Ulrich Weltzli (Kanzleischreiber, später Kanzler) 25 · Jakob Widerl (Sekretär/Registrator) 19 · Johann Ungnad (Kammermeister) 12 · Peter Gamp (Notar) 11 · Lukas Snitzer (Registrator) 11 …
- **Grenze:** Der Filter trifft auch Fürsten mit Kanzleramt im Eintrag (z. B. den Mainzer Erzbischof als Erzkanzler, 39). Ob jemand die Urkunde **bearbeitet** hat (Kanzleivermerk) oder nur im Text vorkommt, sagt `nennung` nicht.
- **Mit Ergänzung:** Rolle `relator` bzw. `registrator` aus dem Kanzleivermerk in `VersoNote` (515 Regesten), verknüpft mit den vorhandenen Register-Personen.

##### Frage 7: Welche Befehle erteilte der König dem Rat, und gegen wen richteten sie sich? *(Ergänzung)*
- **Basismodell:** Verben „befiehlt“ (118), „gebietet“ (98), „lädt“ (78), „fordert“ (42), „verbietet“ (16). Die Betroffenen stehen nur als `nennung` im Register.
- **Mit Ergänzung:** `ri:legalAct {act:'mandate' | 'summons' | 'ban_enforcement' | 'prohibition'}` + `ri:appearsIn {role:'affected'}`
- **Tool:** `legal_acts(act:[…], heft:"RI XIII H. 4")`, danach `regesta_by_entity(role:'affected')`
- **Cypher:**
  ```cypher
  MATCH (:Department {label:'RI13'})<-[:PART_OF]-(:Volume {label:'4'})<-[:PART_OF]-(r:Regesta)
        -[:HAS_ANNOTATION]->(la:Annotation {type:'ri:legalAct'})
  WHERE la.act IN ['mandate','summons','ban_enforcement','prohibition']
  OPTIONAL MATCH (r)<-[:REFERS_TO]-(:Annotation {type:'ri:appearsIn', role:'affected'})<-[:HAS_ANNOTATION]-(e:Entity)
  RETURN la.act, r.identifier, r.date, la.object, collect(e.label) AS betroffen, la.source
  ORDER BY r.startDate;
  ```
- **Erwartung:** n. 35 (Vollzug der von Kg. Sigmund verhängten Acht gegen Lüttich, Huy, St. Truiden, Maastricht, Tongern u. a.), n. 107 (Konrad von Steeg nicht von der Münze verdrängen lassen; 14. Dezember 1446, Graz)
- **Ergebnis (Ergänzung v2, ungeprüft):** 623 Regesten in Heft 4, davon 221 mit Frankfurt als Empfänger; 475 der 623 nennen Betroffene (`affected`). Bei n. 35 fehlen die Betroffenen (Details in [`db/abfragen_ergaenzung.md`](../db/abfragen_ergaenzung.md)).
- **Fallstrick:** Frankfurt kann selbst `affected` sein (im Pilot z. B. die Ladung der Stadt durch den Fiskal, n. 842). Die Antwort muss „Befehl an den Rat“ und „Maßnahme gegen den Rat“ trennen.

##### Frage 8: Wie entwickelte sich der Kontakt über die Jahrzehnte?
- **Modell:** Regesta (`startDate`/`endDate`), Volume
- **Tool:** `count_regesta(group_by:"decade", heft:"RI XIII H. 4")`
- **Cypher:**
  ```cypher
  MATCH (:Department {label:'RI13'})<-[:PART_OF]-(:Volume {label:'4'})<-[:PART_OF]-(r:Regesta)
  WITH r, toInteger(left(r.startDate,3))*10 AS a, toInteger(left(r.endDate,3))*10 AS b
  RETURN CASE WHEN a = b THEN toString(a) + 'er' ELSE 'unsicher ' + a + '–' + b END AS jahrzehnt,
         count(*) AS anzahl
  ORDER BY jahrzehnt;
  ```
- **Ergebnis (geprüft):** 1440er 171 · 1450er 124 · 1460er 198 · **1470er 328** · 1480er 189 · 1490er 44
- **Fallstrick:** „[Vor 1442 April 7]“ ist als `startDate = endDate = 1442-04-07` gespeichert, das „vor“ steht nur noch in `date` (siehe Aufgabe 2).

##### Frage 9: Welche anderen Städte und Herren wurden zusammen mit Frankfurt angeschrieben?
- **Modell:** Entity (Place/Person), `ri:appearsIn {role:'empfaenger'}`, Volume
- **Tool:** `find_entity("Frankfurt", type:"Place")` → Kandidat „Frankfurt (Hessen), Stadt“ → `co_recipients(entity_uuid, heft:"RI XIII H. 4")`
- **Cypher:**
  ```cypher
  MATCH (f:Place {label:'Frankfurt (Hessen), Stadt'})-[:HAS_ANNOTATION]->(:Annotation {type:'ri:appearsIn', role:'empfaenger'})
        -[:REFERS_TO]->(r:Regesta)-[:PART_OF]->(:Volume {label:'4'})-[:PART_OF]->(:Department {label:'RI13'})
  MATCH (r)<-[:REFERS_TO]-(:Annotation {type:'ri:appearsIn', role:'empfaenger'})<-[:HAS_ANNOTATION]-(o:Entity)
  WHERE o <> f
  RETURN o.label AS mitEmpfaenger, count(DISTINCT r) AS gemeinsam
  ORDER BY gemeinsam DESC LIMIT 15;
  ```
- **Ergebnis (geprüft, pro Registereintrag, Juni-Fassung `182ce5fc` von `RI_alles.csv`):** Eppstein // Herren von Eppstein-Königstein // Eberhard III. 8 · Worms 7 · je 6: Eppstein // Herren von Eppstein-Münzenberg // Gottfried VIII., Friedberg, Gelnhausen, Isenburg // Herren bzw. Grafen von Isenburg-Büdingen // Diether I., Mainz // Erzbischof und Kurfürst // Dietrich (Schenk von Erbach), Speyer, Wetzlar · je 5: Köln, Stadt Mainz
  > **Änderung 10.12.2026:** Bisher stand hier „Herren von Eppstein 8 · Grafen von Isenburg 8 · Erzbischof von Mainz 8 · Worms 7“ (danach Wetzlar 6 · Friedberg 6 · Speyer 6 · Gelnhausen 6 · Köln 5 · Stadt Mainz 5). Die ersten drei Werte entstanden durch Zusammenfassen der Mit-Empfänger auf Registerebene 2 (Familie bzw. Amt, z. B. „Mainz // Erzbischof und Kurfürst“). Die Cypher-Abfrage oben und das Tool `co_recipients` (MCP-051) zählen dagegen pro Registereintrag; neue Werte siehe oben. Entscheidung des Teams: Die Prüfwerte werden angepasst, das Tool bleibt unverändert (keine Gruppierung nach Registerebene 2).
- **Fallstrick:** „Frankfurt“ gibt es als Registereintrag mit vielen Untereinträgen („// AO“, „// Kirchen und Klöster // Bartholomäusstift“ …) und zusätzlich als normierten Ort „Frankfurt am Main“. `find_entity` muss die Kandidaten zur Auswahl anbieten.

##### Frage 10: Welche einzelnen Personen begünstigte der König in Frankfurt? *(Ergänzung)*
- **Basismodell:** Begünstigte stehen nur als `nennung` im Register und sind nicht von anderen Erwähnten zu unterscheiden (siehe 1.4).
- **Mit Ergänzung:** `ri:appearsIn {role:'beneficiary', source:'llm'}` auf die vorhandenen Register-Personen, dazu `ri:legalAct`
- **Tool:** `regesta_by_entity(role:"beneficiary", heft:"RI XIII H. 4")`
- **Cypher:**
  ```cypher
  MATCH (:Department {label:'RI13'})<-[:PART_OF]-(:Volume {label:'4'})<-[:PART_OF]-(r:Regesta)
        <-[:REFERS_TO]-(b:Annotation {type:'ri:appearsIn', role:'beneficiary'})<-[:HAS_ANNOTATION]-(e:Person)
  OPTIONAL MATCH (r)-[:HAS_ANNOTATION]->(la:Annotation {type:'ri:legalAct'})
  RETURN e.label, la.act, la.object, r.identifier, r.date, b.source, b.status
  ORDER BY r.startDate;
  ```
- **Erwartung:** Johannes Snyder (n. 110, Bitte um ein Gotteslehen) · Katharina von Ingelheim (n. 32, Schutz) · Konrad von Steeg (n. 107, Frankfurter Münze)
- **Ergebnis (Ergänzung v2, ungeprüft):** 160 Personen als `beneficiary` in 190 Regesten von Heft 4; bei n. 32 und n. 107 fehlt die Rolle (Details in [`db/abfragen_ergaenzung.md`](../db/abfragen_ergaenzung.md)).
- **Fallstrick:** Das Register führt auch Fürsten und Herrscher als `Person` (im Pilot z. B. Erzbischof Adolf von Mainz, Kg. Maximilian). Für „einzelne Personen“ im Sinne von Bürgern und Dienern müssen sie herausgefiltert oder in der Antwort getrennt werden.

---

### Schritt 5: Die regionale Ergänzung

#### 5.1 Was wir per LLM extrahieren

Wir ergänzen das Register dort, wo es nur `nennung` oder `empfaenger` kennt, und fügen Rechtsakte hinzu. **Neue Entities legen wir nur an, wenn eine Person nicht im Register steht.** In der Regel verknüpfen wir die vorhandenen Register-Entities des jeweiligen Regests.

**A) Zusätzliche Rollen** für `ri:appearsIn`

| `role` (neu) | Bedeutung | verfeinert | Beispiel Heft 4 |
|---|---|---|---|
| `beneficiary` | Begünstigter (≠ Empfänger) | `nennung` | Johannes Snyder (n. 110), Katharina von Ingelheim (n. 32) |
| `commissioned` | mit dem Vollzug beauftragt | `empfaenger` | Schultheiß Hermann von Hoch-Weisel (n. 32) |
| `affected` | gegen wen sich die Maßnahme richtet | `nennung` | Lüttich, Huy, St. Truiden, Maastricht, Tongern (n. 35) |
| `petitioner` | auf wessen Bitte gehandelt wird | `nennung` | Bürgermeister und Rat (Bestätigungen „auf Ersuchen“) |
| `payer` | Zahlender | `empfaenger` | Stadt Frankfurt (n. 21) |
| `relator` / `registrator` | Kanzleivermerk: Relator bzw. Registrator | `nennung` | Heinrich Leubing / Jakob Widerl (n. 21) |

Die Register-Rolle bleibt erhalten. Die neue Annotation kommt hinzu, sodass für dieselbe Person z. B. `nennung` (Register) und `beneficiary` (LLM) nebeneinander stehen.

**B) Rechtsakte** (kontrolliertes Vokabular, aus den häufigsten Verben am Anfang der Regesten in Heft 4 abgeleitet)

| `act` | deutsch | Signal im Regest (Anzahl) | Zusatzfelder |
|---|---|---|---|
| `communication` | Mitteilung | „teilt … mit“ (178) | — |
| `mandate` | Befehl/Gebot | „befiehlt“ (118), „gebietet“ (98), „fordert“ (42) | `object` |
| `summons` | Ladung | „lädt“ (78) | `object` |
| `receipt` | Quittung | „quittiert“ (68) | `object`, `year_ref`, `amount` |
| `privilege_confirmation` | Privilegienbestätigung | „bestätigt“ (26) | `object` |
| `privilege_grant` | Privilegienverleihung | „erteilt … Privileg“ | `object` |
| `credential` | Beglaubigung eines Gesandten | „beglaubigt“ (22) | — |
| `request` | Bitte / Erste Bitte | „ersucht“ (21), „bittet“ (14) | `object` |
| `commission` | Auftrag | „beauftragt“ (18) | `object` |
| `prohibition` | Verbot | „verbietet“ (16) | `object` |
| `appointment` | Ernennung | „ernennt“ (13) | `object` |
| `ban_enforcement` | Acht/Aberacht | „Acht“ | — |
| `public_peace` | Landfrieden | „Landfrieden“ | — |
| `other` | sonstiges | — | `label` |

Das umgesetzte Vokabular weicht davon ab: v2 hat 23 Rechtsakte (u. a. zusätzlich `enfeoffment`, `consent`, `ban_release`, `treaty`, `judgment`), `other` trägt `object` statt `label`. Maßgeblich ist [`extraction/VOKABULAR.md`](../extraction/VOKABULAR.md).

#### 5.2 So sieht es im Modell aus

Wir verwenden **dieselben Muster wie RI-alles**, also Annotation-Knoten mit `type`. Damit funktionieren alle Abfragen auf Register und Ergänzung gleich.

```cypher
// Rolle: Johannes Snyder (vorhandener Registereintrag) ist Begünstigter in n. 110
MATCH (r:Regesta {identifier:'[RI XIII] H. 4 n. 110'})
MATCH (e:Person {label:'Snyder, Johannes, Sohn des Wigands'})
CREATE (e)-[:HAS_ANNOTATION]->(:Annotation {
  uuid: randomUUID(), type: 'ri:appearsIn', label: 'ri:appearsIn', role: 'beneficiary',
  evidence: 'dem Johannes, Sohn des Frankfurter Bürgers Wigand Snyder',
  source: 'llm', model: '<Modell + Version>', prompt_version: 'v1',
  confidence: 0.88, status: 'unreviewed', created: datetime()
})-[:REFERS_TO]->(r);

// Rechtsakt: Bitte um ein Gotteslehen (Richtung wie bei ri:placeOfIssue)
MATCH (r:Regesta {identifier:'[RI XIII] H. 4 n. 110'})<-[:PART_OF]-(s:Summary)
CREATE (r)-[:HAS_ANNOTATION]->(la:Annotation {
  uuid: randomUUID(), type: 'ri:legalAct', label: 'ri:legalAct', act: 'request',
  object: 'erstes freiwerdendes Gotteslehen in Frankfurt',
  evidence: 'das erste freiwerdende Gotteslehen in ihrer Stadt zu verleihen',
  source: 'llm', model: '<Modell + Version>', prompt_version: 'v1',
  confidence: 0.91, status: 'unreviewed', created: datetime()
})-[:REFERS_TO]->(s);   // verweist auf das Textfeld mit der Belegstelle
```

**Wo die Daten liegen:** RI-alles auf jlu-buster ist schreibgeschützt. Wir schreiben die Ergänzung in **unsere eigene Neo4j-Instanz** (für die Entwicklung die lokale Vollkopie im Docker-Container). Verknüpft wird über `uuid` von Regest und Entity, die in beiden Datenbanken gleich sind.

#### 5.3 Herkunftskennzeichnung

| `source` | Bedeutung | erkennbar an / Pflichtfelder |
|---|---|---|
| `register` | aus dem RI-Register (bestehende Annotationen in RI-alles) | alle `ri:appearsIn` ohne `source`-Eigenschaft (sie haben `importKey`) |
| `llm` | vom Sprachmodell aus `Summary` oder `VersoNote` erschlossen | `model`, `prompt_version`, `created`, `confidence`, `evidence` |
| `manual` | von uns von Hand angelegt oder korrigiert | `reviewed_by`, `reviewed_at`, ggf. `note` |

So filtert ein Tool nach Herkunft:
```cypher
WHERE coalesce(a.source, 'register') IN $erlaubteQuellen
```

Zusätzlich `status` bei `llm`: `unreviewed` → `verified` (bestätigt, `reviewed_by` gesetzt) oder `rejected` (bleibt für die Evaluation gespeichert, wird nicht ausgegeben). Wird eine LLM-Annotation inhaltlich korrigiert, entsteht eine neue mit `source: 'manual'`, und die alte wird `rejected`.

Für Annotationen aus den formelhaften Kanzleivermerken, die per regulärem Ausdruck statt LLM gewonnen werden, setzen wir zusätzlich `method: 'rule'`.

**Im Chatbot sichtbar:** Jede Aussage nennt ihre Grundlage, z. B. „laut Register: genannt“ bzw. „vom Sprachmodell erschlossen: Begünstigter (ungeprüft)“. Über den Tool-Parameter `source` kann die Lehrkraft LLM-Annotationen ausblenden.

#### 5.4 Extraktions-Pipeline (offline, einmalig für Heft 4)

> Geplant für Heft 4, umgesetzt für ganz RI XIII; Ablauf, Prüfung und Import beschreibt [`extraction/README.md`](../extraction/README.md).

1. **Daten holen:** alle 1054 Regesten mit `Summary`, `VersoNote` und **ihren Register-Entities samt Rollen** (HTML entfernt, nach `laufendenummer` sortiert).
2. **Kontext:** Bei den 22 „desgleichen“-Regesten das vorhergehende Regest mitgeben.
3. **Kanzleivermerke per Regel:** Formeln wie „A. rel.“, „Rta“, Ämter wie „prothon.“, „vicecanc.“ per regulärem Ausdruck; Namen gegen die bereits als `nennung` verknüpften Personen abgleichen.
4. **LLM-Aufruf pro Regest:** Prompt mit Regesttext, Liste der Register-Entities (Label + uuid) und Vokabular aus 5.1. Das LLM ordnet **nur vorhandenen Entities** neue Rollen zu und gibt Rechtsakte als JSON zurück, jeweils mit wörtlicher Belegstelle.
5. **Automatische Prüfung:** `evidence` muss wörtlich im bereinigten Text vorkommen; `role`/`act` nur aus dem Vokabular; `entity_uuid` muss zu diesem Regest gehören.
6. **Stichprobe von Hand:** ca. 50 Regesten als Goldstandard annotieren, Präzision und Trefferquote pro Rolle und Rechtsakt messen. Die Zahlen gehören in die Abgabe.
7. **Import** mit `source: 'llm'`, `status: 'unreviewed'`.

Beispiel einer LLM-Ausgabe für n. 110:

```json
{
  "regest": "[RI XIII] H. 4 n. 110",
  "legal_acts": [
    {"act": "request", "object": "erstes freiwerdendes Gotteslehen in Frankfurt",
     "evidence": "das erste freiwerdende Gotteslehen in ihrer Stadt zu verleihen", "confidence": 0.91}
  ],
  "roles": [
    {"entity_uuid": "<uuid von 'Snyder, Johannes, Sohn des Wigands'>", "role": "beneficiary",
     "evidence": "dem Johannes, Sohn des Frankfurter Bürgers Wigand Snyder", "confidence": 0.88}
  ]
}
```

---

### Befunde für Aufgabe 2 (Fallstricke)

Bei der Erkundung schon gefunden; ausgearbeitet in [Aufgabe 2](#aufgabe-2-fallstricke-des-modells). Die Zahlen zu den Chmel-Dubletten sind dort nach dem Import korrigiert ([Ergebnis der Nachprüfung](#ergebnis-der-nachprüfung-nach-abschluss-des-imports)).

- **Chmel-Dubletten:** erkennbar über `<link riregesten:…>` in `archivalHistory`, das auf die `exchangeIdentifier` des Chmel-Regests zeigt. 124 Regesten aus Heft 4 ↔ 136 Chmel-Regesten (z. B. n. 21 = Chmel n. 558).
  ```cypher
  MATCH (h:Regesta {bandpk:'13004000'}) WHERE h.archivalHistory CONTAINS 'riregesten:'
  WITH h, [x IN split(h.archivalHistory,'riregesten:')[1..] | split(split(x,'>')[0],' ')[0]] AS ziele
  UNWIND ziele AS z
  MATCH (c:Regesta {exchangeIdentifier: z}) WHERE c.bandpk IN ['13000000','13000001']
  RETURN h.identifier, c.identifier;
  ```
- **Datumsangaben:** 483 erschlossen, 41 echte Spannen. „[Vor 1440 November 7]“ ist als ein einzelner Tag gespeichert; unpräzise Angaben wie „[Vor 1442 Herbst]“ werden zum ganzen Jahr.
- **Ausstellungsorte:** 441 Regesten zeigen per `ri:placeOfIssue` auf den **Platzhalter-Ort „-“**. Erschlossene Orte sind nur an `original` („[Frankfurt]“) erkennbar. Register-`austOrt` und `ri:placeOfIssue` sind zwei verschiedene Ortssysteme; bei n. 32 nennt das Register zwei `austOrt` (Köln und Frankfurt).
- **„desgleichen“-Regesten:** nur zusammen mit dem Vorgänger verständlich.
- **`sourceType`** (Werte `U`, `H`, `Dep`, `F`, `D`) kommt in RI-alles nur bei RI VI vor. Bei allen 5.467 `ri:appearsIn`-Annotationen von Heft 4 ist es leer. Aus einem fehlenden Wert darf der Chatbot nichts schließen.
- **Doppelte Registerverknüpfungen:** Bei 44 Regesten (ab n. 428, gehäuft ab n. 997) ist dasselbe Entity zweimal mit derselben Rolle verknüpft. Abfragen verwenden deshalb `count(DISTINCT r)` bzw. `DISTINCT e` (#10).
- **Kanzleivermerke ohne Namen:** ab etwa 1470 meist nur „A.m.p.d.i.“. Eine Frage nach dem Bearbeiter lässt sich dann nicht beantworten, und der Chatbot muss das sagen.

---

## Aufgabe 2: Fallstricke des Modells

Unser Bestand: **RI XIII H. 4** (Frankfurt am Main), 1.054 Regesten, Filter
`r.identifier STARTS WITH '[RI XIII] H. 4 '`.
Stand der Messung: 25.11.2026, lokale Neo4j-Datenbank aus `docker-compose.yml`.

> **Stand:** Der Import ist abgeschlossen. Alle Zahlen sind in der fertigen Datenbank gemessen
> bzw. nachgeprüft. Wo die fertige Datenbank von der ersten Einschätzung abwich, steht das dabei.

---

### Teil 1: Die drei bekannten Probleme

Die Spalte „betroffene Fragen“ ist nach Fragetyp gefüllt, weil unsere zehn Fragen hier noch nicht
eingetragen sind.

#### 1. Doppelte Regesten (Chmel und Hefte)

**Befund**
- 100 unserer Regesten nennen im `Reg.:`-Teil von `archivalHistory` ein Chmel-Regest als Link
  (`riregesten:<exchangeIdentifier>`). Alle 100 Links lassen sich auflösen und führen auf
  94 verschiedene Chmel-Regesten.
- „Gleiches Datum + gleicher Ort“ taugt nicht als Erkennung: 136 unserer Regesten haben ein
  Chmel-Regest vom selben Tag und Ort, 122 davon ohne Verweis. In der Stichprobe waren das
  durchweg andere Urkunden.
- Umgekehrt weicht bei 18 der 100 Links das Datum ab (H. 4 n. 22 „Mai 31“, Chmel n. 558 „Mai 30“),
  und auch der normalisierte Ort stimmt nur bei 71 der 100 überein (Chmel: „Neustadt“,
  Heft: „Wiener Neustadt“).
- 25 weitere Regesten erwähnen Chmel nur außerhalb des `Reg.:`-Teils. Das ist ein Querverweis,
  keine Dublette.
- Im `Reg.:`-Teil verweisen außerdem 27 Regesten auf H. 3, vier auf H. 1 und zwei auf H. 2.
- Im Graphen sind die Links als Annotation abfragbar:
  `(:ArchivalHistory)-[:HAS_ANNOTATION]->(a {type:'a'})-[:REFERS_TO]->(:Regesta)`.
  Darüber hängen 124 unserer Regesten an Chmel, also auch die bloßen Querverweise. Die Kante
  allein unterscheidet Dublette und Querverweis nicht; dafür braucht man die Position im Text
  (hinter `Reg.:`). 407 unserer Regesten verweisen so auf andere Regesten in Heft 4.

**Betroffene Fragen:** alle Zählfragen („wie viele …“) und Ranglisten, sobald die Abfrage über
Heft 4 hinaus auch Chmel oder andere Hefte einbezieht.

**Regel**
- Als Dublette gilt nur ein Verweis im `Reg.:`-Teil.
- Das Heft wird bevorzugt: Gezählt wird das Heft-4-Regest, das verlinkte Chmel-Regest wird nicht
  mitgezählt, sondern als Hinweis angezeigt („auch bei Chmel n. 558, dort mit Mai 30“).
- Fragen nur zu Frankfurt filtern auf Heft 4. Dann gibt es keine Chmel-Dubletten.
- Nicht 1:1 zusammenführen: Mehrere Heft-Regesten können auf dasselbe Chmel-Regest zeigen
  (n. 22–25 → Chmel n. 558).

**Offen:** Bei Verweisen wie „Chmel n. 2, 9“ ist nur die erste Nummer verlinkt, und die passt nicht
immer (H. 4 n. 1 → Chmel n. 2 hat anderes Datum und anderen Ort). Die 18 Links mit abweichendem
Datum sind nicht einzeln durchgesehen.

#### 2. Datumsangaben als Spanne

**Befund**
- Nur 41 Regesten haben `startDate <> endDate` (28 bis zu einem Monat, 13 ein ganzes Jahr, etwa
  „[1467]“). Mehrjährige Spannen gibt es bei uns nicht.
- Weitere 442 Regesten haben ein erschlossenes Datum in eckigen Klammern, aber
  `startDate = endDate`. Davon sind etwa 154 „vor …“ und 184 „etwa …“.
  Beispiel: „[Vor 1441 Mai 26]“ steht als exakt 1441-05-26 im Modell.
- Insgesamt sind 483 von 1.054 Daten (46 %) unsicher, 571 exakt.

**Betroffene Fragen:** alle Zeitfragen (Zeitraum, „im Jahr X“, frühestes/spätestes, Verlauf).

**Regel**
- Es zählt die Überlappung: `r.startDate <= $ende AND r.endDate >= $anfang`.
- Ein Datum gilt als unsicher, wenn `r.startDate <> r.endDate` oder `r.date CONTAINS '['`.
- Der Chatbot nennt die Anzahl der unsicheren Treffer („37 Regesten, davon 12 mit erschlossenem
  Datum“). Bei „vor …“ sagt er ausdrücklich, dass das gespeicherte Datum nur der späteste
  mögliche Tag ist.

#### 3. Fehlende Ausstellungsorte

**Befund**
- Der Ort steht in `origPlaceOfIssue` und ist fast nie leer (1 × NULL). Stattdessen steht
  432 × „[-]“ (mit Varianten) und 9 × „o. O.“. Damit haben 442 Regesten (42 %) keinen Ort,
  und ein `IS NULL`-Test findet sie nicht.
- 52 Orte sind erschlossen und stehen in Klammern („[Frankfurt]“ 10 × neben „Frankfurt“ 30 ×, einmal mit Fußnotenzeichen).
- 35 Werte enthalten Fußnoten-Markup („[Graz]<sup>1</sup>“).
- 427 der 442 ortlosen Regesten sind Stücke, deren Urkunde nicht erhalten ist
  („Org. und Kop. noch nicht aufgetaucht“).

**Betroffene Fragen:** alle Ortsfragen („wo ausgestellt“, „wie viele in Frankfurt“, Itinerar, Karte).

**Regel**
- Lücke offen benennen, kein Erschließen per LLM: Bei verlorenen Stücken ist der Ort wirklich
  unbekannt, ein LLM würde raten.
- Vor dem Vergleich `<sup>…</sup>` und eckige Klammern entfernen. Geklammerte Orte zählen mit,
  mit dem Hinweis „erschlossen“.
- Jede Ortsantwort endet mit der Lücke („bei 442 von 1.054 Regesten ist kein Ort angegeben“).
- „Kein Ort“ heißt: NULL, beginnt mit `[-]` oder beginnt mit `o. O.`.

---

### Teil 2: Weitere Probleme aus der Datenbank (unabhängig von unseren Fragen)

#### A. Ortlose Regesten hängen an einem Schein-Ort „-“

Der Import verknüpft `origPlaceOfIssue` mit einem Ortsverzeichnis. Dort sind „[-]“, „o. O.“ und
ihre Varianten auf den Namen „-“ abgebildet, und dafür gibt es einen echten `Place`-Knoten.
441 unserer 442 ortlosen Regesten fallen bei Ortsfragen also nicht heraus, sondern hängen über
`ri:placeOfIssue` an einem Ort mit `label = '-'` und haben `r.placeOfIssue = '-'`. In einer
Rangliste ist „-“ der häufigste Ausstellungsort, weit vor Wiener Neustadt (132). Nur ein Regest
hat wirklich keinen Ort (NULL).

Zwei weitere Folgen:
- **Doppelte Ortsannotationen:** 44 Regesten haben zwei `ri:placeOfIssue`-Annotationen auf
  denselben Ort (43 × „Linz“ → „Linz an der Donau“, 1 × „[Völkermarkt]“). Wer Annotationen statt Regesten zählt,
  bekommt für Linz 89 statt 46. Ursache und Vorgehen: [db/datenqualitaet/ortsannotationen_dubletten.md](../db/datenqualitaet/ortsannotationen_dubletten.md).
- **„Erschlossen“ geht verloren:** „[Frankfurt]“ und „Frankfurt“ landen beide bei „Frankfurt am
  Main“. Dass ein Ort erschlossen ist, steht nur noch in `origPlaceOfIssue` bzw. `a.original`.

**Regel:** Bei jeder Ortsabfrage `p.label <> '-'` ausschließen und die Zahl getrennt als Lücke
ausweisen. Immer `count(DISTINCT r)` zählen.

#### B. „Frankfurt“ hat vier verschiedene Bedeutungen und Zahlen

| Lesart | Regesten in Heft 4 |
|---|---:|
| Aus dem Frankfurter Bestand (ganzes Heft) | 1.054 |
| „Frankfurt“ kommt im Regestentext vor | 638 |
| Registerlemma „Frankfurt (Hessen), Stadt“ samt Unterlemmata | 460 |
| Nur das Hauptlemma | 389 |
| Ausstellungsort Frankfurt (genannt oder erschlossen) | 41 |

Bestätigt: Für dieselbe Stadt gibt es getrennte `Place`-Knoten. Der Ausstellungsort hängt an
„Frankfurt am Main“ (41 Regesten), die Registernennungen hängen an „Frankfurt (Hessen), Stadt“
(389). Zwischen beiden gibt es keine Verbindung. Zusätzlich existiert ein zweiter Knoten
„Frankfurt am Main“ ohne Bezug zu unserem Heft, außerdem „Frankfurt an der Oder“ und
„Frankfurt auf der Oder“. Das Register führt den Ausstellungsort noch einmal als Unterlemma
„Frankfurt (Hessen), Stadt // AO“ (41 Regesten).

**Regel:** Der Chatbot muss bei „Frankfurt“ klären oder ansagen, welche Lesart er zählt.

#### C. Registerhierarchie: Zählen am Hauptlemma unterschlägt Treffer

Das Register ist hierarchisch. Die Hierarchie ist keine Kante, sondern eine Annotation:
`(kind)-[:HAS_ANNOTATION]->({type:'ri:isSubOf'})-[:REFERS_TO]->(eltern)`. Am Knoten
„Frankfurt (Hessen), Stadt“ hängen 79 direkte Unterlemmata (laut `numberOfChilds` 1.289 im ganzen
Teilbaum). Wer nur das Hauptlemma zählt, findet 389 unserer Regesten, mit Unterlemmata bis zur
zweiten Ebene sind es 460.

Anders als zuerst vermutet tragen die Unterlemmata in der Datenbank den vollen Pfad im Namen
(„Frankfurt (Hessen), Stadt // Juden // Synagoge, jüdische Schule“). Sie sind also verständlich,
aber eine Suche nach exakt „Frankfurt (Hessen), Stadt“ trifft sie nicht. Unterlemmata können
außerdem einen anderen Typ haben als das Oberlemma (unter dem Ort Frankfurt hängen Personen wie
„// Schultheiß“ und Sachen wie „// Messe“).

**Regel:** Entitätsfragen über den Teilbaum auswerten (`ri:isSubOf` folgen oder
`label STARTS WITH`), nicht nur über das Hauptlemma.

#### D. Rollen: „kommt vor“ ist nicht „Empfänger“

Entitäten hängen über `(e)-[:HAS_ANNOTATION]->(a {type:'ri:appearsIn'})-[:REFERS_TO]->(r)` am
Regest, die Rolle steht in `a.role`. Für Heft 4:

| Rolle | Verweise | davon Personen | davon Orte |
|---|---:|---:|---:|
| `nennung` | 3.359 | 2.274 | 881 |
| `empfaenger` | 1.606 | 789 | 798 |
| `austOrt` | 490 | 0 | 490 |
| `p_tot`, `p_komment` | 12 | 12 | 0 |

- Empfänger sind zur Hälfte Orte (Städte als Empfänger), nicht nur Personen.
- Ein eigenes Empfänger-Textfeld (`Recipient`) gibt es in Heft 4 nicht.
- Der Ausstellungsort ist doppelt modelliert: als `ri:placeOfIssue` (612 Regesten mit echtem Ort)
  und als Registerrolle `austOrt` (486 Regesten). Die beiden Wege liefern verschiedene Zahlen und
  führen auf verschiedene Ortsknoten.

**Regel:** Fragen nach Empfängern filtern auf `a.role = 'empfaenger'` und schließen Orte ein;
Fragen nach „erwähnt“ nehmen alle Rollen. Für den Ausstellungsort gilt nur `ri:placeOfIssue`.

#### E. Der Aussteller steht nicht im Text

840 Regestentexte beginnen mit „K. F.“, 212 mit „Kg. F.“. Das Wort „Friedrich“ kommt nur in
42 Texten vor. Eine Volltextsuche nach „Friedrich III.“ findet also fast nichts. Der Aussteller
steht im Feld `Title` (bei uns immer „Friedrich III.“). „Kg.“ und „K.“ unterscheiden die Zeit vor
und nach der Kaiserkrönung 1452.

**Regel:** Aussteller über `Title` bzw. den Heftfilter bestimmen, nie über Textsuche. Dem LLM die
Abkürzungen „K. F.“ und „Kg. F.“ im Prompt erklären.

#### F. Markup und Fußnotenziffern in den Texten

Nach dem Import ist `text` bereinigt: Nur noch einer von 7.806 Textknoten unseres Hefts enthält
ein Tag. `origText` enthält weiter das rohe Markup (2.954 Knoten). Übrig bleiben in `text` aber
die Fußnotenziffern: 329 Regestentexte enthalten ein „[1]“ mitten im Satz.

**Regel:** Für Suche und LLM `text` verwenden, nicht `origText`. Fußnotenziffern vor der Ausgabe
entfernen oder als Verweis auf den `Footnotes`-Knoten erklären.

#### G. Die Hälfte der Regesten sind verlorene Stücke

Bei 517 von 1.054 Regesten (49 %) steht in `archivalHistory` „noch nicht aufgetaucht“. Diese
Stücke sind aus anderen Quellen erschlossen. Sie haben meist kein exaktes Datum und keinen Ort
(427 der 517 sind ortlos). Etwa 371 Regesten beginnen mit „Org.“ (Original erhalten), 158 mit
„Kop.“.

**Regel:** Bei „wie viele Urkunden“ sagen, ob erschlossene Stücke mitgezählt sind. Fragen nach
Überlieferung, Siegel oder Archivsignatur gelten nur für die erhaltenen Stücke.

#### H. Chmel ist anders erschlossen als die Hefte

- Ortsnamen: Chmel schreibt 2.177 × „Neustadt“ und nie „Wiener Neustadt“. Auch der normalisierte
  Ort bleibt „Neustadt“. Chmel und Hefte hängen für dieselbe Stadt an zwei verschiedenen Knoten.
- Text: Chmel-Regesten beginnen ohne Subjekt und klein („erklärt, dass …“), mit anderer
  Rechtschreibung.
- 577 der 8.972 Chmel-Regesten haben eine Datumsspanne. Die 133 Regesten im Chmel-Anhang haben
  gar keinen Ort.

**Regel:** Bei Vergleichen über Hefte und Chmel hinweg reicht auch der normalisierte Ort nicht;
„Neustadt“ und „Wiener Neustadt“ müssen von Hand gleichgesetzt werden. Stilunterschiede bei
Textsuche und Zusammenfassungen einkalkulieren.

#### I. Die Datenbank enthält alle Regesta Imperii, nicht nur Friedrich III.

Von 212.176 Regesten gehören nur 26.067 zu Friedrich III. (RI XIII und Chmel). Eine Abfrage ohne
Filter zählt alle Herrscher mit. „Frankfurt“ als Ausstellungsort gibt es datenbankweit in
mindestens acht Schreibweisen („Frankfurt“ 2.541, „Frankfurt [a. Main]“ 404, „Frankfurt am Main“
312, „Frankfurt a. Main“ 277 …).

**Regel:** Jede Abfrage beginnt mit dem Heft- oder Herrscherfilter.

#### J. Regestennummern

- Sieben Nummern haben einen Buchstabenzusatz (391a, 399a, 811a, 816a, 816b, 817a, 932a). Die
  höchste Nummer ist 1047, es sind aber 1.054 Regesten.
- `regestennummernorm` ist ein Text. Sortieren danach ergibt „10“ vor „2“.
- Im Register stehen zwei Nummern, die auf kein Regest passen („#4-1241“, „#4-907 (?)“). Diese
  Verweise sind beim Import verloren gegangen. Jedes unserer Regesten hat aber mindestens eine
  Entität.

**Regel:** Nach `sorting` sortieren, nie die Anzahl aus der höchsten Nummer ableiten.

#### K. Viele Regesten am selben Tag, darunter Serienschreiben

An 208 Tagen gibt es mehr als ein Regest (zusammen 653 Regesten, bis zu 19 an einem Tag). Darunter
sind gleichlautende Schreiben an verschiedene Empfänger als eigene Regesten (n. 1000 an Nürnberg,
n. 1001 an Speyer, beide 10. Dezember 1489 zum Feldzug).

**Regel:** „Das Regest vom …“ ist oft mehrdeutig; dann alle Treffer des Tages nennen. Bei
Zählfragen zu einem Thema sagen, dass Serienschreiben einzeln zählen.

#### L. Datumsfelder: Text und echtes Datum nebeneinander, Fehlwerte werden zu 2021

`startDate` und `endDate` sind Zeichenketten im ISO-Format. Daneben gibt es jetzt echte
Datumswerte in `isoStartDate` und `isoEndDate` (bei allen 1.054 Regesten vorhanden). Ungültige
Daten hat der Import auf `2021-01-01` gesetzt und das Original in `startDateWrong` bzw.
`endDateWrong` abgelegt. Das betrifft datenbankweit 10 Regesten, davon 2 bei Friedrich III. und
keines in Heft 4.

**Regel:** Für Datumsrechnung `isoStartDate`/`isoEndDate` nehmen. Zeitabfragen über Heft 4 hinaus
schließen Regesten mit `startDateWrong` oder `endDateWrong` aus.

#### M. Sehr unterschiedlich lange Texte

Die Regestentexte sind zwischen 32 und 11.562 Zeichen lang (Mittel 511). Lange Regesten sprengen
ein knappes Kontextfenster und dominieren eine Ähnlichkeitssuche anders als kurze.

**Regel:** Für das LLM eine Längenobergrenze oder Abschnitte vorsehen und Kürzungen ansagen.

#### N. Felder, die nur bei einem Teil vorhanden sind

| Feld | Regesten mit Feld |
|---|---|
| Title, Date, Summary, ArchivalHistory, Identifier | 1.054 |
| PlaceOfIssue | 1.053 |
| OriginalDate (Datierung im Wortlaut) | 540 |
| VersoNote (Rückvermerk) | 515 |
| Footnotes | 428 |
| Recipient, Witnesses, Incipit, Commentary, Literature | 0 |

Fragen zu Zeugen, Incipit oder Kanzlei lassen sich für unser Heft nicht aus eigenen Feldern
beantworten. Der Regestentext steht nur im `Summary`-Knoten, nicht als Eigenschaft am Regest.

---

#### O. Eigenschaften der Entitäten sind Annotationen, keine Properties

Ein `Entity`-Knoten hat nur `label`, `uuid`, `pathLength` und `numberOfChilds`. Alles andere
hängt als eigene Annotation mit `a.type` und `a.value` daran: `xmlId`, `wikidataId`, `latitude`,
`longitude`, `latLong`, `type`, `normalizedGerman`. Eine Abfrage wie `p.latitude` oder
`p.normalizedGerman` liefert deshalb immer NULL, ohne Fehlermeldung.

Koordinaten gibt es an zwei Stellen:
- am Regest (`r.nLatLong`, `r.latitude`, `r.longitude`) für den Ausstellungsort: bei 612 von
  1.054 Regesten vorhanden;
- als Annotation an Registerorten: nur 172 der 412 in Heft 4 vorkommenden Orte haben welche.

**Regel:** Entitätseigenschaften immer über die Annotation lesen. Kartenantworten nennen, wie
viele Treffer keine Koordinaten haben.

---

### Ergebnis der Nachprüfung nach Abschluss des Imports

| Punkt | Ergebnis |
|---|---|
| A Schein-Ort „-“ | Bestätigt: 441 Regesten hängen daran. Neu: 44 Regesten mit doppelter Ortsannotation. |
| B Frankfurt-Knoten | Bestätigt: getrennte Knoten für Ausstellungsort und Registerlemma, dazu ein zweiter „Frankfurt am Main“. |
| C Hierarchie | Bestätigt (389 gegenüber 460). Korrigiert: Unterlemmata tragen den vollen Pfad im Namen; die Hierarchie ist eine Annotation. |
| D Rollen | Bestätigt, Zahlen aus der Datenbank eingesetzt. |
| F Markup | Entschärft: `text` ist sauber, es bleiben Fußnotenziffern in 329 Texten. |
| J Register | Korrigiert: Jedes Regest hat mindestens eine Entität. |
| L Datum | Bestätigt: 10 Fehlwerte datenbankweit, keiner in Heft 4. |
| Teil 1 | Datums- und Ortszahlen unverändert. Chmel-Links korrigiert auf 100 Links zu 94 Chmel-Regesten, 18 mit abweichendem Datum. |

---

## Aufgabe 3: Systemarchitektur

> Entwurf zu Meilenstein 1 (Abgabe), danach nicht mehr fortgeschrieben. Abschnitt 7 „Noch zu klären“ in diesem Kapitel zeigt den damaligen Stand. Die umgesetzte Architektur beschreiben die Bereichsdokus ([MCP-Server](../mcp/ARCHITECTURE.md), [Backend](../backend/README.md), [Frontend](../frontend/README.md)); die Gesamtübersicht steht in [architektur.md](architektur.md).

![Architekturdiagramm des Regesta-Imperii-Chatbots](bilder/Architecture_Design.drawio.png)

### 1. Überblick

Wir planen eine browserbasierte Chatbot-Anwendung für den Geschichtsunterricht. Die Anwendung soll Fragen zu den Regesta Imperii beantworten und Ergebnisse durch Karten, Zeitleisten, Personennetzwerke und Steckbriefe visualisieren.

Die Architektur besteht aus drei Bereichen:

- **Frontend:** React
- **Backend:** Python / FastAPI mit Agentic Harness, LLM Client und MCP Client
- **Daten & Tools:** Neo4j MCP Server (RI-alles) und Wikidata MCP Server

### 2. Frontend – React

React stellt die Benutzeroberfläche bereit und kommuniziert über eine REST-API (JSON) mit dem Backend.

Geplante Funktionen: Chat, Karte, Zeitleiste, Personennetzwerk, Steckbrief und Quellenansicht.

Die Visualisierungen werden anhand strukturierter Daten vom Backend erstellt. Beispielsweise können bei geografischen Fragen Orte mit Markierungen und der Anzahl zugehöriger Regesten auf einer Karte erscheinen.

### 3. Backend – Python / FastAPI

**Was ist FastAPI?**

FastAPI ist ein Python-Webframework zur Entwicklung von HTTP-APIs. Damit können wir beispielsweise einen Endpunkt `/chat` bereitstellen, über den das React-Frontend Fragen sendet und Antworten empfängt.

**Warum FastAPI?**

- Unser bestehender Chatbot-Prototyp verwendet bereits Python.
- Gute Unterstützung für asynchrone Verarbeitung.
- Automatische Validierung und API-Dokumentation.
- Einfache Integration unserer bestehenden LLM- und MCP-Logik.

[FastAPI-Dokumentation](https://fastapi.tiangolo.com/)

#### Agentic Harness

Der Agentic Harness übernimmt die zentrale Orchestrierung:

- Benutzeranfragen verarbeiten und an das LLM weitergeben.
- Geeignete MCP-Tools auswählen und ausführen lassen.
- Ergebnisse validieren und aufbereiten.
- Antworten mit Quellen und Visualisierungsdaten bereitstellen.

Das LLM übernimmt die sprachliche Interpretation. Deterministische Aufgaben wie Berechnungen und Datenfilterung sollen möglichst durch Code oder Datenbankabfragen erfolgen.

### 4. LLM Client und Inference Engine

Der **LLM Client** kommuniziert über eine OpenAI-kompatible API mit dem Sprachmodell.

Die **Inference Engine** führt das LLM aus. Beispiele sind Unsloth Studio, llama.cpp und vLLM.

Unser bisheriger Prototyp verwendet **Unsloth Studio mit Qwen3-8B (Q4_K_M)**.

Weitere Modellbeispiele aus der Vorlesung:

| Modell | Quantisierung |
| --- | --- |
| Qwen3.6-35B-A3B | Q8 |
| Qwen3.8-27B | Q8 |
| Gemma-4-26B-A4B | Q8 |
| Qwen3.8-Flash-Next | Q4 |
| gpt-oss-120b | Q4 |

Für das Projekt sollen der THM-KI-Dienst und ein alternativer LLM-Dienst per Konfiguration austauschbar sein.

Unsloth ist **keine MCP-Komponente**, sondern dient zur lokalen Ausführung des Sprachmodells.

### 5. MCP Client und MCP Server

Das **Model Context Protocol (MCP)** ermöglicht den standardisierten Zugriff auf externe Werkzeuge und Datenquellen.

Der MCP Client befindet sich im Python-Backend. Er entdeckt verfügbare Tools, führt Tool-Aufrufe über die jeweiligen MCP-Server aus und gibt die Ergebnisse an den Agentic Harness zurück.

**Neo4j MCP Server:**

- Verbindung zur gemeinsamen RI-alles-Datenbank.
- Lesender Zugriff über Cypher-Tools.
- RI-alles dient als primäre Quelle für historisch belegte Antworten.

**Wikidata MCP Server:**

- Zugriff auf externe Informationen zu Personen und Orten.
- Unterstützung für die Steckbrief-Funktion.
- Wikidata-Informationen werden als externe Quelle gekennzeichnet.

**Dokumentation:**

- [MCP-Spezifikation (2026-07-28)](https://modelcontextprotocol.io/specification/2026-07-28)
- [Python MCP SDK](https://github.com/modelcontextprotocol/python-sdk)
- [Neo4j MCP](https://neo4j.com/developer/genai-ecosystem/model-context-protocol-mcp/)

### 6. Beispielhafter Datenfluss

1. Die Lehrkraft stellt eine Frage im React-Frontend.
2. FastAPI übergibt sie an den Agentic Harness.
3. Das LLM interpretiert die Frage und schlägt einen Tool-Aufruf vor.
4. Der MCP Client ruft das entsprechende Tool auf dem Neo4j- oder Wikidata-MCP-Server auf.
5. Der MCP Server liefert die Daten zurück.
6. Das Backend verarbeitet und überprüft die Ergebnisse.
7. Das Frontend zeigt die Antwort mit Quellen und gegebenenfalls einer Visualisierung an.

**Wichtig:** Das LLM greift nicht direkt auf die Datenbanken zu. Der Agentic Harness kontrolliert die Tool-Ausführung. Antworten über Regesten müssen durch RI-alles und entsprechende Quellenlinks belegt sein.

### 7. Noch zu klären

- Verbindung und Schema von RI-alles überprüfen.
- Geeigneten Wikidata MCP Server auswählen.
- LLM-Modelle und Provider vergleichen.
- Bibliotheken für Karte, Zeitleiste und Personennetzwerk festlegen.
- Validierung und Fehlerbehandlung konkretisieren.

Die Architektur ist zunächst ein Entwurf für Meilenstein 1 und wird während der Implementierung überprüft und gegebenenfalls angepasst.
