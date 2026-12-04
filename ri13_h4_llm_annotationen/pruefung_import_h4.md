# Prüfung: Import der LLM-Ergänzung H. 4 und Abfragen zu Frage 3, 7, 10

Issue #8 · geprüft am 04.12.2026 in der lokalen Instanz (Neo4j 5.26, Import aus `docker compose`).

Vergleichsgrundlage: Abschnitt 2.3 in [neu_Aufgabe1_Frankfurt_RI_XIII_H4.md](neu_Aufgabe1_Frankfurt_RI_XIII_H4.md).

## 1. Import

```bash
docker cp ri13_h4_llm_annotationen/import_llm_annotationen.cypher gbs-projekt-neo4j-1:/tmp/import_llm.cypher
docker exec gbs-projekt-neo4j-1 cypher-shell -u neo4j -p password -f /tmp/import_llm.cypher
```

Laufzeit etwa 20 s.

| Prüfung | Erwartet | Ergebnis |
|---|---|---|
| `ri:legalAct` | 1.101 | **1.101** |
| `ri:appearsIn` (LLM-Rollen) | 1.456 | **1.456** |
| Rechtsakte am Regest (`(Regesta)-[:HAS_ANNOTATION]->(a)`) | alle | alle 1.101 |
| Rollen mit Entity und Regest (`(Entity)-[:HAS_ANNOTATION]->(a)-[:REFERS_TO]->(Regesta)`) | alle | alle 1.456 |
| Verteilung `act` und `role` | wie Abschnitt 5.1 | identisch |

Kontrolle:

```cypher
MATCH (a:Annotation) WHERE a.importKey STARTS WITH 'llm-v1:H4:'
RETURN a.type, count(*);
```

## 2. Frage 3: Privilegien für Frankfurt

Abfrage wie im Dokument (LLM-Rolle `beneficiary` oder Register-Rolle `empfaenger`).

| | Dokument | Ergebnis |
|---|---|---|
| Privilegienakte in ganz H. 4 | 60 (36 Verleihungen, 24 Bestätigungen) | **60** (36 / 24) |
| Treffer der Abfrage | 25 Regesten, eines davon falsch (n. 426) | **26 Akte in 25 Regesten** (16 Verleihungen, 10 Bestätigungen) |
| ohne n. 426 | 25 Akte in 24 Regesten (15 / 10) | 25 Akte in 24 Regesten (15 / 10) |

n. 426 ist eine Verleihung an die Mainzer Stiftsgeistlichkeit, Frankfurt ist dort nur Empfänger. **Plausibel**, die bekannte Lücke bleibt: Die Abfrage braucht `empfaenger` als Ersatz für fehlende `beneficiary`-Rollen und liefert dadurch einen falschen Treffer.

## 3. Frage 7: Befehle an den Rat und Betroffene

| | Dokument | Ergebnis |
|---|---|---|
| Regesten mit Frankfurt als Empfänger | 389 | **389** |
| Akte (mandate, summons, prohibition, ban_enforcement) | 169 in 167 Regesten | **169 in 167** |
| davon Befehle / Ladungen / Verbote / Achtsachen | 108 / 42 / 10 / 9 | 108 / 42 / 10 / 9 |
| Regesten mit `affected` | 93 | **93** |
| häufigste Betroffene | Türken 13, Karl von Burgund 8, Ludwig von Bayern-Landshut 7, Matthias von Ungarn 6, Brügge 5 | identisch |
| Frankfurt selbst `affected` | 4 Fälle | 4 bei Befehlsakten (5 Regesten insgesamt: n. 492, 495, 555, 626, 842) |

**Plausibel.** Abweichung in der Abfrage: Die Cypher-Abfrage im Dokument filtert **nicht** auf Frankfurt als Empfänger und liefert 573 Akte in 560 Regesten (ganz H. 4). Die Zahlen im Dokument gelten nur mit diesem Zusatz:

```cypher
AND EXISTS {
  MATCH (r)<-[:REFERS_TO]-(:Annotation {type:'ri:appearsIn', role:'empfaenger'})
        <-[:HAS_ANNOTATION]-(:Place {label:'Frankfurt (Hessen), Stadt'})
}
```

## 4. Frage 10: Begünstigte Personen

| | Dokument | Ergebnis |
|---|---|---|
| Begünstigte in Regesten an Frankfurt | 55 Personen, 70 Rollen | **55 Personen, 70 Rollen** |
| zugehörige Akte | vor allem Befehle (29) und Bitten (21) | Befehle **36**, Bitten 21, Verbote 8 |
| Beispiele (Waldner, Steeg, Nachtrabe …) | genannt | vorhanden |
| Fürsten als `Person` (Adolf von Mainz, Maximilian, Albrecht von Brandenburg, Ulrich von Württemberg) | 2–3-mal | 2–3-mal |

**Plausibel.** Abweichungen:

- Wie bei Frage 7 fehlt der Frankfurt-Filter in der Cypher-Abfrage des Dokuments. Ohne ihn liefert sie 190 Rollen für 135 Personen in ganz H. 4.
- Die Zahl der Befehle weicht ab (36 statt 29). Gezählt wurden Begünstigten-Rollen in Regesten mit einem Befehl. Wie die 29 im Dokument gezählt wurden, ist unklar.
- Der Fallstrick bestätigt sich: Unter den häufigsten „Personen“ stehen Fürsten. Für die Antwort im Chatbot müssen sie gefiltert oder getrennt ausgegeben werden.

## 5. Weitere Befunde

- Die Annotationen haben **kein Feld `confidence`**, obwohl Abschnitt 5.2/5.3 es vorsieht. Vorhanden sind `evidence`, `evidence_field`, `source`, `model`, `prompt_version`, `status`, `created`. Für die Extraktion aller Hefte (#13) entscheiden, ob `confidence` dazukommt.
- Für das MCP-Tool `legal_acts` und `regesta_by_entity` (#18, #24): Der Empfänger-Filter muss Parameter sein. Sonst stimmen die Antworten nicht mit den Fragen überein.

## 6. Rückgängig machen

```cypher
MATCH (a:Annotation) WHERE a.importKey STARTS WITH 'llm-v1:H4:' DETACH DELETE a;
```
