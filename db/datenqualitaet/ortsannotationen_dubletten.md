# Doppelte Ortsannotationen – Regesta-Imperii-Chatbot

**Stand:** 05.12.2026

Datenbank RI-alles (Neo4j 5.26), #10.

## Befund

Manche Regesten haben zwei `ri:placeOfIssue`-Annotationen:

```cypher
(r:Regesta)-[:HAS_ANNOTATION]->(a:Annotation {type:'ri:placeOfIssue'})-[:REFERS_TO]->(p:Place)
```

| | Heft 4 | ganz RI XIII |
|---|---:|---:|
| Regesten mit zwei Annotationen auf **denselben** Ort | 44 | 1.366 |
| Regesten mit Annotationen auf **verschiedene** Orte | 0 | 29 |

- **Heft 4:**
  - 43 Regesten mit „Linz“ zeigen zweimal auf „Linz an der Donau“, ein Regest (n. 506, „[Völkermarkt]“) zweimal auf „Völkermarkt“.
  - Wer Annotationen statt Regesten zählt, bekommt für Linz 89 statt 46.
- **Ganz RI XIII:**
  - Linz macht 1.303 der 1.366 Fälle aus.
  - Dazu kommen kleinere Fälle, zum Beispiel Brisach → Breisach am Rhein (29), [Augsburg] (9), Feistritz → Windisch-Feistritz (8) und Rotenmann → Rottenmann (3).
- **Die beiden Annotationen sind inhaltlich gleich**, nur die `uuid` unterscheidet sie. Sie zeigen auf denselben `Place`-Knoten.

## Ursache

- Das Importskript (`99_combined-script.cyp`, Schritt „RI-Ausstellungsorte-geo erstellen“) liest `RI-Places.csv` aus dem Regesta-Imperii-Datenrepositorium. Für **jede CSV-Zeile** sucht es alle Regesten mit `origPlaceOfIssue = Original` und legt mit `CREATE` je eine Annotation an.
- In der CSV stehen 682 Schreibweisen (`Original`) mehrfach:
  - **114 davon mit derselben Normalform:** Daraus entstehen die doppelten Annotationen auf denselben Ort. Beispiel: „Linz“ steht als ID 2809 und als ID 7451 in der CSV, beide Male als „Linz an der Donau“ mit denselben Koordinaten.
  - **Die übrigen mit verschiedenen Normalformen:** Daraus entstehen die Annotationen auf verschiedene Orte (siehe unten).
- Die Dubletten entstehen also im Import, nicht in den Regesten. Ein neuer Import (Reseed) erzeugt sie wieder.

## Vorgehen: in Abfragen berücksichtigen, nicht bereinigen

**Die Datenbank bleibt unverändert.** Gründe:
- Jede frisch geseedete Instanz hätte die Dubletten wieder. Eine Bereinigung müsste jedes Teammitglied nach jedem Reseed von Hand nachholen.
- Für Zählungen reicht `DISTINCT`. Die doppelten Annotationen tragen keine abweichende Information.

**Regeln für alle Abfragen (MCP-Tools, Backend, Auswertungen):**
1. Regesten zählen, nicht Annotationen: immer `count(DISTINCT r)`.
2. Den Ort eines Regests über `DISTINCT p` bestimmen. Kommen mehrere verschiedene Orte heraus, gilt der Fall als mehrdeutig (siehe unten).
3. Für Karte und Ortsangaben bevorzugt die Eigenschaften am Regest verwenden: `r.placeOfIssue` und `r.nLatLong`. Sie sind pro Regest eindeutig.
4. Den Platzhalter „-“ ausschließen (siehe [koordinaten.md](koordinaten.md)).

```cypher
// Ausstellungsorte in Heft 4, je Regest einmal gezählt
MATCH (:Department {label:'RI13'})<-[:PART_OF]-(:Volume {label:'4'})<-[:PART_OF]-(r:Regesta)
      -[:HAS_ANNOTATION]->(:Annotation {type:'ri:placeOfIssue'})-[:REFERS_TO]->(p:Place)
WHERE p.label <> '-'
RETURN p.label AS ort, count(DISTINCT r) AS regesten
ORDER BY regesten DESC
```

## Mehrdeutige Orte (29 Regesten, nicht in Heft 4)

| `origPlaceOfIssue` | Annotationen auf | am Regest gesetzt | Regesten |
|---|---|---|---:|
| Baden | „Baden“ und „Baden im Aargau“ | Baden im Aargau (47.47, 8.31) | 28 |
| Prag {recte: Graz} | „Prag“ und „Graz“ | Prag | 1 |

- **Woher kommt der Wert am Regest?** Das Importskript überschreibt `r.placeOfIssue` und die Koordinaten pro CSV-Zeile. Es gewinnt also die zuletzt gelesene Zeile, nicht unbedingt die richtige.
- **Baden:** Die 28 Regesten stammen aus den Heften 1, 12, 13, 19, 20, 26, 37 und Chmel. Bei Friedrich III. kann auch Baden bei Wien gemeint sein. Das ist nicht einzeln geprüft.
- **Prag {recte: Graz}:** Gemeint ist laut Regest Graz.
- **Folge für Heft 4 und den Frankfurt-Fokus:** keine.
- **Weiteres Vorgehen:** Die Korrektur gehört zum W2-Issue „fehlende Koordinaten ergänzen“ (siehe [koordinaten.md](koordinaten.md)).

## Abfragen zum Nachvollziehen

```cypher
// Regesten mit mehreren Ortsannotationen, getrennt nach gleichem und verschiedenem Ort
MATCH (:Department {label:'RI13'})<-[:PART_OF]-(v:Volume)<-[:PART_OF]-(r:Regesta)
      -[:HAS_ANNOTATION]->(a:Annotation {type:'ri:placeOfIssue'})-[:REFERS_TO]->(p:Place)
WITH r, v, count(a) AS anz, count(DISTINCT p) AS orte
WHERE anz > 1
RETURN CASE WHEN orte = 1 THEN 'gleicher Ort' ELSE 'verschiedene Orte' END AS art,
       count(r) AS regesten, sum(CASE WHEN v.label = '4' THEN 1 ELSE 0 END) AS in_h4
```

```cypher
// Häufigste Orte mit doppelter Annotation
MATCH (:Department {label:'RI13'})<-[:PART_OF]-(:Volume)<-[:PART_OF]-(r:Regesta)
      -[:HAS_ANNOTATION]->(a:Annotation {type:'ri:placeOfIssue'})-[:REFERS_TO]->(p:Place)
WITH r, p, count(a) AS anz
WHERE anz > 1
RETURN p.label, r.origPlaceOfIssue, count(r) AS regesten
ORDER BY regesten DESC
```
