# Abfragen auf die LLM-Ergänzung – Regesta-Imperii-Chatbot

**Stand:** 18.12.2026

Abfragen zu den Fragen 3, 7 und 10 auf die Ergänzung v2 (Prompt v2, alle Annotationen `status: 'unreviewed'`), #42.

Die Ergänzung liegt für ganz RI XIII vor: 33.306 Rechtsakte (`ri:legalAct`) und 52.390 Rollen (`ri:appearsIn` mit `source: 'llm'`). Rechtsakte hängen am Regest, Rollen verbinden einen vorhandenen Registereintrag mit dem Regest (Modell in [Aufgabe 1, Abschnitt 5.2](../docs/meilenstein1.md#aufgabe-1-testfragen-und-regionale-ergänzung)).

## Wo die Abfragen liegen

| Frage | Abfrage | Im Chatbot |
| --- | --- | --- |
| 3 Welche Privilegien bestätigte oder verlieh Friedrich der Stadt? | `legal_acts(acts=["privilege_confirmation", "privilege_grant"], heft=…)` in [`mcp/src/ri_mcp/legal_acts.py`](../mcp/src/ri_mcp/legal_acts.py) | über das Tool `legal_acts` (#43) |
| 7 Welche Befehle erteilte der König dem Rat, und gegen wen? | `legal_acts(acts=["mandate", "summons", "ban_enforcement", "prohibition"], heft=…)`; Betroffene stehen in `roles` mit `role: "affected"` | über das Tool `legal_acts` (#43) |
| 10 Welche einzelnen Personen begünstigte der König? | `find_entity(type="Person", role="beneficiary", heft=…)`, dann `regesta_by_entity` | mit den vorhandenen Tools |

`legal_acts` nutzt dieselben Bausteine wie die übrigen Tools (`mcp/src/ri_mcp/scope.py`): nur RI XIII, ohne Heft keine Chmel-Dubletten, Datum als Spanne, abgelehnte Annotationen (`rejected`) nie, jedes Regest einmal mit allen passenden Rechtsakten. Optional schränkt ein Registereintrag mit Rolle ein, z. B. Frankfurt als Empfänger für „der Stadt“ bzw. „dem Rat“. Jeder Rechtsakt kommt mit `object`, `year_ref`, `amount`, `evidence`, `confidence` und Herkunft (`source`, `prompt_version`, `status`).

Kern der Abfrage für Frage 7 in Heft 4, zum Nachvollziehen im Neo4j Browser:

```cypher
MATCH (:Department {label: 'RI13'})<-[:PART_OF]-(:Volume {label: '4'})<-[:PART_OF]-(r:Regesta)
      -[:HAS_ANNOTATION]->(a:Annotation {type: 'ri:legalAct'})
WHERE a.act IN ['mandate', 'summons', 'ban_enforcement', 'prohibition']
  AND coalesce(a.status, '') <> 'rejected'
WITH r, collect(a.act) AS acts
OPTIONAL MATCH (r)<-[:REFERS_TO]-(p:Annotation {type: 'ri:appearsIn', role: 'affected'})<-[:HAS_ANNOTATION]-(e:Entity)
RETURN r.identifier, acts, collect(DISTINCT e.label) AS betroffen
ORDER BY r.startDate, r.sorting;
```

## Zahlen pro Heft

Zahl der Regesten (nicht der Rechtsakte), gemessen mit `legal_acts`:

| Umfang | Frage 3 | Frage 7 | Frage 7 mit Betroffenen | Frage 10 |
| --- | --- | --- | --- | --- |
| Heft 4 | 49 | 623 | 475 | 160 Personen in 190 Regesten |
| Heft 4, Frankfurt als Empfänger | 19 | 221 | – | – |
| Heft 7 | 59 | 586 | 465 | 194 Personen in 257 Regesten |
| RI XIII ohne Chmel-Dubletten | 4.226 | 10.559 | – | – |
| RI XIII, Frankfurt als Empfänger | 42 | 274 | – | – |

Laufzeit: pro Heft unter 0,2 s, ganz RI XIII rund 6 s.

## Abgleich mit den Erwartungen aus Aufgabe 1

| Frage | Erwartung | Ergebnis |
| --- | --- | --- |
| 3 | n. 31: Bestätigung der beiden Frankfurter Messen | richtig (`privilege_confirmation`) |
| 7 | n. 107: Konrad von Steeg nicht von der Münze verdrängen | richtig (`mandate`, Konrad von Steeg `affected`) |
| 7 | n. 35: Acht gegen Lüttich, Huy, St. Truiden, Maastricht, Tongern | **Lücke:** Akt richtig (`mandate`, `prohibition`), als betroffen ist aber nur Frankfurt eingetragen |
| 10 | Johannes Snyder (n. 110) | richtig (`beneficiary`) |
| 10 | Katharina von Ingelheim (n. 32), Konrad von Steeg (n. 107) | **Lücke:** nicht als `beneficiary` erfasst (n. 32: Ingelheim `affected`; n. 107: Konrad `affected`) |

Die Lücken sind in `mcp/tests/test_legal_acts.py` als `xfail` mit Grund vermerkt und gehen in die Goldstandard-Auswertung (#40). Die Erwartungen werden nicht an die Daten angepasst.
