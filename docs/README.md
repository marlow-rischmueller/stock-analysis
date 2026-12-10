# Aktienresearch – Projektdokumentation
Maßgeblicher Stand: [PLAN.md](PLAN.md), [STATUS.md](STATUS.md) und [HANDOFF.md](HANDOFF.md) | Öffentliche Projektvorstellung (Englisch): [README](../README.md)

Ziel: privates, lokales, möglichst automatisiertes und nachvollziehbares Research-System für langfristige Aktienanalysen ohne verpflichtende laufende Abokosten.

## Dokumentenindex
- 01_Anforderungen.md – Ziele, Umfang und Oberfläche
- 02_Architektur.md – technische Umsetzung und Heimnetz
- 03_Datenquellen.md – Datenbeschaffung und Qualitätsregeln
- 04_KI_Dokumente.md – MarkItDown, Ollama und RAG
- 05_Bewertungsmodell.md – Kennzahlen, Scoring und Bewertung
- 06_Analysten.md – externe Einschätzungen
- 07_Roadmap_Tests.md – Entwicklungsplan und Abnahme
- 08_Entscheidungen.md – Entscheidungen und offene Fragen
- 10_Kennzahlen_Scores.md – Kennzahlenkatalog, Score-Profile und Modellparameter
- 11_Datenmodell.md – Entitäten, Versionierung und Speichergrenzen
- 12_Chat_Lokale_Inferenz.md – spätere Chatfunktion und lokale Modelloptionen
- 13_Betrieb_Automatisierung.md – E09–E18, Skalierung und Laufzeit
- 14_Agenten_Workflow.md – verbindlicher Claude/Codex-Prozess (Vorrang vor dem allgemeinen Workflow)
- 15_Referenzprojekte.md – externe Open-Source-Referenzen, Sichtung und Übernahmeregister (E66)
- PLAN.md – einziger gültiger Arbeitsplan (Pakete, Status)
- HANDOFF.md – aktueller Arbeitsstand zur Wiederaufnahme
- STATUS.md – gemessener Stand (Tests, Spikes, Ressourcen)
- BEREINIGUNG.md, archiv/ – entfernte Branches/Worktrees, überholte Stände
- workflow/ – allgemeiner Entwicklungsworkflow und Auftragsvorlagen (Skripte unter tools/workflow/)
- 09_Quellen.md – technische Referenzen
- AGENTS.md / CLAUDE.md – Einstieg für Coding-Agenten
- CHANGELOG.md – fortlaufende Änderungen

## Pflege
Markdown ist das führende Format: Git-freundlich, leicht editierbar, von Codex und Claude Code direkt lesbar. Neue Entscheidungen in 08 und Änderungen im Changelog erfassen; betroffene Fachdateien aktualisieren. Status unterscheiden: bestätigt, vorgeschlagen, offen. Keine frühere Entscheidung stillschweigend überschreiben. Dokumentversion im Changelog erhöhen; Stand wird in Git versioniert. Neue Sessions beginnen mit CLAUDE.md, PLAN.md und HANDOFF.md. Lokale Konfiguration nur in `.env` (Vorlage `.env.example`), nie in Git.
