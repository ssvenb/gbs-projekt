# Anleitung für den Unterricht – Regesta-Imperii-Chatbot

**Stand:** 21.12.2026

Für Lehrkräfte, die den Chatbot zu den Regesten Friedrichs III. (Schwerpunkt Frankfurt, RI XIII Heft 4) im Unterricht einsetzen. Entwicklerwissen ist nicht nötig.

## Voraussetzungen

- [Docker Desktop](https://www.docker.com/products/docker-desktop/) ist installiert und gestartet.
- Das Projekt liegt auf dem Rechner, als Git-Klon oder als entpacktes ZIP von GitHub.
- Ein Zugang zu einem LLM-Dienst, z. B. das Token für den THM-Server aus dem Kurs-Pad („Zugriff auf ein LLM an der THM“). Der Dienst muss vom Rechner aus erreichbar sein; der THM-Server nur im THM-Netz oder per VPN. Ohne VPN geht GWDG Chat AI, siehe [LLM-Dienst wechseln](../backend/README.md#llm-dienst-wechseln).
- Rund 15 GB freier Speicher: etwa 7 GB für die Datenbank, der Rest für Container und Downloads.

## Starten

1. Im Projektordner die Datei `backend/.env.example` kopieren und die Kopie `backend/.env` nennen.
2. In `backend/.env` hinter `LLM_API_KEY=` das Token eintragen und speichern. Die Datei nicht weitergeben.
3. Im Projektordner ein Terminal öffnen und starten:

   ```bash
   docker compose up -d --build
   ```

4. Den Browser auf **http://localhost:5173** öffnen.

**Beim ersten Start** baut Docker die Datenbank auf: Es lädt RI-alles (rund 330 MB), importiert es und danach die Ergänzung durch das Sprachmodell. Das dauert **gut 35 Minuten**, unter Windows mit dem Projekt auf `C:\` deutlich länger. Erst danach ist die Seite erreichbar. Den ersten Start deshalb **am Vortag** machen. Jeder weitere Start dauert unter einer Minute.

Den Fortschritt zeigt Docker Desktop unter „Containers“ beim Container `setup` oder das Terminal mit:

```bash
docker compose logs -f setup
```

## Beenden

```bash
docker compose stop
```

Oder in Docker Desktop das Projekt `gbs-projekt` anhalten. Die Datenbank bleibt erhalten, der nächste Start geht schnell. Nicht den Ordner `db/neo4j-data` löschen, sonst läuft der lange Import erneut.

## Typische Fehler

| Was man sieht | Ursache | Abhilfe |
|---|---|---|
| Die Seite lädt nicht | Der erste Import läuft noch, oder Docker Desktop ist nicht gestartet | In Docker Desktop prüfen, ob `setup` noch läuft; warten |
| Container `setup` endet mit Fehler | Der Download von RI-alles ist abgebrochen, oder der Import selbst wurde unterbrochen | Download: `docker compose up -d` erneut ausführen, er lädt neu. Unterbrochener Import: Die Datenbank muss neu aufgebaut werden, siehe [CONTRIBUTING.md](../CONTRIBUTING.md#datenbank-und-einmaliger-import) |
| Fehlermeldung im Chat statt Antwort | LLM-Dienst nicht erreichbar oder Token falsch | Token in `backend/.env` prüfen, Netz prüfen (THM-Server nur mit VPN), danach `docker compose up -d --force-recreate backend` |
| „Die Antwort konnte nicht ausgegeben werden, da sie nicht belegte Regestennummern enthält.“ | Das Sprachmodell hat eine Regestennummer genannt, die es nicht abgerufen hat; die App gibt die Antwort deshalb nicht aus | Frage noch einmal stellen oder enger fassen |
| „Die Anfrage konnte nicht innerhalb der erlaubten Tool-Runden abgeschlossen werden.“ | Die Frage brauchte zu viele Datenbankabfragen | Frage enger fassen, z. B. auf ein Heft oder einen Zeitraum |
| Port 5173, 8000, 8001, 7474 oder 7687 belegt | Ein anderes Programm nutzt den Port | Das andere Programm beenden |

## Bedienung

Links steht der **Chat**, rechts die **Ansichten** (auf schmalen Bildschirmen darunter).

- **Chat:** Frage eingeben und abschicken. Während der Antwort zeigt der Chat, welche Datenbankabfragen das Sprachmodell gerade stellt. Eine Antwort dauert meist 20 Sekunden bis 2 Minuten.
- **Quellenliste:** Unter jeder Antwort stehen die abgerufenen Regesten. Gekennzeichnet ist, welche die Antwort zitiert. Der Pfeil öffnet das Regest auf [regesta-imperii.de](https://www.regesta-imperii.de).
- **Quellenansicht:** Ein Klick auf eine Signatur öffnet rechts Datum, Ort und Text des Regests.
- **Karte:** Bei Fragen nach Ausstellungsorten zeigt sie die Orte mit der Zahl der Regesten. Regesten ohne Ort werden gezählt, aber nicht gezeichnet. Unter der Antwort erscheint dann **Karte anzeigen**.
- **Zeitleiste:** Bei Fragen nach der Entwicklung über die Zeit zeigt sie Regesten je Jahr oder Jahrzehnt. Ein Klick auf einen Balken listet die Regesten dieses Zeitraums.
- **Token-Anzeige:** Unter **Einstellungen** im Chatkopf lässt sich „Token-Verbrauch anzeigen“ einschalten. Dann steht unter jeder Antwort, wie viel Text an das Sprachmodell ging und zurückkam. Das zeigt, was eine Frage „kostet“.
- **Personennetzwerk** zeigt Personen, die gemeinsam in Regesten stehen.
- **Steckbrief** zeigt Daten aus den Regesten und, deutlich getrennt, Angaben aus Wikidata (externe Quelle), z. B. nach „Wer war Kaspar Schlick?“.

Jede Frage wird **für sich** beantwortet. Der Chatbot kennt frühere Fragen nicht; Rückfragen wie „Und im Jahr danach?“ funktionieren deshalb nicht. Neu laden der Seite leert den Chat.

## Beispielfragen

Diese Fragen haben im [Testprotokoll](meilenstein2.md#testprotokoll-zehn-fragen-mit-vier-sprachmodellen-34), in der [Demo](meilenstein2.md#demo-drehbuch-5-minuten-37) und in der [Prüfung vom 21.12.2026](pruefprotokolle.md#neutraler-systemprompt-137) gut funktioniert. Nennt eine Frage kein Heft, wertet der Chatbot ganz RI XIII aus:

| Frage | Was man sieht |
|---|---|
| Was regelte der Frankfurter Landfrieden von 1442? | Zusammenfassung von H. 4 n. 41 mit Quelle |
| Wie entwickelte sich der Kontakt zu Frankfurt über die Jahrzehnte? | Zeitleiste der Regesten mit Frankfurt nach Jahrzehnten |
| Von wo aus schrieb Friedrich an Frankfurt? | Karte der Ausstellungsorte der Schreiben an Frankfurt (Wiener Neustadt, Wien, Graz …) |
| Von welchen Orten aus stellte Friedrich III. die Urkunden in Heft 4 aus? | Karte mit Wiener Neustadt, Graz, Wien, Frankfurt und weiteren Orten |
| Welche Kanzleibeamten wirkten an den Frankfurter Urkunden mit? | Relatoren und Registratoren mit Häufigkeit und Belegen |
| Welche Befehle erteilte der König dem Rat von Frankfurt, und gegen wen richteten sie sich? | längere Antwort, das Modell liest ganze Regesten nach |

Besser meiden:

- *Welche Urkunden stellte Friedrich III. 1442 in Frankfurt aus?* Die Liste ist lang (über ganz RI XIII mehrere hundert Regesten), Einzelheiten werden oft falsch zusammengefasst. Mit „in Heft 4“ wird sie kürzer.

## Was der Chatbot nicht kann

- **Nur RI XIII:** Er kennt nur die Regesten Friedrichs III. (RI XIII). Ohne Angabe eines Hefts wertet er ganz RI XIII aus. Wer nur die Urkunden aus Frankfurter Archiven will, nennt Heft 4 in der Frage.
- **Kein Vorwissen:** Er antwortet nur aus der Datenbank. Was dort nicht steht, nennt er nicht belegt. Allgemeine Geschichtsfragen beantwortet er deshalb bewusst nicht.
- **Gekürzte Texte:** In Listen sieht das Modell nur die ersten 300 Zeichen eines Regests. Bei langen Regesten fehlt dann manchmal, gegen wen sich eine Maßnahme richtet.
- **Lange Trefferlisten:** Bei vielen Treffern wertet es eine Auswahl aus und sagt das.
- **Unterschiedliche Antworten:** Dieselbe Frage kann zweimal verschieden beantwortet werden.
- **Rechtsakte noch nicht im Chat:** Die vom Sprachmodell erschlossenen Rechtsakte (z. B. Privilegienbestätigungen) sind in der Datenbank, aber noch nicht abfragbar. Rollen wie „Begünstigter“ nutzt der Chatbot schon.

## Angaben prüfen

Der Chatbot ist ein Werkzeug zum Finden, kein Beleg. Zwei Dinge gehören deshalb in jede Stunde:

- **Quellen nachlesen.** Jede Regestennummer in der Antwort prüft die App gegen die abgerufenen Daten. Die Zusammenfassung selbst kann trotzdem falsch sein. Der Link in der Quellenliste führt zum Regest auf regesta-imperii.de.
- **Angaben des Sprachmodells sind ungeprüft.** Rechtsakte und Rollen wie „Begünstigter“ oder „Betroffener“ hat ein Sprachmodell aus den Regestentexten erschlossen. Bisher hat niemand sie geprüft (`status: 'unreviewed'`, siehe [db/README.md](../db/README.md#herkunft-und-prüfstatus)). Angaben aus dem Register stammen dagegen von den Bearbeitern der Regesta Imperii.

## Datenschutz

Die App hat keine Konten und keine Anmeldung. Sie verarbeitet keine personenbezogenen Daten der Nutzenden außer dem, was in den Fragetext geschrieben wird. Deshalb im Unterricht **keine Namen oder persönlichen Angaben in Fragen** schreiben.

| Was | Wohin | Wie lange |
|---|---|---|
| Fragetext, Systemprompt, Ergebnisse der Datenbankabfragen | an den LLM-Dienst aus `backend/.env` (z. B. THM-Server) | nach den Regeln des Dienstes; die App selbst speichert davon nichts |
| Fragetext | an das Backend auf dem eigenen Rechner | nur für die Dauer der Antwort, außer das Sitzungsprotokoll ist an |
| Namen von Personen und Orten aus der Frage, wenn der Chat dazu Wikidata abfragt | an die Wikidata-API (Wikimedia Foundation) | nach den Regeln von Wikimedia |
| Sitzungsprotokoll | Datei auf dem eigenen Rechner, nur bei `SESSION_LOG=true` | bis zum Löschen |
| Einstellung „Token-Verbrauch anzeigen“ | `localStorage` des Browsers (`regesta-chatbot.show-token-usage`) | bis zum Löschen der Browserdaten |
| Chatverlauf | nur in der geöffneten Seite | bis zum Neuladen |

**Sitzungsprotokoll**: Ist in `backend/.env` `SESSION_LOG=true` gesetzt, schreibt das Backend jede Frage mit Antwort, Reasoning des Modells, Datenbankabfragen samt ihren Ergebnissen (ganze Regestentexte), Quellen und Token-Verbrauch in eine JSON-Datei (#116, #118) unter `logs/sessions/<datum>/<sitzungs-id>.json` im Projektordner. Die Sitzungs-ID ist eine Zufallszahl je geöffneter Seite, sie lässt keinen Schluss auf Personen zu. Zugangsdaten stehen nicht darin. Das Protokoll dient der Auswertung im Projekt. **Im Unterricht ausschalten** (`SESSION_LOG=false`, Standard), danach `docker compose up -d --force-recreate backend`. Vorhandene Protokolle löscht man, indem man den Ordner `logs/sessions` löscht. Einzelheiten: [backend/README.md](../backend/README.md#sitzungsprotokoll).

**Logs des Backends** (`docker compose logs backend`) enthalten Zeitpunkt, Modell und Token-Zahlen je Anfrage, aber nicht den Fragetext.
