# Änderungsprotokoll

## 2026-12-13 – GR1-Korrekturen: Stichtagstreue und Identität (M2.25a/a2, b, d, g/g2)
- Gesamtreview GR1 (Stichtag/Datenintegrität) fand Fehler im Zusammenspiel der Pakete; behoben und abschließend unabhängig freigegeben (E143–E149).
- Fakten zum Stichtag: Filing- und Abrufzeit, Revision je Reihe, Lückenfakten dedupliziert (M2.25a/a2).
- Identität zum Stichtag: Wirksamkeit von CIK-Kanten, wiederholte CIK-Übergänge fail-closed mit gekennzeichnetem Historienbruch (M2.25b, E145).
- Markttermine nach Ereignisdatum gefiltert (M2.25d).
- CIK-Wiederverwendung: Fakten und Qualität liefern `409 cik_reused` für alle betroffenen Emittenten, auch über Vorgänger-CIKs; Stichtag UTC-normalisiert (M2.25g/g2).
- SEC-Nachfolge Option B (M2.14b2e6–e9): Nachfolgeverknüpfungen nur noch manuell bestätigt mit Pflichtnotiz; Dokumentauszug als ungeprüftes Zitat mit Accession-Abgleich und SHA-256 über den unveränderten Text („Sichtbarkeit ungeprüft“); keine automatische Verknüpfung aus Textbelegen.
- Werkzeug W2.1b: pytest bewahrt temporäre Testverzeichnisse nur noch bei Fehlschlag auf; `check.sh` meldet die Testtemp-Größe (volle Suite hinterlässt 2,4 MB statt 2,2 GB).
- Entscheidungen E150/E151: SEC-Nachfolge Option B (Neuschnitt M2.14b2e9), zeitunabhängige Mehrklassen-Sperre bis M3.0 (M2.15g), Testtemp-Aufbewahrung (W2.1).

## 2026-12-13 – Stichtagstreue Stammdaten (M2.14b3, F28b)
- Migration 0010: Erfassungszeit (`recorded_at`) für Firmen und Wertpapiere; Lesen zum Stichtag blendet später erfasste und Altzeilen ohne Erfassungszeit aus; abweichendes Wiederholschreiben wird zurückgerollt. API-Vertrag 1.1.1, Service 1.0.1.
- Entscheidungen E137–E140: Mehrklassen-Sperre für v0.2 (M2.15e), Aktienbasis-Modell als Pflichtpaket M3.0, SEC-Nachfolge Option B wartet auf Nutzerentscheidung.

## 2026-12-12 – Rückkehr zum Regelbetrieb (Organisation, Werkzeug)
- Bestandsaufnahme und genehmigter Plan bis v0.2 / Roadmap bis v1.0 (E127–E131). Regelbetrieb E19 mit Codex, dynamische Modellwahl Luna/Terra/Sol × low/medium/high.
- `tools/workflow/codex-run.sh`: aktuelles Standardmodell, Modell und Effort immer ausdrücklich, Resume behält die Ursprungskonfiguration, lokale Lauftabelle (nicht getrackt). Auftragsvorlagen mit Abnahme, Fallstricken, Abbruch, Orakel-/Mutationsprüfung und Befundgewichtung.
- Öffentliches Repository: interne Messdaten nur noch lokal (E128).

## 2026-12-10 – Öffentliche Projektvorstellung (nur Dokumentation)
- README neu (Englisch), `LICENSE`, `THIRD_PARTY_NOTICES.md` und Datenfluss-Diagramm auf `main`, zurückgeführt nach `develop` (E126). Keine Codeänderung, kein neuer Tag.

## 0.9.0 – 2026-12-09 (Software-Vorabversion v0.2.0-alpha.1 auf main)
- **Ausnahme E97 fortgesetzt** nach unerwartetem PC-Neustart (Wiederaufnahme E106): Claude-Subagenten statt Codex mit Modell-/Effort-Wahl (Haiku/Sonnet/Opus, `.claude/agents/`, `docs/workflow/modellstrategie-e97.md`); zwei 5-Stunden-Limits ohne Datenverlust (Resume).
- Software (develop, gemergt): M2.14b2f Erfassungszeit Identität (Migration 0009, F21/F23); M2.11a/a2 Streamlit-Datenansicht als reiner API-Client (Streamlit 1.68.0, Extra `ui`, E107); M2.19 Lesedienst `research.services` + API-Vertrag 1.1.0 (Wertpapiere, Kurse, Datenqualität zum Stichtag; F20; as_of-Obergrenze); M2.11b Oberfläche Kurse/Datenqualität (F26); M2.15b2c Aktienzahl je Klasse in Normalisierung/Qualität angewandt (Positivregel E116, Normalisierung 1.1.0, Qualität 1.5.0). 2058 Tests, Abdeckung 92 %.
- Geparkt (nicht gemergt): Belegsichtbarkeit M2.14b2e2/e3/e4 (bester Stand e4, nächster Neuschnitt e5, Nutzerentscheidung E124); M2.15b2/b2b durch M2.15b2c ersetzt.
- **Abschluss E97 (10.12. ca. 05:30, E125):** Startfreigabe AUSGESETZT, Agentendefinitionen gesperrt; danach wieder E19 (Codex) nach erneuter Freigabe.
- Git: Manager darf `develop` pushen (E117); einmaliger Merge nach `main` als Vorabversion `v0.2.0-alpha.1` (E118); README-Statushinweis „in Entwicklung“. Entscheidungen E106–E125.

