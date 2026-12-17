# Testprotokoll: zehn Fragen mit zwei Sprachmodellen (#34)

**Ergebnis:** Die Akzeptanzkriterien von #34 sind nicht vollständig erfüllt. Von 20 Antworten sind
4 richtig, 15 teilweise richtig und 1 falsch. Zahlen aus den Tools stimmen durchgehend. Fehler
entstehen dort, wo das Modell gekürzte Regesten zusammenfasst oder Zahlen deutet.

## Testaufbau

| | |
|---|---|
| Datum | 17.12.2026 |
| Stand | `main`, Commit `cd9105c` (vor der Linkkorrektur #100) |
| Daten | Neo4j-Instanz des Projekts, Standardbereich RI XIII, Heft 4 |
| Modell A | `Qwen3.6-35B-A3B-GGUF-UD-Q8_K_XL` |
| Modell B | `gemma-4-26B-A4B-it-GGUF-UD-Q8_K_XL` |
| Ablauf | jede Frage einmal je Modell, ohne Verlauf, über die Schnittstelle des Backends |
| Vergleich | Abfragen in Neo4j und Volltexte der zitierten Regesten |

**Einschränkungen**

- #34 verlangt „beide LLM-Dienste“. Beide Modelle laufen auf demselben THM-Dienst. Ein zweiter
  Dienst wurde nicht getestet.
- Jede Frage lief nur einmal je Modell. Antworten können bei einer Wiederholung abweichen.
- Geprüft wurden die zentralen Aussagen und Zahlen, nicht jeder einzelne Satz.

**Bewertung**

- **richtig:** kein Fehler gefunden, Belege passen
- **teilweise:** Kern stimmt, aber einzelne Fehler, Lücken oder fehlende Belege
- **falsch:** eine Hauptaussage widerspricht den Regesten

## Übersicht

| Nr. | Frage | Qwen | Zeit | Gemma | Zeit |
|---|---|---|---|---|---|
| 1 | Welche Urkunden stellte Friedrich III. 1442 in Frankfurt aus? | teilweise | 111 s | teilweise | 128 s |
| 2 | Von wo aus schrieb Friedrich an Frankfurt? | teilweise | 55 s | teilweise | 91 s |
| 3 | Welche Privilegien bestätigte oder verlieh Friedrich der Stadt Frankfurt? | teilweise | 180 s | teilweise | 86 s |
| 4 | Welche Steuern zahlte Frankfurt an den König? | teilweise | 55 s | teilweise | 90 s |
| 5 | Was regelte der Frankfurter Landfrieden von 1442? | richtig | 31 s | teilweise | 37 s |
| 6 | Welche Kanzleibeamten wirkten an den Frankfurter Urkunden mit? | richtig | 76 s | teilweise | 61 s |
| 7 | Welche Befehle erteilte der König dem Rat von Frankfurt, und gegen wen richteten sie sich? | richtig | 111 s | **falsch** | 150 s |
| 8 | Wie entwickelte sich der Kontakt zu Frankfurt über die Jahrzehnte? | teilweise | 21 s | richtig | 17 s |
| 9 | Welche anderen Städte und Herren wurden zusammen mit Frankfurt angeschrieben? | teilweise | 90 s | teilweise | 65 s |
| 10 | Welche einzelnen Personen begünstigte der König in Frankfurt? | teilweise | 84 s | teilweise | 44 s |
| | **Summe** | 3 richtig, 7 teilweise | 814 s | 1 richtig, 8 teilweise, 1 falsch | 769 s |

## Einzelergebnisse

Alle Nummern ohne weitere Angabe stehen für `[RI XIII] H. 4 n. …`.

### Frage 1: Urkunden 1442

**Referenz:** 19 Regesten vom 30.05. bis 14.08.1442 (n. 21–27 und 30–41).

- **Beide:** alle 19 Regesten genannt und zitiert. n. 35 und 36 sind falsch wiedergegeben:
  Frankfurt soll die Acht gegen andere Städte (u. a. Lüttich und Maastricht, Leiden und Delft)
  vollziehen. Die Antworten behaupten, die Acht gegen Frankfurt werde aufgehoben.
- **Qwen:** n. 32 nennt den Bruder „Wilhelm vom Stein“, richtig ist Wilhelm von Ingelheim.
- **Gemma:** n. 32 macht aus Katharina von Ingelheim, der Witwe Hugels vom Stein, zwei Personen.
  n. 41 (Landfrieden) bleibt unklar beschrieben.

### Frage 2: Ausstellungsorte

**Referenz:** Wiener Neustadt 132, Graz 110, Wien 100, Linz 46, Frankfurt 41, Nürnberg 27, Köln 23;
ohne Ort 442.

- **Qwen:** alle Zahlen richtig. Der „Hoftag von Mai 1442“ ist nicht belegt, n. 16 kündigt ihn für den
  15. April an.
- **Gemma:** genannte Orte passen zu den Regesten. Es fehlen Häufigkeiten und wichtige Orte wie Linz,
  Nürnberg und Köln, weil nur 25 Treffer ausgewertet wurden.

### Frage 3: Privilegien

**Referenz:** laut Extraktion Privilegien an die Stadt u. a. in n. 31, 42, 85, 149, 214, 412, 419,
426, 729, 748, 767, 776, 861, 862 und 879.

- **Qwen:** die zitierten Bestätigungen passen (n. 31, 37, 214, 233, 500, 527), auch der Hinweis, dass
  n. 500 nicht besiegelt wurde. Es fehlen u. a. das Stadtgericht (n. 412, 419), die Quelle in Soden
  (n. 861) und die Fischerei im Main (n. 862).
- **Gemma:** zitierte Regesten passen weitgehend, die Auswahl endet aber 1444. Alles Spätere fehlt.

### Frage 4: Steuern

**Referenz:** Stadtsteuer zum Martinstag, 1114 Pfund Heller abzüglich 3 1/2 Schilling bzw. 928 Gulden
(n. 21, 25, 215, 226).

- **Qwen:** Stadtsteuer richtig. Judensteuern stehen unter den Abgaben der Stadt, n. 61 betrifft
  aber die Juden in mehreren Bistümern und in Baden.
- **Gemma:** Fälligkeit und Gulden richtig und gut belegt. „1114 Pfennig“ ist falsch, gemeint sind
  Pfund Heller.

### Frage 5: Landfrieden

**Referenz:** n. 41.

- **Qwen:** kein Fehler gefunden. Die Antwort weist darauf hin, dass der Text gekürzt vorliegt.
- **Gemma:** weitgehend richtig. „under augen“ wird als „unter Zeugen“ erklärt, das steht nicht im
  Regest.
- **Beide:** Die Bestimmungen nach dem Bauernschutz fehlen, weil `get_regest` den Text nach
  4.000 Zeichen kürzt.

### Frage 6: Kanzleibeamte

**Referenz:** 18 Relatoren (Ungnad 8, Rot 7, Zeidler 4, Pfullendorf 4), 25 Registratoren (Widerl 18,
Pernwert 16, Snitzer 11, Geisler 8, Hecht 8, Wurm 7, Kolbeck 7).

- **Qwen:** Zahlen richtig, alle zwölf Beispielregesten passen zur Person.
- **Gemma:** Namen und Gesamtzahlen richtig, aber keine Häufigkeiten und keine Regesten als Beleg.

### Frage 7: Befehle an den Rat

**Referenz:** u. a. n. 2, 3, 13 sowie n. 35 und 36 (Vollzug der Acht gegen die Städte im Raum Lüttich
bzw. gegen Hans von Hemstet und niederländische Städte).

- **Qwen:** n. 35 und 36 mit allen Betroffenen richtig, dazu n. 2, 3 und 13. Es ist nur eine Auswahl.
- **Gemma:** n. 35 und 36 fehlen. Die Antwort behauptet deshalb, die Befehle hätten sich gegen
  niemanden gerichtet. Das ist falsch.

### Frage 8: Entwicklung über die Jahrzehnte

**Referenz:** 1440er 171, 1450er 124, 1460er 198, 1470er 328, 1480er 189, 1490er 44; zusammen 1.054.

- **Qwen:** alle Zahlen richtig, die Deutung ist falsch. Gezählt sind alle Regesten in Heft 4, nicht
  die in Frankfurt ausgestellten Urkunden. Sie belegen also keine Aufenthalte des Königs.
- **Gemma:** alle Zahlen richtig, keine Deutung.

### Frage 9: Mitempfänger

**Referenz:** Eberhard III. von Eppstein-Königstein 8, Worms 8; je 6 u. a. Friedberg, Gelnhausen,
Speyer und Wetzlar. Ohne die Untereinträge von Frankfurt hat Worms 7, beide Werte sind richtig.

- **Qwen:** geprüfte Zahlen richtig. „278 gemeinsame Regeste“ ist falsch, 278 ist die Zahl der
  Mitempfänger. Kein Regest ist zitiert.
- **Gemma:** Namen und „278 weitere Empfänger“ richtig. Häufigkeiten und zitierte Regesten fehlen.

### Frage 10: Begünstigte Personen

**Referenz:** 160 Einträge, u. a. Maximilian I. 6, Albrecht Achilles 5, Adolf II. von Mainz 5, Johann
von Linden 4.

- **Qwen:** geprüfte Häufigkeiten richtig. „Peter Menger“ ist falsch, der Eintrag heißt Hans Menger.
- **Gemma:** Namen passen, Häufigkeiten fehlen.
- **Beide:** kein Regest zitiert. Genannt werden alle Begünstigten in Heft 4, nicht nur Personen aus
  Frankfurt.

## Akzeptanzkriterien

| Kriterium | Ergebnis |
|---|---|
| Für jede Frage und jeden Dienst: richtig, Quellen korrekt, nichts erfunden | nicht erfüllt: 4 von 20 Antworten ohne gefundenen Fehler, zweiter Dienst nicht getestet |
| Fragen 1, 2, 5, 8 und 9 liefern richtige Antworten mit Regestenlinks | nicht erfüllt: die Tool-Zahlen stimmen, aber nur Frage 5 (Qwen) und Frage 8 (Gemma) sind ohne Fehler |

## Befunde

1. **Gekürzte Kurztexte:** `search_regesta` liefert je Regest höchstens 300 Zeichen. Bei n. 35 und 36
   fehlt dadurch, gegen wen sich die Acht richtet, und beide Modelle ergänzen falsch. Mit dem
   Volltext (Frage 7, Qwen) stimmt die Antwort.
2. **Nur die ersten Treffer:** Gemma wertet oft nur 25 Treffer aus. Spätere Regesten fehlen dann
   (Fragen 2 und 3).
3. **Fehlende Belege:** Bei den Fragen 9 und 10 zitiert kein Modell Regesten, bei Frage 6 nur Qwen.
4. **Falsche Links (behoben):** Während des Tests führten alle Regestenlinks auf „Fehler 404“. Seit
   #100 kommen sie aus der Datenbank. Nachtest auf `45c85c4` mit Frage 5 (Qwen): Die App zeigt für
   n. 41 den richtigen Link, er öffnet das passende Regest.

## Für die Demo

- **Modell:** Qwen. Es liefert mehr Belege und beantwortet Frage 7 richtig.
- **Gut geeignet:** Fragen 5, 6 und 7. Frage 8 zeigt die Zeitleiste, den Deutungstext dabei nicht
  übernehmen.
- **Mit Vorsicht:** Frage 1, wegen n. 35 und 36.
