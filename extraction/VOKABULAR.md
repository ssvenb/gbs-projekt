# Vokabular für die Extraktion

Das Vokabular legt fest, welche Rechtsakte (`act`) und Rollen (`role`) das Sprachmodell vergeben darf. Jede Fassung liegt als eigene Datei in `src/extraction/` vor. Ihre Version steht an jeder Annotation als `prompt_version` und im `importKey`.

| Datei | Stand | Grundlage |
|---|---|---|
| `vocab_v1.json` | Pilot | häufigste Verben in RI XIII H. 4 ([Aufgabe 1](../docs/meilenstein1.md#aufgabe-1-testfragen-und-regionale-ergänzung), Abschnitt 5.1) |
| `vocab_v2.json` | **eingefroren 04.12.2026**, Standard | v1 plus Stichprobe aus fünf weiteren Bänden (#15) |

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
