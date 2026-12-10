# Neo4j-MCP-Server

Projektspezifischer MCP-Server für den Regesta-Imperii-Chatbot. Er bietet dem Backend über das
Model Context Protocol (Transport Streamable HTTP) feste Tools zur Abfrage der Neo4j-Datenbank an.
Das LLM schreibt kein Cypher, es wählt nur Tools und Parameter.

- [REQUIREMENTS.md](REQUIREMENTS.md): was der Server leisten muss (MCP-001 bis MCP-060)
- [ARCHITECTURE.md](ARCHITECTURE.md): wie er gebaut ist
- Fachliche Grundlage: [Aufgabe 1](../aufgaben/Aufgabe1_Frankfurt_RI_XIII_H4.md),
  [Aufgabe 2 – Fallstricke](../aufgaben/aufgabe2_fallstricke.md)

## Voraussetzungen

- Python 3.12+ und [uv](https://docs.astral.sh/uv/)
- Eine laufende Neo4j mit dem RI-Import (`docker compose up -d` im Repo-Root, siehe
  [CONTRIBUTING.md](../CONTRIBUTING.md))

## Konfiguration

Die Datei `.env` im Verzeichnis `mcp/` aus `.env.example` anlegen und die Zugangsdaten eintragen.
Die `.env` gehört nicht ins Repository.

| Variable | Standard | Bedeutung |
|---|---|---|
| `NEO4J_URI` | `neo4j://localhost:7687` | Adresse der Neo4j-Instanz |
| `NEO4J_USER` | – | Benutzer mit Leserechten (#12) |
| `NEO4J_PASSWORD` | – | Passwort, nur in `.env` |
| `MCP_HOST` | `127.0.0.1` | Adresse, auf der der Server lauscht |
| `MCP_PORT` | `8001` | Port; der Pfad ist `/mcp/` |

## Start

Im Verzeichnis `mcp/`:

```bash
uv sync
uv run ri-mcp
```

Der Server ist dann unter `http://127.0.0.1:8001/mcp/` erreichbar. Das ist der Standardwert von
`MCP_NEO4J_URL` im [Backend](../backend/README.md).
