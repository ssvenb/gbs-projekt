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

## Oberfläche

Auf breiten Bildschirmen steht der Chat links und der Ansichtenbereich rechts. Der Nachrichtenverlauf und die aktive Ansicht lassen sich unabhängig voneinander scrollen. Auf schmalen Bildschirmen stehen die Ansichten unter dem Chat und sind über die Seite erreichbar.

Der Ansichtenbereich startet mit **Karte**. Über die Reiter **Zeitleiste**, **Personennetzwerk**, **Steckbrief** und **Quellenansicht** lässt sich die Ansicht wechseln. Die Reiter sind auch mit der Tastatur bedienbar. Jede Ansicht zeigt zunächst einen eigenen Leerzustand.

Die **Quellenliste** zeigt kompakte Quellenlinks direkt unter der jeweiligen Chatantwort. Der Reiter **Quellenansicht** ist für den Volltext und die detaillierten Metadaten eines ausgewählten Regests vorgesehen und zeigt derzeit einen Platzhalter.

## Projektstruktur

```text
src/
├── components/
│   ├── AgentActivity.tsx
│   ├── ChatInput.tsx
│   ├── ChatMessage.tsx
│   ├── Sources.tsx
│   └── visualizations/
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

Das Frontend verwendet den Streaming-Endpunkt `POST /api/chat/stream`. Die Antworten werden über Server-Sent Events (SSE) schrittweise übertragen und direkt in der Chatansicht aktualisiert.

Der bisherige Endpunkt `POST /api/chat` bleibt im Backend verfügbar.

Während der lokalen Entwicklung leitet der Vite-Proxy Anfragen mit dem Präfix `/api` an `http://127.0.0.1:8000` weiter.

Unterstützte SSE-Events:

| Event | Beschreibung |
|---|---|
| `reasoning_delta` | Vom LLM bereitgestellter Reasoning-Text |
| `answer_delta` | Schrittweise generierte Antwort |
| `tool_start` | Beginn eines MCP-Tool-Aufrufs |
| `tool_end` | Abschluss oder Fehler eines Tool-Aufrufs |
| `sources` | Quellenlinks |
| `visualization` | Strukturierte Visualisierungsdaten |
| `error` | Fehlermeldung |
| `done` | Ende der Anfrage |

Die Darstellung von Reasoning hängt vom verwendeten Modell und LLM-Server ab. Nicht jedes Modell stellt Reasoning-Texte bereit.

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
- Responsives Layout mit Chat und fünf auswählbaren Visualisierungsansichten

**Vorbereitet, aber noch nicht vollständig integriert:**

- Anzeige von MCP-Tool-Aktivitäten während der Ausführung
- Datenstrukturen für Karte, Zeitleiste, Steckbrief und Personennetzwerk

**Noch ausstehend:**

- Integration der ausgewählten Bibliotheken und Darstellung historischer Daten in den Ansichten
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

Die ausgewählten Bibliotheken werden bei der Umsetzung der jeweiligen Visualisierungskomponenten installiert und integriert.
