# Gemessener Stand

Nur verifizierte Werte. Status je Zahl: `NOT_RUN` · `SIMULIERT` (Fixtures/Mocks) · `LIVE` (echter Abruf/echte Hardware) ·
`HISTORISCH_BERICHTET`; jeweils mit Beleg (Commit, Pfad unter `.local/verify-*` oder `var/`).

## Tests
| Prüfung | Stand | Ergebnis | Status | Beleg |
|---|---|---|---|---|
| volle Suite (`tools/check.sh`) | develop 032c98e | 606 passed, 1 skipped (Symlink-Recht), 1 abgewählt (Live), Ruff/mypy grün | SIMULIERT (Fixtures) | Manager-Lauf außerhalb Sandbox 06.12.2026, `.local/verify-032c98e` |
| volle Suite nach Ausnahmefenster E68 (Pakete durch Claude-Subagenten statt Codex) | develop 0eaa1c6 | 749 passed, 1 skipped, 1 abgewählt, Ruff/mypy grün, Coverage 94 %, Historien-Leak-Scan (echte `.env`) ohne Fund, 111 s | SIMULIERT (Fixtures) | Manager-Lauf 07.12.2026, `.local/verify-0eaa1c6` |
| volle Suite nach Merge M2.18a/a2 (Fenster E79, Claude-Subagenten statt Codex) | develop 22b9d28 | 1123 passed, 1 skipped, 1 abgewählt, Ruff/mypy grün, Coverage 94 %, 114 s | SIMULIERT (Fixtures) | Manager-Lauf 08.12.2026, `.local/verify-22b9d28` |
| volle Suite nach Merge M2.14b2d (Fenster E79) | develop 375f119 | 1187 passed, 1 skipped, 1 abgewählt, Ruff/mypy grün, Coverage 94 %, 140 s | SIMULIERT (Fixtures) | Manager-Lauf 08.12.2026, `.local/verify-375f119` |
| volle Suite nach Merge M2.14b2a2 (Fenster E79) | develop fcb3e25 | 1264 passed, 1 skipped, 1 abgewählt, Ruff/mypy grün, 144 s | SIMULIERT (Fixtures) | Manager-Lauf 08.12.2026, `.local/verify-fcb3e25` |
| volle Suite nach Merge M2.18b (Fenster E79) | develop f6413ff | 1288 passed, 1 skipped, 1 abgewählt, Ruff/mypy grün, 154 s | SIMULIERT (Fixtures) | Manager-Lauf 08.12.2026, `.local/verify-f6413ff` |
| volle Suite nach Merge M2.18c (Fenster E79) | develop a4ff296 | 1435 passed, 1 skipped, 1 abgewählt, Ruff/mypy grün, 160 s | SIMULIERT (Fixtures) | Manager-Lauf 08.12.2026, `.local/verify-a4ff296` |
| volle Suite nach Merge M2.8 (Fenster E97) | develop 709c2c7 | 1503 passed, 1 skipped, 1 abgewählt, Ruff/mypy grün, 175 s | SIMULIERT (Fixtures) | Manager-Lauf 08.12.2026, `.local/verify-709c2c7` |
| volle Suite nach Merge M2.15a2 (Fenster E97) | develop e19e052 | 1593 passed, 1 skipped, 1 abgewählt, Ruff/mypy grün, 178 s | SIMULIERT (Fixtures) | Manager-Lauf 09.12.2026, `.local/verify-e19e052` |
| volle Suite nach Merge M2.14b2b (Fenster E97) | develop 8475808 | 1624 passed, 1 skipped, 1 abgewählt, Ruff/mypy grün, 182 s | SIMULIERT (Fixtures) | Manager-Lauf 09.12.2026, `.local/verify-8475808` |
| volle Suite nach Merge M2.15b1 (Fenster E97) | develop 99a9ea6 | 1674 passed, 1 skipped, 1 abgewählt, Ruff/mypy grün, 196 s | SIMULIERT (Fixtures) | Manager-Lauf 09.12.2026, `.local/verify-99a9ea6` |
| volle Suite nach PC-Neustart (Fenster E97) | develop dbf04dc | 1674 passed (1. Lauf durch Windows-Anwendungssteuerung blockiert, E106), Leak-Scan ohne Fund | SIMULIERT (Fixtures) | `.local/verify-dbf04dc` |
| volle Suite nach Merge M2.14b2f (Fenster E97) | develop 66fa3ba | 1693 passed, 1 skipped, 1 abgewählt, Ruff/mypy grün, Coverage 95 %, 226 s | SIMULIERT (Fixtures) | Manager-Lauf 09.12.2026, `.local/verify-66fa3ba` |
| volle Suite nach Merge M2.11a/a2 (Fenster E97) | develop 44b6b01 | 1812 passed, 1 skipped, 1 abgewählt, Ruff/mypy grün, 204 s | SIMULIERT (Fixtures) | Manager-Lauf 09.12.2026, `.local/verify-44b6b01` |
| volle Suite nach Merge M2.19 (Fenster E97) | develop 9e68659 | 1877 passed, 1 skipped, 1 abgewählt, Ruff/mypy grün, Abdeckung 93 %, 286 s | SIMULIERT (Fixtures) | Manager-Lauf 09.12.2026, `.local/verify-9e68659` |
| volle Suite nach Merge M2.11b (Fenster E97), Basis main-Merge v0.2.0-alpha.1 | develop 5cc53b5 | 1980 passed, 1 skipped, 1 abgewählt, Ruff/mypy grün, Abdeckung 92 %, Historien-Leak-Scan ohne Fund, 280 s | SIMULIERT (Fixtures) | Manager-Lauf 09.12.2026, `.local/verify-5cc53b5` |
| volle Suite nach Merge M2.15b2c (Fenster E97) | develop 67beb6a | 2058 passed, 1 skipped, 1 abgewählt, Ruff/mypy grün, Abdeckung 92 %, Historien-Leak-Scan ohne Fund, 261 s | SIMULIERT (Fixtures) | Manager-Lauf 10.12.2026, `.local/verify-67beb6a` |
| Abschluss Fenster E97 (Abschlussstand, nur Doku nach 67beb6a) | develop 6064c21 | 2058 passed, 1 skipped, 1 abgewählt, Ruff/mypy grün, Abdeckung 92 %, Historien-Leak-Scan ohne Fund, 253 s | SIMULIERT (Fixtures) | Manager-Lauf 10.12.2026, `.local/verify-6064c21` |
| volle Suite nach Merge M2.25a/a2 Faktenstichtag (Codex) | develop cc04ae0 | 2288 passed, 1 skipped, 1 abgewählt, Ruff/mypy grün, 293 s | SIMULIERT (Fixtures) | Manager-Lauf 13.12.2026, `.local/verify-cc04ae0-20261213` |
| volle Suite nach Merge M2.14b3/b3c (regulärer Workflow, Codex) | develop 8febb35 | 2257 passed, 1 skipped, 1 abgewählt, Ruff/mypy grün, 308 s; vorher nach 40749a2 2 failed (IR-Migrationstests, behoben M2.14b3c) | SIMULIERT (Fixtures) | Manager-Lauf 13.12.2026, `.local/verify-8febb35-20261213` |
| M2.18 (geparkt, nicht gemergt) | `feature/M2.18-ir-followup` 2b013f2 | 826 passed laut Implementierungsbericht; 2 Reviews ohne Freigabe (E76) | SIMULIERT, ungeprüft | `.local/reviews/M2.18-*.out` |
| Hook-Tests `.claude/hooks/tests` | W0.6 (05.12.2026) | 41 OK | SIMULIERT | Manager-Lauf 05.12.2026 (HANDOFF) |
| Leak-Scan mit echter `.env` | develop 2fcc4b2 | Git-Historie 0, `.local/reviews|prompts|berichte` 0; Gegenprobe `.local/claude-handoffs` 1 erwarteter Fund | LIVE | `tools/secret-guard.sh scan`, Wert nie ausgegeben |

