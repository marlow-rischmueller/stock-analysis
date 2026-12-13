# Arbeitsplan – Aktienresearch

Einziger gültiger Plan (E30). Nur der Manager ändert ihn. Ablauf und Regeln: `docs/14_Agenten_Workflow.md`.
Status: `offen` · `läuft` · `FERTIG <merge-commit>` · `geparkt: <Grund>` · `wartet: <Freigabe/Angabe>`.
Klasse: K = kritisch, N = normal (beide mit E19-Review), S = Spike (Manager prüft Bericht), D = Doku (Manager).
Meilensteine gemäß E20 (Softwareversionen). Pakete ab v0.2 sind vorläufig geschnitten und werden vor Beginn des Meilensteins
präzisiert; der Zuschnitt darf sich nach Spike-Ergebnissen ändern (Begründung in 08).

**Startfreigabe:** **ERTEILT 12.12.2026 (E127)** – Regelbetrieb E19: Codex implementiert und reviewt, höchstens eine Codex-Session, Modellwahl Luna/Terra/Sol × low/medium/high (E127). Ausnahmen (E68, E79, E97) beendet und nicht reaktivierbar; kein Sonderreset ohne Nutzerfreigabe.
**Reihenfolge (v0.2, Stand 12.12.2026, E131):** W1.1 → M2.14b2e5 (geparkt, E132) → M2.14b2e6/e7 (Option B) → M2.15c (F30) → M2.14b3 (F28b, Migration 0010) → GR1 → GR2 → M2.20 Importlauf → M2.21 Bestätigungsbefehle → GR3 → M2.10 Live-Import (kontrollierter Einstieg, dann 16 Testtitel) → M2.22 Restpunkte → UI-Abnahme Nutzer → GR4 → Abschluss v0.2 (main nur mit Freigabe). Reihenfolge passt der Manager an Abhängigkeiten und Befunde an. Erledigt in E97: M2.8, M2.11a/a2, M2.11b, M2.14b2b, M2.14b2f, M2.15a2, M2.15b1, M2.15b2c, M2.19; Vorabversion v0.2.0-alpha.1 auf main.
**Speicher (E61):** Originale und nicht wiederbeschaffbare Daten bleiben erhalten; nur reproduzierbare Zwischenergebnisse, Temp-Dateien und identische Duplikate werden eingespart.
**Referenz (E66):** Bei jedem Paket `docs/15_Referenzprojekte.md` auf passende Ansätze prüfen; nichts ungeprüft übernehmen.
**Meilenstein-Kickoff:** Vor Beginn jedes Meilensteins präzisiert der Manager Pakete und Abnahmekriterien in diesem Plan (E35).
**Modellwahl:** KI- und Embedding-Modelle nach gemessener Qualität, Zuverlässigkeit und Ressourcen, nicht nach Größe oder Geschwindigkeit allein (E35).

## W0 – Vorbereitung
| ID | Paket | Ziel (ein Satz) | Klasse | Abhängig | Status |
|---|---|---|---|---|---|
| W0.0 | Steuerdateien | Workflow einpassen, Doku anpassen, PLAN/HANDOFF/STATUS, `.env.example`, initialer Commit, `develop` | D | – | FERTIG (siehe HANDOFF) |
| W0.1 | Workflow-Werkzeuge | Kontext-Hook sichert PLAN/STATUS/08 statt nicht vorhandener Dateien, Hook-README vom Vorprojekt bereinigt, Hook-Tests grün, `.gitattributes` (LF für `*.sh`/`*.py`, da Git autocrlf sonst Shell-Skripte mit CRLF auscheckt) | N | W0.0 | FERTIG a745454 |
| W0.2 | Projektgerüst | `pyproject.toml`, Paket `src/research/` laut 02, venv, Python-Version entschieden, pytest/Ruff/mypy/Coverage/pre-commit, Marker `live` (Standard aus), lokales Prüfskript, fester Testtemp, typisierte Konfiguration aus `.env` mit Maskierung vertraulicher Felder (E32: `SEC_CONTACT_EMAIL` nie in Logs/Repr/Fehlern, Test dazu) und Sperre für SEC-Live-Abrufe bei Platzhalter | N | W0.0 | FERTIG 736427c |
| W0.4 | Secret-Schutz | Lokale Commit-Sperre: pre-commit-Prüfung liest vertrauliche Werte (z. B. `SEC_CONTACT_EMAIL`) zur Laufzeit aus `.env` und blockiert Commits, deren Inhalt sie enthält; Scan-Werkzeug für Git-Historie, Berichte und Logs unter `.local/` (gibt nur Fundorte aus, nie den Wert); Tests mit Testwerten (E39) | K | W0.2 | FERTIG 5baccb4 |
| W0.6 | LIMIT-Erkennung `codex-run.sh` nur bei Exit≠0 und Treffer am Logende | N | W0.5 | FERTIG 05.12.2026 |
| W0.5 | Secret-Schutz Nachbesserung | Restrisiken Review W0.4 (UTF-16, Schlüssel-Schreibweise, .env-Dekodierfehler, stderr-Filter in Skripten), Test-Isolation (Regression außerhalb Sandbox), Review-Modus codex-run.sh `workspace-write` (E41), Scan vs. Testfixtures | K | W0.4 | FERTIG 2fcc4b2 |
| W0.3 | Codex-Praxistest | `codex exec` schreibend/lesend, Session-ID, `resume`, Hintergrundmeldung, Sandbox unter Windows (kein Netz, Temp) nachweisen; Skripte ggf. korrigieren | D | – | read-only, Netzsperre, Session-ID, resume: OK 05.12.2026 (E37); schreibend wird mit W0.1 nachgewiesen |

