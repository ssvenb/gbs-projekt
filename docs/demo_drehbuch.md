# Demo-Drehbuch (5 Minuten, #37)

Ablauf mit drei Fragen für die Demo zu Meilenstein 2. Modell: Qwen über den THM-Server
(`LLM_MODEL=Qwen3.6-35B-A3B-GGUF-UD-Q8_K_XL`). Die Fragen und Antwortzeiten stammen aus dem
[Testprotokoll](testprotokoll_34.md), die Zeiten können abweichen. Wartezeiten zum Erklären nutzen.

## Ablauf

| Zeit | Schritt | Was man zeigt |
|---|---|---|
| 0:00–0:30 | **Einstieg** | Ziel: Chatbot zu den Regesten Friedrichs III. mit Schwerpunkt Frankfurt (RI XIII, Heft 4). Aufbau: Neo4j, MCP-Server, Backend mit LLM, Frontend. |
| 0:30–1:45 | **Frage 1:** *Was regelte der Frankfurter Landfrieden von 1442?* (ca. 30 s) | Während der Antwort: die Tool-Aufrufe live im Chat. Danach: Antwort mit Signatur H. 4 n. 41, Quellenliste, Reiter **Quellenansicht**, Klick auf den Link zu regesta-imperii.de. |
| 1:45–2:45 | **Frage 2:** *Wie entwickelte sich der Kontakt zu Frankfurt über die Jahrzehnte?* (ca. 20 s) | Reiter **Zeitleiste** mit 1440er bis 1490er (Höhepunkt 1470er: 328). Klick auf einen Balken öffnet die Liste der Regesten. |
| 2:45–4:00 | **Frage 3:** *Von welchen Orten aus stellte Friedrich III. die Urkunden in Heft 4 aus?* (ca. 40 s) | Reiter **Karte** mit den Ausstellungsorten: Wiener Neustadt 132, Graz 110, Wien 100, Frankfurt 41 und weitere. |
| 4:00–4:30 | **Belege und Kosten** | Im Chat: unter **Einstellungen** „Token-Verbrauch anzeigen“ einschalten. Dazu sagen: Jede genannte Regestennummer wird gegen die abgerufenen Daten geprüft, unbelegte Antworten gibt die App nicht aus. |
| 4:30–5:00 | **Ausblick** | Personennetzwerk und Steckbrief sind vorbereitet, aber noch leer. Grenzen aus dem Testprotokoll: gekürzte Texte, Fehler beim Zusammenfassen. |

## Reservefragen

Nur stellen, wenn Zeit übrig ist oder eine Hauptfrage ausfällt.

- **Welche Kanzleibeamten wirkten an den Frankfurter Urkunden mit?** (ca. 75 s) Zeigt die Rollen aus
  dem Register (Relator, Registrator) mit Häufigkeiten und Belegen. Mit Qwen richtig beantwortet.
- **Welche Befehle erteilte der König dem Rat von Frankfurt, und gegen wen richteten sie sich?**
  (ca. 110 s) Zeigt, dass das Modell ganze Regesten nachliest: die Acht gegen Lüttich, Maastricht und
  Städte in den Niederlanden. Mit Qwen richtig beantwortet, für die Hauptrunde aber zu lang.

## Nicht verwenden

- **Von wo aus schrieb Friedrich an Frankfurt?** Das Modell liest „an Frankfurt“ manchmal als Empfänger
  und zählt nach Ort statt das Itinerar abzurufen. Dann bleibt die Karte leer und die Zahlen gelten für
  ganz RI XIII. Stattdessen Frage 3 in der Form oben stellen.
- **Welche Urkunden stellte Friedrich III. 1442 in Frankfurt aus?** Die Liste ist lang, und bei
  n. 35 und 36 geben die Modelle die Acht oft falsch wieder.
- **Personennetzwerk und Steckbrief nicht anklicken.** Dort steht nur ein Platzhalter.

## Vorbereitung

1. Vor der Demo `docker compose up -d --build backend` ausführen, damit der aktuelle Stand und Qwen
   geladen sind.
2. Einen neuen Chat öffnen, damit keine älteren Antworten mit falschen Links sichtbar sind (#100).
3. Alle drei Fragen einmal vorab stellen, um zu prüfen, ob der THM-Server erreichbar ist.

## Plan B

Bildschirmaufnahme dieses Ablaufs, falls Netz oder LLM-Dienst ausfallen.
