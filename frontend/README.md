# Frontend – Regesta Chatbot

Das Frontend ist die browserbasierte Benutzeroberfläche des Regesta Chatbots im Modul **Graphbasierte Systeme**.

Die Anwendung ermöglicht die Eingabe historischer Fragen und zeigt die Antworten des Backends in einer Chatansicht an.

## Technologien

- React mit TypeScript
- Vite
- CSS

## Voraussetzungen

- Node.js und npm
- Laufendes FastAPI-Backend auf `http://127.0.0.1:8000`

## Installation und Start

Im Verzeichnis `frontend/`:

```bash
npm install
npm run dev
```

Anschließend ist die Anwendung standardmäßig unter `http://localhost:5173` erreichbar.

Für einen Produktionsbuild:

```bash
npm run build
```

## Projektstruktur

```text
src/
├── components/
│   ├── ChatInput.tsx
│   ├── ChatMessage.tsx
│   └── Sources.tsx
├── services/
│   └── chatApi.ts
├── types/
│   └── chat.ts
├── App.tsx
├── App.css
└── index.css
```

## Kommunikation mit dem Backend

Das Frontend sendet Chatnachrichten über `POST /api/chat` an das FastAPI-Backend.

Während der lokalen Entwicklung leitet der Vite-Proxy Anfragen mit dem Präfix `/api` an `http://127.0.0.1:8000` weiter.

Die API liefert aktuell eine Mock-Antwort im folgenden Format:

```json
{
  "answer": "Mock response for: Hallo",
  "sources": [],
  "visualization": null
}
```

## Aktueller Stand

Bereits umgesetzt:

- Chatoberfläche mit Nachrichtenverlauf
- Eingabe und Versand von Nachrichten
- Kommunikation mit dem FastAPI-Backend
- Ladeanzeige und grundlegende Fehlerbehandlung
- Automatisches Scrollen zu neuen Nachrichten
- Darstellung von Quellenlinks, sofern vorhanden
- Responsives Layout

Die Anbindung an LLM und MCP sowie die Darstellung von Karten, Zeitleisten und Personennetzwerken sind für die weitere Entwicklung vorgesehen.