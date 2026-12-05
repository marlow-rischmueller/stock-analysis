# Arbeitsplan – Aktienresearch

Einziger gültiger Plan (E30). Nur der Manager ändert ihn. Ablauf und Regeln: `docs/14_Agenten_Workflow.md`.
Status: `offen` · `läuft` · `FERTIG <merge-commit>` · `geparkt: <Grund>` · `wartet: <Freigabe/Angabe>`.
Klasse: K = kritisch, N = normal (beide mit E19-Review), S = Spike (Manager prüft Bericht), D = Doku (Manager).
Meilensteine gemäß E20 (Softwareversionen). Pakete ab v0.2 sind vorläufig geschnitten und werden vor Beginn des Meilensteins
präzisiert; der Zuschnitt darf sich nach Spike-Ergebnissen ändern (Begründung in 08).

**Startfreigabe:** Implementierung und Codex-Sessions erst nach ausdrücklicher Startfreigabe des Nutzers (Stand 05.12.2026: ausstehend).

## W0 – Vorbereitung
| ID | Paket | Ziel (ein Satz) | Klasse | Abhängig | Status |
|---|---|---|---|---|---|
| W0.0 | Steuerdateien | Workflow einpassen, Doku anpassen, PLAN/HANDOFF/STATUS, `.env.example`, initialer Commit, `develop` | D | – | FERTIG (siehe HANDOFF) |
| W0.1 | Workflow-Werkzeuge | Kontext-Hook sichert PLAN/STATUS/08 statt nicht vorhandener Dateien, Hook-README vom Vorprojekt bereinigt, Hook-Tests grün, `.gitattributes` (LF für `*.sh`/`*.py`, da Git autocrlf sonst Shell-Skripte mit CRLF auscheckt) | N | W0.0 | offen |
| W0.2 | Projektgerüst | `pyproject.toml`, Paket `src/research/` laut 02, venv, Python-Version entschieden, pytest/Ruff/mypy/Coverage/pre-commit, Marker `live` (Standard aus), lokales Prüfskript, fester Testtemp, Konfiguration aus `.env` | N | W0.0 | offen |
| W0.3 | Codex-Praxistest | `codex exec` schreibend/lesend, Session-ID, `resume`, Hintergrundmeldung, Sandbox unter Windows (kein Netz, Temp) mit trivialer Aufgabe nachweisen; Skripte ggf. korrigieren | D | W0.2 | offen |

## v0.1 – Machbarkeit (P0)
| ID | Paket | Ziel (ein Satz) | Klasse | Abhängig | Status |
|---|---|---|---|---|---|
| M1.1 | Host-Messung | CPU/RAM/Speicher/Windows des App-Hosts und freier Platz für `var/` erfassen | S | W0.2 | offen |
| M1.2 | SEC-Spike | Ticker→CIK, Submissions und Companyfacts für die Testliste; Abdeckung Kernkennzahlen 10 J./Quartale, Quartal/YTD- und Restatement-Fälle, Rate-Limit/Fehlerverhalten, Datenmengen | S | W0.2 | wartet: SEC-Kontakt in `.env` + Nutzerfreigabe (E23) |
| M1.3 | yfinance-Spike (E17) | Nutzungsbedingungen prüfen und melden; Feldmatrix verifiziert/unverifiziert/fehlend/veraltet für Kurse, Splits, Dividenden, Fundamentaldaten, Konsens, Ratings, Ziele, Schätzungen; wiederholte Abrufe an ≥ 3 Tagen, Stichproben gegen datierte Originalmeldungen | S | W0.2 | offen |
| M1.4 | MarkItDown-Spike (E28) | Konvertierung echter 10-K/10-Q (HTML) und IR-PDFs vs. pypdf/PyMuPDF/pdfplumber: Textqualität, Tabellen, Seiten-/Abschnittsanker, Laufzeit, Speicher, Stabilität | S | M1.2 (SEC-Dokumente), W0.2 | offen (IR-PDFs vorab möglich) |
| M1.5 | Ollama-Spike (E28) | Verbindung, Modellliste, strukturierte JSON-Ausgabe; alle vorhandenen Modelle mit identischen Aufgaben: Ergebnisqualität, Quellenzuordnung, Enthaltung, Latenz/Tokens/s, Fehler bei Wiederholung, VRAM/GPU (`ollama ps`) | S | W0.2 | offen (Ollama-PC bereit gemeldet 05.12.2026) |
| M1.6 | RAG-Spike (E28) | Chunking mit Quellenankern, BM25 + Ollama-Embeddings, kleines Testset mit bekannten Belegen/fehlenden Fakten/Widersprüchen: Retrieval-Recall, Zitattreue, Enthaltung, Laufzeit, Indexgröße | S | M1.4, M1.5 | offen |
| M1.7 | Spike-Bericht v0.1 | Ergebnisse in STATUS, Entscheidungen D07/D08/D14/Provider/Modellwahl in 08, erste Ressourcenhochrechnung Testliste, Zwischenbericht HTML; volle Suite; Merge nach `main` nach Freigabe | D | M1.1–M1.6 | offen |

