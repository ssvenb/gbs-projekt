# Datenbank – Regesta-Imperii-Chatbot

**Stand:** 21.12.2026

Unsere Neo4j-Instanz (5.26, Docker) enthält RI-alles aus dem RAMEN-Importskript. Diese Datei beschreibt, was wir **zusätzlich** anlegen: die LLM-Ergänzung, Indizes, Statusknoten und einen Datenbankbenutzer. Das Schema von RI-alles selbst beschreibt [Meilenstein 1, Aufgabe 1, Abschnitt 1.1](../docs/meilenstein1.md#11-aufbau-von-ri-alles), seine Fallstricke [Aufgabe 2](../docs/meilenstein1.md#aufgabe-2-fallstricke-des-modells).

Wir ändern keine Daten von RI-alles. Neue Angaben kommen nur als eigene `Annotation`-Knoten dazu und lassen sich über `source` von den Registerdaten trennen.

## Ablauf beim ersten Start

Der Dienst `setup` in [`docker-compose.yml`](../docker-compose.yml) führt drei Skripte aus [`import/`](import/) nacheinander aus:

| Schritt | Skript | Ergebnis |
|---|---|---|
| 1 | [`import-once.sh`](import/import-once.sh) | RI-alles in fester Fassung, genau einmal und nur in eine leere Datenbank |
| 2 | [`import-llm-once.sh`](import/import-llm-once.sh) mit [`import-llm.cyp`](import/import-llm.cyp) | LLM-Ergänzung aus [`import/llm/`](import/llm/), wiederaufnehmbar |
| 3 | [`create-mcp-user.sh`](import/create-mcp-user.sh) | Benutzer `mcp` für den MCP-Server |

Jeder weitere Start überspringt fertige Schritte. Feste Datenfassung, Verhalten bei Abbrüchen und Dauer stehen in [CONTRIBUTING.md, Abschnitt „Datenbank und einmaliger Import“](../CONTRIBUTING.md#datenbank-und-einmaliger-import).

## LLM-Ergänzung

Für ganz RI XIII hat ein Sprachmodell aus den Regestentexten **Rechtsakte** und **Rollen** erschlossen ([Extraktion](../extraction/README.md), erlaubte Werte im [Vokabular v2](../extraction/VOKABULAR.md#vokabular-v2-vollständig)). Neue Personen oder Orte legt die Ergänzung nicht an.

### Rechtsakt: `ri:legalAct`

```text
(:Regesta)-[:HAS_ANNOTATION]->(:Annotation {type: 'ri:legalAct'})
```

| Eigenschaft | Inhalt |
|---|---|
| `act` | Rechtsakt aus dem Vokabular, z. B. `privilege_confirmation` |
| `object`, `year_ref`, `amount` | Gegenstand, Bezugsjahr einer Quittung, Betrag; je nach Akt leer |
| `evidence`, `evidence_field` | wörtliche Belegstelle und das Textfeld, aus dem sie stammt (`Summary`, `VersoNote` …) |
| `confidence` | Selbsteinschätzung des Modells (0–1) |
| `source`, `model`, `prompt_version` | immer `llm`, das Modell und die Vokabular-Version (`v2`) |
| `status` | Prüfstatus, siehe [unten](#herkunft-und-prüfstatus) |
| `importKey`, `uuid`, `created` | eindeutiger Schlüssel des Imports, eigene uuid, Zeitpunkt des Imports |
| `type`, `label` | beide `ri:legalAct` |

### Rolle: `ri:appearsIn` mit `source: 'llm'`

```text
(:Entity)-[:HAS_ANNOTATION]->(:Annotation {type: 'ri:appearsIn', source: 'llm'})-[:REFERS_TO]->(:Regesta)
```

Gleiche Form wie die Register-Verknüpfungen von RI-alles, aber als eigener Knoten daneben. Die Register-Verknüpfung bleibt unverändert.

| Eigenschaft | Inhalt |
|---|---|
| `role` | Rolle aus dem Vokabular, z. B. `beneficiary`, `affected`, `relator` |
| `register_role` | Register-Rolle(n) desselben Eintrags in diesem Regest, z. B. `empfaenger`, `nennung` |
| `evidence`, `evidence_field`, `confidence`, `source`, `model`, `prompt_version`, `status`, `importKey`, `uuid`, `created` | wie beim Rechtsakt |
| `type`, `label` | beide `ri:appearsIn` |

Wie sich Rollen der Ergänzung und Register-Rollen unterscheiden, steht im [Vokabular](../extraction/VOKABULAR.md#abgrenzung-zu-den-register-rollen).

### Schlüssel `importKey`

Format `llm-<version>:<heft>:<regest-uuid>:A<i>` für Rechtsakte und `…:R<i>` für Rollen, z. B. `llm-v2:H4:<uuid>:A1`. Der Import legt Knoten mit `MERGE` über diesen Schlüssel an. Ein zweiter Lauf erzeugt deshalb keine Dubletten, ein abgebrochener setzt fort. Regesten findet er über ihre `uuid`, die bei jedem RI-Import gleich bleibt, Entities über die Register-ID (`Annotation {type: 'xmlId'}`).

### Beispiel

Rechtsakte und Rollen eines Regests:

```cypher
MATCH (r:Regesta {identifier: '[RI XIII] H. 4 n. 31'})
OPTIONAL MATCH (r)-[:HAS_ANNOTATION]->(act:Annotation {type: 'ri:legalAct'})
OPTIONAL MATCH (e:Entity)-[:HAS_ANNOTATION]->(role:Annotation {type: 'ri:appearsIn', source: 'llm'})-[:REFERS_TO]->(r)
RETURN act.act, act.object, e.label, role.role, role.register_role, role.status;
```

Die Abfragen für die Testfragen 3, 7 und 10 stehen in [`abfragen_ergaenzung.md`](abfragen_ergaenzung.md).

## Herkunft und Prüfstatus

| `source` | Bedeutung | Stand 19.12.2026 |
|---|---|---|
| `register` | aus RI-alles; die Annotationen haben keine `source`-Eigenschaft, Abfragen nehmen `coalesce(a.source, 'register')` | alle Bestandsdaten |
| `llm` | vom Sprachmodell erschlossen | 33.306 Rechtsakte, 52.390 Rollen |
| `manual` | von uns von Hand angelegt oder korrigiert, mit `reviewed_by`, `reviewed_at`, ggf. `note` | keine |

Jede LLM-Annotation startet mit `status: 'unreviewed'`. Nach einer Prüfung wird sie

- `verified`: bestätigt, `reviewed_by` und `reviewed_at` gesetzt, oder
- `rejected`: falsch. Sie bleibt für die Auswertung gespeichert, der MCP-Server gibt sie aber in keinem Tool aus (MCP-032 in [`mcp/REQUIREMENTS.md`](../mcp/REQUIREMENTS.md)).

Eine inhaltliche Korrektur ist eine neue Annotation mit `source: 'manual'`; die alte wird `rejected`. Bisher ist keine Annotation geprüft, alle 85.696 sind `unreviewed`. Die Bewertung einer Stichprobe ist mit #40 für W4 geplant ([Prüfliste aus dem Pilot](../ri13_h4_llm_annotationen/README.md)).

## Indizes, Constraint und Statusknoten

Zusätzlich zu den Constraints aus dem RAMEN-Skript legen unsere Skripte an:

| Name | auf | angelegt von | Zweck |
|---|---|---|---|
| `import_status_name` (Unique-Constraint) | `ImportStatus.name` | `import-once.sh` | verhindert, dass zwei gleichzeitige `setup` beide importieren |
| `annotation_import_key_rindex` | `Annotation.importKey` | `import-llm.cyp` | `MERGE` beim LLM-Import |
| `annotation_value_index` | `Annotation.value` | `import-llm.cyp` | Entity über die Register-ID finden |
| `regesta_uuid_index` | `Regesta.uuid` | `import-llm.cyp` | Regest über die uuid finden |

Statusknoten `(:ImportStatus)`, abfragbar mit `MATCH (m:ImportStatus) RETURN m`:

| `name` | Eigenschaften |
|---|---|
| `ri-import` | `status` (`running`, `failed`, `complete`), `startedAt`, `finishedAt` bzw. `failedAt` |
| `llm-import` | dieselben, dazu `version` sowie `legalActRows`, `roleRows` und die Zahl der Zeilen ohne Regest, ohne Entity oder mit mehreren Entities (`legalActsWithoutRegesta`, `rolesWithoutRegesta`, `rolesWithoutEntity`, `rolesWithSeveralEntities`) |

## Personennetzwerk (GDS)

Neo4j startet mit dem Plugin Graph Data Science (Community, 2.13) neben APOC (`NEO4J_PLUGINS` in `docker-compose.yml`). Die Kennzahlen werden nicht gespeichert, sondern pro Anfrage in einer Lesetransaktion berechnet (`mcp/src/ri_mcp/gds.py`, #41). So gilt derselbe Umfang wie bei den übrigen Tools: `heft`, Zeitraum, ohne `heft` ganz RI XIII ohne Chmel-Dubletten, abgelehnte LLM-Rollen ausgeschlossen. Die Chmel-Dubletten erkennt der MCP-Server in Python; ein Schritt in `setup` könnte sie nicht ausschließen.

| Schritt | Inhalt |
|---|---|
| Projektion | Personen (`:Person`), die in denselben Regesten vorkommen (`ri:appearsIn`, jede Rolle); ungerichtete Kante mit `weight` = Zahl der gemeinsamen Regesten. Personen ohne gemeinsames Regest fehlen. |
| PageRank | gewichtet, `concurrency: 1` |
| Degree | Zahl der Personen, mit denen jemand gemeinsam vorkommt |
| Louvain | gewichtet, `concurrency: 1`; die Community-Nummern sind nur innerhalb einer Anfrage vergleichbar |
| Ergebnis | die `limit` Personen mit dem höchsten PageRank mit Kennzahlen und Community, ihre Kanten untereinander, je Community Größe und bis zu drei Mitglieder mit dem höchsten PageRank, Zahl der Personen, Paare und Communities im ganzen Netz |

Die Projektion liegt nur im GDS-Katalog und wird nach der Anfrage gelöscht. `concurrency: 1` macht PageRank und Louvain reproduzierbar und ist schneller: Louvain brauchte mit 4 Threads 16–28 s, mit einem 2 s.

Messung 21.12.2026, Benutzer `mcp`:

| Umfang | Personen | Paare | Dauer |
|---|---|---|---|
| H. 4 | 1.045 | 17.094 | ca. 3 s |
| ganz RI XIII ohne Chmel-Dubletten | 18.347 | 208.420 | ca. 6 s |

## Benutzer `mcp`

Der MCP-Server meldet sich als eigener Benutzer `mcp` an (#12), nicht als `neo4j`. Die Neo4j Community Edition kennt keine Rollen, jeder Benutzer darf schreiben. Lesend ist der Zugriff, weil der MCP-Server nur Lesetransaktionen ausführt. Der eigene Benutzer hält das Admin-Passwort aus dem MCP-Server heraus. Name und Passwort kommen aus `MCP_NEO4J_USER` und `MCP_NEO4J_PASSWORD` (Standard `mcp` / `mcp-password`); in `mcp/.env` gehören sie als `NEO4J_USER` und `NEO4J_PASSWORD`.

## Zahlen

Stand 19.12.2026, Datenbank nach dem Import vom 17.12.2026 (RI-alles Fassung `8ae81a60`, Ergänzung `v2`):

| | Anzahl |
|---|---|
| Regesten in RI-alles | 214.290 |
| Rechtsakte (`ri:legalAct`) | 33.306 an 23.758 Regesten |
| Rollen (`ri:appearsIn`, `source: 'llm'`) | 52.390 für 15.639 Registereinträge in 20.162 Regesten |
| Register-Verknüpfungen (`ri:appearsIn` ohne `source`) | 156.660 |
| CSV-Zeilen ohne Regest oder Entity | 0 |

Anzahl je Rechtsakt und Rolle, gesamt und für Heft 4, steht im [Vokabular](../extraction/VOKABULAR.md#vokabular-v2-vollständig).

## Rückgängig machen und neu importieren

Nur die LLM-Ergänzung entfernen, eine neue Extraktionsversion einspielen oder die ganze Datenbank neu aufbauen: siehe [CONTRIBUTING.md, Abschnitt „Datenbank und einmaliger Import“](../CONTRIBUTING.md#datenbank-und-einmaliger-import).

## Weitere Dokumente

- [Extraktion](../extraction/README.md): Pipeline, Prüfregeln, Export der CSV-Dateien
- [Vokabular](../extraction/VOKABULAR.md): alle Rechtsakte und Rollen, Abgrenzung zu den Register-Rollen
- [Abfragen auf die Ergänzung](abfragen_ergaenzung.md): Fragen 3, 7 und 10
- Datenqualität: [Koordinaten der Ausstellungsorte](datenqualitaet/koordinaten.md), [doppelte Ortsannotationen](datenqualitaet/ortsannotationen_dubletten.md)
