# Meilenstein 2: Chatbot mit Quellen und Live-Demo – Regesta-Imperii-Chatbot

**Stand:** 18.12.2026

Ergebnisse der Gruppe 2 (Frankfurt am Main, RI XIII H. 4) zu Meilenstein 2: Kurzbericht vom 17.12.2026 und Live-Demo am 18.12.2026. Testprotokoll und Drehbuch lagen bis #130 als einzelne Dateien unter `docs/`.

- [Kurzbericht](#kurzbericht): Instanz, Tools und Fallstricke, beantwortete Fragen, LLM-Ergänzung, Funktionen, Probleme und Plan, Aufteilung
- [Testprotokoll](#testprotokoll-zehn-fragen-mit-vier-sprachmodellen-34): die zehn Fragen aus Meilenstein 1 mit vier Sprachmodellen (#34)
- [Demo-Drehbuch](#demo-drehbuch-5-minuten-37): Ablauf der Live-Demo (#37)

---

## Kurzbericht

Abgegeben am 17.12.2026 (1–2 Seiten nach den Punkten der Aufgabenstellung). Der Text entspricht der Abgabe. Das in Punkt 3 als ausstehend genannte Protokoll steht im Kapitel [Testprotokoll](#testprotokoll-zehn-fragen-mit-vier-sprachmodellen-34).

### 1. Eigene Neo4j-Instanz

Unsere Neo4j-Instanz (5.26) läuft lokal in Docker. RI-alles ist mit dem bereitgestellten [Importskript](https://github.com/RAMEN-Suite/ramen-projects/blob/dev/imports/ri/99_combined-script.cyp) importiert: 214.290 Regesten, davon 26.828 in RI XIII und 1.054 in Heft 4.

Das Skript passen wir nur technisch an. `RI_alles.csv` ist auf eine feste Fassung (Commit 8ae81a60) gesetzt und wird vorab geladen und geprüft. Der Import läuft genau einmal, weil ein zweiter Lauf Texte verdoppeln würde.

### 2. Tools und Fallstricke

Das Sprachmodell schreibt kein Cypher. Es wählt aus sieben festen Tools unseres MCP-Servers, der auf unserer Instanz arbeitet: `search_regesta`, `get_regest`, `find_entity`, `regesta_by_entity`, `itinerary`, `count_regesta` und `co_recipients`. Die Regeln gegen die Fallstricke stecken in den Abfragen dieser Tools:

| Fallstrick | Lösung |
|---|---|
| Doppelte Regesten (Chmel und Hefte) | Ohne Heftangabe zählt nur die Heftfassung, die Chmel-Dublette entfällt. |
| Datum als Spanne, falsche Datumswerte | Gesucht wird nach überlappenden Zeiträumen. Als falsch markierte Daten fallen heraus, unsichere werden gekennzeichnet. |
| Fehlende Orte, Schein-Ort „-“ | Sie werden als „ohne Ort“ ausgewiesen, in Heft 4 bei 442 Regesten. |
| Registerhierarchie | Untereinträge zählen mit, jedes Regest aber nur einmal. |
| „Kommt vor“ ist nicht „Empfänger“ | Jede Rolle wird mit ihrer Herkunft (Register oder LLM) ausgegeben. |

### 3. Beantwortete Fragen mit Quellen

Fünf unserer zehn Fragen aus Meilenstein 1 sind mit den Registerdaten beantwortbar. Für vier davon stimmen die Zahlen der Tools mit unseren geprüften Werten überein. Bei Frage 5 prüfen wir, dass der Regestentext vorliegt.

| Frage (Heft 4) | Ergebnis | Beispielquelle |
|---|---|---|
| 1. Welche Urkunden stellte Friedrich III. 1442 in Frankfurt aus? | 19 Regesten | [H. 4 n. 21](https://www.regesta-imperii.de/id/1442-05-30_1_0_13_4_0_9591_21) |
| 2. Von wo aus schrieb er an Frankfurt? | Wiener Neustadt 132, Graz 110, Wien 100, Linz 46, Frankfurt 41 | Regesten je Ort über `search_regesta` |
| 5. Was regelte der Frankfurter Landfrieden von 1442? | Zusammenfassung des Regests | [H. 4 n. 41](https://www.regesta-imperii.de/id/1442-08-14_1_0_13_4_0_9611_41) |
| 8. Wie entwickelte sich der Kontakt? | Höhepunkt in den 1470er Jahren mit 328 von 1.054 Regesten | Regesten je Jahr über die Zeitleiste |
| 9. Wer wurde zusammen mit Frankfurt angeschrieben? | Eberhard III. von Eppstein-Königstein 8, Stadt Worms 7 | [H. 4 n. 91](https://www.regesta-imperii.de/id/1445-09-15_1_0_13_4_0_9661_91) |

Antworten zu einzelnen Regesten führen ihre Quellen mit Regestennummer und Link auf, reine Zählungen nennen das ausgewertete Heft. Findet der Chatbot keinen Beleg, sagt er das ausdrücklich. Zusätzlich liefen 18 Testfragen der Gruppen durch den Chatbot. Nur eine erreichte danach noch das Rundenlimit. Ein Protokoll zur Richtigkeit aller Antworten steht noch aus.

### 4. Ergänzung per LLM-Extraktion

Die Extraktion ist für ganz RI XIII abgeschlossen: 24.624 Regesten, also alle ohne die 2.204 Chmel-Dubletten. In unsere Instanz importiert sind 33.306 Rechtsakte und 52.390 Rollen, davon 1.487 und 2.348 in Heft 4.

Wir legen keine neuen Personen oder Orte an. Jedes Ergebnis wird ein eigener Annotation-Knoten:

- **Rechtsakt** (`ri:legalAct`) hängt am Regest. Beispiel [H. 4 n. 31](https://www.regesta-imperii.de/id/1442-07-15_1_0_13_4_0_9601_31): `privilege_confirmation`, Bestätigung der beiden Frankfurter Messen.
- **Rolle** (`ri:appearsIn`) verbindet einen vorhandenen Registereintrag mit dem Regest, zum Beispiel als Begünstigter oder Betroffener.

Die Herkunft steht an jeder Annotation: `source: 'llm'`, Modell, Prompt-Version v2, Konfidenz, Belegstelle aus dem Regest und `status: 'unreviewed'`. Über einen eindeutigen Schlüssel (`importKey`) lässt sich der Import ohne Dubletten wiederholen. Die Qualität haben wir noch nicht an einer Stichprobe gemessen.

### 5. Laufende Funktionen

Vier Funktionen der App sind umgesetzt:

- **Chat** mit Quellenliste unter jeder Antwort
- **Karte** der Ausstellungsorte mit Zahl der Regesten je Ort
- **Zeitleiste**, ein Klick auf einen Balken öffnet die Regesten dieses Zeitraums
- **Quellenansicht** mit Regestentext und Link zu Regesta Imperii

Personennetzwerk und Steckbrief sind als Reiter angelegt, aber noch ohne Inhalt.

### 6. Probleme und Plan

- **Import:** Der Download von `RI_alles.csv` brach mehrfach ab. Seit wir die Datei vorab laden und prüfen, läuft dieser Schritt durch.
- **Orte:** Beim letzten Import fehlte bei 38.005 Regesten die Verknüpfung zum Ausstellungsort. Wir haben den Ortsschritt des Skripts für diese Regesten wiederholt. Eine automatische Prüfung fehlt noch.
- **LLM-Dienst:** Das eingestellte Modell ließ sich am 17.12. nicht laden. Mit einem anderen Modell desselben Dienstes antwortet der Chatbot wieder.
- **Ergänzung im Chat:** Die Rechtsakte sind in der Datenbank, aber noch kein Tool liest sie. Die Herkunft „vom Sprachmodell“ ist im Chat noch nicht sichtbar.
- **Antwortqualität:** Der Chatbot ergänzt vereinzelt Deutungen ohne Beleg, und Antworten auf dieselbe Frage können abweichen. Das prüfen wir im Testprotokoll.

**Plan bis zur Unterrichtsstunde**

| Zeitraum | Ziel |
|---|---|
| 04.–08.01. | Tool für Rechtsakte, Fragen 3, 7 und 10 im Chat, Personennetzwerk, Steckbrief mit Wikidata, Stichprobe zur Qualität der Extraktion |
| 11.–15.01. | Installation auf einem fremden Rechner, Fehlermeldungen, Testprotokoll, erster Unterrichtsentwurf |
| 18.–22.01. | Kurzbericht und Generalprobe zu Meilenstein 3 |
| 25.01. | Abgabe von App und Dokumentation |
| 29.01. oder 05.02. | Unterrichtsstunde |

### 7. Aufteilung in der Gruppe

Testfragen, Dokumentation und Unterrichtsstunde übernehmen wir gemeinsam.

| Person | Bereich |
|---|---|
| Alexandr Ergheledji | Datenbank, Import, LLM-Extraktion |
| Sven Blanke | MCP-Server und Tools |
| Yohanes Kirana | Backend und Frontend |

---

## Testprotokoll: zehn Fragen mit vier Sprachmodellen (#34)

**Ergebnis:** Die Akzeptanzkriterien von #34 sind nicht vollständig erfüllt. Von 40 Antworten sind
7 richtig, 27 teilweise richtig und 4 falsch; 2 hat das Backend verworfen. Zahlen aus den Tools geben
die Modelle fast immer richtig wieder. Fehler entstehen meist dort, wo ein Modell gekürzte Regesten
zusammenfasst oder Zahlen deutet.

### Testaufbau

| | |
|---|---|
| Datum | 17.12.2026 |
| Stand | Qwen und Gemma: `main`, Commit `cd9105c`; Nemotron: `45c85c4` (mit Linkkorrektur #100) |
| Daten | Neo4j-Instanz des Projekts, Standardbereich RI XIII, Heft 4 |
| Dienst 1: THM-Framework-Server | Qwen: `Qwen3.6-35B-A3B-GGUF-UD-Q8_K_XL` |
| | Gemma: `gemma-4-26B-A4B-it-GGUF-UD-Q8_K_XL` |
| Dienst 2: NVIDIA NIM | Lightning (klein): `nvidia/nemotron-3.5-lightning-30b-a3b` |
| | Ultra (groß): `nvidia/nemotron-3-ultra-550b-a55b` |
| Ablauf | jede Frage einmal je Modell, ohne Verlauf, über die Schnittstelle des Backends |
| Vergleich | Abfragen in Neo4j und Volltexte der zitierten Regesten |

**Einschränkungen**

- Jede Frage lief nur einmal je Modell. Antworten können bei einer Wiederholung abweichen.
- Geprüft wurden die zentralen Aussagen und Zahlen, nicht jeder einzelne Satz.

**Bewertung**

- **richtig:** kein Fehler gefunden, Belege passen
- **teilweise:** Kern stimmt, aber einzelne Fehler, Lücken oder fehlende Belege
- **falsch:** eine Hauptaussage widerspricht den Regesten
- **verworfen:** Das Backend hat die Antwort wegen nicht belegter Regestennummern nicht ausgegeben

### Übersicht

| Nr. | Frage | Qwen | Gemma | Lightning | Ultra |
|---|---|---|---|---|---|
| 1 | Welche Urkunden stellte Friedrich III. 1442 in Frankfurt aus? | teilweise | teilweise | teilweise | **verworfen** |
| 2 | Von wo aus schrieb Friedrich an Frankfurt? | teilweise | teilweise | teilweise | teilweise |
| 3 | Welche Privilegien bestätigte oder verlieh Friedrich der Stadt Frankfurt? | teilweise | teilweise | teilweise | teilweise |
| 4 | Welche Steuern zahlte Frankfurt an den König? | teilweise | teilweise | **falsch** | **verworfen** |
| 5 | Was regelte der Frankfurter Landfrieden von 1442? | richtig | teilweise | **falsch** | teilweise |
| 6 | Welche Kanzleibeamten wirkten an den Frankfurter Urkunden mit? | richtig | teilweise | teilweise | teilweise |
| 7 | Welche Befehle erteilte der König dem Rat von Frankfurt, und gegen wen richteten sie sich? | richtig | **falsch** | **falsch** | teilweise |
| 8 | Wie entwickelte sich der Kontakt zu Frankfurt über die Jahrzehnte? | teilweise | richtig | richtig | richtig |
| 9 | Welche anderen Städte und Herren wurden zusammen mit Frankfurt angeschrieben? | teilweise | teilweise | teilweise | teilweise |
| 10 | Welche einzelnen Personen begünstigte der König in Frankfurt? | teilweise | teilweise | teilweise | richtig |
| | **richtig / teilweise / falsch / verworfen** | 3 / 7 / 0 / 0 | 1 / 8 / 1 / 0 | 1 / 6 / 3 / 0 | 2 / 6 / 0 / 2 |

Bei Ultra betreffen die Abzüge der Fragen 2, 5, 6, 7 und 9 nur Nebenaussagen.

**Antwortzeit in Sekunden**

| Modell | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | Summe |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Qwen | 111 | 55 | 180 | 55 | 31 | 76 | 111 | 21 | 90 | 84 | 814 |
| Gemma | 128 | 91 | 86 | 90 | 37 | 61 | 150 | 17 | 65 | 44 | 769 |
| Lightning | 53 | 31 | 42 | 24 | 21 | 17 | 84 | 10 | 54 | 14 | 350 |
| Ultra | 66 | 50 | 103 | 139 | 89 | 54 | 90 | 16 | 60 | 92 | 759 |

### Einzelergebnisse

Alle Nummern ohne weitere Angabe stehen für `[RI XIII] H. 4 n. …`.

#### Frage 1: Urkunden 1442

**Referenz:** 19 Regesten vom 30.05. bis 14.08.1442 (n. 21–27 und 30–41).

- **Qwen und Gemma:** alle 19 Regesten genannt und zitiert. n. 35 und 36 sind falsch wiedergegeben:
  Frankfurt soll die Acht gegen andere Städte (u. a. Lüttich und Maastricht, Leiden und Delft)
  vollziehen. Die Antworten behaupten, die Acht gegen Frankfurt werde aufgehoben.
- **Qwen:** n. 32 nennt den Bruder „Wilhelm vom Stein“, richtig ist Wilhelm von Ingelheim.
- **Gemma:** n. 32 macht aus Katharina von Ingelheim, der Witwe Hugels vom Stein, zwei Personen.
  n. 41 (Landfrieden) bleibt unklar beschrieben.
- **Lightning:** alle 19 Regesten genannt. Bei n. 35 und 36 fehlt, gegen wen sich die Acht richtet.
- **Ultra:** verworfen, siehe Befund 5.

#### Frage 2: Ausstellungsorte

**Referenz:** Wiener Neustadt 132, Graz 110, Wien 100, Linz 46, Frankfurt 41, Nürnberg 27, Köln 23;
ohne Ort 442.

- **Qwen:** alle Zahlen richtig. Der „Hoftag von Mai 1442“ ist nicht belegt, n. 16 kündigt ihn für den
  15. April an.
- **Gemma:** genannte Orte passen zu den Regesten. Es fehlen Häufigkeiten und wichtige Orte wie Linz,
  Nürnberg und Köln, weil nur 25 Treffer ausgewertet wurden.
- **Lightning:** genannte Orte belegt, die Rangfolge ist falsch: Hainburg steht vor Graz. Linz fehlt.
- **Ultra:** wertet als einziges Modell gezielt die 410 Regesten mit Frankfurt als Empfänger aus
  (Wiener Neustadt 73, Graz 64, Wien 57). Die Zahlen stimmen. Es sind aber 41 Orte, nicht 42.

#### Frage 3: Privilegien

**Referenz:** laut Extraktion Privilegien an die Stadt u. a. in n. 31, 42, 85, 149, 214, 412, 419,
426, 729, 748, 767, 776, 861, 862 und 879.

- **Qwen:** die zitierten Bestätigungen passen (n. 31, 37, 214, 233, 500, 527), auch der Hinweis, dass
  n. 500 nicht besiegelt wurde. Es fehlen u. a. das Stadtgericht (n. 412, 419), die Quelle in Soden
  (n. 861) und die Fischerei im Main (n. 862).
- **Gemma:** zitierte Regesten passen weitgehend, die Auswahl endet aber 1444. Alles Spätere fehlt.
- **Lightning:** Auswahl endet 1459. Die Steuer in n. 73 beträgt 928 Gulden, nicht 190.
- **Ultra:** die zitierten Regesten passen, auch n. 276–280 zum Schutz der Messen. Alles nach 1458
  fehlt.

#### Frage 4: Steuern

**Referenz:** Stadtsteuer zum Martinstag, 1114 Pfund Heller abzüglich 3 1/2 Schilling bzw. 928 Gulden
(n. 21, 25, 215, 226).

- **Qwen:** Stadtsteuer richtig. Judensteuern stehen unter den Abgaben der Stadt, n. 61 betrifft
  aber die Juden in mehreren Bistümern und in Baden.
- **Gemma:** Fälligkeit und Gulden richtig und gut belegt. „1114 Pfennig“ ist falsch, gemeint sind
  Pfund Heller.
- **Lightning:** nennt für 1437 „1404 Pfund“ statt 1114. Außerdem rechnet es 10.466 Gulden aus n. 911
  Frankfurt zu, das waren die Steuern der Reichsstädte im Elsass.
- **Ultra:** verworfen. Auch der korrigierte Entwurf enthielt Nummern, die nicht abgerufen wurden,
  z. B. „Chmel, Anh. n. 23“.

#### Frage 5: Landfrieden

**Referenz:** n. 41.

- **Qwen:** kein Fehler gefunden. Die Antwort weist darauf hin, dass der Text gekürzt vorliegt.
- **Gemma:** weitgehend richtig. „under augen“ wird als „unter Zeugen“ erklärt, das steht nicht im
  Regest.
- **Lightning:** erklärt das Judenprivileg n. 33 zum Teil des Landfriedens. Die Regeln zu Fehde und
  Pfändung fehlen, weil n. 41 nicht vollständig abgerufen wurde.
- **Ultra:** ausführlichste Antwort, mit Hinweis auf den gekürzten Text. Dass Pfänder „öffentlich“
  verkauft werden, steht nicht im Regest.
- **Alle:** Die Bestimmungen nach dem Bauernschutz fehlen, weil `get_regest` den Text nach
  4.000 Zeichen kürzt.

#### Frage 6: Kanzleibeamte

**Referenz:** 18 Relatoren (Ungnad 8, Rot 7, Zeidler 4, Pfullendorf 4), 25 Registratoren (Widerl 18,
Pernwert 16, Snitzer 11, Geisler 8, Hecht 8, Wurm 7, Kolbeck 7).

- **Qwen:** Zahlen richtig, alle zwölf Beispielregesten passen zur Person.
- **Gemma:** Namen und Gesamtzahlen richtig, aber keine Häufigkeiten und keine Regesten als Beleg.
- **Lightning:** Zahlen richtig, kein Regest als Beleg.
- **Ultra:** beide Listen mit richtigen Häufigkeiten. Falsch ist nur, dass Ungnad in n. 21–25
  durchgehend Relator sei: In n. 21 ist es Leubing, belegt ist Ungnad in n. 25.

#### Frage 7: Befehle an den Rat

**Referenz:** u. a. n. 2, 3, 13 sowie n. 35 und 36 (Vollzug der Acht gegen die Städte im Raum Lüttich
bzw. gegen Hans von Hemstet und niederländische Städte).

- **Qwen:** n. 35 und 36 mit allen Betroffenen richtig, dazu n. 2, 3 und 13. Es ist nur eine Auswahl.
- **Gemma:** n. 35 und 36 fehlen. Die Antwort behauptet deshalb, die Befehle hätten sich gegen
  niemanden gerichtet. Das ist falsch.
- **Lightning:** n. 35 und 36 fehlen. Befehle hätten sich „gegen Konrad von Weinsberg“ gerichtet, er
  sollte die Steuer aber nur entgegennehmen. Quittungen werden als Befehle gezählt. Die fünf Links zu
  n. 21–25 im Text sind erfunden.
- **Ultra:** n. 35 und 36 mit allen Betroffenen richtig, dazu n. 107. Der Bruder in n. 32 wird im
  Regest genannt (Wilhelm von Ingelheim), die Antwort bestreitet das.

#### Frage 8: Entwicklung über die Jahrzehnte

**Referenz:** 1440er 171, 1450er 124, 1460er 198, 1470er 328, 1480er 189, 1490er 44; zusammen 1.054.

- **Qwen:** alle Zahlen richtig, die Deutung ist falsch. Gezählt sind alle Regesten in Heft 4, nicht
  die in Frankfurt ausgestellten Urkunden. Sie belegen also keine Aufenthalte des Königs.
- **Gemma, Lightning, Ultra:** alle Zahlen richtig, keine falsche Deutung.

#### Frage 9: Mitempfänger

**Referenz:** Eberhard III. von Eppstein-Königstein 8, Worms 8; je 6 u. a. Friedberg, Gelnhausen,
Speyer und Wetzlar. Ohne die Untereinträge von Frankfurt hat Worms 7, beide Werte sind richtig.

- **Qwen:** geprüfte Zahlen richtig. „278 gemeinsame Regeste“ ist falsch, 278 ist die Zahl der
  Mitempfänger. Kein Regest ist zitiert.
- **Gemma:** Namen und „278 weitere Empfänger“ richtig. Häufigkeiten und zitierte Regesten fehlen.
- **Lightning:** geprüfte Häufigkeiten richtig und mit Regesten belegt. Auch hier sind 278 Mitempfänger
  als 278 Regesten bezeichnet.
- **Ultra:** beste Antwort: 278 richtig gedeutet, Regesten je Mitempfänger. Kleiner Fehler: Burg
  Friedberg hat 5 gemeinsame Regesten, nicht 4.

#### Frage 10: Begünstigte Personen

**Referenz:** 160 Einträge, u. a. Maximilian I. 6, Albrecht Achilles 5, Adolf II. von Mainz 5, Johann
von Linden 4.

- **Qwen:** geprüfte Häufigkeiten richtig. „Peter Menger“ ist falsch, der Eintrag heißt Hans Menger.
- **Gemma:** Namen passen, Häufigkeiten fehlen.
- **Lightning:** Zahlen richtig, nennt aber auch Gruppen wie die Frankfurter Juden.
- **Ultra:** geprüfte Häufigkeiten richtig, fünf passende Regesten zitiert.
- **Qwen, Gemma, Lightning:** kein Regest zitiert.
- **Alle:** Genannt werden alle Begünstigten in Heft 4, nicht nur Personen aus
  Frankfurt.

### Akzeptanzkriterien

| Kriterium | Ergebnis |
|---|---|
| Für jede Frage und jeden Dienst: richtig, Quellen korrekt, nichts erfunden | nicht erfüllt: 7 von 40 Antworten ohne gefundenen Fehler; beide Dienste getestet |
| Fragen 1, 2, 5, 8 und 9 liefern richtige Antworten mit Regestenlinks | nicht erfüllt: ohne Fehler sind nur Frage 5 (Qwen) und Frage 8 (Gemma, Lightning, Ultra) |

### Befunde

1. **Gekürzte Kurztexte:** `search_regesta` liefert je Regest höchstens 300 Zeichen. Bei n. 35 und 36
   fehlt dadurch, gegen wen sich die Acht richtet, und Qwen und Gemma ergänzen falsch. Mit
   dem Volltext (Frage 7, Qwen und Ultra) stimmt die Antwort.
2. **Nur die ersten Treffer:** Die Modelle werten oft nur die ersten 25 bis 50 Treffer aus. Spätere
   Regesten fehlen dann, vor allem bei Frage 3.
3. **Fehlende Belege:** Regesten zitieren bei Frage 6 nur Qwen und Ultra, bei Frage 9 nur Lightning und
   Ultra, bei Frage 10 nur Ultra.
4. **Falsche Links (behoben):** Während des Tests mit Qwen und Gemma führten alle Regestenlinks auf „Fehler 404“. Seit
   #100 kommen sie aus der Datenbank. Nachtest auf `45c85c4` mit Frage 5 (Qwen): Die App zeigt für
   n. 41 den richtigen Link, er öffnet das passende Regest.
5. **Datum als Bereich gelesen (Korrektur in PR #103):** Die Prüfung im Backend liest „n. 21 – 30. Mai 1442“ als
   Bereich n. 21–30 und verwirft die Antwort. Das passt zu den abgelehnten Nummern bei Frage 1 (Ultra):
   21-30, 22-31, 26-4. „n. 21 – 1442 Mai 30“ wird richtig erkannt.
   Nachtest mit der Korrektur, Frage 1 zweimal mit Ultra: Beide Antworten kommen durch und nennen alle
   19 Regesten. Sie wären „teilweise“: n. 21 nennt 1510 statt 1114 Pfund, und einmal ist bei n. 35
   Nürnberg als geächtete Stadt erfunden.
6. **Links im Antworttext (offen):** Das Backend prüft Signaturen, aber keine Links im Text. Lightning
   gab fünf erfundene Links aus. Die Links in der Quellenliste kommen aus der Datenbank.

### Für die Demo

- **Modell:** Ultra, sobald PR #103 gemergt ist. Es liefert die meisten Belege und im Test keine
  insgesamt falsche Antwort. Ohne die Korrektur ist Qwen die sichere Wahl.
- **Nicht geeignet:** Lightning ist am schnellsten, hat aber drei falsche Antworten.
- **Gute Fragen:** 5, 6 und 7 (Qwen und Ultra), 8 für die Zeitleiste, 9 und 10 mit Ultra.

---

## Demo-Drehbuch (5 Minuten, #37)

Ablauf mit drei Fragen für die Demo zu Meilenstein 2. Modell: Qwen über den THM-Server
(`LLM_MODEL=Qwen3.6-35B-A3B-GGUF-UD-Q8_K_XL`). Die Fragen und Antwortzeiten stammen aus dem
[Testprotokoll](#testprotokoll-zehn-fragen-mit-vier-sprachmodellen-34), die Zeiten können abweichen. Wartezeiten zum Erklären nutzen.

### Ablauf

| Zeit | Schritt | Was man zeigt |
|---|---|---|
| 0:00–0:30 | **Einstieg** | Ziel: Chatbot zu den Regesten Friedrichs III. mit Schwerpunkt Frankfurt (RI XIII, Heft 4). Aufbau: Neo4j, MCP-Server, Backend mit LLM, Frontend. |
| 0:30–1:45 | **Frage 1:** *Was regelte der Frankfurter Landfrieden von 1442?* (ca. 30 s) | Während der Antwort: die Tool-Aufrufe live im Chat. Danach: Antwort mit Signatur H. 4 n. 41, Quellenliste, Reiter **Quellenansicht**, Klick auf den Link zu regesta-imperii.de. |
| 1:45–2:45 | **Frage 2:** *Wie entwickelte sich der Kontakt zu Frankfurt über die Jahrzehnte?* (ca. 20 s) | Reiter **Zeitleiste** mit 1440er bis 1490er (Höhepunkt 1470er: 328). Klick auf einen Balken öffnet die Liste der Regesten. |
| 2:45–4:00 | **Frage 3:** *Von welchen Orten aus stellte Friedrich III. die Urkunden in Heft 4 aus?* (ca. 40 s) | Reiter **Karte** mit den Ausstellungsorten: Wiener Neustadt 132, Graz 110, Wien 100, Frankfurt 41 und weitere. |
| 4:00–4:30 | **Belege und Kosten** | Im Chat: unter **Einstellungen** „Token-Verbrauch anzeigen“ einschalten. Dazu sagen: Jede genannte Regestennummer wird gegen die abgerufenen Daten geprüft, unbelegte Antworten gibt die App nicht aus. |
| 4:30–5:00 | **Ausblick** | Personennetzwerk und Steckbrief sind vorbereitet, aber noch leer. Grenzen aus dem Testprotokoll: gekürzte Texte, Fehler beim Zusammenfassen. |

### Reservefragen

Nur stellen, wenn Zeit übrig ist oder eine Hauptfrage ausfällt.

- **Welche Kanzleibeamten wirkten an den Frankfurter Urkunden mit?** (ca. 75 s) Zeigt die Rollen aus
  dem Register (Relator, Registrator) mit Häufigkeiten und Belegen. Mit Qwen richtig beantwortet.
- **Welche Befehle erteilte der König dem Rat von Frankfurt, und gegen wen richteten sie sich?**
  (ca. 110 s) Zeigt, dass das Modell ganze Regesten nachliest: die Acht gegen Lüttich, Maastricht und
  Städte in den Niederlanden. Mit Qwen richtig beantwortet, für die Hauptrunde aber zu lang.

### Nicht verwenden

- **Von wo aus schrieb Friedrich an Frankfurt?** Das Modell liest „an Frankfurt“ manchmal als Empfänger
  und zählt nach Ort statt das Itinerar abzurufen. Dann bleibt die Karte leer und die Zahlen gelten für
  ganz RI XIII. Stattdessen Frage 3 in der Form oben stellen.
- **Welche Urkunden stellte Friedrich III. 1442 in Frankfurt aus?** Die Liste ist lang, und bei
  n. 35 und 36 geben die Modelle die Acht oft falsch wieder.
- **Personennetzwerk und Steckbrief nicht anklicken.** Dort steht nur ein Platzhalter.

### Vorbereitung

1. Vor der Demo `docker compose up -d --build backend` ausführen, damit der aktuelle Stand und Qwen
   geladen sind.
2. Einen neuen Chat öffnen, damit keine älteren Antworten mit falschen Links sichtbar sind (#100).
3. Alle drei Fragen einmal vorab stellen, um zu prüfen, ob der THM-Server erreichbar ist.

### Plan B

Bildschirmaufnahme dieses Ablaufs, falls Netz oder LLM-Dienst ausfallen.