## v0.2 – Daten (P1)
| ID | Paket | Ziel (ein Satz) | Klasse | Abhängig | Status |
|---|---|---|---|---|---|
| M2.1 | Datenverträge | Typisierte Domänenmodelle (Company, Security, Filing, Fact, Price, CorporateAction, SourceSnapshot, Provenienz) | K | M1.7 | offen |
| M2.2 | Speicher | DuckDB-Schema mit Migrationen, ein koordinierter Writer-Service, Rohdatenarchiv mit Hash, Revisionen, As-of-Abfrage | K | M2.1 | offen |
| M2.3 | SEC-Adapter | Provider-Interface, CIK-Mapping, Submissions/Companyfacts, Ratenbegrenzung, Cache, Backoff – offline mit Fixtures | K | M2.2 | offen |
| M2.4 | XBRL-Normalisierung | Tag→Metrik-Mapping v1, Einheiten, Perioden, Quartal/YTD, Q4-Ableitung, TTM, Restatements | K | M2.3 | offen |
| M2.5 | Kursdaten-Adapter | yfinance-Kurse, Splits, Dividenden mit expliziter Preisbasis und Metadaten | K | M2.2 | offen |
| M2.6 | Datenqualität | Prüfregeln (Bilanzgleichung, Einheiten, Duplikate, Quellenabweichung), Qualitätsindikator, fehlend ≠ 0 | K | M2.4, M2.5 | offen |
| M2.7 | Jobs und Freigaben | Persistente deduplizierte Jobs, Retry, Status, Scheduler nur bei laufender App, Catch-up, Testlisten-/E09-Freigabesperren | K | M2.2 | offen |
| M2.8 | API-Grundgerüst | FastAPI auf Loopback, versionierter Vertrag (Health, Firmen, Fakten, Jobs), Vertragstests | K | M2.2 | offen |
| M2.9 | IR-Registry | Verifizierte IR-URLs je Firma, manuelle Pflege, Status | N | M2.2 | offen |
| M2.10 | Testlisten-Import | Live-Import der Testliste durch Manager, manuelle Stichprobe gegen Originalberichte, Abschluss v0.2 | D | M2.3–M2.8 | offen |

## v0.3 – Fundamentalanalyse
| ID | Paket | Ziel | Klasse | Abhängig | Status |
|---|---|---|---|---|---|
| M3.1 | Kennzahlenkatalog v1 | Definitionen, Formeln, Quellen, Sonderfälle, Testfälle der 60–80 Kennzahlen (E25: recherchiert, begründet, versioniert) | D | M2.10 | offen |
| M3.2 | Kennzahlen-Engine | Versionierte Berechnung Wachstum, Profitabilität, Stabilität, Cashflow, Kapitalallokation, Planbarkeit | K | M3.1 | offen |
| M3.3 | Multiples und Historie | KGV, KUV, EV/EBIT usw., historische Perzentile | K | M3.2 | offen |
| M3.4 | Sektoren und Profile | Offene 11-Sektoren-Taxonomie, Unterprofile, Nichtanwendbarkeit Banken/Versicherer/REIT | K | M3.2 | offen |
| M3.5 | Scores | Quality, Growth, Financial Health, Risk, Data Quality mit Abdeckung und effektiven Gewichten, Profile konfigurierbar | K | M3.3, M3.4 | offen |
| M3.6 | API Kennzahlen/Scores | Endpunkte und Vertragstests | K | M3.5 | offen |

