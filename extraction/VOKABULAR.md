# Vokabular für die Extraktion – Regesta-Imperii-Chatbot

**Stand:** 16.12.2026

Das Vokabular legt fest, welche Rechtsakte (`act`) und Rollen (`role`) das Sprachmodell vergeben darf. Wie die Ergebnisse in der Datenbank abgelegt sind, steht in [db/README.md](../db/README.md#llm-ergänzung). Jede Fassung liegt als eigene Datei in `src/extraction/` vor. Ihre Version steht an jeder Annotation als `prompt_version` und im `importKey`.

| Datei | Stand | Grundlage |
|---|---|---|
| `vocab_v1.json` | Pilot | häufigste Verben in RI XIII H. 4 ([Aufgabe 1](../docs/meilenstein1.md#aufgabe-1-testfragen-und-regionale-ergänzung), Abschnitt 5.1) |
| `vocab_v2.json` | **eingefroren 04.12.2026**, Standard | v1 plus Stichprobe aus fünf weiteren Bänden (#15) |

## Vokabular v2 vollständig

**Quelle** ist [`src/extraction/vocab_v2.json`](src/extraction/vocab_v2.json). Daraus entstehen der Prompt (Bedeutungen, Zusatzfelder, `prompt_rules`) und die Prüfung der Ergebnisse. Der MCP-Server hat eine Kopie der Schlüssel in [`mcp/src/ri_mcp/errors.py`](../mcp/src/ri_mcp/errors.py) (`ROLES`, `LEGAL_ACTS`), damit er unbekannte Werte abweisen kann. Bei einer neuen Vokabular-Version muss diese Kopie mitgezogen werden.

**Zusatzfelder eines Rechtsakts:** `object` ist der Gegenstand in wenigen Worten (z. B. „Bestätigung der beiden Frankfurter Messen“), `year_ref` das Jahr, auf das sich eine Quittung bezieht, `amount` der Betrag mit Währung. Welche Felder bei welchem Akt vorgesehen sind, steht in `act_fields` und in der Tabelle.

<!-- vocab-doc:start (erzeugt mit `extraction vocab-doc --update VOKABULAR.md`, nicht von Hand ändern) -->
Anzahl in der importierten Ergänzung (`db/import/llm/*_v2.csv`, Stand 16.12.2026).

**Rechtsakte** (23, Schlüssel `act`)

| `act` | Bedeutung | Zusatzfelder | RI XIII | Heft 4 |
|---|---|---|---|---|
| `communication` | Mitteilung (teilt mit, schreibt, antwortet) | – | 4.798 | 259 |
| `mandate` | Befehl oder Gebot (befiehlt, gebietet, fordert) | `object` | 9.719 | 522 |
| `summons` | Ladung (lädt vor, zu einem Tag) | `object` | 1.857 | 133 |
| `receipt` | Quittung (quittiert) | `object`, `year_ref`, `amount` | 784 | 77 |
| `privilege_confirmation` | Bestätigung eines Privilegs (bestätigt) | `object` | 2.208 | 26 |
| `privilege_grant` | Verleihung eines Privilegs, auch Legitimation (erteilt, verleiht ein Privileg); nicht Standeserhebung oder Wappen (ennoblement) | `object` | 2.318 | 29 |
| `credential` | Beglaubigung eines Gesandten (beglaubigt) | – | 241 | 28 |
| `request` | Bitte oder Erste Bitte (ersucht, bittet) | `object` | 1.075 | 87 |
| `commission` | Auftrag (beauftragt) | `object` | 1.547 | 96 |
| `prohibition` | Verbot (verbietet) | `object` | 945 | 80 |
| `appointment` | Ernennung (ernennt) | `object` | 470 | 23 |
| `ban_enforcement` | Acht oder Aberacht, auch Vollzug der Acht | – | 119 | 10 |
| `public_peace` | Landfrieden | – | 76 | 2 |
| `enfeoffment` | Belehnung oder Verleihung von Regalien (belehnt, verleiht Regalien) | `object` | 2.175 | 20 |
| `consent` | Zustimmung oder Genehmigung (genehmigt, erklärt seine Zustimmung) | `object` | 546 | 12 |
| `ban_release` | Lösung aus der Acht (absolviert, löst aus der Acht) | `object` | 129 | 4 |
| `treaty` | Vertrag, Bündnis, Einung, Teilungs- oder Erbvertrag zwischen Parteien (schließen ein Bündnis, treffen eine Übereinkunft) | `object` | 435 | 5 |
| `judgment` | Urteil oder Schiedsspruch, auch Entscheidung des Kammergerichts und Widerruf von Urteilen (urteilt, entscheidet, Spruch) | `object` | 630 | 37 |
| `sale` | Verkauf, Aufsandung oder Übertragung von Besitz (verkauft, übergibt, tritt ab) | `object`, `amount` | 202 | 0 |
| `pledge_debt` | Verpfändung, Schuldbrief, Schuldübernahme oder Darlehen (verpfändet, schuldet, leiht) | `object`, `amount` | 687 | 4 |
| `protection` | Aufnahme in den Schutz des Herrschers oder Reichs (Schutz und Schirm) | `object` | 456 | 16 |
| `ennoblement` | Standeserhebung oder Wappenbrief (erhebt in den Adels-, Ritter- oder Freiherrenstand, verleiht ein Wappen) | `object` | 793 | 3 |
| `other` | sonstiger Rechtsakt (Verrechnung, Vidimus, Revers u. a.) | `object` | 1.096 | 14 |
| **Summe** | | | **33.306** | **1.487** |

**Rollen** (8, Schlüssel `role`; „nur Personen“ = `person_only_roles`)

| `role` | Bedeutung | nur Personen | RI XIII | Heft 4 |
|---|---|---|---|---|
| `beneficiary` | Begünstigter der Handlung (nicht identisch mit dem Empfänger des Schreibens) | nein | 16.573 | 324 |
| `commissioned` | mit dem Vollzug oder der Ausführung beauftragt | nein | 9.323 | 496 |
| `affected` | gegen wen sich die Maßnahme richtet oder wen sie betrifft | nein | 18.745 | 1.173 |
| `petitioner` | auf wessen Bitte oder Ersuchen gehandelt wird | nein | 3.002 | 112 |
| `payer` | wer zahlt oder zahlen soll | nein | 1.252 | 44 |
| `relator` | Kanzleivermerk: Relator (ad mandatum ... relatio) | ja | 823 | 39 |
| `registrator` | Kanzleivermerk: Registrator (Rta, Registrata) | ja | 1.756 | 107 |
| `chancery` | Kanzleibeamter, der im Kanzleivermerk unterfertigt, ohne Relator oder Registrator zu sein | ja | 916 | 53 |
| **Summe** | | | **52.390** | **2.348** |

**Rolle der Ergänzung gegen die Register-Rolle** (RI XIII; hat ein Eintrag mehrere Register-Rollen, zählt jede)

| `role` | `empfaenger` | `nennung` | andere | ohne |
|---|---|---|---|---|
| `beneficiary` | 5.818 | 10.692 | 65 | 0 |
| `commissioned` | 3.542 | 5.765 | 16 | 0 |
| `affected` | 5.514 | 13.144 | 88 | 0 |
| `petitioner` | 509 | 2.479 | 15 | 0 |
| `payer` | 115 | 1.137 | 0 | 0 |
| `relator` | 6 | 817 | 0 | 0 |
| `registrator` | 6 | 1.750 | 0 | 0 |
| `chancery` | 1 | 915 | 0 | 0 |
<!-- vocab-doc:end -->

Neu erzeugen nach einem neuen Import:

```bash
uv run python -m extraction.cli vocab-doc --stand 16.12.2026 --update VOKABULAR.md
```

### Abgrenzung zu den Register-Rollen

RI-alles verknüpft Registereinträge über `ri:appearsIn` mit einer **Register-Rolle**. Die häufigsten sind `nennung` (im Regest genannt), `empfaenger` (Empfänger des Schreibens), `austOrt` und `datOrt` (Ausstellungs- und Datierungsort laut Register) sowie `p_tot` und `p_komment`. Sie sagen, *wo* ein Eintrag vorkommt, nicht *welche Rolle er in der Handlung* hat.

Die Rollen der Ergänzung beschreiben die Handlung. Sie stehen als eigene `ri:appearsIn`-Annotation mit `source: 'llm'` neben der Register-Verknüpfung und ersetzen sie nicht. Neue Entities legt die Ergänzung nicht an; jede Rolle hängt an einem vorhandenen Registereintrag. Die Register-Rolle dieses Eintrags steht im Import als `register_role`.

Die Beispiele stammen aus der Erkundung von Heft 4 ([Aufgabe 1, Abschnitt 1.4](../docs/meilenstein1.md#14-was-dem-register-fehlt-ansatzpunkte-für-die-ergänzung)); die Rollen dort sind die erwarteten, nicht einzeln gegen den Import geprüft.

- **Empfänger ≠ Begünstigter:** Der Rat von Frankfurt ist `empfaenger`, wenn der König ihn bittet, einem Bürger ein Lehen zu geben (H. 4 n. 110). Begünstigt (`beneficiary`) ist der Bürger, der im Register nur als `nennung` steht.
- **Empfänger kann Beauftragter sein:** Ein Schultheiß, dem der König den Schutz einer Person befiehlt, ist `empfaenger` und `commissioned`, die Person `nennung` und `beneficiary` (H. 4 n. 32).
- **Nennung kann vieles sein:** Hinter `nennung` stehen Betroffene (`affected`, z. B. geächtete Städte in H. 4 n. 35) ebenso wie Kanzleibeamte (`relator`, `registrator`, `chancery`, z. B. Heinrich Leubing in H. 4 n. 21).
- **Der Empfänger ist nicht immer zusätzlich Begünstigter:** Steht eine Stadt schon als `empfaenger` im Register, vergibt das Modell `beneficiary` nicht in jedem Fall. Fragen wie „Was wurde der Stadt verliehen?“ brauchen deshalb beide Rollen (siehe [Abfragen auf die Ergänzung](../db/abfragen_ergaenzung.md)).

Die letzte Tabelle oben zeigt, wie sich die Rollen der Ergänzung auf die Register-Rollen verteilen.

## Stichprobe (#15)

Die Regesten wurden mit v1 extrahiert, gleichmäßig über den jeweiligen Band verteilt (`extract --sample 40`):

| Band | Regesten | Rechtsakte | Rollen | verworfen | ohne Rechtsakt |
|---|---|---|---|---|---|
| H. 7 | 39 | 53 | 116 | 10 | 0 |
| H. 12 | 40 | 78 | 167 | 49 | 1 |
| H. 21 | 124 | 183 | 346 | 51 | 2 |
| H. 32 | 40 | 49 | 42 | 16 | 1 |
| Chmel | 40 | 40 | 68 | 9 | 3 |
| **Summe** | **283** | **403** | **739** | **135** | **7** |

**Befunde:**
- 22 Rechtsakte landeten unter `other`. Darunter sind wiederkehrende Gruppen, die v1 nicht abdeckt: Verträge und Bündnisse (7), Schuld und Verpfändung (4), Urteile (3), Verkauf (2), Reichsschutz (2), Standeserhebung (1, zusätzlich eine Wappenverleihung unter `privilege_grant`).
- Außerhalb des Vokabulars vergab das Modell nur einmal einen Wert, die Rolle `consent`. Die Rollen von v1 reichen aus.
- 115 der 135 Verwerfungen waren Belege, die nicht wörtlich im Text stehen. Meist hatte das Modell lange Belege mit `[...]` gekürzt. Ein Regest mit einer langen Namensliste (H. 12 n. 1) machte allein 16 davon aus.
- Chmel-Regesten sind knapper und liefern weniger Rollen. Mit dem Vokabular funktionieren sie trotzdem.

## Änderungen in v2

**Neue Rechtsakte** (Häufigkeit in RI XIII per Stichwortsuche in `Summary`, grob):

| `act` | Bedeutung | Stichprobe | RI XIII (Stichwort) |
|---|---|---|---|
| `treaty` | Vertrag, Bündnis, Einung, Teilungs- oder Erbvertrag | 7 | ~820 |
| `judgment` | Urteil, Schiedsspruch, Kammergericht, Widerruf von Urteilen | 3 | ~2.400 |
| `sale` | Verkauf, Aufsandung, Übertragung von Besitz | 2 | ~780 |
| `pledge_debt` | Verpfändung, Schuldbrief, Schuldübernahme, Darlehen | 4 | ~3.300 |
| `protection` | Aufnahme in Reichs- oder Herrscherschutz (Schutz und Schirm) | 2 | ~510 |
| `ennoblement` | Standeserhebung, Wappenbrief | 2 | ~300 |

**Geänderte Beschreibungen:**
- `privilege_grant` umfasst ausdrücklich auch Legitimationen, Standeserhebungen dagegen nicht.
- `other` nennt keine Urteile mehr.
- `amount` ist nun auch bei `sale` und `pledge_debt` vorgesehen.

**Zusätzliche Regeln im Prompt** (`prompt_rules`):
- Der Beleg ist eine kurze, zusammenhängende Stelle, höchstens ein Satz, ohne `[...]` oder `...`.
- Für Rollen genügt der Name der Entity. Der Prompt enthält dazu ein Beispiel.
- `other` nur, wenn kein anderer Rechtsakt passt.

**Nicht aufgenommen:** `obligation` (Revers, Gelöbnis). Dafür gab es nur 2 Fälle, die Abgrenzung zu `treaty` und `receipt` ist unscharf, und die Fälle bleiben unter `other`.

**Unverändert:** Alle Akte und Rollen aus v1 bleiben erhalten. Ergebnisse aus v1 lassen sich also weiter einordnen.

## Gegenprobe v1 ↔ v2

Gleiche Regesten, je einmal mit v1 und mit v2 extrahiert:

| Band | Version | Regesten | Rechtsakte | Rollen | `other` | neue Akte | verworfen |
|---|---|---|---|---|---|---|---|
| H. 12 | v1 | 38 | 76 | 156 | 2 | – | 48 (17 %) |
| H. 12 | v2 | 38 | 74 | 200 | 6 | 14 | 12 (4 %) |
| H. 21 | v1 | 31 | 47 | 89 | 1 | – | 14 (9 %) |
| H. 21 | v2 | 31 | 44 | 88 | 0 | 2 | 15 (10 %) |

- **H. 12:** Mit den neuen Belegregeln werden 44 Rollen mehr gültig, die Verwerfungen fallen von 17 % auf 4 %. Die neuen Akte kommen 14-mal vor, meist `pledge_debt` und `treaty`.
- **H. 21:** Die Verwerfungen bleiben etwa gleich. Was übrig bleibt, sind vor allem Namen, die das Modell leicht umformuliert (z. B. „Städte Liegnitz, Goldberg“). Die Prüfung verwirft sie, es entstehen also keine falschen Annotationen.
- Eine erste Fassung der Regel („notfalls nur ihr Name“) führte dazu, dass das Modell Namen aus der Entity-Liste zitierte. Seitdem steht im Prompt ausdrücklich, dass Belege nur aus den Textfeldern stammen dürfen.
- Der H.-12-Lauf entstand vor dieser letzten Klarstellung, der H.-21-Lauf mit der eingefrorenen Fassung.
- 9 Regesten aus H. 21 und 2 aus H. 12 scheiterten an `429` (Rate-Limit) und fehlen im Vergleich. Seitdem wartet die Pipeline bei `429` länger.

## Auswertung erzeugen

```bash
uv run python -m extraction.cli analyze --output out/analyse.md                     # alle Hefte in out/, Version aus --vocab
uv run python -m extraction.cli --vocab vocab_v1.json analyze --heft 7 --heft 12    # nur bestimmte Hefte
```