## Spikes v0.1
| Spike | Ergebnis | Status | Beleg |
|---|---|---|---|
| M1.1 Host | Intel i3-10100 (4 Kerne/8 Threads), 15,7 GB RAM (8,7 frei bei laufenden Sitzungen), Windows 11 Pro Build 26300, C: 108 GB frei von 237 GB, nur Intel UHD 630 (keine KI-taugliche GPU). Folgen: schwere KI ausschließlich auf Ollama-PC; schwere Tests seriell; lokales Chatmodell ohne Ollama-PC (D18) nur kleine CPU-Modelle; Speicherbedarf der Testliste in M1.2/M1.3 messen | LIVE 2026-12-05 | CIM-Abfrage |
| M1.2 SEC Lauf 1 | 16 Ticker: Ticker→CIK 16/16 (BRK-B → CIK 1067983, Klassen A/B), submissions + companyfacts + je 2 neueste 10-K/10-Q-HTML; 13 MB, 75 s bei 2 Anfr./s, 0 Fehler, Leak-Scan der Ausgabe 0. Abdeckung 12 Kernkonzepte: 179/192 vorhanden, 13 fehlend (Banken/REIT/V/BRK-B erwartbar: operating_income JPM/O/XOM, capex V/F/JPM/O, EPS V/BRK-B, LTD XOM/BRK-B, Liabilities AMZN/KO); Restatements 645 Fälle; älteste Periode 2006. Befunde: (a) XOM-Ticker zeigt 2026 auf neue Holding CIK 2115436 mit nur 2026er-Daten, Historie beim Vorgänger-CIK → Nachfolge-Verknüpfung nötig; (b) Tag-Wechsel über die Zeit (MSFT SalesRevenueNet 2009–2017 → RevenueFromContract… 2016–2026; Spike nimmt erstes Tag) → Normalisierung muss Tag-Kette je Periode zusammenführen | LIVE 2026-12-05 | `var/spikes/sec/lauf-1` (bericht.md/csv, manifest.json) |
| M1.3 yfinance-Feldmatrix Tag 1 | 16 Ticker × 16 Endpunkte = 256: 248 vorhanden, 2 leer (Dividenden; Unternehmen ohne Dividende erwartbar), 6 veraltet (Quartalsabschlüsse von 2 Tickern > 120 Tage), 0 Fehler/429; Laufzeit 6 min (Drosselung ≥ 1 s). Alle Werte unverifiziert; Tag 2/3 und Stichproben gegen Originalmeldungen ausstehend | LIVE 2026-12-05 | `var/spikes/yfinance/tag1-20261205`, `matrix-tag1/` |
| M1.5 Ollama erreichbar, Bestand | Ollama 0.40.13, 13 Modelle (Liste in PLAN), kein Embedding-Modell, kein Modell geladen | LIVE 2026-12-05 | `/api/version`, `/api/tags`, `/api/show`, `/api/ps` vom App-Host |
| Embedding-Modelle geladen | bge-m3, qwen3-embedding:0.6b, embeddinggemma per `/api/pull` (98/56/54 s) | LIVE 2026-12-05 | `/api/tags` |
| M1.5 Ollama-Modellvergleich Lauf 1 | 8 Modelle × 6 Aufgaben × 3 Wdh. × Thinking an/aus = 288 Läufe, 18 Fehler (ministral ohne Thinking-Unterstützung, HTTP 400); beste Mittel ohne Thinking: glm-4.7-flash 0,98, gemma4:e4b 0,98 (Median 1,2 s), gemma4:31b 0,96; Thinking 3–18× langsamer ohne Qualitätsgewinn; Benchmark weitgehend gesättigt; VRAM-Messung unplausibel | LIVE 2026-12-05 (Ollama 0.40.21) | `var/spikes/ollama/lauf-1`, `lauf-1-bewertung.md`, E54 |
| M1.6 RAG mit Embeddings | 1014 Chunks (387 > 2000 Zeichen geteilt), 3 Modelle, Index 25 MB, Indexierung 2 min; Recall@10 DE: BM25 0,33 / dense embeddinggemma 0,67; EN-übersetzt: BM25 0,67 / hybrid bge-m3 1,0 / hybrid qwen3-embedding 0,83 (R@3 0,83); Enthaltung über Schwellen 0/3; erster Versuch scheiterte an Netzfehler bzw. Kontextlänge | LIVE 2026-12-05 | `var/spikes/rag/eval-split-*`, `chunks-pypdf-split/HINWEIS.md`, E55 |

