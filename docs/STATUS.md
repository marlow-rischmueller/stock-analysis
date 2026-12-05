# Gemessener Stand

Nur verifizierte Werte. Status je Zahl: `NOT_RUN` · `SIMULIERT` (Fixtures/Mocks) · `LIVE` (echter Abruf/echte Hardware) ·
`HISTORISCH_BERICHTET`; jeweils mit Beleg (Commit, Pfad unter `.local/verify-*` oder `var/`).

## Tests
| Prüfung | Stand | Ergebnis | Status | Beleg |
|---|---|---|---|---|
| volle Suite (`tools/check.sh`) | develop 56e9fc0 | 219 passed, 1 skipped (Symlink-Recht), Ruff/mypy grün, Historien-Scan 0 | SIMULIERT (Fixtures) | Manager-Lauf außerhalb Sandbox 05.12.2026 |
| Hook-Tests `.claude/hooks/tests` | develop 2fcc4b2 | 40 OK | SIMULIERT | Manager-Lauf 05.12.2026 |
| Leak-Scan mit echter `.env` | develop 2fcc4b2 | Git-Historie 0, `.local/reviews|prompts|berichte` 0; Gegenprobe `.local/claude-handoffs` 1 erwarteter Fund | LIVE | `tools/secret-guard.sh scan`, Wert nie ausgegeben |

## Spikes v0.1
| Spike | Ergebnis | Status | Beleg |
|---|---|---|---|
| M1.1 Host | Intel i3-10100 (4 Kerne/8 Threads), 15,7 GB RAM (8,7 frei bei laufenden Sitzungen), Windows 11 Pro Build 26300, C: 108 GB frei von 237 GB, nur Intel UHD 630 (keine KI-taugliche GPU). Folgen: schwere KI ausschließlich auf Ollama-PC; schwere Tests seriell; lokales Chatmodell ohne Ollama-PC (D18) nur kleine CPU-Modelle; Speicherbedarf der Testliste in M1.2/M1.3 messen | LIVE 2026-12-05 | CIM-Abfrage |
| M1.2 SEC Lauf 1 | 16 Ticker: Ticker→CIK 16/16 (BRK-B → CIK 1067983, Klassen A/B), submissions + companyfacts + je 2 neueste 10-K/10-Q-HTML; 13 MB, 75 s bei 2 Anfr./s, 0 Fehler, Leak-Scan der Ausgabe 0. Abdeckung 12 Kernkonzepte: 179/192 vorhanden, 13 fehlend (Banken/REIT/V/BRK-B erwartbar: operating_income JPM/O/XOM, capex V/F/JPM/O, EPS V/BRK-B, LTD XOM/BRK-B, Liabilities AMZN/KO); Restatements 645 Fälle; älteste Periode 2006. Befunde: (a) XOM-Ticker zeigt 2026 auf neue Holding CIK 2115436 mit nur 2026er-Daten, Historie beim Vorgänger-CIK → Nachfolge-Verknüpfung nötig; (b) Tag-Wechsel über die Zeit (MSFT SalesRevenueNet 2009–2017 → RevenueFromContract… 2016–2026; Spike nimmt erstes Tag) → Normalisierung muss Tag-Kette je Periode zusammenführen | LIVE 2026-12-05 | `var/spikes/sec/lauf-1` (bericht.md/csv, manifest.json) |
| M1.3 yfinance-Feldmatrix Tag 1 | 16 Ticker × 16 Endpunkte = 256: 248 vorhanden, 2 leer (Dividenden; Unternehmen ohne Dividende erwartbar), 6 veraltet (Quartalsabschlüsse von 2 Tickern > 120 Tage), 0 Fehler/429; Laufzeit 6 min (Drosselung ≥ 1 s). Alle Werte unverifiziert; Tag 2/3 und Stichproben gegen Originalmeldungen ausstehend | LIVE 2026-12-05 | `var/spikes/yfinance/tag1-20261205`, `matrix-tag1/` |
| M1.4 MarkItDown | – | NOT_RUN | – |
| M1.5 Ollama erreichbar, Bestand | Ollama 0.40.13, 13 Modelle (Liste in PLAN), kein Embedding-Modell, kein Modell geladen | LIVE 2026-12-05 | `/api/version`, `/api/tags`, `/api/show`, `/api/ps` vom App-Host |
| Embedding-Modelle geladen | bge-m3, qwen3-embedding:0.6b, embeddinggemma per `/api/pull` (98/56/54 s) | LIVE 2026-12-05 | `/api/tags` |
| M1.5 Ollama-Modellvergleich | – | NOT_RUN | – |
| M1.6 RAG | – | NOT_RUN | – |

## Umgebung (gesehen 05.12.2026, nicht gemessen)
Codex CLI 0.172.0, Python 3.13.16, Git, Firefox vorhanden. App-Host = Entwicklungs-PC (E24).
| M1.4 Dokumentkonvertierung | develop 4f331fe | 5 Dokumente × Engines, 2 Läufe, Phrasen 100 %; Wahl E46 | LIVE (lokal, IR-PDFs E23) | `var/spikes/docs/vergleich-1.md` |
| M1.6 RAG BM25 offline | develop 4fe0c6b | 9 Fragen: Recall@10 2/6 (DE 0/3), Enthaltung nicht trennbar | LIVE (lokal, ohne Embeddings) | `var/spikes/rag/eval-pypdf-bm25/` |
