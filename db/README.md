# Datenbank – Regesta-Imperii-Chatbot

**Stand:** 21.12.2026

Unsere Neo4j-Instanz (5.26, Docker) enthält RI-alles aus dem RAMEN-Importskript. Diese Datei beschreibt, was wir **zusätzlich** anlegen: die LLM-Ergänzung, Indizes, Statusknoten und einen Datenbankbenutzer. Das Schema von RI-alles selbst beschreibt [Meilenstein 1, Aufgabe 1, Abschnitt 1.1](../docs/meilenstein1.md#11-aufbau-von-ri-alles), seine Fallstricke [Aufgabe 2](../docs/meilenstein1.md#aufgabe-2-fallstricke-des-modells).

Wir ändern keine Daten von RI-alles. Neue Angaben kommen nur als eigene `Annotation`-Knoten dazu und lassen sich über `source` von den Registerdaten trennen. Einzige Ausnahme sind die Ausstellungsorte in RI XIII (#25): Falsche oder fehlende Koordinaten und Orte werden am Regest berichtigt, der alte Wert bleibt in `latLong_ri` und `placeOfIssue_ri`.

## Ablauf beim ersten Start

Vor Neo4j laden `fetch-dump` und `restore` den Dump der geprüften Instanz, falls `db/neo4j-data` noch keine Datenbank hat ([unten](#dump-51)). Danach führt der Dienst `setup` in [`docker-compose.yml`](../docker-compose.yml) sechs Skripte aus [`import/`](import/) nacheinander aus. Nach dem Dump finden sie ihre Marker vor und überspringen sich:

| Schritt | Skript | Ergebnis |
|---|---|---|
| 1 | [`import-once.sh`](import/import-once.sh) | RI-alles in fester Fassung, genau einmal und nur in eine leere Datenbank |
| 2 | [`import-llm-once.sh`](import/import-llm-once.sh) mit [`import-llm.cyp`](import/import-llm.cyp) | LLM-Ergänzung aus [`import/llm/`](import/llm/), wiederaufnehmbar |
| 3 | [`fix-llm-once.sh`](import/fix-llm-once.sh) mit [`fix-llm.cyp`](import/fix-llm.cyp) | Korrekturen der LLM-Ergänzung, einmal pro Version ([unten](#korrekturen-v21-154)) |
| 4 | [`fix-places.sh`](import/fix-places.sh) mit [`fix-places.cyp`](import/fix-places.cyp) | Koordinaten der Ausstellungsorte in RI XIII berichtigt und ergänzt, bei jedem Start ([Details](datenqualitaet/koordinaten.md), #25) |
| 5 | [`create-indexes.sh`](import/create-indexes.sh) | Volltextindizes für die unscharfe Suche, bei jedem Start ([unten](#indizes-constraint-und-statusknoten)) |
| 6 | [`create-mcp-user.sh`](import/create-mcp-user.sh) | Benutzer `mcp` für den MCP-Server |

Jeder weitere Start überspringt fertige Schritte. Feste Datenfassung, Verhalten bei Abbrüchen und Dauer stehen in [CONTRIBUTING.md, Abschnitt „Datenbank und einmaliger Import“](../CONTRIBUTING.md#datenbank-und-einmaliger-import).

## Dump (#51)

Statt des Imports kann der erste Start einen Dump der geprüften Instanz laden. Er liegt als Asset eines GitHub-Releases, weil er mit 1,45 GB nicht ins Repo passt.

| Dienst | Skript | Ergebnis |
|---|---|---|
| `fetch-dump` (curl) | [`fetch-dump.sh`](import/fetch-dump.sh) | Lädt den Dump aus `DUMP_URL` in das Volume `dump` und prüft `DUMP_SHA256`. Nur ohne Datenbank in `db/neo4j-data`; eine gültige Kopie wird wiederverwendet. Endet immer erfolgreich, Fehler stehen in `fetch-error.txt`. |
| `restore` (neo4j) | [`restore-once.sh`](import/restore-once.sh) | `neo4j-admin database load neo4j` in den leeren Ordner. Scheitert das Laden, entfernt es die halbe Datenbank und endet mit einem Fehler, dann startet Neo4j nicht. |

- **Danach:** `setup` findet die Marker aus dem Dump und überspringt den Import. Neuere Versionen der Ergänzung oder der Korrekturen spielt es wie bisher nach. Den Benutzer `mcp` legt es neu an, weil die `system`-Datenbank nicht im Dump ist.
- **Platz:** Das Volume `dump` behält den Dump (1,45 GB) für einen erneuten Neuaufbau. Wer den Platz braucht, löscht es nach dem ersten Start mit `docker volume rm gbs-projekt_dump`.
- **Stand 22.12.2026:** `neo4j-2026-12-22.dump` mit RI-alles (`ri-import`), Ergänzung `v2` und Korrekturen `v2.1`, 214.290 Regesten, 85.936 LLM-Annotationen.

**Neuen Dump veröffentlichen**

1. Instanz auf den gewünschten Stand bringen (`docker compose run --rm setup`).
2. `bash db/dump/create-dump.sh` im Projektordner ausführen. Das Skript prüft, dass alle Marker `complete` sind und keine Regest-uuid doppelt vorkommt, stoppt `neo4j` für den Dump und startet es wieder. Ergebnis: `db/dump/out/neo4j-<datum>.dump` mit `.sha256` (git-ignoriert).
3. Den Dump als Asset an ein Release hängen: `gh release create dump-<datum> db/dump/out/neo4j-<datum>.dump --title "Datenbank-Dump <datum>"`.
4. `DUMP_URL` (Download-Link des Assets) und `DUMP_SHA256` beim Dienst `fetch-dump` in `docker-compose.yml` zusammen ändern.

Ein neuer Dump wirkt nur bei einer leeren Datenbank. Eine bestehende Instanz behält ihre Daten, `setup` ergänzt neue Versionen.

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

## Korrekturen v2.1 (#154)

Die Zählung in ganz RI XIII ergab drei Fehler der Ergänzung `v2`, die sich gezielt beheben lassen. `setup` wendet die Korrekturen nach dem Import an; `v2` bleibt unverändert importiert, der ursprüngliche Wert bleibt an der Annotation erhalten.

| Fehler in `v2` | Korrektur | Annotationen |
|---|---|---|
| Kanzleirolle (`relator`, `registrator`, `chancery`) nicht aus dem Kanzleivermerk, meist Friedrich III. als Relator aus „K. F. schreibt …“ (112 in H. 23) | Regel: `status: 'rejected'`, alter Status in `status_llm` | 128 von 3.495 |
| Steuerjahr `year_ref` einer Quittung steht nicht in Regest oder Kanzleivermerk, den Texten, die das Modell gesehen hat, oder ist keine Jahreszahl („letztem Martinstag“) | Regel: `year_ref` geleert, alter Wert in `year_ref_llm` | 89 von 244 |
| Quittung ohne Zahler (`payer`) | Nachprüfung mit einem Modell der GWDG (`deepseek-v4.1-flash-1017`, `extraction verify-payer`), Ergebnis in [`import/llm/roles_v2.1.csv`](import/llm/roles_v2.1.csv), `prompt_version: 'v2.1'` | 240 Zahler in 322 Regesten |

Jede korrigierte Annotation trägt `fix_reason` (`kanzleirolle-ohne-kanzleivermerk`, `steuerjahr-ohne-beleg`) und `fix_version`. Danach haben 685 von 776 Regesten mit Quittung einen Zahler (vorher 453). In den übrigen zahlt meist der König selbst, der nicht im Register des Regests steht. Fehlende oder falsch zugeordnete Rollen allgemein (z. B. H. 4 n. 35) behebt das nicht; ihre Menge misst #40.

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
| `regesta_text_de` (Volltext, Analyzer `german`) | `Summary.text`, `Commentary.text` | `create-indexes.sh` | unscharfe Suche in `search_regesta` (#160) |
| `entity_label_de` (Volltext, Analyzer `german`) | `label` von `Entity`, `Person`, `Place`, `Thing`, `Event` | `create-indexes.sh` | unscharfe Suche in `find_entity` (#160) |

Die Volltextindizes des RAMEN-Skripts (`summary_search`, `entity_search` …) nutzen den Analyzer `standard-no-stop-words`, der keine Umlaute faltet: `nurenberg~` findet dort 43 Regesten von RI XIII, in `regesta_text_de` 2.124. Neo4j lehnt einen zweiten Volltextindex auf genau `Entity.label` als gleichwertig ab, auch mit anderem Analyzer. Deshalb deckt `entity_label_de` alle fünf Labels ab; es sind dieselben Knoten. `create-indexes.sh` läuft bei jedem Start (`IF NOT EXISTS`), also auch bei bestehenden Instanzen und nach dem Dump. Der erste Aufbau dauert auf der vollen Datenbank etwa 4 Minuten. Test: `bash db/import/test_create_indexes.sh` (Docker, etwa 2 Minuten).

Statusknoten `(:ImportStatus)`, abfragbar mit `MATCH (m:ImportStatus) RETURN m`:

| `name` | Eigenschaften |
|---|---|
| `ri-import` | `status` (`running`, `failed`, `complete`), `startedAt`, `finishedAt` bzw. `failedAt` |
| `llm-import` | dieselben, dazu `version` sowie `legalActRows`, `roleRows` und die Zahl der Zeilen ohne Regest, ohne Entity oder mit mehreren Entities (`legalActsWithoutRegesta`, `rolesWithoutRegesta`, `rolesWithoutEntity`, `rolesWithSeveralEntities`) |
| `llm-fixes` | `status`, `version` (z. B. `v2.1`), `base` (`v2`), Zeitpunkte sowie `rejectedChanceryRoles`, `clearedTaxYears`, `addedPayers` |

## Personennetzwerk (GDS)

Neo4j startet mit dem Plugin Graph Data Science (Community, 2.13) neben APOC (`NEO4J_PLUGINS` in `docker-compose.yml`). Die Kennzahlen werden nicht gespeichert, sondern pro Anfrage in einer Lesetransaktion berechnet (`mcp/src/ri_mcp/gds.py`, #41). So gilt derselbe Umfang wie bei den übrigen Tools: `heft`, Zeitraum, ohne `heft` ganz RI XIII ohne Chmel-Dubletten, abgelehnte LLM-Rollen ausgeschlossen. Die Chmel-Dubletten erkennt der MCP-Server in Python; ein Schritt in `setup` könnte sie nicht ausschließen.

| Schritt | Inhalt |
|---|---|
| Projektion | Personen (`:Person`), die in denselben Regesten vorkommen (`ri:appearsIn`, jede Rolle oder nur die aus `roles`); ungerichtete Kante mit `weight` = Zahl der gemeinsamen Regesten, mindestens `min_weight`, und `share` = Summe von 1/(n-1) über diese Regesten (n = Zahl der Personen, die im Regest zählen). Personen ohne gemeinsames Regest fehlen. |
| PageRank | gewichtet mit `share`, `concurrency: 1` |
| Degree | Zahl der Personen, mit denen jemand gemeinsam vorkommt |
| Louvain | gewichtet mit `share`, `concurrency: 1`; die Community-Nummern sind nur innerhalb einer Anfrage vergleichbar |
| Ergebnis | die `limit` Personen mit dem höchsten PageRank mit Kennzahlen und Community, ihre Kanten untereinander mit bis zu drei Beleg-Regesten und den häufigsten Rollenpaaren (MCP-072), je Community Größe und bis zu drei Mitglieder mit dem höchsten PageRank, Zahl der Personen, Paare und Communities im ganzen Netz |

Warum `share`: Ein Regest mit 146 Personen ergibt über 10.000 Paare. Zählte jedes davon so viel wie ein Paar aus einem Regest mit zwei Personen, würden lange Namenslisten PageRank und Communities bestimmen. Mit 1/(n-1) trägt jedes Regest je Person zusammen genau 1 bei. Ausgegeben wird nur `weight`, die Zahl der gemeinsamen Regesten.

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