## v0.1 – Machbarkeit (P0)
| ID | Paket | Ziel (ein Satz) | Klasse | Abhängig | Status |
|---|---|---|---|---|---|
| M1.1 | Host-Messung | CPU/RAM/Speicher/Windows des App-Hosts und freier Platz für `var/` erfassen | S | – | FERTIG (STATUS, 05.12.2026) |
| M1.2 | SEC-Spike | Ticker→CIK, Submissions und Companyfacts für die Testliste; Abdeckung Kernkennzahlen 10 J./Quartale, Quartal/YTD- und Restatement-Fälle, Rate-Limit/Fehlerverhalten, Datenmengen | S | W0.2, W0.4 | Skripte FERTIG 3903437; Lauf 1 LIVE 05.12.2026 (STATUS, E44) |
| M1.3 | yfinance-Spike (E17) | Nutzungsbedingungen prüfen und melden; Feldmatrix verifiziert/unverifiziert/fehlend/veraltet für Kurse, Splits, Dividenden, Fundamentaldaten, Konsens, Ratings, Ziele, Schätzungen; wiederholte Abrufe an ≥ 3 Tagen, Stichproben gegen datierte Originalmeldungen | S | W0.2 | Skripte FERTIG 813aeca; Livelauf Tag 1 05.12.2026 (weitere Tage folgen) |
| M1.4 | MarkItDown-Spike (E28) | Konvertierung echter 10-K/10-Q (HTML) und IR-PDFs vs. pypdf/PyMuPDF/pdfplumber: Textqualität, Tabellen, Seiten-/Abschnittsanker, Laufzeit, Speicher, Stabilität | S | M1.2 (SEC-Dokumente), W0.2 | Skripte FERTIG 4f331fe; Livelauf 05.12.2026 |
| M1.5 | Ollama-Spike (E28) | Strukturierte JSON-Ausgabe (mit/ohne Thinking) und identisches Aufgabenset (Extraktion, belegte Qualitativanalyse mit Gegenbelegen, Klassifikation, Zusammenfassung) für die Kandidaten unten: Ergebnisqualität, Quellenzuordnung, Enthaltung, Latenz/Tokens/s, Fehler bei Wiederholung, VRAM/CPU-Auslagerung je Kontextlänge (`/api/ps`) | S | W0.2 | fertig: Lauf 1 ausgewertet (E54) |
| M1.6 | RAG-Spike (E28) | Embedding-Kandidaten vergleichen (DE/EN, Finanztexte), Chunking mit Quellenankern, BM25 + Ollama-Embeddings, kleines Testset mit bekannten Belegen/fehlenden Fakten/Widersprüchen: Retrieval-Recall, Zitattreue, Enthaltung, Laufzeit, Indexgröße | S | M1.4, M1.5 | fertig: BM25 + Embeddings DE/EN (E51, E55) |
| M1.7 | Spike-Bericht v0.1 | Ergebnisse in STATUS, Entscheidungen D07/D08/D14/Provider/Modellwahl in 08, erste Ressourcenhochrechnung Testliste, Zwischenbericht HTML; volle Suite; Merge nach `main` nach Freigabe | D | M1.1–M1.6 | fertig, Merge `main` `8c53a62` Tag `v0.1` (E56) |

### Ollama-Modellkandidaten (vorläufig, E33 – Einschätzung, nicht gemessen)
Bestand 05.12.2026: Ollama 0.40.13, 13 Sprachmodelle plus 3 Embedding-Modelle (nach Freigabe geladen). GPU 24 GB VRAM: Modelle ab ca. 19 GB lassen wenig Platz für Kontext.
| Aufgabe | Kandidaten in M1.5 | Begründung |
|---|---|---|
| Qualitative Analyse mit Belegen (Moat, Management, Risiken, Gegenanalyse) | `qwen3.8:27b`, `gemma4:26b-a4b-it-qat`, `gpt-oss:20b`, `gemma4:31b-it-q4_K_M` | stärkste Allzweckmodelle; 26b-a4b und gpt-oss als MoE schnell mit Platz für langen Kontext; 31b dicht, aber knapp im VRAM |
| Strukturierte Extraktion (Analystenmeldungen, Guidance, Tabellen ins Schema) | `gemma4:26b-a4b-it-qat`, `gpt-oss:20b`, `ministral-3:14b`, `glm-4.7-flash` | schnell, Tool-/JSON-fähig |
| Klassifikation/Relevanz (Nachrichtenkategorien, Chunk-Vorauswahl) | `gemma4:e4b-it-q4_K_M`, `gemma4:12b-it-q4_K_M`, `ministral-3:14b` | klein und schnell |
| Lange Dokumente zusammenfassen | `gemma4:26b-a4b-it-qat`, `gpt-oss:20b` | wenig VRAM-Bedarf, damit großer Kontext ohne Auslagerung |
| Späterer Chat (D17/D18) | `gpt-oss:20b`, `gemma4:26b-a4b-it-qat`; ohne Ollama-PC: `gemma4:e4b` als Referenz | Antwortzeit, Größe |
| Nur Vergleich/Referenz | `nemotron-cascade-2:30b-a3b`, `deepseek-r1:14b` | Nemotron 22,6 GB sehr knapp; R1 älter, langes Thinking |
| Nicht für App-Aufgaben | `qwen3-coder:30b`, `devstral-small-2:24b`, `north-mini-code-1.0` | Code-Modelle |
| Embeddings (RAG) | `bge-m3` (1,08 GB), `qwen3-embedding:0.6b` (0,60 GB), `embeddinggemma` (0,58 GB) – geladen 05.12.2026 | mehrsprachig DE/EN; Auswahl per Retrieval-Test in M1.6 |

