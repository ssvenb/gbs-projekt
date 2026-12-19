# Projektdokumentation – Regesta-Imperii-Chatbot

## Planung

- [Arbeitsplan](../ARBEITSPLAN.md) mit Meilensteinen, Aufgaben und Zuständigkeiten
- [Mitarbeit und lokale Umgebung](../CONTRIBUTING.md)

## Ergebnisse der Meilensteine

- [Meilenstein 1](meilenstein1.md): [Fragen und Tools (Aufgabe 1)](meilenstein1.md#aufgabe-1-testfragen-und-regionale-ergänzung), [Fallstricke (Aufgabe 2)](meilenstein1.md#aufgabe-2-fallstricke-des-modells), [Architektur-Entwurf (Aufgabe 3)](meilenstein1.md#aufgabe-3-systemarchitektur)
- [Meilenstein 2](meilenstein2.md): [Kurzbericht](meilenstein2.md#kurzbericht), [Testprotokoll mit vier Sprachmodellen](meilenstein2.md#testprotokoll-zehn-fragen-mit-vier-sprachmodellen-34), [Demo-Drehbuch](meilenstein2.md#demo-drehbuch-5-minuten-37)

## Anwendung

- [Anleitung für den Unterricht](anleitung_unterricht.md): Start ohne Entwicklerwissen, Bedienung, Beispielfragen, Grenzen, Datenschutz
- [Architektur der Anwendung](architektur.md): Dienste, Weg einer Frage, welche Tools welche Ansicht füllen, Grenzen
- MCP-Server: [Start und Tools](../mcp/README.md), [Architektur](../mcp/ARCHITECTURE.md), [Anforderungen](../mcp/REQUIREMENTS.md)
- [Backend](../backend/README.md) mit Sitzungsprotokoll und Token-Verbrauch
- [Frontend](../frontend/README.md)
- [Prüfprotokolle](pruefprotokolle.md): Live-Prüfungen und Messungen von Backend und Frontend (Token-Erfassung, Token-Anzeige, Zeitleiste)

## Daten und LLM-Ergänzung

- [Datenbank](../db/README.md): was zu RI-alles dazukommt (LLM-Ergänzung, Indizes, Statusknoten, Benutzer `mcp`), Herkunft und Prüfstatus, Zahlen
- [Extraktion](../extraction/README.md) von Rechtsakten und Rollen über ganz RI XIII
- [Vokabular der Extraktion](../extraction/VOKABULAR.md), darin [alle Rechtsakte und Rollen von v2](../extraction/VOKABULAR.md#vokabular-v2-vollständig) mit Anzahl und Abgrenzung zu den Register-Rollen
- [Abfragen auf die LLM-Ergänzung (Fragen 3, 7, 10)](../db/abfragen_ergaenzung.md)
- [Datenqualität](../db/datenqualitaet/)
- [Pilot zu Heft 4](../ri13_h4_llm_annotationen/README.md) (verworfen, ersetzt durch die Extraktion über ganz RI XIII)
