# Frontend – Regesta Chatbot

Das Frontend ist die browserbasierte Benutzeroberfläche des Regesta-Imperii-Chatbots im Modul **Graphbasierte Systeme**.

Die Anwendung ermöglicht die Eingabe historischer Fragen und zeigt Antworten sowie vom LLM bereitgestellte Reasoning-Texte in Echtzeit an.

## Technologien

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

## Installation und Start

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

Die Oberflächentests laufen mit `npm test`, der Lint-Check mit `npm run lint`.

## Oberfläche

Auf breiten Bildschirmen steht der Chat links und der Ansichtenbereich rechts. Der Nachrichtenverlauf und die aktive Ansicht lassen sich unabhängig voneinander scrollen. Auf schmalen Bildschirmen stehen die Ansichten unter dem Chat und sind über die Seite erreichbar.

Der Ansichtenbereich startet mit **Karte**. Über die Reiter **Zeitleiste**, **Personennetzwerk**, **Steckbrief** und **Quellenansicht** lässt sich die Ansicht wechseln. Die Reiter sind auch mit der Tastatur bedienbar.

Der Chat zeigt Antworten als Markdown und führt die **Quellenliste** direkt unter der jeweiligen Antwort. Ein Klick auf eine Signatur öffnet die **Quellenansicht** mit den Quellen dieser Antwort und springt zum ausgewählten Regest. Die Ansicht zeigt die vom MCP-Server gelieferten Datums- und Ortsangaben, Regestentexte und weiteren Metadaten. Zitierte und zusätzlich abgerufene Regesten sind gekennzeichnet. Die Pfeile in der Quellenliste öffnen vorhandene Links zu den Originaleinträgen.

### Token-Verbrauch anzeigen

Im Chatkopf öffnet **Einstellungen** die Option **Token-Verbrauch anzeigen**. Sie ist standardmäßig ausgeschaltet. Die Beschreibung lautet: „Zeigt den Token-Verbrauch und die Anzahl der LLM-Aufrufe unter jeder Antwort an.“

Bei eingeschalteter Option steht eine kleine, zurückhaltende Textzeile am Ende jeder erfolgreich abgeschlossenen Assistentenantwort, nach der Quellenliste und vorhandenen Aktionen **Karte anzeigen** bzw. **Zeitleiste anzeigen**. Sie kann auf schmalen Bildschirmen umbrechen. Formatbeispiel:

```text
25.461 Input-Tokens · 1.464 Output-Tokens · 3 LLM-Aufrufe
```

- **Input-Tokens** sind die vom Anbieter gemeldeten Eingabe-Tokens, summiert über alle Modellaufrufe der Anfrage. Dazu gehören auch erneut übertragene Prompts, Werkzeugdefinitionen und bisherige Tool-Ergebnisse.
- **Output-Tokens** sind die gemeldeten Ausgabe-Tokens aller Modellaufrufe. Je nach Anbieter können Reasoning-Tokens enthalten sein.
- **LLM-Aufrufe** zählt logische Modellaufrufe einschließlich Tool-Runden. Es zählt weder einzelne SSE-Chunks noch MCP-Werkzeuge oder HTTP-Wiederholungen. Bei einem Aufruf lautet die Beschriftung **1 LLM-Aufruf**.
- **Unbekannt** bedeutet, dass für die betreffende Token-Summe keine vollständigen Anbieterangaben vorliegen. Eingabe und Ausgabe werden unabhängig bewertet. Eine gemeldete **0** bleibt sichtbar und ist ein bekannter Wert. Es findet keine Schätzung statt.

Die Auswahl wird unter `regesta-chatbot.show-token-usage` in `localStorage` gespeichert und beim Neuladen wiederhergestellt. Nur der gespeicherte Wert `true` schaltet die Anzeige ein; fehlende oder ungültige Werte lassen sie ausgeschaltet. Ist der Speicher nicht verfügbar, bleibt die Auswahl für die laufende Seite nutzbar. Es gibt keine Speicherung des Chatverlaufs über Seitenneuladungen hinweg.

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

## Kommunikation mit dem Backend

Das Frontend verwendet den Streaming-Endpunkt `POST /api/chat/stream`. Agent-Aktivitäten werden über Server-Sent Events (SSE) schrittweise übertragen. Die geprüfte Antwort und die Quellen folgen am Ende der Tool-Schleife.