## v0.2 – Daten (P1)
| ID | Paket | Ziel (ein Satz) | Klasse | Abhängig | Status |
|---|---|---|---|---|---|
| M2.1 | Datenverträge | Typisierte Domänenmodelle (Company, Security, Filing, Fact, Price, CorporateAction, SourceSnapshot, Provenienz) | K | M1.7 | FERTIG e5a8dc4 |
| M2.2 | Speicher | DuckDB-Schema mit Migrationen, ein koordinierter Writer-Service, Rohdatenarchiv mit Hash, Revisionen, As-of-Abfrage | K | M2.1 | FERTIG 55d9534 |
| M2.3 | SEC-Adapter | Provider-Interface, CIK-Mapping, Submissions/Companyfacts, Ratenbegrenzung, Cache, Backoff – offline mit Fixtures | K | M2.2 | FERTIG 06d2b92 |
| M2.4 | XBRL-Normalisierung | Tag→Metrik-Mapping v1, Einheiten, Perioden, Quartal/YTD, Q4-Ableitung, TTM, Restatements | K | M2.3 | FERTIG aec263e (E52) |
| M2.5 | Kursdaten-Adapter | yfinance-Kurse, Splits, Dividenden mit expliziter Preisbasis und Metadaten | K | M2.2 | FERTIG (E53); Nachtrag yfinance-Logging in M2.12 erledigt |
| M2.6 | Datenqualität | Prüfregeln (Bilanzgleichung, Einheiten, Duplikate, Quellenabweichung), Qualitätsindikator, fehlend ≠ 0 | K | M2.4, M2.5 | FERTIG 7a7e15a (E58) |
| M2.7 | Jobs und Freigaben | Persistente deduplizierte Jobs, Retry, Status, Scheduler nur bei laufender App, Catch-up, Testlisten-/E09-Freigabesperren | K | M2.2 | FERTIG de59b00 (Impl. Codex 01a24922; **Review Claude-Subagent statt Codex, E68**: FREIGABE, Nachträge → M2.16) |
| M2.8 | API-Grundgerüst | FastAPI auf Loopback, versionierter Vertrag (Health, Firmen, Fakten, Jobs), Vertragstests | K | M2.2 | **FERTIG** 709c2c7 (Impl. **Sonnet**, Reviews Opus, **Claude-Subagent statt Codex, E97**; Review 2 FREIGABE, E100) |
| M2.9 | IR-Registry | Verifizierte IR-URLs je Firma, manuelle Pflege, Status | N | M2.2 | FERTIG 1a43c08 (**Impl. und Review Claude-Subagent statt Codex, E68**; Migration 0006; Nachträge → M2.18) |
| M2.11 | Frühe Datenansicht | Einfache Streamlit-Ansicht als reiner API-Client: Firmen der Testliste, Fakten mit Periode/Einheit/Quelle/Abrufzeit, Kurse, Datenqualität, Jobstatus – für frühes Nutzerfeedback (E36) | N | M2.8 | offen |
| M2.11a | Streamlit-Client (nur Lesen) | Status, Firmen, Fakten mit Stichtag/Provenienz, IR-Quellen, Jobs über API v1; Kurse/Qualität als Hinweis (E107) | N | M2.8 | **FERTIG** 44b6b01 mit M2.11a2 (Impl. Sonnet/medium, Reviews Sonnet/high, Opus/medium, Sonnet/high; E110/E111; Reste F26) |
| M2.19 | Lesedienst Datenbasis | DB → Reihen (as_of) → Normalisierung → Qualität zum Stichtag als Service; API-Endpunkte Wertpapiere/Kurse/Qualität; F20; F25(3,4) | K | M2.14b2f | **FERTIG** 9e68659 (R1 KEINE, R2 FREIGABE; E112, E114; Rest F28) |
| M2.11b | UI Kurse/Qualität | Ergänzung M2.11a um Kurse und Qualitätsbefunde aus M2.19 (+F26) | N | M2.19, M2.11a | **FERTIG** 5cc53b5 (R1 KEINE, R2 FREIGABE; E119; Rest F29) |
| M2.12 | Nachträge Datenbasis | Mapping v1.1 (CAT/F net_income aus ProfitLoss − NCI, V equity inkl. NCI; Befund M2.6-Echtdaten), yfinance-Logging bereinigen (M2.5-Review 2), M2.6-Review-Punkte Split-Richtung/Rumpfjahr | K | M2.6 | FERTIG 032c98e (E59) |
| M2.13 | Abweichende Geschäftsjahres-/Quartalsenden | M2.6-Aktualität ordnet Einreichungen per exaktem Monatsende zu → Fehlalarm bei KO (Quartalsende z. B. 03.04.); allgemein für 52/53-Wochen-Jahre, Nicht-Monatsenden und GJ-Wechsel über Periodenfenster wie M2.4 (E52, E63) | K | M2.6 | FERTIG d737d25 (**Impl. und Review Claude-Subagent statt Codex, E68**; QUALITY_VERSION 1.3.0; geringe Befunde → M2.17) |
| M2.14 | Identitätsmodell | Allgemein statt firmenspezifisch (E63): Emittent mit interner ID, zeitlich begrenzte CIK-Verknüpfungen (Vorgänger/Nachfolger mit Beleg oder manueller Bestätigung), Ticker-Historie je Wertpapier, Aktienklassen als eigene Wertpapiere; Historien nur bei nachgewiesener Vergleichbarkeit zusammenführen, sonst getrennt mit sichtbarer Lücke (Fall XOM CIK 2115436) | K | M2.2, M2.3 | teilweise: **M2.14a** FERTIG 77fe66b, **M2.14b1** (Fusion/Abspaltung getrennte Reihen) FERTIG af0fced – beide Impl. und Review Claude-Subagent statt Codex (E68). Offen **M2.14b2**: Ableitung aus SEC submissions `formerNames`/8-K12B mit Beleg, Anwendung auf Faktenreihen (Normalisierung/Qualität, XOM), Aufnahme-Kennung statt spin_off bei Aufnahme in bestehenden Nachfolger, Vorgänger mit mehreren Nachfolgern (Aufspaltung) als Bruch, READMEs normalization/providers Vertragsversion |
| M2.14b2a | SEC-Nachfolge ableiten/bestätigen + Segmentregeln | (E80) | K | M2.14b1 | geparkt: 2 Reviews ohne Freigabe (E26, E83), Branch `feature/M2.14b2a-succession`, Tag `sicherung/M2.14b2a-nach-review-2` (**Impl. und Reviews Claude-Subagent statt Codex, E79**); neu geschnitten in M2.14b2a2/M2.14b2c |
| M2.14b2a2 | SEC-Nachfolge (neu geschnitten) | Nur Ableitung/Bestätigung aus geparktem Branch + N3/N4 (E83), history_segments unverändert | K | M2.14b1 | FERTIG fcb3e25 (**Impl. und Review Claude-Subagent statt Codex, E79**; geringe Befunde → F16) |
| M2.14b2e | Belegsichtbarkeit härten (F16) | Belegauszug nur aus sicher sichtbarem Text: adversariale CSS-Formen (`! important`, Kommentare in CSS, selbstschließende verborgene Elemente, `visibility:hidden`, Klassen mit verbergenden Regeln aus `<style>`), konservative Ablehnung bei unklarer Sichtbarkeit, Testlücken N2 schließen; Erkenntnisse 04 | K | M2.14b2a2 | geparkt (abgelöst durch M2.14b2e5 nach E130; **Claude-Subagent statt Codex, E79**; Pflicht vor M2.10, E90; nach 2 Reviews geparkt, Tag `sicherung/M2.14b2e-nach-review-2`; **Neuschnitt M2.14b2e2** geschlossene Welt: R1/R2 KEINE FREIGABE → geparkt (E109, E113); Neuschnitt **M2.14b2e3** Malschichten/vertical-align: R1/R2 KEINE FREIGABE → geparkt (E121, Tag `sicherung/M2.14b2e3-nach-review-2`); **Neuschnitt M2.14b2e4**: R1/R2 KEINE → geparkt (E124, Tag `sicherung/M2.14b2e4-nach-review-2`); **nächster Neuschnitt M2.14b2e5** (2 Altregeln, Basis 55e4b0b), Nutzerentscheidung Restrisiko empfohlen) |
| M2.14b2c | Strukturereignisse am CompanyLink | (E83) | K | M2.14b1 | geparkt: 2 Reviews ohne Freigabe (E26, E84), Tag `sicherung/M2.14b2c-nach-review-2` (**Impl. und Reviews Claude-Subagent statt Codex, E79**) |
| M2.14b2d | Strukturereignisse, Positivregel | Vertrag 1.2.0/Migration 0007 übernommen, `history_segments` nach Positivregel E84, erschöpfende Orakelprüfung | K | M2.14b1 | FERTIG 375f119 (**Impl. und Reviews Claude-Subagent statt Codex, E79**; Review 1 KEINE, Review 2 FREIGABE; E84–E87) |
| M2.14b2b | Identität in Faktenreihen | Normalisierung/Qualität je Historienreihe über CIK-Wechsel, sichtbare Lücke ohne Vergleichbarkeit, XOM-Fall (E80) | K | M2.14b2a | **FERTIG** 8475808 (**Claude-Subagent statt Codex, E97, Opus**; Review 2 FREIGABE, E102/E104; Resthinweise F23) |
| M2.15a | Aktienzahl je Klasse (Kern) | iXBRL-Parser dei-Aktienzahl je ClassOfStockAxis, Verträge Klassenzuordnung/belegte wirtschaftliche Gleichwertigkeit, reine Summenfunktion (E82) | K | M2.14a | **FERTIG** als M2.15a2 e19e052 (**Claude-Subagent statt Codex, E97, Opus**; M2.15a geparkt nach 2 Reviews, E101/E103; Restbefund F22) |
| M2.15b | Aktienzahl je Klasse (Integration) | Persistenz, Anwendung in Normalisierung/Qualität, Bewertungssperre aufheben nur mit Beleg (E82) | K | M2.15a, M2.14b2b | geteilt (E104): **M2.15b1** Persistenz + F22 **FERTIG** 99a9ea6 (Opus, Migration 0008, E105); **M2.15b2** Anwendung Normalisierung/Qualität: R1/R2 KEINE → geparkt (E115, E116); Neuschnitt **M2.15b2b** (Positivregel, Opus/high): R1/R2 KEINE → geparkt (E120, E122); Neuschnitt **M2.15b2c** **FERTIG** 118bbef (R2 FREIGABE, E123; Rest F30); **M2.15b3** F19 nach Merge der Belegsichtbarkeit |
| M2.15 | Aktienzahl je Aktienklasse | Aktienzahl je Klasse aus Filing-iXBRL (`ClassOfStockAxis`), wirtschaftlich gleichwertige Gesamtzahl nur bei belegtem Umtauschverhältnis (BRK-A/B, V A/B/C, F B) → hebt Bewertungssperren auf (E59, E63) | K | M2.14 | offen |
| M2.16 | Nachträge Jobs | M2.7-Review: Einreihen (data_change) während laufendem Job darf nicht verloren gehen (Folgelauf/Flag, E11); Jobhistorie indizieren/abschließen statt Vollscan; Massenaufnahme-Freigabe als widerrufbare Backend-Aktion (mit M2.8) | K | M2.7 | FERTIG 223ce8a (**Impl. und Review Claude-Subagent statt Codex, E68**; Migration 0004) |
| M2.17 | Nachträge Einreichungsplan | M2.13-Review (gering): Monatsend-Kalender nach Nicht-Monatsende-Quartal vom Monatsende projizieren; `_anniversary` öffentlich machen; Instant-Rückfall nur mit Dauerwerten; Fenster 14 Tage an M2.10-Echtdaten validieren | N | M2.13 | FERTIG 3ddcc18 (**Impl. und Review Claude-Subagent statt Codex, E68**; QUALITY_VERSION 1.3.1; Fenster-Validierung offen → M2.10) |
| M2.18 | Nachträge IR-Registry | M2.9-Review: Stichtagsabfragen (`active_sources`/`coverage`) aus der Statushistorie statt aktuellem Status; erneutes add darf alten Zeitraum nicht überschreiben; Pfad-Normalisierung (`/a/../b`, abschließender Slash nach Regel); Secret-Query-Heuristik präzisieren (author fälschlich abgelehnt, code/access_key durchgelassen); Port 0/IP-Literale ablehnen; FK-Prüfung gegen company | N | M2.9 | geparkt: 2 Reviews ohne Freigabe (E26, E76). Branch `feature/M2.18-ir-followup` (Tag `sicherung/M2.18-nach-review-2`, **Impl. und Reviews Claude-Subagent statt Codex, E68**), NICHT gemergt. Neu schneiden: Secret-Query-Erkennung als eigenes kleines Paket mit Tabelle positiver/negativer Namen; Stichtag/URL-Härtung separat; erneut mit Review |
| M2.18a | Vertrauliche URL-Parameter | Neu geschnitten (E77/E78): zuverlässige Erkennung vertraulicher Query-/Matrix-/Fragment-Parameter inkl. Kodierungen, Schreibweisen, Komposita, Unicode; tabellengetriebene Tests mit Mutationsnachweis | K | M2.9 | FERTIG e648987 mit M2.18a2 (**Impl. und Reviews Claude-Subagent statt Codex, E68/E77/E79**; E81) |
| M2.18a2 | Restpunkte vertrauliche URL-Parameter | Neu geschnitten nach 2. Review M2.18a: CDN-Signaturen (Akamai), OAuth assertion/code_verifier, Fragment-Dekodierung, Fehlablehnungsliste, sicheres Laden gespeicherter Zeilen | K | M2.18a | FERTIG e648987 (**Impl. Claude-Subagent statt Codex E77, Review 2 Claude-Subagent statt Codex E79**: FREIGABE; geringe Restpunkte → F13) |
| M2.18b | IR-Stichtag aus Historie | Stichtagsabfragen aus Ereignishistorie, Zeitpunkte recorded_at/valid/verified_at getrennt (E76), Modi as_known_at/as_valid_on | N | M2.9 | FERTIG f6413ff (**Impl. und Reviews Claude-Subagent statt Codex, E79**; Review 1 KEINE, Review 2 FREIGABE; E91/E92; keine Migration; Hinweis → F17) |
| M2.18c | IR-URL-Härtung | Pfad-Normalisierung RFC 3986, IP-Literale/Port/IDN, Firmenprüfung | N | M2.18a | FERTIG a4ff296 (**Impl. und Reviews Claude-Subagent statt Codex, E79**; Review 1 KEINE, Review 2 FREIGABE; E94/E95; F17 erledigt) |
| M2.10 | Testlisten-Import | Live-Import durch den Manager (E23) mit M2.20: zuerst kontrollierter Einstieg mit wenigen repräsentativen Firmen (Initialisierung, Migrationen, Provenienz, Idempotenz, Wiederaufnahme, Datenqualität, Bestätigungsabläufe), dann die 16 Testtitel; Speichermessung je Datenart (E61), Stichproben gegen Originalberichte (je Firma 5 Kennzahlen), Fenster 14 Tage (F2), Gewichte (F7) bewerten; Messbericht in STATUS (LIVE). Keine Erweiterung | D | GR3, M2.21 | offen |
| W2 | Repository-Bereinigung (E150) | Bestandsaufnahme, sichere Cache-/Temp-Bereinigung, Freigabeliste für Weitergehendes, HTML-Bericht; in ruhigen Phasen | N | – | offen (Manager) |
| W2.1/W2.1b | Testtemp-Aufbewahrung (E151, E152) | pytest `retention_policy="failed"`, Größenzeile in `check.sh`; keine eigene Prüfsperre (pytest-Sperrdateien) | N | – | FERTIG: W2.1 geparkt nach 2 Reviews (Sperre), W2.1b FREIGABE in Review 2 → Merge a7bf403; Testtemp je Suite 2,2 GB → 2,4 MB |
| W1.1 | Codex-Startskript (E127) | `codex-run.sh`: Standard gpt-6.2-sol, Modell/Effort immer ausdrücklich, Resume mit Ursprungskonfiguration, Lauftabelle `.local/metriken/` | N | – | FERTIG (Manager-Werkzeug, E127; Hook-Tests 47 grün) |
| M2.14b2e5 | Begrenzte Belegprüfung (E130, +F19) | Gemeinsames kleines Modul für sichtbaren Text, fail-closed: Auszug nur `official_filing`, wenn außerhalb aller verbergenden/nicht sicher bewertbaren Stilmerkmale; sonst Ablehnung mit Grund → manuelle Bestätigung; Provenienz Accession/Prüfsumme/Prüfversion; Aktienklassen nutzen dasselbe Modul. Nicht-Ziele: Layout, Geometrie, Farben, Rendering, RAG. Höchstens 2 Reviews, sonst Option B | K | – | geparkt: 2 Reviews ohne Freigabe → Option B (E132), Tag `sicherung/M2.14b2e5-nach-review-2` |
| M2.14b2e6 | SEC-Nachfolge Option B (E130, E132) | Jede Nachfolge `manual_confirmed` mit Pflichtnotiz; Dokumentauszug nur als ungeprüftes Zitat (Accession gegen submissions, SHA-256, „Sichtbarkeit ungeprüft“); kein `official_filing` mehr für Nachfolgen | K | – | geparkt nach 2 Reviews (nur Testlücken, E133) → Neuschnitt M2.14b2e7 |
| M2.14b2e7 | Abnahmetests Option B vollständig (E133) | G1 Herkunft+vollständiger Beleg aller neuen Links, G2 Notizpflicht alle Pfade, G3 Meldungstext; Basis e6 | K | – | geparkt; Merge genehmigt unter Bedingung Freigabe (E136) → M2.14b2e8 |
| M2.14b2e8 | Stichtagsdimension der Option-B-Tests (E136) | Tests G1/G2 für abweichenden Stichtag (Begründung ersetzt weder Notiz noch Beleg); Basis e7 | K | – | geparkt nach 2 Reviews (E139) → Neuschnitt M2.14b2e9 (E150) |
| M2.14b2e9 | Option B: vier Testlücken (E150) | Vier Testlücken aus e8-Review 2: merger × Vorgänger-Accession; abweichender Stichtag × Wortlaut/Hash; Notizpflicht bei gleichem Vorgänger-Emittenten bzw. Kontinuität mit Strukturbruch; mehrdeutige Kandidaten × ausdrückliche CIK-Wahl; Basis e8; ein Review des Gesamtstands e6–e9 mit festem Maßstab | K | M2.14b2e8 | FERTIG: Review 1 FREIGABE (E150-Maßstab) → Merge e6–e9 221993a, Suite 4605 grün |
| M2.15c | Doppelanomalien Aktienklassen (F30) | Zuordnungs-Member bei jeder Anomalieart erhalten; getrennte not_assessable-Ergebnisse gleichen Tags vereinigen; jede Anomaliepaarung → Sperre mit Grund; Korpus BRK/V/F/GOOGL unverändert | K | – | geparkt nach 2 Reviews (E135) → Neuschnitt M2.15d |
| M2.15d | Klassenwächter Regel W (E135) | Ein Wächter vor der Bewertung: ≥ 2 zugeordnete Wertpapiere am Stichtag → nur mit vollständiger Klassensumme bewertbar | K | – | geparkt (E137); Vorarbeit für M3.0 |
| M2.15e | Mehrklassen-Sperre v0.2 (E137, E138, F30) | Klassen-Evidenz aus jeder gespeicherten Quelle am Stichtag (stichtagstreu) → `shares_outstanding` gesperrt mit sichtbarem Grund, übrige Metriken unberührt; nicht geladen → Sperre; alle Aufrufer (API, CLI, Übersicht) über eine Ladefunktion; kein Aktienbasis-Modell | K | – | geparkt (M2.15e/f, E141) → E142 Option B: M2.15g (E150) |
| M2.15g | Zeitunabhängige Mehrklassen-Sperre (E142 B, E150) | Jeder belastbare gespeicherte Klassenbeleg der Firma sperrt `shares_outstanding` und Abhängiges für alle Stichtage bis M3.0; sichtbar als vorübergehende Sicherheitsregel (keine historische Aussage); übrige Metriken und Endpunktsemantik wie develop; alle Aufrufer über eine Ladefunktion | K | – | geparkt nach 2 Reviews (E153); ersetzt durch M2.15h (E154) |
| M2.15h | Systemweite Aktienbasis-Sperre (E154) | Für alle Firmen: Aktienzahlen keine Berechnungsgrundlage, abhängige Kennzahlen/Bewertungen gesperrt, Hinweis „Aktienbasis ungeprüft bis M3.0“; Rohdaten gekennzeichnet einsehbar; Inventar aller Verwender, kein Umgehungsweg; keine Zuordnungslogik | K | – | offen (Sol medium / Sol high) |
| M2.14b3 | Erfassungszeit Company/Security (F28b) | Migration 0010 additiv: recorded_at für Company/Security, as_of-Lesen blendet später Erfasstes aus; F28(1) Altzeilen-Traversal nur, falls vor dem Import doch Altbestand entsteht (Annahme wird vor M2.10 geprüft) | K | – | erledigt (Merge 40749a2 + M2.14b3c, E140) |
| GR1 | Gesamtreview Stichtag/Integrität | Migrationen 0001–0010, Revisionen, recorded_at, as_of in Speicher/Service/API, Identität und CIK-Wechsel, Historienreihen; eigener Orakelprüfer, Mutationsstichprobe; nur Lesen | K | M2.14b3 | erledigt: KEINE FREIGABE → M2.25a–e (E143) |
| M2.25a–g | GR1-Korrekturen | g Sperre bei CIK-Wiederverwendung (E148), g2 UTC-Grenze (E149); f gemeinsamer Fakten-Zuordnungsweg bei CIK-Wiederverwendung (E147); a Faktenstichtag (Abrufzeit, Revision je Abschnitt); b Identitätsstichtag (Kanten-Intervall, CIK-Wiederverwendung, wiederholter Übergang); c Nachfolge-Folgebestätigung (nach E139); d Markttermine; e Migration 0002 Altbestand; danach GR1-Nachprüfung | K | GR1 | a erledigt (Merge cc04ae0, E144); b erledigt (Merge bc049a3, E145); d erledigt (Merge 2268da0); GR1-Nachprüfung KEINE FREIGABE → f geparkt nach 2 Reviews (E148) → g 2 Reviews (Befund R1 geschlossen, R2 ein UTC-Befund) → g2 FREIGABE → Merge daa43d3, **GR1 abgeschlossen** (E149); e entfällt (E146, kein Altbestand, bereits fail-closed) |
| GR2 | Gesamtreview Aktienklassen/Sperren | Aktienklassen, Aktienzahlen, Bewertungssperren, Normalisierung/Qualität, Belegprüfung; Kombinationsprüfer, unabhängige Referenzwerte | K | M2.14b2e9, M2.15h | offen (Review Sol high) |
| M2.20 | Importlauf Testliste | Reproduzierbarer Befehl: Testliste anlegen, SEC submissions/companyfacts/benötigte Dokumente, Kurse über die vorhandenen Ingest-Dienste; idempotent, fortsetzbar, Trockenlauf, Protokoll je Datenart; E09-Testlistensperre wirksam; Offline-Fixtures für Erst-/Folgelauf/Abbruch; Schema-Vorprüfung der Zieldatenbank (neu oder aktuelles Schema, sonst Abbruch mit klarer Meldung, E146); keine Kontaktadresse in Logs. Nicht: Scheduler-Automatik, Universumserweiterung | K | M2.14b3 | offen (Sol medium / Sol high) |
| M2.21 | Bestätigungsbefehle | Bedienweg für Nachfolgebestätigung (XOM) und Klassen-Gleichwertigkeit mit Beleg oder Notiz, Trockenlauf zeigt Wirkung, append-only; F14 | K | M2.14b2e5, M2.20 | offen (Terra medium / Sol medium) |
| GR3 | Gesamtreview Import/Sicherheit | Importlauf, Jobs/Freigabesperren, SEC-Zugriff (Rate-Limit, E32), IR-/URL-Sicherheit, API/UI-Grenze; Angriffsfälle selbst erzeugen | K | M2.20, M2.21 | offen (Review Sol high) |
| M2.22 | Restpunkte gering | F20, F26, F29, F13, F25-Rest: Testlücken/Randfälle; Mutationen der Befunde werden rot | N | – | offen (Luna medium / Sol medium) |
| M2.23 | UI-Abnahme | Sichtprüfung mit echten Daten in Firefox durch den Nutzer; kleine UI-Korrekturen als Paket mit Review. Nicht: LAN (v0.4) | N | M2.10 | offen |
| GR4 | Gesamtreview Datenbasis | End-to-end an einer Kopie der echten DB: Plausibilität, Stichproben gegen Originalberichte, Testqualität; nur Lesen, kein Netz | K | M2.10 | offen (Review Sol medium) |
| M2.24 | Abschluss v0.2 | STATUS/README/CHANGELOG auf tatsächlichen Stand, volle Suite + Leak-Scan, Ressourcenhochrechnung, Zwischenbericht; Merge nach main und Tag v0.2.0 nur mit Nutzerfreigabe | D | alle | offen |