## 0.8.0 – 2026-12-08
- **Befristete Ausnahmen E79 (08.12. 12:19–ca. 18:50, Wochenlimit) und E97 (bis 10.12.2026 07:00):** Implementierung und Reviews durch **Claude-Subagenten statt Codex** (alle bisher Opus 5.5); E97 erlaubt bis drei parallele Subagenten und Modellwahl (E98).
- Software (develop): M2.18a/a2 Erkennung vertraulicher URL-Parameter; M2.14b2d Strukturereignisse am CompanyLink (Vertrag 1.2.0, Migration 0007) und Positivregel für Historienreihen; M2.14b2a2 SEC-Nachfolge belegt ableiten/bestätigen (XOM-Echtdaten); M2.18b IR-Stichtagsabfragen as_known_at/as_valid_on; M2.18c IR-URL-Härtung (Pfad, Host, Port, IDN, Steuerzeichen, Sonderhosts). 1435 Tests, Coverage 94 %.
- Abhängigkeiten fastapi/uvicorn (Laufzeit) und httpx (dev) gepinnt, `tools/requirements-lock.txt` (E90). Doku: Sichtbarkeit/Prompt Injection (04), Invariantenprüfung (07). Entscheidungen E79–E98.

## 0.7.0 – 2026-12-07
- **Befristete Ausnahme E68 (07.12.2026, bis 23:00):** Implementierung und Reviews durch **Claude-Subagenten statt Codex** (Codex-Limit). Betroffen: M2.7 (nur Review; Implementierung Codex), M2.13, M2.16, M2.17, M2.14a, M2.9, M2.14b1 (Implementierung und Review), M2.18 (Implementierung, zwei Reviews ohne Freigabe – geparkt, nicht gemergt). Kennzeichnung in PLAN, 08 (E68–E76), Commit-/Merge-Nachrichten, HANDOFF und Zwischenbericht 5.
- Software (develop): Jobs und Freigaben (M2.7) mit Folgejob, indizierter Historie und widerrufbarer Massenaufnahme-Freigabe (M2.16, Migrationen 0003/0004); Einreichungsplan bei 52/53-Wochen- und Nicht-Monatsend-Kalendern (M2.13/M2.17, QUALITY_VERSION 1.3.1); Identitätsmodell Teil 1 (M2.14a, Vertragsversion 1.1.0, Migration 0005) und getrennte Reihen bei Fusion/Abspaltung (M2.14b1); IR-Registry (M2.9, Migration 0006); Nachträge M2.18 nur als Sicherungsbranch.
- Neue Nachtragspakete M2.16–M2.18, M2.14 geteilt (a/b1/b2). Danach vollständige Pause bis zur erneuten Freigabe (E65 gilt wieder).

## 0.6.0 – 2026-12-06
- Software: v0.1 auf `main` (Tag `v0.1`, E56); v0.2 auf `develop`: M2.1–M2.6 und M2.12 gemergt (606 Tests), M2.7 umgesetzt, aber ungeprüft (E60).
- Nutzerentscheidungen zu Zwischenbericht 4: Speicherstrategie (E61), Planfreigabe v0.2 ff. (E62), allgemeines Identitätsmodell für CIK/Ticker/Aktienklassen und abweichende GJ-Enden (E63, Pakete M2.13–M2.15), Zeitbegriffe Analystendaten (E64), Codex-Option A und vollständige Entwicklungspause bis zur erneuten Startfreigabe (E65), Referenzprojekt daily_stock_analysis (E66).
- Neu: `15_Referenzprojekte.md`, `workflow/SECRET_SCHUTZ.md` (aus Projekt-README verschoben). Projekt-README neu als Nutzerübersicht. PLAN: Status vereinheitlicht, Liste bekannter Fehler/Einschränkungen, Reihenfolge nach Freigabe, Backlog ergänzt. 06, 09, 11 ergänzt.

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