## v0.4 – Quantitatives MVP
| ID | Paket | Ziel | Klasse | Abhängig | Status |
|---|---|---|---|---|---|
| M4.1 | Einfache Bewertung | Gewinn-/FCF-Rendite, Median-KGV-Fair-Value, 5-Jahres-Projektion, Graham optional | K | M3.6 | offen |
| M4.2 | Buffett-Modul | Owner Earnings mit Bandbreiten und offenen Annahmen | K | M3.6 | offen |
| M4.3 | DCF und Szenarien | 10-Jahres-FCFF-DCF, historische/Management-Szenarien Bear/Base/Bull, Sensitivität | K | M3.6 | offen |
| M4.4 | Reverse DCF, EPV, Renditeprojektion | 3/5/10 Jahre, Sicherheitsmarge | K | M4.3 | offen |
| M4.5 | Valuation-/Investment-Score | Optionaler Investment Score, Profile, keine externen Meinungen | K | M4.1–M4.4 | offen |
| M4.6 | Analyse-Snapshots | Reproduzierbare Läufe, Neuberechnungsregeln E11 (max. täglich kursgetrieben) | K | M4.5 | offen |
| M4.7 | Streamlit-UI | Übersicht, Fundamentaldaten, Bewertung, Datenqualität/Quellen; reiner API-Client, Handy-tauglich | N | M4.6 | offen |
| M4.8 | LAN-Betrieb | Start/Stop-Skripte, Bindung, Zugriffsschutz, Backup/Restore Grundstufe | K | M4.7 | offen |
| M4.9 | Abnahme v0.4 | Volle Suite, Zwischenbericht, Nutzertest des klickbaren MVP (E06-Feedback), Merge nach `main` nach Freigabe | D | M4.1–M4.8 | offen |

## v0.5–v2.0 (grob, Zuschnitt vor Beginn)
| Meilenstein | Inhalt |
|---|---|
| v0.5 Analysten | Ereignisschema, Konsens/Ratings/Ziele nach M1.3-Feldmatrix, Analystenszenario, eigener Reiter |
| v0.6 Dokumente/RAG | IR-/SEC-Dokumentarchiv, Konvertierung mit Seitenankern, Hybridindex (Technik nach M1.6) |
| v0.7 Qualitative KI | Standardmodule mit Belegpflicht, Gegenanalyse, Belegprüfung, Modellvergleich |
| v0.8 Screener/Watchlists | E14, Peer-Vergleich, Export |
| v0.9 Automatisierung/QA | Intervalle/Catch-up E10, Benachrichtigungen E16, Nachrichten E15, Backup-Ausbau E18; Auslegung „Browser geschlossen“ zur Bestätigung |
| v1.0 US-Plattform | Ressourcenmessung, Entscheidungsvorlage S&P 500 (Nutzerfreigabe), US-Abnahme 07 |
| v2.0 Europa | ESEF/IFRS, ISIN, Mehrwährung |

## Nutzertests / Freigaben
| Wann | Inhalt | Vorbedingung | Status |
|---|---|---|---|
| vor W0.1 | Startfreigabe Implementierung/Codex | Steuerdateien vorliegend | offen |
| vor M1.2 | SEC-Kontakt in `.env` + Freigabe | – | offen |
| vor M1.5 | Ollama-PC bereit (eingeschaltet, Dienst läuft, LAN-Zugriff) | – | erledigt 05.12.2026 (Windows-App, Nutzer angemeldet; LAN-Erreichbarkeit laut Nutzer früher getestet) |
| M1.7 | Spike-Bericht prüfen, Merge v0.1 nach `main` | volle Suite grün | offen |
| M4.9 | Klickbares MVP auf Laptop/Handy testen | volle Suite grün, Checkliste | offen |
