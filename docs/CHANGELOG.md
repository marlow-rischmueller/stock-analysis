# Änderungsprotokoll

## 0.5.0 – 2026-12-05
- Erprobten Entwicklungsworkflow übernommen und angepasst (E21–E31): Review für alle Codepakete, Git mit `develop`, Live-Zugriffe in P0 durch Manager (SEC erst nach Kontaktadresse und Freigabe), eigenständige fachliche Detailentscheidungen (E25), Eskalation ohne ungeprüfte Restkorrekturen (E26), volle Suite je Meilenstein/vor `main` (E27), Qualitätskriterien der KI-Spikes (E28), `.env.example` (E29).
- 14 neu gefasst; 07, 13, README angepasst. Steuerdateien PLAN, HANDOFF, STATUS, BEREINIGUNG, archiv angelegt. Workflow nach `docs/workflow/`, Skripte nach `tools/workflow/`.
- Keine Implementierung, keine Live-Zugriffe, keine Codex-Session.

## 0.1.0 – 2026-12-04
- Erstfassung aus bisherigen Gesprächen: Ziele, Module, quantitative und qualitative Analyse, externe Analysten, Datenqualität, Kostenrahmen.
- Nutzerangaben zu Windows/LAN, vorhandener Ollama-Hardware, US-first, Europa später, 5+ Jahre, Coding-Agenten übernommen.
- MarkItDown als Kandidat, SEC/IR-Quellenhierarchie, Yahoo-Adapter und technische Sicherheits-/Testanforderungen ergänzt.
- Architektur, Roadmap, Entscheidungsliste und Agentenanweisungen angelegt. Noch keine Implementierung oder Live-Tests.

## 0.2.0 – 2026-12-04
- E01–E08 und Entwicklungsprinzip angenommen; breite Rohdaten, einfache Bewertung, Buffett-Ansatz, Sektoren, kein Monte Carlo, strikte Backend-Trennung, TDD.
- RAG konkretisiert, DuckDB erläutert, FastAPI und Hybrid-RAG als Vorschläge ergänzt.
- Kennzahlen/Score-Parameter und Datenmodell als fortlaufende Fachdateien ergänzt. Alte Gewichtung als abgelöst markiert. Keine Live-Tests oder Implementierung.

## 0.3.0 – 2026-12-04
- Unternehmenschat ausdrücklich als spätere Erweiterung bestätigt.
- Alternative lokale Inferenz, Modelladapter, Embedding-Unabhängigkeit und FastAPI/Streamlit erläutert. Keine Laufzeit ausgewählt oder getestet; keine Implementierung.

## 0.4.0 – 2026-12-04
- E09–E20 angenommen und mit Nutzerergänzungen dokumentiert; FastAPI im MVP bestätigt.
- Kontrollierte Skalierung, manuelle KI-/Dokumentfreigabe, App-Laufzeit, tägliche kursgetriebene Berechnung, yfinance-Spike und Betriebsregeln ergänzt.
- Sequenzieller Claude-Manager/Codex-Workflow und Review-Eskalation verbindlich; Roadmap und Agentenanweisungen angepasst.
- Nachrichtenabgrenzung teilweise offen; keine Implementierung, Live-Tests oder Ressourcenmessungen durchgeführt.
