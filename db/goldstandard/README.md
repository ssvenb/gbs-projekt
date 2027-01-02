# Goldstandard RI XIII – Anleitung (#40)

**Stand:** 22.12.2026

Mit einer Stichprobe, die zwei Personen von Hand bewerten, messen wir, wie gut die LLM-Ergänzung ist. Bewertet wird der Stand in der Datenbank: Extraktion `v2` mit den Korrekturen `v2.1` aus #154. Verworfene Annotationen (`rejected`) sind nicht dabei.

| Datei | Inhalt |
|---|---|
| [`stichprobe.md`](stichprobe.md) | Je Regest: Text, Kanzleivermerk, Register-Entities und die LLM-Annotationen, zum Lesen |
| `stichprobe.csv` | Die 150 Regesten mit Heft und uuid (nicht bearbeiten) |
| `pruefung_A.csv`, `pruefung_B.csv` | Eine Zeile je LLM-Annotation, 444 Zeilen; Person A bzw. B füllt `urteil` und `anmerkung` aus |
| `fehlend_A.csv`, `fehlend_B.csv` | Annotationen, die das LLM übersehen hat; anfangs leer |
| `pruefung_final.csv`, `fehlend_final.csv` | Ergebnis des Abgleichs, Grundlage der Zahlen |
| `auswertung.md` | Ergebnis von `gold-score` |

**Stichprobe:** H. 4 und vier weitere Hefte, per Zufall mit Seed 40 aus H. 1–40 gezogen: H. 3, 31, 35, 39. Aus jedem Heft 30 Regesten, ebenfalls per Zufall, ohne Chmel-Dubletten. Erzeugt mit

```bash
cd extraction
uv run python -m extraction.cli gold-sample --person A --person B
```

Das Kommando überschreibt vorhandene Prüflisten nur mit `--force`; dabei gehen die Bewertungen verloren.

## Bewerten

Beide Personen arbeiten unabhängig und sprechen sich erst beim Abgleich ab. Wer A und wer B ist, steht unten.

1. `stichprobe.md` lesen (auf GitHub oder in einem Markdown-Viewer).
2. In `pruefung_<A|B>.csv` (in Excel öffnen) für jede Zeile `urteil` eintragen:
   - `richtig`: Der Rechtsakt bzw. die Rolle steht so im Regest, und die Belegstelle trägt die Angabe. Bei Rechtsakten zählen auch Gegenstand, Jahr und Betrag (Spalte `angabe`); ist davon etwas falsch, ist die Zeile `falsch`.
   - `falsch`: alles andere, z. B. falsche Kategorie, falsche Entity, Angabe nicht belegt. Den Grund kurz in `anmerkung` schreiben.
3. In `fehlend_<A|B>.csv` jede Annotation eintragen, die das LLM übersehen hat: `regest` wie in der Stichprobe (z. B. `H. 4 n. 23`), `art` (`Rechtsakt` oder `Rolle`), `kategorie` aus dem Vokabular, bei Rollen `entity` mit dem Registereintrag, `beleg` als Textstelle.
   - Ist eine Annotation `falsch`, weil die Kategorie oder die Entity nicht stimmt, gehört die richtige Fassung zusätzlich nach `fehlend`.
   - Gezählt wird nur, was das Vokabular abdeckt; Rollen nur für Entities im Register des Regests.
4. Speichern als CSV mit Semikolon. „CSV UTF-8“ ist am besten, das normale Excel-CSV (Windows-1252) geht auch. Keine Spalten umbenennen oder löschen, keine Zeilen löschen.

**Vokabular** (Bedeutungen in [VOKABULAR.md](../../extraction/VOKABULAR.md)):

- Rechtsakte: communication, mandate, summons, receipt, privilege_confirmation, privilege_grant, credential, request, commission, prohibition, appointment, ban_enforcement, public_peace, enfeoffment, consent, ban_release, treaty, judgment, sale, pledge_debt, protection, ennoblement, other
- Rollen: beneficiary, commissioned, affected, petitioner, payer, relator, registrator, chancery

## Abgleich und Auswertung

```bash
cd extraction
uv run python -m extraction.cli gold-score --person A    # Zwischenstand einer Person, nur Konsole
```

Nach beiden Bewertungen gehen A und B die abweichenden Urteile zusammen durch. Das Ergebnis tragen sie in `pruefung_final.csv` und `fehlend_final.csv` ein (am einfachsten eine der beiden Listen kopieren und anpassen). Dann:

```bash
uv run python -m extraction.cli gold-score               # schreibt auswertung.md
```

- **Übereinstimmung:** Anteil gleicher Urteile und Cohens κ zwischen A und B, berechnet vor dem Abgleich aus den Einzellisten.
- **Präzision** = richtig / bewertet: Wie viele LLM-Annotationen stimmen?
- **Trefferquote** = richtig / (richtig + fehlend): Wie viel von dem, was im Regest steht, hat das LLM gefunden?
- **F1:** harmonisches Mittel aus beiden.
- Alle Werte je Heft, gesamt sowie je Rechtsakt und Rolle.

`gold-score` bricht mit einer Meldung ab, wenn ein Urteil fehlt oder ungültig ist, eine Zeile doppelt vorkommt oder ein Regest in `fehlend` nicht zur Stichprobe gehört.

## Wer bewertet

| Kürzel | Person |
|---|---|
| A | Alexandr Ergheledji |
| B | offen |
