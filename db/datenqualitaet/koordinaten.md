# Koordinaten der Ausstellungsorte – Regesta-Imperii-Chatbot

**Stand:** 05.12.2026

Datenbank RI-alles (Neo4j 5.26), #11.

## Wo die Koordinaten liegen

- Die Koordinaten stehen **direkt am Regest** und kommen aus RI-Places:
  - `r.latitude` und `r.longitude` als Text, teils mit Leerzeichen am Ende
  - `r.latLong`
  - `r.nLatLong` als `point` (WGS 84)
  - Für Abfragen und die Karte am besten `nLatLong` verwenden.
- Der Ausstellungsort selbst steht in `r.placeOfIssue`, in der Originalschreibweise in `r.origPlaceOfIssue`.
- Zusätzlich verweist `(r)-[:HAS_ANNOTATION]->(:Annotation {type:'ri:placeOfIssue'})-[:REFERS_TO]->(:Place)` auf den Registerort. Die `Place`-Knoten haben **keine** Koordinaten.
- Andere Knoten mit Koordinaten gibt es außer `Collection` nicht.

## Heft 4 (Frankfurt)

| | Regesten |
|---|---:|
| Regesten in H. 4 | 1.054 |
| mit Ausstellungsort | 612 |
| davon mit Koordinaten | **612 (100 %)** |
| Platzhalter „-“ (erschlossene Stücke, Deperdita) | 441 |
| ohne `placeOfIssue` (n. 377) | 1 |

- **Alle 48 Ausstellungsorte in Heft 4 haben Koordinaten.** Die Liste der Orte ohne Koordinaten ist für Heft 4 also leer.
- Die 442 Regesten ohne Ort haben keinen bekannten Ausstellungsort:
  - Es sind meist erschlossene Ladungen, Mandate oder Urteile mit Datum in eckigen Klammern.
  - `origPlaceOfIssue` lautet dort `[-]` oder `o. O.`.
  - Sie gehören nicht auf die Karte und müssen in Abfragen ausgeschlossen werden (siehe Fallstricke im Arbeitsplan).
- Die häufigsten Orte sind Wiener Neustadt (132), Graz (110), Wien (100), Linz an der Donau (46) und Frankfurt am Main (41).

### Auffällige Koordinaten

Zwei Werte sind ungenau, sie fallen auf einer Karte auf:

| Ort | in der DB | tatsächlich (etwa) | Abweichung |
|---|---|---|---|
| Graz (110 Regesten) | 47.0400, 15.2600 | 47.0707, 15.4395 | ca. 14 km westlich |
| Venedig (1 Regest) | 45.2626, 12.1935 | 45.4408, 12.3155 | ca. 22 km südlich |

Korrigiert wird hier nichts; das gehört zum Issue „fehlende Koordinaten ergänzen“ in W2.

## Ganz RI XIII (zur Einordnung)

| | Regesten |
|---|---:|
| Regesten | 26.067 |
| mit Ausstellungsort | 20.388 |
| davon mit Koordinaten | 18.042 (88,5 %) |
| ohne Koordinaten | 2.346 an 137 Orten |

- **2.178 der 2.346 Lücken stammen von „Neustadt“ im Chmel-Band.** Gemeint ist Wiener Neustadt, das in den Heften Koordinaten hat. Diese eine Zuordnung zu ergänzen schließt etwa 93 % der Lücken.
- Die übrigen 136 Orte haben zusammen 168 Regesten ohne Koordinaten, meist kleine Orte im Chmel-Band und in Suppl. 1.
- Frankfurt ist nie betroffen.
- Vollständige Liste: [orte_ohne_koordinaten_ri13.csv](orte_ohne_koordinaten_ri13.csv) mit Ausstellungsort, Regesten, davon ohne Koordinaten und Hefte.

## Abfragen

Abdeckung pro Ausstellungsort in Heft 4:

```cypher
MATCH (:Department {label:'RI13'})<-[:PART_OF]-(:Volume {label:'4'})<-[:PART_OF]-(r:Regesta)
WHERE r.placeOfIssue IS NOT NULL AND NOT trim(r.placeOfIssue) IN ['-', '']
RETURN r.placeOfIssue AS ort, count(r) AS regesten,
       sum(CASE WHEN r.nLatLong IS NOT NULL THEN 1 ELSE 0 END) AS mit_koordinaten
ORDER BY regesten DESC
```

Orte ohne Koordinaten in ganz RI XIII; Grundlage der CSV, dort sind die Hefte sortiert:

```cypher
MATCH (:Department {label:'RI13'})<-[:PART_OF]-(v:Volume)<-[:PART_OF]-(r:Regesta)
WHERE r.placeOfIssue IS NOT NULL AND NOT trim(r.placeOfIssue) IN ['-', '']
WITH trim(r.placeOfIssue) AS ort, v.label AS heft, r
WITH ort, count(r) AS regesten, sum(CASE WHEN r.nLatLong IS NULL THEN 1 ELSE 0 END) AS ohne,
     collect(DISTINCT CASE WHEN r.nLatLong IS NULL THEN heft END) AS hefte
WHERE ohne > 0
RETURN ort, regesten, ohne, hefte ORDER BY ohne DESC, ort
```

Wichtig: `Volume {label:'4'}` immer über `Department {label:'RI13'}` filtern. In RI-alles gibt es den Bandnamen „4“ auch in anderen Abteilungen; ohne Filter zählt man 1.271 statt 1.054 Regesten.