## Umgebung (gesehen 05.12.2026, nicht gemessen)
Codex CLI 0.172.0, Python 3.13.16, Git, Firefox vorhanden. App-Host = Entwicklungs-PC (E24).
| M1.4 Dokumentkonvertierung | develop 4f331fe | 5 Dokumente × Engines, 2 Läufe, Phrasen 100 %; Wahl E46 | LIVE (lokal, IR-PDFs E23) | `var/spikes/docs/vergleich-1.md` |
| M1.6 RAG BM25 offline | develop 4fe0c6b | 9 Fragen: Recall@10 2/6 (DE 0/3), Enthaltung nicht trennbar | LIVE (lokal, ohne Embeddings) | `var/spikes/rag/eval-pypdf-bm25/` |

## Offene fachliche Einschränkungen (v0.2)
- Aktienbasis (E154): In v0.2 sind Aktienzahlen für **alle** Firmen keine Berechnungsgrundlage; davon abhängige Kennzahlen und Bewertungen sind mit dem Hinweis „Aktienbasis ungeprüft bis M3.0“ gesperrt (Paket M2.15h, offen). Aktienzahlen und Klassendaten werden vollständig importiert und gekennzeichnet angezeigt; nicht aktienabhängige Daten bleiben verfügbar. Das vollständige Aktienbasis-Modell folgt mit M3.0 (Pflicht in v0.3).