## Bekannte Fehler und Einschränkungen (Stand 06.12.2026)
| # | Thema | Wirkung | Erledigung |
|---|---|---|---|
| F1 | Jobs: Folgejob übernimmt Retry mit attempts=0 – dauerndes Einreihen während Läufen verlängert Retry-Kette ohne globale Obergrenze (M2.16-Review, gering); Backfill-Test prüft Reihenfolge nur über id | theoretisch erhöhte Providerlast | vor Produktivnutzung Scheduler (M2.8/M3) |
| F2 | ~~Aktualität KO Fehlalarm~~ behoben durch M2.13 (KO 25→100; AAPL/COST/JNJ/NVDA jetzt bewertbar); Fenster 14 Tage nur an 16 Titeln geprüft | – | M2.17/M2.10 |
| F12 | Aktualität: ersetzt ein 10-Q/A alle Werte des Originals, zählt das Einreichungsdatum des Amendments (`facts_as_of`, Altverhalten; M2.13-Review) | Einreichung kann verspätet erscheinen | Backlog Datenqualität |
| F3 | XOM: neue Holding CIK 2115436 ohne Historie (Indikator 75,5, Sperre) | Bewertung gesperrt | M2.14 |
| F4 | Aktienzahl bei mehreren Aktienklassen (BRK-B, V, F) nur je Klasse | Bewertung gesperrt | M2.15 |
| F5 | Banken/REITs/Versicherer (JPM, O, BRK) ohne passende Kennzahlen | not_applicable, bewusst | Sektormodelle M3.4 |
| F6 | XBRL: 8-K-Recasts übersprungen (Fakten ohne fy), Dimensionen, Fremdwährung (E52) | einzelne Werte fehlen | M3.1/M3.2 prüfen |
| F7 | Qualitätsgewichte 30/25/20/15/10 nicht validiert (E58) | Indikator vorläufig | nach M2.10-Stichprobe |
| F8 | yfinance-Spike: Lauf an Handelstag nach Börsenschluss fehlt (E57); Analystenwerte ohne Veröffentlichungsdatum (E64) | Änderungsverhalten unbekannt | vor/in v0.5 |
| F9 | Ollama: Benchmark gesättigt, VRAM-Messung unplausibel (E54); RAG-Testset klein, Enthaltung nicht trennbar, Tabellen-Chunks (E55, E46) | Modellwahl vorläufig | v0.5/v0.6 |
| F10 | Ollama-PC derzeit nicht erreichbar (E56) | KI-Läufe nicht möglich | Nutzer stellt bereit |
| F13 | IR-URL: Ablaufregel nicht für Matrix-Parameter (`/x;h=abc;e=1`), Name `expiration` fehlt; Komposita mit Token `e` (z. B. `eDocs`) werden abgelehnt, README nennt das nicht ausdrücklich (M2.18a2-Review 2, gering) | Lücke nur in Namensliste, CDNs signieren über Query; Fehlablehnung für Registry-Arten vertretbar | Nachtrag mit nächster IR-Änderung (M2.18c-Folgepaket) |
| F14 | Identität: offene `IssuerCikLink` lässt sich append-only nicht beenden (Bestätigung einer späteren Nachfolge scheitert mit Fehler); `absorption` nicht von „Abspaltung, später beendet“ unterscheidbar; Signal (b) ohne Höchstgrenze (M2.14b2a-Bericht) | sicherer Fehler, keine Falschverknüpfung | Korrekturverfahren mit M2.14b2b/M2.10 |
| F15 | README Identitätsmodell: Zusatzregel „undatierter Link aus p“ verweist auf E85(3) statt E86 (M2.14b2d-Review 2, gering) | nur Doku | mit nächster Domänenänderung (M2.14b2a2/b2b) |
| F16 | SEC-Nachfolge-Beleg: adversariale CSS-Formen (`display:none ! important`, `display:/**/none`, selbstschließendes verborgenes div, CSS-Klassen, visibility:hidden) gelten als sichtbar; Testlücken (hidden-Attribut, template, !important, Quartalsfenster-Grenze) (M2.14b2a2-Review, gering) | Auszug kann theoretisch aus verborgenem Text stammen; Bestätigung bleibt ausdrücklich manuell | **Pflicht vor automatisierter Nutzung** (E90), eigenes Paket M2.14b2e vor M2.10 |
| F17 | IR as_valid_on: Quelle, die durch später erfasstes retire mit früherem valid_to entfällt, erscheint ohne Kennzeichen gar nicht (Coverage retroactive_count 0, ≈2,4 % Zufallsabfragen); Coverage-Zähler „nachträglich entfallen“ ergänzen, README:146 präzisieren (M2.18b-Review 2, mittel, kein Hindernis) | Abdeckungsanzeige im as_valid_on-Modus unterschätzt nachträgliche Änderungen | mit M2.18c |
| F18 | IR-URL: kodierte Homoglyph-Secrets in Matrix/Fragment ohne eigenen Test (Verhalten korrekt); `*.nip.io`-artige Namen mit eingebetteter IP angenommen → IP-Prüfung im Abrufer (E95 Pflicht) (M2.18c-Review 2, gering) | keine, solange Abrufer E95 umsetzt | M2.10/M2.11 Abrufer |
| M2.14b2f | Erfassungszeit Identität | F21 (Migration 0009 recorded_at für Identitätstabellen, Stichtagslesen) + F23 | K | M2.14b2b, M2.15b1 | **FERTIG** 66fa3ba (**Claude-Subagent statt Codex, E97, Opus/medium**; Review 1 FREIGABE, E108; Reste F25) |
| F26 | M2.11a2-Restbefunde (gering) | Importgrenzen-Test: `__builtins__`/getattr/sys.modules/compile-Formen; Paketauflösung für Unterpakete, Test-IDs | nur absichtliche Umgehung | mit M2.11b |
| F25 | M2.14b2f-Restbefunde (gering) | 00:00:00-UTC-Annahme als Mitternachtsausnahme; tzdata nicht gepinnt (Ersatz-DST ungetestet); lookback_risk nicht an Qualität/API; Prüfsumme 0009 nicht fest | Randfall/Testlücke | tzdata-Pin Manager; Rest M2.19 |
| F30 | M2.15b2c-Restbefunde (E123) | Zuordnungs-Member auch bei conflict/missing_class/instant_after_day/unknown_member/missing_ratio in class_members; getrennte not_assessable-Ergebnisse gleichen Tags vereinigen | mehrklassige Firma könnte bei Doppelanomalie bewertet werden | **Pflicht vor M2.10** | → M2.15e (v0.2 konservativ), vollständig M3.0 (E138) |
| F29 | M2.11b-Restbefunde (E119) | Importgrenze: Annotationsausnahme nur `float`; Reflexionsformen (_getframe, inspect, pickle/marshal, __subclasses__, type(0.0)) verbieten; quality_version-Anzeige testen | niedrig (nur absichtliche Umgehung) | nächstes UI-Paket | offen |
| F28 | M2.19-Restbefunde (E114) | Altzeilen ohne Erfassungszeit: Traversal/CIK-Auswahl zusätzlich nach fachlicher Gültigkeit oder in recorded_unknown; Company/Security ohne Erfassungszeit (Migration) | niedrig | vor historischer Analyse | M2.14b3 (F28b); F28(1) nur bei Altbestand |
| F27 | Folgepunkt M2.14b2e2 (E113) | Kontrastregel überfiltert: Hintergrundmenge dokumentweit statt je Vorfahrenkette/abschneidender Box; XOM −11,8 % (weiß auf #0c479d verborgen). Risiko: dunkle Fläche verbirgt allen schwarzen Text → Pflichtauszug fehlt → manuelle Bestätigung (E109). Vor RAG prüfen. | N | M2.14b2e3 | offen |
| F24 | Folgepunkt M2.14b2e2 | Enge Zulassung `display:flex` (row/column, ohne order/wrap/reverse) in der Sichtbarkeits-Positivliste; MSFT-10-Q verliert sonst ~11 % Text (Aufzählungen/Fußcontainer). Fail-closed bis dahin. | K | M2.14b2e2 | offen, eigenes Paket mit Review, vor RAG-Ausbau |
| F23 | M2.14b2b-Hinweise: Reihen-ID auch bei gleicher (nicht CIK-basierter) company_id in mehreren Reihen; Grenztag effective_on == Stichtag ungetestet; Zuordnung nach UTC-Datum von filed_at (Annahmezeit abends ET) | Ergebnis-ID/Grenzfall | ~~vor Speicherung M2.10~~ erledigt M2.14b2f |
| F22 | M2.15a2-Restbefund: Klassenfakt mit abweichender `scheme`-Schreibweise oder fremder CIK wird als `other_entity` weder erfasst noch blockierend → Teilsumme bei unvollständigen Zuordnungen; Hinweise Member-Präfixvergleich, Decimal-Exaktheit bei Verhältnissen | Teilsumme (selten) | ~~**Pflicht M2.15b**~~ erledigt M2.15b (E123) |
| F21 | Identitätstabellen (IssuerCikLink, CompanyLink, HistoryContinuity) ohne Erfassungszeitpunkt → historische Reihenbildung nutzt fachliche Gültigkeit als Näherung (Rückschaurisiko) (M2.14b2b) | Reproduzierbarkeit historischer Analysen | ~~Migration vor M2.10-Rückblick~~ erledigt M2.14b2f (66fa3ba) |
| F20 | M2.8-Hinweise: Fixtures mit gleichen Werten (6 Mutationen überleben: Host lower(), currency/unit, valid_to, note, Item-mode, coverage.day), extremes as_of → 500 statt 422, naive Clock still lokal, HEAD → 405 | Testlücke/Randfall | mit M2.11 |
| F19 | M2.15a nutzt eigene Sichtbarkeitsfunktion (`shares/text.py`) statt `research.documents` (M2.14b2e) – nach Merge beider vereinheitlichen | uneinheitliche Belegprüfung | M2.14b2e5 (E130) |
| F11 | Restordner alter Worktrees (BEREINIGUNG) | nur Speicher | manuell nach Neustart |

## v0.3 – Fundamentalanalyse
| ID | Paket | Ziel | Klasse | Abhängig | Status |
|---|---|---|---|---|---|
| M3.0 | Aktienbasis-Modell (E138, Pflicht) | Ein Resolver „Aktienbasis einer Firma zu Stichtag T, Erfassungsstand as_of“: Wertpapiere aus Zuordnungen und Filing-Belegen, Basis, Äquivalenzen, Kurswertpapier/Bezugsgröße, Zustand vollständig/unvollständig/widersprüchlich/nicht geladen; manuelle Aktienbasen mit Herkunft, Gültigkeit, Erfassungszeit, Bezugsgröße, Begründung; alle Aufrufer; Vorarbeit M2.15c–g und deren Reviews (E135, E137, E153); **zuerst Untersuchung des vollständigen fachlichen Datenmodells (E154), dann Implementierung**; hebt die Sperre M2.15h auf | K | M2.24 | offen – **Voraussetzung aller je-Aktie-Kennzahlen** |
| M3.1 | Kennzahlenkatalog v1 | Definitionen, Formeln, Quellen, Sonderfälle, Testfälle der 60–80 Kennzahlen (E25: recherchiert, begründet, versioniert) | D | M2.10 | offen |
| M3.2 | Kennzahlen-Engine | Versionierte Berechnung Wachstum, Profitabilität, Stabilität, Cashflow, Kapitalallokation, Planbarkeit; je-Aktie-Kennzahlen (FCF/Umsatz je Aktie, Verwässerung, Wachstum je Aktie) erst nach M3.0 | K | M3.1 (je Aktie: M3.0) | offen |
| M3.3 | Multiples und Historie | KGV, KUV, EV/EBIT usw., historische Perzentile | K | M3.2 | offen |
| M3.4 | Sektoren und Profile | Offene 11-Sektoren-Taxonomie, Unterprofile, Nichtanwendbarkeit Banken/Versicherer/REIT | K | M3.2 | offen |
| M3.5 | Scores | Quality, Growth, Financial Health, Risk, Data Quality mit Abdeckung und effektiven Gewichten, Profile konfigurierbar | K | M3.3, M3.4 | offen |
| M3.6 | API Kennzahlen/Scores | Endpunkte und Vertragstests | K | M3.5 | offen |
| M3.7 | Kennzahlenansicht | Datenansicht um Kennzahlen, Trends, Scores mit Formel/Inputs/Quelle erweitern; Nutzerfeedback v0.3 (E36) | N | M3.6, M2.11 | offen |

## v0.4 – Quantitatives MVP
| ID | Paket | Ziel | Klasse | Abhängig | Status |
|---|---|---|---|---|---|
| M4.1 | Einfache Bewertung | Gewinn-/FCF-Rendite, Median-KGV-Fair-Value, 5-Jahres-Projektion, Graham optional | K | M3.6 | offen |
| M4.2 | Buffett-Modul | Owner Earnings mit Bandbreiten und offenen Annahmen | K | M3.6 | offen |
| M4.3 | DCF und Szenarien | 10-Jahres-FCFF-DCF, historische/Management-Szenarien Bear/Base/Bull, Sensitivität | K | M3.6 | offen |
| M4.4 | Reverse DCF, EPV, Renditeprojektion | 3/5/10 Jahre, Sicherheitsmarge | K | M4.3 | offen |
| M4.5 | Valuation-/Investment-Score | Optionaler Investment Score, Profile, keine externen Meinungen | K | M4.1–M4.4 | offen |
| M4.6 | Analyse-Snapshots | Reproduzierbare Läufe, Neuberechnungsregeln E11 (max. täglich kursgetrieben) | K | M4.5 | offen |
| M4.7 | Streamlit-UI | Frühe Ansicht zum MVP ausbauen: Übersicht, Fundamentaldaten, Bewertung, Datenqualität/Quellen; reiner API-Client, Handy-tauglich | N | M4.6, M3.7 | offen |
| M4.8 | LAN-Betrieb | Start/Stop-Skripte, Bindung nur an LAN-Interface, Zugriffsschutz (Token/Passwort), Host-Allowlist statt Loopback-Prüfung, CSRF bleibt, keine Internet-Portfreigabe, Firewall nur privates Netz, Backup/Restore Grundstufe; Sicherheitsreview Sol high | K | M4.7 | offen |
| M4.10 | Scheduler-Verdrahtung | Aktualisierung bei laufender App (E10/E11, F1) mit den Ingest-Diensten aus M2.20, vorgezogen aus v0.9, da das MVP aktuelle Kurse braucht | K | M2.20, M4.6 | offen |
| M4.9 | Abnahme v0.4 | Volle Suite, Zwischenbericht, Nutzertest des klickbaren MVP (E06-Feedback), Merge nach `main` nach Freigabe | D | M4.1–M4.8 | offen |

## v0.5–v2.0 (grob, Zuschnitt vor Beginn)
| Meilenstein | Inhalt |
|---|---|
| v0.5 Analysten | Ereignisschema, Konsens/Ratings/Ziele nach M1.3-Feldmatrix, eigene Snapshot-Historie (E57) mit getrenntem Abruf-/Veröffentlichungszeitpunkt bzw. „Aktualität unbekannt“ (E64), Analystenszenario, eigener Reiter; härterer Ollama-Benchmark v2 (E54) |
| v0.6 Dokumente/RAG | IR-/SEC-Dokumentarchiv (IR-PDFs selektiv, Standard 3 Jahre, nie automatisch löschen – E61 D), Konvertierung mit Seitenankern, Volltext erhalten, Hybridindex mit einem Embedding-Modell float32 nach Benchmark, Standard relevante Abschnitte/optional voll (E61 E/F), Tabellen-Chunks (E46); vollständige Dokumentsichtbarkeit (F24, F27, geparkte M2.14b2e2–e4 als mögliche Vorarbeit, E130); Ollama-PC (F10) Voraussetzung |
| v0.7 Qualitative KI | Standardmodule mit Belegpflicht, Gegenanalyse, Belegprüfung, Modellvergleich; Vorschlag: versionierter Analysekontext mit Datenstatus/-limits und strukturierte These mit Belegen und Ungültigkeitsbedingungen (Referenz 15, E66); Prompts/Antworten/Modellversionen archiviert (E61 G) |
| v0.8 Screener/Watchlists | E14, Peer-Vergleich, Export |
| v0.9 Automatisierung/QA | Intervalle/Catch-up E10, Benachrichtigungen E16, Nachrichten E15, Backup-Ausbau E18; Auslegung „Browser geschlossen“ zur Bestätigung |
| v1.0 US-Plattform | Ressourcenmessung, Entscheidungsvorlage S&P 500 (Nutzerfreigabe), US-Abnahme 07 |
| v2.0 Europa | ESEF/IFRS, ISIN, Mehrwährung |

## Backlog (vereinbart, nach v1.0 bzw. ohne festen Meilenstein – bleibt erhalten, E35)
| Thema | Herkunft |
|---|---|
| Unternehmenschat mit RAG, strukturierten Finanzdaten, Quellen und Stichtagen | D17, 12 |
| Alternative lokale KI-Laufzeiten (llama.cpp, llama-cpp-python, LM Studio, MLX-LM), kleines Modell ohne Ollama-PC, lokales Query-Embedding | D18, 12 |
| Backtesting mit Point-in-time-Daten, Analystentrefferquote | 05, 06, E20 |
| Portfolioanalyse, kurzfristige/technische Analyse, weltweite Abdeckung | F09, P6 |
| Weitere Benachrichtigungskanäle (E-Mail, Telegram, ntfy) | E16 |
| SOTP, Residual Income, weitere Bewertungsmodelle | E04/05 |
| Nasdaq 100, Russell 1000/2000, historische Indexmitgliedschaft | E09 |
| Weitere Datenanbieter (Finnhub, FMP u. a.) nach Prüfung von Lizenz/Limits | 03, 06 |
| Weitere Nachrichtenmedien über offizielle Quellen hinaus | E15 |
| Alternative Web-Oberfläche (React/Vue) auf derselben API | E06 |
| Europa (v2.0) | E20 |
| Thesen-Überwachung: Ungültigkeitsbedingungen gespeicherter Investmentthesen automatisch gegen neue Daten prüfen und melden (Vorschlag, neue Funktion) | E66, Referenz 15 |
| SEC-Originale auslagern/Cache-Grenze, stärkere Kompression, Parquet-Archiv – nur bei Bedarf und neuer Entscheidung | E61 B/I |

## Nutzertests / Freigaben
| Wann | Inhalt | Vorbedingung | Status |
|---|---|---|---|
| vor W0.1 | Startfreigabe Implementierung/Codex | Steuerdateien vorliegend | erteilt 05.12.2026 |
| vor M1.2 | SEC-Kontakt (`SEC_CONTACT_EMAIL`) in `.env` | – | erledigt 05.12.2026 (E39) |
| vor M1.6 | Freigabe: Embedding-Modelle per Ollama-API auf den Ollama-PC laden | – | erledigt 05.12.2026 (3 Modelle geladen) |
| vor M1.5 | Ollama-PC bereit (eingeschaltet, Dienst läuft, LAN-Zugriff) | – | erledigt 05.12.2026 (Windows-App, Nutzer angemeldet; LAN-Erreichbarkeit laut Nutzer früher getestet) |
| nach Pause (E65) | Erneute ausdrückliche Startfreigabe Entwicklung/Codex | Bestandsaufnahme 12.12.2026 | erteilt 12.12.2026 (E127–E131) |
| M2.23 | UI mit echten Daten ansehen (Abnahme v0.2) | M2.10 | offen |
| M2.24 | Merge v0.2 nach `main`, Tag v0.2.0 | GR1–GR4, Abnahme, volle Suite | offen |
| vor Erweiterung Universum | Speichermessung und Hochrechnung vorlegen (E09, E61) | M2.10 | offen |
| nach M2.11 | Frühe Datenansicht ansehen, Rückmeldung (optional, blockiert nicht) | Testlisten-Daten importiert | offen |
| nach M3.7 | Kennzahlenansicht ansehen, Rückmeldung (optional) | – | offen |
| Bericht 4 | Speicherstrategie, Planfreigabe, Codex-Option | – | erteilt 06.12.2026 (E61–E66) |
| M1.7 | Spike-Bericht prüfen, Merge v0.1 nach `main` | volle Suite grün | erteilt 06.12.2026, `main` `8c53a62`, Tag `v0.1` (E56) |
| M4.9 | Klickbares MVP auf Laptop/Handy testen | volle Suite grün, Checkliste | offen |
