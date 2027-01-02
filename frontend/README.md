# Frontend – Regesta-Imperii-Chatbot

## Zweck

Das Frontend ist die browserbasierte Benutzeroberfläche des Regesta-Imperii-Chatbots im Modul **Graphbasierte Systeme**.

Die Anwendung ermöglicht die Eingabe historischer Fragen und zeigt Antworten sowie vom LLM bereitgestellte Reasoning-Texte in Echtzeit an.

### Technologien

- React mit TypeScript
- Vite
- CSS
- Font Awesome für Icons
- Server-Sent Events (SSE) für Streaming
- Leaflet für die Karte und Recharts für die Zeitleiste

## Voraussetzungen

- Node.js und npm
- Laufendes FastAPI-Backend unter `http://127.0.0.1:8000`
- Erreichbarer LLM-Server für die Generierung von Antworten

Für datenbankgestützte Antworten werden zusätzlich ein MCP-Server und die entsprechende Datenbank benötigt.

## Konfiguration

Das Frontend braucht keine `.env`. Vite leitet Anfragen an `/api` an das Backend weiter (`vite.config.ts`). Das Ziel steht in der Umgebungsvariable `API_URL`, Standard ist `http://127.0.0.1:8000`; im Docker-Stack setzt `docker-compose.yml` sie auf `http://backend:8000`.

## Start

Im Verzeichnis `frontend/` ausführen:

```bash
npm install
npm run dev
```

Anschließend ist die Anwendung standardmäßig unter `http://localhost:5173` erreichbar.

Für einen Produktionsbuild:

```bash
npm run build
```

Im Docker-Stack baut der Dienst `frontend` die Anwendung und liefert sie mit `vite preview` unter `http://localhost:5173` aus.

## Schnittstelle

Das Frontend verwendet den Streaming-Endpunkt `POST /api/chat/stream`. Agent-Aktivitäten werden über Server-Sent Events (SSE) schrittweise übertragen. Die geprüfte Antwort und die Quellen folgen am Ende der Tool-Schleife.

Der bisherige Endpunkt `POST /api/chat` bleibt im Backend verfügbar. Sein typisierter Client-Helfer berücksichtigt das additive `usage`-Objekt, wird von der Oberfläche aber nicht aufgerufen.

Während der lokalen Entwicklung leitet der Vite-Proxy Anfragen mit dem Präfix `/api` an `http://127.0.0.1:8000` weiter.

