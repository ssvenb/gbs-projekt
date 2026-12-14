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

## Projektstruktur

```text
src/
├── components/
│   ├── AgentActivity.tsx
│   ├── ChatInput.tsx
│   ├── ChatMessage.tsx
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

Der bisherige Endpunkt `POST /api/chat` bleibt im Backend verfügbar.

Während der lokalen Entwicklung leitet der Vite-Proxy Anfragen mit dem Präfix `/api` an `http://127.0.0.1:8000` weiter.

Unterstützte SSE-Events:

| Event | Beschreibung |
|---|---|
| `reasoning_delta` | Vom LLM bereitgestellter Reasoning-Text |
| `answer_delta` | Vollständige, auf Regest-Signaturen geprüfte Antwort |
| `tool_start` | Beginn eines MCP-Tool-Aufrufs |
| `tool_end` | Abschluss oder Fehler eines Tool-Aufrufs |
| `sources` | Regesten mit Metadaten und Zitatkennzeichnung für die jeweilige Antwort |
| `visualization` | Karten- und Zeitreihenergebnisse der jeweiligen Antwort |
| `error` | Fehlermeldung |
| `done` | Ende der Anfrage |

Die Darstellung von Reasoning hängt vom verwendeten Modell und LLM-Server ab. Nicht jedes Modell stellt Reasoning-Texte bereit.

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

## Aktueller Stand

Bereits umgesetzt:

- Chatoberfläche mit Nachrichtenverlauf
- Eingabe und Versand von Nachrichten
- Echtzeit-Streaming von LLM-Antworten über SSE
- Expandierbare und einklappbare Anzeige von Reasoning und Agent-Aktivitäten
- Unterstützung für unterschiedliche Reasoning-Ausgaben der Modelle, sofern diese als separate Streaming-Daten bereitgestellt werden
- Ladeanzeige und grundlegende Fehlerbehandlung
- Automatisches Scrollen während der Nachrichtengenerierung
- Darstellung von Quellenlinks, sofern vorhanden
- Karte der Ausstellungsorte und Zeitleiste mit Regestenliste je Assistentenantwort
- Responsives Layout mit Chat und fünf auswählbaren Visualisierungsansichten

**Vorbereitet, aber noch nicht vollständig integriert:**

- Datenstrukturen für Steckbrief und Personennetzwerk

**Noch ausstehend:**

- Visualisierung von Personennetzwerk und Steckbrief
- Erweiterte Quellenvalidierung und Visualisierungslogik
- Optimierung des automatischen Scrollverhaltens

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