Der bisherige Endpunkt `POST /api/chat` bleibt im Backend verfügbar. Sein typisierter Client-Helfer berücksichtigt das additive `usage`-Objekt, wird von der Oberfläche aber nicht aufgerufen.

Während der lokalen Entwicklung leitet der Vite-Proxy Anfragen mit dem Präfix `/api` an `http://127.0.0.1:8000` weiter.

Beide Chat-Endpunkte erhalten `{ "message": …, "session_id": … }`. Die Sitzungs-ID entsteht einmal pro Seitenaufruf mit `crypto.randomUUID()` (`src/services/chatApi.ts`) und bleibt für alle Fragen gleich, bis die Seite neu geladen wird. Das Backend nutzt sie nur für das Sitzungsprotokoll (`SESSION_LOG`, siehe [Backend](../backend/README.md#sitzungsprotokoll), #116); ohne eingeschaltetes Protokoll wird sie nicht gespeichert.

Unterstützte SSE-Events:

| Event | Beschreibung |
|---|---|
| `reasoning_delta` | Vom LLM bereitgestellter Reasoning-Text |
| `answer_delta` | Vollständige, auf Regest-Signaturen geprüfte Antwort |
| `tool_start` | Beginn eines MCP-Tool-Aufrufs |
| `tool_end` | Abschluss oder Fehler eines Tool-Aufrufs |
| `sources` | Regesten mit Metadaten und Zitatkennzeichnung für die jeweilige Antwort |
| `visualization` | Karten- und Zeitreihenergebnisse der jeweiligen Antwort |
| `usage` | Token-Verbrauch der Anfrage; nach `visualization` und unmittelbar vor `done`, wenn eine Antwort ausgegeben wird |
| `error` | Fehlermeldung |
| `done` | Ende der Anfrage |

Die Darstellung von Reasoning hängt vom verwendeten Modell und LLM-Server ab. Nicht jedes Modell stellt Reasoning-Texte bereit.

Das `usage`-Event enthält direkt `{ "input_tokens": 25461, "output_tokens": 1464, "llm_calls": 3 }`. Beide Token-Felder können `null` sein. Dieselben Felder stehen im `usage`-Objekt der JSON-Antwort. Die Zahlen sind ein Formatbeispiel. Das Frontend ordnet die Metadaten der Assistentennachricht der jeweiligen Anfrage zu; `usage` beendet den Stream nicht und `done` überschreibt die Werte nicht. Sichtbar werden sie erst nach erfolgreichem Abschluss der Stream-Verarbeitung.

### Daten für Karte und Zeitleiste

Beim `visualization`-Event ordnet das Frontend `map` und `timeline` der zugehörigen Assistentennachricht zu. Beide Listen stehen im selben Format in der JSON-Antwort. Jedes Werkzeugergebnis enthält seine eigenen Filter und Angaben zur Paginierung.

### Karte der Ausstellungsorte

- Die Karte zeigt die `itinerary`-Ergebnisse der neuesten Assistentenantwort. **Karte anzeigen** öffnet die Ergebnisse einer früheren Antwort zusammen mit ihrer Frage.
- Leaflet zeichnet Kreise an den vom MCP-Server gelieferten Koordinaten. Der Radius entspricht einem gemeinsamen Faktor mal Quadratwurzel der Regestenzahl. Die Kreisfläche ist damit proportional zur Anzahl. Der Grundfaktor beträgt 3 Pixel und wird bei Bedarf für die gesamte Seite reduziert, sodass der größte Kreis einen Radius von höchstens 32 Pixeln hat. Die Legende gilt für die ausgewählte Seite.
- Ein Klick auf einen Kreis zeigt Ort, Regestenzahl, Zahl der Regesten mit erschlossenem Ausstellungsort und vorhandene Datumsgrenzen. Beim Wechsel der Ergebnisseite richtet sich der Ausschnitt an ihren Koordinaten aus.
- **Regesten ohne Ausstellungsort** sind die Gesamtzahl `without_place` für die Abfrage. **Ausstellungsorte ohne verfügbare Koordinaten** werden mit ihren Regestenzahlen für die aktuelle Seite aufgelistet. Diese Ortszeilen bleiben als Lücken sichtbar.
- Bei mehreren Ergebnissen wählt man eine Seite mit ihren eigenen Heft- und Datumsfiltern aus. Teilseiten zeigen den Bereich der Ortszeilen und die Gesamtzahl. Weitere Seiten müssen bereits in der Antwort vorliegen. Die Karte führt keine zusätzlichen Tool-Aufrufe aus.
- Die Karte braucht vorhandene `itinerary`-Ergebnisse und für den Kartenhintergrund Zugriff auf OpenStreetMap. `itinerary` liefert Ortsaggregate. Einzelregesten und ihre Links stehen in der Quellenliste der Antwort.

### Zeitleiste der Regesten

Recharts zeigt die Ergebnisse von `count_regesta` als horizontale Balken pro Jahr oder Jahrzehnt. Beschriftung und Anzahl stammen aus `group` und `regesta`. Standardmäßig zeigt der Reiter **Zeitleiste** die neueste Antwort mit ihrer Frage. **Zeitleiste anzeigen** unter einer früheren Antwort öffnet deren Ergebnisse erneut.

Mit **Zeitleistenergebnis** lässt sich zwischen gelieferten Aggregationen oder Teilseiten wechseln. Jede Auswahl zeigt ihre ursprünglichen Filter, etwa Heft, Datumsgrenzen, Ausstellungsort und Registereintrag. **Teilseite** kennzeichnet einen Ausschnitt der insgesamt `total` Zeitgruppen. Das Diagramm zeigt die bereits gelieferten Gruppen. **Regesten gesamt (Abfrage)** zeigt `total_regesta` getrennt von der Summe der angezeigten Gruppen. Die Gesamtzahl kann auch Regesten ohne vollständige Datumsgrenzen enthalten.

Eine Datierung über mehrere Jahres- oder Jahrzehntgruppen erscheint als eigene **unsicher** beschriftete Gruppe mit gestricheltem Balkenrand. Eine unsichere Datierung innerhalb einer einzigen Gruppe wird in dieser Gruppe gezählt.

Ein Klick auf einen Balken oder **Enter** bzw. **Leertaste** auf einem fokussierten Balken öffnet **Regesten** unter dem Diagramm. Die Liste zeigt die Signatur, verfügbare Datums- und Ortsangaben, den Regestenauszug sowie vorhandene Links zu den Originaleinträgen. Gekürzte Auszüge sind gekennzeichnet. Die erwartete Balkenzahl und die Zahl der gefundenen Regesten werden getrennt angezeigt. **Vorherige Regestenseite** und **Nächste Regestenseite** blättern durch Seiten mit bis zu zehn Treffern.

Beim Laden, bei leeren Ergebnissen und bei Fehlern erscheinen Hinweise auf Deutsch. Die Detailabfrage ist für Gruppen mit bekannten Jahresgrenzen und ohne Registerfilter verfügbar. Ein Periodenwechsel startet die Regestenliste auf der ersten Seite. Beim Wechsel zu einem anderen Reiter innerhalb derselben Antwort bleibt die Auswahl erhalten. [API für die Regestenliste](../backend/README.md#regesten-zu-einer-zeitgruppe)

#### Zeitleiste lokal prüfen

1. Starte die Anwendung mit einem bereits importierten RI-XIII-Datenbestand nach der bestehenden Startanleitung. [Lokale Umgebung](../CONTRIBUTING.md#1-lokale-umgebung)
2. Frage „Wie viele Regesten enthält Heft 4 pro Jahr? Verwende `count_regesta` mit `heft="4"`, `group_by="year"` und `limit=100`.“ Öffne **Zeitleiste** oder **Zeitleiste anzeigen**. Im geprüften Datenbestand enthält die vollständige Jahresaggregation 54 Gruppen.
3. Wähle **1442** mit der Maus oder Tastatur. Prüfe, dass **Regesten 1–10 von 39** erscheint. Öffne einen vorhandenen Link **Bei Regesta Imperii öffnen** und prüfe mit **Nächste Regestenseite**, dass die Anzeige zu **Regesten 11–20 von 39** wechselt.
4. Frage „Wie viele Regesten enthält Heft 4 pro Jahrzehnt? Verwende `count_regesta` mit `heft="4"` und `group_by="decade"`.“ Wähle im neuen Ergebnis **1490er** und prüfe die 44 Treffer. Öffne anschließend die erste Antwort über **Zeitleiste anzeigen** erneut und prüfe die zugehörige Frage und die Jahresbalken. [Ergebnisse der Live-Prüfung](../backend/README.md#verifikation-von-heft-4)

## Verifikation der Token-Anzeige (Stufe 3, 17.12.2026)

Stufe 3 ist **teilweise verifiziert**. In den bereits ausgeführten Läufen bestanden **44 Frontend-Tests** und **69 Backend-Tests**. `npm run lint`, `npm run build` einschließlich TypeScript-Prüfung und `git diff --check` bestanden ebenfalls. Die bisherige localStorage-Warnung ließ sich auf den Zugriff des neuen Einstellungslesers auf Nodes Web-Storage in älteren App-Tests zurückführen. Der bereits vorhandene In-Memory-Speicher wird nun vor jedem App-Test eingerichtet; der anschließende vollständige Testlauf blieb ohne diese Warnung. Vite meldete weiterhin die bekannte Warnung zur Hauptbundle-Größe.

Die Frontend-Tests prüfen die Zuordnung mehrerer Antworten, den Erhalt der Metadaten nach `done`, das standardmäßige Ausblenden, sofortiges Umschalten ohne zusätzliche Anfrage, das Wiederherstellen der Einstellung bei erneutem Mounten und den Umgang mit nicht verfügbarem Speicher. Außerdem prüfen sie fehlende und fehlerhafte Metadaten, unabhängig unbekannte Eingabe-/Ausgabewerte, echte Nullen, deutsche Zahlenformate, Singular/Plural sowie das Ausblenden bei Fehlern und simulierten Abbrüchen. Die bestehenden Quellen-, Karten- und Zeitleistentests bestanden unverändert.

**Browserprüfung offen:** Der Browserzugriff meldete „The browser access host is unavailable“; der Zugriff auf Chrome über Computer Use meldete „Computer Use permissions are not granted“. Daher wurden in dieser Stufe keine echten Browser-Screenshots erstellt. Desktop- und Schmalbildschirmdarstellung, tatsächlicher Zeilenumbruch und horizontaler Überlauf, Tastaturfokus, Scrollverhalten, Persistenz bei einer echten Seitenneuladung sowie die sichtbaren Token-Werte gegen Backend-Logs sind noch manuell zu prüfen. Die automatisierten DOM-Tests ersetzen diese visuellen Prüfungen nicht. Es gibt derzeit kein separates dunkles Theme.

Nach Freigabe des Browserzugriffs:

1. Mit fehlendem Eintrag `regesta-chatbot.show-token-usage` starten und die ausgeschaltete Option prüfen. „Wie viele Regesten enthält Heft 4?“ fragen und auf den Abschluss warten.
2. **Einstellungen** mit der Tastatur öffnen, **Token-Verbrauch anzeigen** fokussieren und mit der Leertaste umschalten. Prüfen, dass dieselbe Antwort ihre Metadaten ohne weiteren Chat-POST ein- und ausblendet.
3. Nach Jahrzehnten und konkreten Regesten aus Heft 4 fragen. Quellenlinks und **Zeitleiste anzeigen** prüfen; die Token-Zeile muss darunter stehen. Beide Antworten müssen ihre eigenen Werte behalten. Im Netzwerk-Panel muss `usage` unmittelbar vor `done` stehen. Mit dem jeweiligen `chat_usage`-Log vergleichen.
4. Die aktivierte Einstellung durch Neuladen prüfen. Der Chatverlauf wird dabei nicht gespeichert. Desktop und beispielsweise 375 Pixel Breite prüfen, Quellenansicht, Karte und Zeitleiste wechseln und beide Scrollbereiche kontrollieren. Screenshots mit aktivierter Anzeige aufnehmen.

Live-API-Messungen und Anbietergrenzen stehen im [Backend-Prüfprotokoll](../backend/README.md#prüfung-der-token-anzeige-stufe-3-17122026).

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

- Datenstrukturen für Steckbrief und Personennetzwerk

**Noch ausstehend:**

- Visualisierung von Personennetzwerk und Steckbrief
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