Beide Chat-Endpunkte erhalten `{ "message": …, "session_id": … }`. Jeder Chat erhält eine eigene Sitzungs-ID mit `crypto.randomUUID()`; sie bleibt für alle Fragen und nach dem Wiederherstellen aus Local Storage gleich. Das Backend nutzt sie nur für das Sitzungsprotokoll (`SESSION_LOG`, siehe [Backend](../backend/README.md#sitzungsprotokoll), #116); ohne eingeschaltetes Protokoll wird sie nicht gespeichert.

Unterstützte SSE-Events:

| Event | Beschreibung |
|---|---|
| `reasoning_delta` | Vom LLM bereitgestellter Reasoning-Text |
| `answer_delta` | Vollständige, auf Regest-Signaturen geprüfte Antwort |
| `tool_start` | Beginn eines MCP-Tool-Aufrufs |
| `tool_end` | Abschluss oder Fehler eines Tool-Aufrufs |
| `sources` | Regesten mit Metadaten und Zitatkennzeichnung für die jeweilige Antwort |
| `visualization` | Karten- und Zeitreihenergebnisse sowie Steckbriefe aus Wikidata zur jeweiligen Antwort |
| `usage` | Token-Verbrauch der Anfrage; nach `visualization` und unmittelbar vor `done`, wenn eine Antwort ausgegeben wird |
| `error` | Fehlermeldung |
| `done` | Ende der Anfrage |

Die Darstellung von Reasoning hängt vom verwendeten Modell und LLM-Server ab. Nicht jedes Modell stellt Reasoning-Texte bereit.

Das `usage`-Event enthält direkt `{ "input_tokens": 25461, "output_tokens": 1464, "llm_calls": 3 }`. Beide Token-Felder können `null` sein. Dieselben Felder stehen im `usage`-Objekt der JSON-Antwort. Die Zahlen sind ein Formatbeispiel. Das Frontend ordnet die Metadaten der Assistentennachricht der jeweiligen Anfrage zu; `usage` beendet den Stream nicht und `done` überschreibt die Werte nicht. Sichtbar werden sie erst nach erfolgreichem Abschluss der Stream-Verarbeitung.

### Daten für Karte und Zeitleiste

Beim `visualization`-Event ordnet das Frontend `map` und `timeline` der zugehörigen Assistentennachricht zu. Beide Listen stehen im selben Format in der JSON-Antwort. Jedes Werkzeugergebnis enthält seine eigenen Filter und Angaben zur Paginierung.

`profile` enthält Steckbriefe aus Wikidata (#45). Jeder Eintrag trägt `source.external: true` und darf nur mit dieser Herkunft angezeigt werden. Der Reiter **Steckbrief** zeigt sie getrennt von den Daten aus dem RI-Graphen (#49).

### Karte der Ausstellungsorte

- Die Karte zeigt die `itinerary`-Ergebnisse der neuesten Assistentenantwort. **Karte anzeigen** öffnet die Ergebnisse einer früheren Antwort zusammen mit ihrer Frage.
- Leaflet zeichnet Kreise an den vom MCP-Server gelieferten Koordinaten. Der Radius entspricht einem gemeinsamen Faktor mal Quadratwurzel der Regestenzahl. Die Kreisfläche ist damit proportional zur Anzahl. Der Grundfaktor beträgt 3 Pixel und wird bei Bedarf für die gesamte Seite reduziert, sodass der größte Kreis einen Radius von höchstens 32 Pixeln hat. Die Legende gilt für die ausgewählte Seite.
- Ein Klick auf einen Kreis zeigt Ort, Regestenzahl, Zahl der Regesten mit erschlossenem Ausstellungsort und vorhandene Datumsgrenzen. Beim Wechsel der Ergebnisseite richtet sich der Ausschnitt an ihren Koordinaten aus.
- **Regesten ohne Ausstellungsort** sind die Gesamtzahl `without_place` für die Abfrage. **Ausstellungsorte ohne verfügbare Koordinaten** werden mit ihren Regestenzahlen für die aktuelle Seite aufgelistet. Diese Ortszeilen bleiben als Lücken sichtbar.
- Bei mehreren Ergebnissen wählt man eine Seite mit ihren eigenen Heft- und Datumsfiltern aus. Teilseiten zeigen den Bereich der Ortszeilen und die Gesamtzahl. Weitere Seiten müssen bereits in der Antwort vorliegen. Die Karte führt keine zusätzlichen Tool-Aufrufe aus.
- Die Karte braucht vorhandene `itinerary`-Ergebnisse und für den Kartenhintergrund Zugriff auf OpenStreetMap. `itinerary` liefert Ortsaggregate. Einzelregesten und ihre Links stehen in der rechten Quellenansicht.

### Zeitleiste der Regesten

Recharts zeigt die Ergebnisse von `count_regesta` als horizontale Balken pro Jahr oder Jahrzehnt. Beschriftung und Anzahl stammen aus `group` und `regesta`. Standardmäßig zeigt der Reiter **Zeitleiste** die neueste Antwort mit ihrer Frage. **Zeitleiste anzeigen** unter einer früheren Antwort öffnet deren Ergebnisse erneut.

Mit **Zeitleistenergebnis** lässt sich zwischen gelieferten Aggregationen oder Teilseiten wechseln. Jede Auswahl zeigt ihre ursprünglichen Filter, etwa Heft, Datumsgrenzen, Ausstellungsort und Registereintrag. **Teilseite** kennzeichnet einen Ausschnitt der insgesamt `total` Zeitgruppen. Das Diagramm zeigt die bereits gelieferten Gruppen. **Regesten gesamt (Abfrage)** zeigt `total_regesta` getrennt von der Summe der angezeigten Gruppen. Die Gesamtzahl kann auch Regesten ohne vollständige Datumsgrenzen enthalten.

Eine Datierung über mehrere Jahres- oder Jahrzehntgruppen erscheint als eigene **unsicher** beschriftete Gruppe mit gestricheltem Balkenrand. Eine unsichere Datierung innerhalb einer einzigen Gruppe wird in dieser Gruppe gezählt.

Ein Klick auf einen Balken oder **Enter** bzw. **Leertaste** auf einem fokussierten Balken öffnet **Regesten** unter dem Diagramm. Die Liste zeigt die Signatur, verfügbare Datums- und Ortsangaben, den Regestenauszug sowie vorhandene Links zu den Originaleinträgen. Gekürzte Auszüge sind gekennzeichnet. Die erwartete Balkenzahl und die Zahl der gefundenen Regesten werden getrennt angezeigt. **Vorherige Regestenseite** und **Nächste Regestenseite** blättern durch Seiten mit bis zu zehn Treffern.

Beim Laden, bei leeren Ergebnissen und bei Fehlern erscheinen Hinweise auf Deutsch. Die Detailabfrage ist für Gruppen mit bekannten Jahresgrenzen und ohne Registerfilter verfügbar. Ein Periodenwechsel startet die Regestenliste auf der ersten Seite. Beim Wechsel zu einem anderen Reiter innerhalb derselben Antwort bleibt die Auswahl erhalten. [API für die Regestenliste](../backend/README.md#regesten-zu-einer-zeitgruppe)

## Tests

Im Verzeichnis `frontend/` ausführen:

```bash
npm test
npm run lint
npm run build
```

`npm run build` prüft dabei auch die Typen (TypeScript). Messungen und frühere Prüfungen der Oberfläche stehen in den [Prüfprotokollen](../docs/pruefprotokolle.md).

### Zeitleiste von Hand prüfen

1. Starte die Anwendung mit einem bereits importierten RI-XIII-Datenbestand nach der bestehenden Startanleitung. [Lokale Umgebung](../CONTRIBUTING.md#1-lokale-umgebung)
2. Frage „Wie viele Regesten enthält Heft 4 pro Jahr? Verwende `count_regesta` mit `heft="4"`, `group_by="year"` und `limit=100`.“ Öffne **Zeitleiste** oder **Zeitleiste anzeigen**. Im geprüften Datenbestand enthält die vollständige Jahresaggregation 54 Gruppen.
3. Wähle **1442** mit der Maus oder Tastatur. Prüfe, dass **Regesten 1–10 von 39** erscheint. Öffne einen vorhandenen Link **Bei Regesta Imperii öffnen** und prüfe mit **Nächste Regestenseite**, dass die Anzeige zu **Regesten 11–20 von 39** wechselt.
4. Frage „Wie viele Regesten enthält Heft 4 pro Jahrzehnt? Verwende `count_regesta` mit `heft="4"` und `group_by="decade"`.“ Wähle im neuen Ergebnis **1490er** und prüfe die 44 Treffer. Öffne anschließend die erste Antwort über **Zeitleiste anzeigen** erneut und prüfe die zugehörige Frage und die Jahresbalken. [Ergebnisse der Live-Prüfung](../docs/pruefprotokolle.md#zeitleiste-für-heft-4-stufe-6)

## Oberfläche

Links steht der ein- und ausklappbare Chatverlauf, in der Mitte die Unterhaltung und rechts der Bereich **Quellen und Visualisierungen**. Die Trennlinie zwischen Chat und rechter Ansicht lässt sich mit der Maus ziehen oder mit den Pfeiltasten verschieben. Chat und aktive Ansicht lassen sich unabhängig voneinander scrollen. Auf schmalen Bildschirmen stehen Chat und Ansichten untereinander; der Trenner entfällt. Lange Texte brechen innerhalb ihrer Karten um.

Der Ansichtenbereich startet mit **Karte**. Über die Reiter **Zeitleiste**, **Personennetzwerk**, **Steckbrief** und **Quellenansicht** lässt sich die Ansicht wechseln. Die Reiter sind auch mit der Tastatur bedienbar. Nutzerfragen erscheinen als blaue Nachrichten, KI-Antworten als helle Karten. Laufende und fehlgeschlagene Antworten sind am Rand gekennzeichnet. Die kompakte **Agent-Aktivität** steht vor dem Antworttext und zeigt die Anzahl der Schritte; nach Abschluss ist sie standardmäßig eingeklappt. Eine manuelle Auf- oder Zuklappwahl bleibt während des Streamings erhalten. Der diskrete Hinweis zur **KI-Transparenz** steht direkt unter dem Chatkopf.

Der Chat zeigt Antworten als Markdown ohne Quellenliste unter der Nachricht. Ein Klick auf eine zitierte Signatur öffnet die **Quellenansicht** mit allen Quellen dieser Antwort und springt zum ausgewählten Regest. Die Ansicht zeigt die vom MCP-Server gelieferten Datums- und Ortsangaben, Regestentexte und weiteren Metadaten. Zitierte und zusätzlich abgerufene Regesten sind gekennzeichnet; vorhandene Links öffnen die Originaleinträge.

Das in Issue #55 erwähnte ursprüngliche UI-Mockup liegt nicht im Repository. `docs/bilder/` enthält ein Architekturdiagramm, aber keinen Oberflächenentwurf. Eine Übereinstimmung mit dem Original-Mockup ist daher nicht verifiziert.

### Token-Verbrauch anzeigen

Im Chatkopf öffnet **Einstellungen** die Option **Token-Verbrauch anzeigen**. Sie ist standardmäßig ausgeschaltet. Die Beschreibung lautet: „Zeigt den Token-Verbrauch und die Anzahl der LLM-Aufrufe unter jeder Antwort an.“

Bei eingeschalteter Option steht eine kleine, zurückhaltende Textzeile am Ende jeder erfolgreich abgeschlossenen Assistentenantwort, nach vorhandenen Aktionen **Karte anzeigen** bzw. **Zeitleiste anzeigen**. Sie kann auf schmalen Bildschirmen umbrechen. Formatbeispiel:

```text
25.461 Input-Tokens · 1.464 Output-Tokens · 3 LLM-Aufrufe
```

- **Input-Tokens** sind die vom Anbieter gemeldeten Eingabe-Tokens, summiert über alle Modellaufrufe der Anfrage. Dazu gehören auch erneut übertragene Prompts, Werkzeugdefinitionen und bisherige Tool-Ergebnisse.
- **Output-Tokens** sind die gemeldeten Ausgabe-Tokens aller Modellaufrufe. Je nach Anbieter können Reasoning-Tokens enthalten sein.
- **LLM-Aufrufe** zählt logische Modellaufrufe einschließlich Tool-Runden. Es zählt weder einzelne SSE-Chunks noch MCP-Werkzeuge oder HTTP-Wiederholungen. Bei einem Aufruf lautet die Beschriftung **1 LLM-Aufruf**.
- **Unbekannt** bedeutet, dass für die betreffende Token-Summe keine vollständigen Anbieterangaben vorliegen. Eingabe und Ausgabe werden unabhängig bewertet. Eine gemeldete **0** bleibt sichtbar und ist ein bekannter Wert. Es findet keine Schätzung statt.

Die Auswahl wird unter `regesta-chatbot.show-token-usage` in `localStorage` gespeichert und beim Neuladen wiederhergestellt. Nur der gespeicherte Wert `true` schaltet die Anzeige ein; fehlende oder ungültige Werte lassen sie ausgeschaltet. Ist der Speicher nicht verfügbar, bleibt die Auswahl für die laufende Seite nutzbar. Die getrennte Speicherung des Chatverlaufs ist unten beschrieben.

Umschalten wirkt sofort auf bereits abgeschlossene Antworten. Die Metadaten bleiben auch bei ausgeschalteter Anzeige an ihrer Nachricht gespeichert. Der Schalter sendet keine Anfrage und wird nicht an das Backend übertragen; dessen Token-Erfassung und Protokollierung laufen unabhängig davon weiter.

Bei fehlendem `usage`-Objekt, etwa von älteren Backend-Versionen, erscheint keine Zeile. Fehlerhafte optionale Angaben werden verworfen, ohne das Streaming zu unterbrechen. Nutzernachrichten, fehlgeschlagene Anfragen und unvollständig abgebrochene Antworten zeigen keinen Verbrauch. Normal abgeschlossene Fallback-Antworten dürfen ihre gemeldeten Werte anzeigen.

## Projektstruktur

```text
src/
├── components/
│   ├── AgentActivity.tsx
│   ├── ChatInput.tsx
│   ├── ChatMessage.tsx
│   ├── ChatSettings.tsx
│   ├── Sources.tsx
│   └── visualizations/
│       ├── MapView.tsx
│       ├── SourceView.tsx
│       ├── TimelineView.tsx
│       ├── TimelineLookupResults.tsx
│       ├── VisualizationPanel.tsx
│       └── VisualizationPlaceholder.tsx
├── services/
│   ├── chatApi.ts
│   └── timelineApi.ts
├── types/
│   ├── agent.ts
│   ├── chat.ts
│   ├── source.ts
│   ├── stream.ts
│   ├── view.ts
│   └── visualization.ts
├── App.tsx
├── App.css
└── index.css
```

`view.ts` definiert die Reiter. `visualization.ts` enthält die Datenmodelle für Visualisierungen.

## Aktueller Stand

Bereits umgesetzt:

- Chatoberfläche mit Nachrichtenverlauf
- Eingabe und Versand von Nachrichten
- Echtzeit-Streaming von LLM-Antworten über SSE
- Expandierbare und einklappbare Anzeige von Reasoning und Agent-Aktivitäten
- Unterstützung für unterschiedliche Reasoning-Ausgaben der Modelle, sofern diese als separate Streaming-Daten bereitgestellt werden
- Ladeanzeige und grundlegende Fehlerbehandlung
- Automatisches Scrollen während der Nachrichtengenerierung (zieht die Ansicht derzeit auch dann nach unten, wenn man nach oben gescrollt hat, #120)
- Darstellung von Quellenlinks, sofern vorhanden
- Optionaler Token-Verbrauch unter abgeschlossenen Antworten mit lokal gespeicherter Sichtbarkeitseinstellung
- Karte der Ausstellungsorte und Zeitleiste mit Regestenliste je Assistentenantwort
- Quellenansicht mit zitierten und zusätzlich abgerufenen Regesten; bei Karte und Zeitleiste lädt das Backend bis zu 100 Regesten als Quellen nach (#110)
- Sitzungs-ID für das Sitzungsprotokoll des Backends (#116)
- Responsives Layout mit Chat und fünf auswählbaren Visualisierungsansichten

**Vorbereitet, aber noch nicht vollständig integriert:**

- Registerdaten im Steckbrief (bisher Regesten der Antwort und Kennzahlen der im Netzwerk gewählten Person)

**Noch ausstehend:**

- Erweiterte Quellenvalidierung und Visualisierungslogik
- Automatisches Scrollen nur, wenn die Ansicht unten ist (#120)
- Anzeige von Rechtsakten und Rollen aus der LLM-Ergänzung (#43, #47)

Die weitere Entwicklung konzentriert sich auf die Visualisierung historischer Daten und die Integration der vom MCP-Server bereitgestellten Funktionen.

## Auswahl der Visualisierungsbibliotheken

Die Visualisierungsbibliotheken wurden anhand der funktionalen Anforderungen, ihrer Anpassbarkeit, der Integration in React und TypeScript sowie des zu erwartenden Implementierungsaufwands ausgewählt.

| Ansicht | Bibliothek | Begründung |
|---|---|---|
| Karte | [Leaflet](https://leafletjs.com/) und [React Leaflet](https://react-leaflet.js.org/) | Unterstützt interaktive Karten mit individuell gestaltbaren Markern, Popups und geografischen Koordinaten. Die Anzahl der Regesten pro Ausstellungsort kann über die Markergröße dargestellt werden. React Leaflet ermöglicht die Integration in die bestehende React-Anwendung. |
| Zeitleiste | [Recharts](https://recharts.github.io/) | Responsives Balkendiagramm für Regestenzahlen je Jahr oder Jahrzehnt mit Tooltips und auswählbaren Zeitgruppen. |
| Personennetzwerk | [Cytoscape.js](https://js.cytoscape.org/) | Unterstützt interaktive Graphvisualisierungen, verschiedene Layout-Algorithmen und eine flexible Gestaltung von Knoten und Kanten. Knotengröße und Farbe können anhand von Zentralitätswerten und Community-Zugehörigkeiten angepasst werden. Im Vergleich zu Sigma.js liegt der Schwerpunkt für dieses Projekt auf der flexiblen Darstellung überschaubarer Teilgraphen. |

Für die Steckbrief- und Quellenansicht werden React und CSS ohne zusätzliche Visualisierungsbibliotheken verwendet.

Die einzelnen Visualisierungen werden als eigenständige React-Komponenten implementiert. Die zugrunde liegenden Datenmodelle bleiben unabhängig von den verwendeten Bibliotheken. Dadurch können einzelne Bibliotheken bei Bedarf ausgetauscht werden, ohne die Backend-Schnittstellen oder die übrige Anwendungsstruktur grundlegend verändern zu müssen.

Leaflet und React Leaflet sind für die Karte integriert, Recharts für die Zeitleiste. Cytoscape.js ist für das Personennetzwerk vorgesehen.

### Chat-Sitzungen (Issue #143, Stage 1 bis 3)

„Neuer Chat“ legt eine Unterhaltung mit eigenen IDs, Zeitstempeln und Nachrichten an.
Der vorläufige Titel stammt aus der ersten Frage. Nach der ersten erfolgreich abgeschlossenen Antwort wird daraus deterministisch ein kurzer Titel erzeugt (maximal 60 Zeichen, ohne weiteren LLM-Aufruf). Fehlgeschlagene Anfragen behalten den vorläufigen Titel. Die `session_id` bleibt für alle Requests dieser
Unterhaltung gleich; unterschiedliche Chats verwenden unterschiedliche IDs.
Chats und die aktive Chat-ID werden als versionierter Snapshot unter
`regesta-chatbot.chats.v1` im Local Storage des Browsers gespeichert. Das ist unabhängig
vom optionalen Backend-Protokoll `SESSION_LOG`: Lokales Löschen entfernt keine Backend-Logs.
IDs, Titel, Zeitstempel und vollständige Nachrichten einschließlich Quellen, Zitatmarkierungen,
Visualisierungen, Reasoning, Aktivitäten, Token-Verbrauch und Fehlerstatus bleiben erhalten.

Während Streams laufen, wird höchstens einmal pro Sekunde ein Zwischenstand serialisiert.
Erstellung, Auswahl, Umbenennen, Löschen und Statuswechsel einer Anfrage lösen zusätzlich eine Speicherung
im nächsten Event-Loop-Durchlauf aus. `pagehide` und das Aushängen der App speichern noch offene
Änderungen. Bei einem abrupten Browserabbruch kann der letzte Zwischenstand fehlen.
Nach dem Neuladen werden laufende Antworten als fehlgeschlagen und laufende Aktivitäten als
fehlerhaft markiert; eine deutsche Meldung kennzeichnet die unterbrochene Anfrage.

Die Wiederherstellung prüft Version, IDs und verschachtelte Datenstrukturen. Ungültige oder
unbekannte Formate werden nicht geladen und nicht überschrieben; die App startet mit einem
neuen Chat im Speicher und zeigt einen Hinweis. Bei blockiertem oder vollem Local Storage
erscheint ebenfalls ein nicht blockierender Hinweis. Weitere Schreibversuche werden bis zum
Neuladen ausgesetzt. Die Token-Anzeigeeinstellung behält ihren separaten Speicherschlüssel.

Streams laufen beim Wechsel im Hintergrund weiter. Jeder Request bindet seine Updates
an die ursprüngliche Chat-ID und Assistant-Nachrichten-ID, einschließlich Fehlern und
Abschluss. Pro Chat läuft höchstens ein Request; andere Chats bleiben benutzbar.
Quellen, Visualisierungen, Tool-Aktivitäten und Token-Verbrauch bleiben Teil der jeweiligen
Nachricht. Beim Wechsel wird die Detailauswahl zurückgesetzt; der Eingabeentwurf wird verworfen.
Das Drei-Punkte-Menü jeder Chatzeile enthält „Umbenennen“, „JSON exportieren“ und „Löschen“. Es lässt sich mit Pfeiltasten bedienen und mit Escape schließen, ohne den aktiven Chat zu wechseln.
„Löschen“ öffnet einen Bestätigungsdialog mit dem Chatnamen und dem Hinweis, dass die Aktion nicht rückgängig gemacht werden kann. Der Fokus liegt zunächst auf „Abbrechen“; ein Klick auf den Hintergrund löscht nichts. Beim Löschen des aktiven Chats wird ein vorhandener
Chat gewählt oder ein neuer leerer Chat angelegt. Bereits gestartete Requests können noch
enden; ihre Updates können gelöschte Chats nicht wiederherstellen.
„Umbenennen“ öffnet einen modalen Dialog mit beschriftetem, vorausgefülltem Eingabefeld. Enter speichert, Escape oder „Abbrechen“
verwirft die Eingabe. Beim Schließen kehrt der Fokus zum auslösenden Menütaster zurück; nach dem Löschen zum aktiven Chat. Leere Titel sind ungültig; Leerraum wird normalisiert. Manuelle Titel
werden sofort angezeigt und gespeichert und niemals automatisch überschrieben. Ältere
Snapshots ohne Titelherkunft bleiben lesbar.

„JSON exportieren“ lädt genau den gewählten Chat mit allen Nachrichten und deren Metadaten
als UTF-8-JSON herunter, auch wenn gerade ein anderer Chat angezeigt wird. Die Datei enthält
`version: 1` und `chat`, einschließlich `session_id`, Zeitstempeln, Quellen/Zitatmarkierungen,
Karte/Zeitleiste, Reasoning, Aktivitäten, Token-Verbrauch und Abschlussstatus. Ein laufender
Chat wird als momentaner Zwischenstand exportiert. Modellmetadaten stehen dem aktuellen
Frontend-Vertrag nicht zur Verfügung und werden nicht erfunden. Nur bekannte Frontend-Felder
werden exportiert, keine Umgebungsvariablen oder Backend-Diagnostik. Texte der Unterhaltung
bleiben unverändert. Der Dateiname verwendet die Chat-ID statt des frei gewählten Titels.
Local Storage und Backend-`SESSION_LOG` werden durch den Export nicht verändert.

Eine Synchronisierung zwischen
mehreren geöffneten Browser-Tabs ist nicht implementiert; der letzte Schreibvorgang gewinnt.

### Modell und Anfragedauer

Der Chatkopf zeigt das aktuell konfigurierte Modell über `GET /api/model`. Der Endpunkt
liefert ausschließlich die Modell-ID; bei Nichterreichbarkeit erscheint „nicht verfügbar“.
Die Anzeige ist informativ und ändert kein Modell. Jede Assistentenantwort speichert ihr
tatsächlich verwendetes Modell weiterhin in Chat-Daten und JSON-Export. Unter der Antwort
erscheint die gesamte serverseitig gemessene Anfragedauer in Sekunden. Ist die Einstellung
„Token-Verbrauch anzeigen“ aktiv, stehen Dauer und Token-Zahlen in derselben dezent
formatierten Zeile. Bei fehlender Dauer erscheint kein geschätzter Wert.

### Tool-Aufrufe prüfen

Unter „Agent-Aktivität“ bleibt jeder MCP-Aufruf anhand seiner Tool-Call-ID
als eigene aufklappbare Aktivität sichtbar. Die Details zeigen die für die Oberfläche
freigegebenen Argumente und einen kompakten Ergebnisüberblick. Gleiche Tool-Namen mit
gleichen normalisierten Argumenten werden ab dem zweiten Aufruf als „Wiederholt“ markiert;
unterschiedliche Argumente bleiben eigenständige Aufrufe. Ältere gespeicherte Aktivitäten
ohne Details zeigen „Nicht verfügbar“. Der Backend-Session-Trace behält weiterhin den
vollständigen Tool-Inhalt; SSE sendet nur begrenzte Zusammenfassungen.

### Chronologische Agent-Schritte und Antworten kopieren

Der Stream sendet vor jeder LLM-Runde `round_start` mit einer fortlaufenden Rundennummer.
Reasoning-Fragmente und Tool-Aufrufe werden in Empfangsreihenfolge dieser Runde
zugeordnet. Ein Schritt ohne Reasoning zeigt seine Tool-Aufrufe trotzdem. Nach Abschluss
oder Fehler klappen die Schritte ein; während des Streams bleibt der aktuelle Schritt
offen. Die Details jedes Tools bleiben separat aufklappbar. Ältere Chats ohne `steps`
verwenden ihre bisherigen Reasoning- und Tool-Felder als einen Schritt.

Die Einstellung „Gedankengang und Tool-Aufrufe anzeigen“ steuert nur die Anzeige und wird
getrennt von der Token-Einstellung im Local Storage gespeichert. „Antwort kopieren“ kopiert
den sichtbaren Antworttext und zitierte Quellen als `Signatur (URL)`, soweit der Link
vorhanden ist. Reasoning, Tool-Daten, Dauer und Token-Zahlen werden nicht kopiert.
