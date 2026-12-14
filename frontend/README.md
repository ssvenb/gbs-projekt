# Frontend – Regesta Chatbot

Das Frontend ist die browserbasierte Benutzeroberfläche des Regesta-Imperii-Chatbots im Modul **Graphbasierte Systeme**.

Die Anwendung ermöglicht die Eingabe historischer Fragen und zeigt Antworten sowie vom LLM bereitgestellte Reasoning-Texte in Echtzeit an.

## Technologien

- React mit TypeScript
- Vite
- CSS
- Font Awesome für Icons
- Server-Sent Events (SSE) für Streaming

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

Die automatisierten Oberflächentests laufen mit `npm test`.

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
│       ├── VisualizationPanel.tsx
│       └── VisualizationPlaceholder.tsx
├── services/
│   └── chatApi.ts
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

Das typisierte `visualization`-Event speichert `map` und `timeline` an der zugehörigen Assistentennachricht. Dieselbe Struktur steht in der JSON-Antwort. Die nachfolgenden Ansichten können direkt `message.visualization?.map` und `message.visualization?.timeline` lesen.

- **Karte (#32)** zeigt die `itinerary`-Ergebnisse pro Assistentenantwort. Standardmäßig gehört die Karte zur neuesten Antwort. **Karte anzeigen** öffnet die Ergebnisse einer älteren Antwort und zeigt die zugehörige Frage.
- **Zeitleiste (#33)** verwendet je `count_regesta`-Seite `query.group_by`, `items[].group` als Beschriftung und `items[].regesta` als Balkenwert. `start_year`, `end_year` und `uncertain` liefern Zeitraum und Unsicherheitsmarkierung. Für eine Folgeabfrage können die Jahresgrenzen mit den ursprünglichen `query`-Filtern kombiniert werden. `total_regesta` ist der Gesamtwert, während `total` die Zahl der Gruppen ist.

Mehrere Werkzeugergebnisse bleiben als eigene Seiten erhalten. Filter und Paginierung stehen an jeder Seite. Einzelne Regest-Links kommen weiterhin aus `sources`.

### Karte der Ausstellungsorte

- Leaflet zeichnet Kreise an den vom MCP-Server gelieferten Koordinaten. Der Radius entspricht einem gemeinsamen Faktor mal Quadratwurzel der Regestenzahl. Die Kreisfläche ist damit proportional zur Anzahl. Der Grundfaktor beträgt 3 Pixel und wird bei Bedarf für die gesamte Seite reduziert, sodass der größte Kreis einen Radius von höchstens 32 Pixeln hat. Die Legende gilt für die ausgewählte Seite.
- Ein Klick auf einen Kreis zeigt Ort, Regestenzahl, Zahl der Regesten mit erschlossenem Ausstellungsort und vorhandene Datumsgrenzen. Beim Wechsel der Ergebnisseite richtet sich der Ausschnitt an ihren Koordinaten aus.
- **Regesten ohne Ausstellungsort** sind die Gesamtzahl `without_place` für die Abfrage. **Ausstellungsorte ohne verfügbare Koordinaten** werden mit ihren Regestenzahlen für die aktuelle Seite aufgelistet. Diese Ortszeilen bleiben als Lücken sichtbar.
- Bei mehreren Ergebnissen wählt man eine Seite mit ihren eigenen Heft- und Datumsfiltern aus. Teilseiten zeigen den Bereich der Ortszeilen und die Gesamtzahl. Weitere Seiten müssen bereits in der Antwort vorliegen. Die Karte führt keine zusätzlichen Tool-Aufrufe aus.
- Die Karte braucht vorhandene `itinerary`-Ergebnisse und für den Kartenhintergrund Zugriff auf OpenStreetMap. `itinerary` liefert Ortsaggregate. Einzelregesten und ihre Links stehen in der Quellenliste der Antwort.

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
- Kartenansicht mit Ausstellungsorten und Zeitreihendaten an der jeweiligen Assistentenantwort
- Responsives Layout mit Chat und fünf auswählbaren Visualisierungsansichten

**Vorbereitet, aber noch nicht vollständig integriert:**

- Anzeige von MCP-Tool-Aktivitäten während der Ausführung
- Datenstrukturen für Steckbrief und Personennetzwerk

**Noch ausstehend:**

- Integration der ausgewählten Bibliotheken für Zeitleiste und Personennetzwerk
- Integration der projektspezifischen MCP-Tools
- Erweiterte Quellenvalidierung und Visualisierungslogik
- Optimierung des automatischen Scrollverhaltens

Die weitere Entwicklung konzentriert sich auf die Visualisierung historischer Daten und die Integration der vom MCP-Server bereitgestellten Funktionen.

## Auswahl der Visualisierungsbibliotheken

Die Visualisierungsbibliotheken wurden anhand der funktionalen Anforderungen, ihrer Anpassbarkeit, der Integration in React und TypeScript sowie des zu erwartenden Implementierungsaufwands ausgewählt.

| Ansicht | Bibliothek | Begründung |
|---|---|---|
| Karte | [Leaflet](https://leafletjs.com/) und [React Leaflet](https://react-leaflet.js.org/) | Unterstützt interaktive Karten mit individuell gestaltbaren Markern, Popups und geografischen Koordinaten. Die Anzahl der Regesten pro Ausstellungsort kann über die Markergröße dargestellt werden. React Leaflet ermöglicht die Integration in die bestehende React-Anwendung. |
| Zeitleiste | [Recharts](https://recharts.github.io/) | Ermöglicht responsive und individuell gestaltbare Balkendiagramme mit interaktiven Tooltips und Klickereignissen. Für die Darstellung aggregierter Regestenzahlen pro Jahr oder Jahrzehnt ist ein Balkendiagramm besser geeignet als eine ereignisbasierte Zeitleiste mit vis-timeline. |
| Personennetzwerk | [Cytoscape.js](https://js.cytoscape.org/) | Unterstützt interaktive Graphvisualisierungen, verschiedene Layout-Algorithmen und eine flexible Gestaltung von Knoten und Kanten. Knotengröße und Farbe können anhand von Zentralitätswerten und Community-Zugehörigkeiten angepasst werden. Im Vergleich zu Sigma.js liegt der Schwerpunkt für dieses Projekt auf der flexiblen Darstellung überschaubarer Teilgraphen. |

Für die Steckbrief- und Quellenansicht werden React und CSS ohne zusätzliche Visualisierungsbibliotheken verwendet.

Die einzelnen Visualisierungen werden als eigenständige React-Komponenten implementiert. Die zugrunde liegenden Datenmodelle bleiben unabhängig von den verwendeten Bibliotheken. Dadurch können einzelne Bibliotheken bei Bedarf ausgetauscht werden, ohne die Backend-Schnittstellen oder die übrige Anwendungsstruktur grundlegend verändern zu müssen.

Leaflet und React Leaflet sind für die Karte integriert. Die weiteren Bibliotheken werden bei der Umsetzung ihrer Visualisierungskomponenten installiert.
