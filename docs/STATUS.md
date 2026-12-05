# Gemessener Stand

Nur verifizierte Werte. Status je Zahl: `NOT_RUN` · `SIMULIERT` (Fixtures/Mocks) · `LIVE` (echter Abruf/echte Hardware) ·
`HISTORISCH_BERICHTET`; jeweils mit Beleg (Commit, Pfad unter `.local/verify-*` oder `var/`).

## Tests
| Prüfung | Stand | Ergebnis | Status | Beleg |
|---|---|---|---|---|
| volle Suite | – | noch kein Code | NOT_RUN | – |
| Hook-Tests `.claude/hooks/tests` | – | – | NOT_RUN | – |

## Spikes v0.1
| Spike | Ergebnis | Status | Beleg |
|---|---|---|---|
| M1.1 Host | – | NOT_RUN | – |
| M1.2 SEC | – | NOT_RUN | – |
| M1.3 yfinance-Feldmatrix | – | NOT_RUN | – |
| M1.4 MarkItDown | – | NOT_RUN | – |
| M1.5 Ollama erreichbar, Bestand | Ollama 0.40.13, 13 Modelle (Liste in PLAN), kein Embedding-Modell, kein Modell geladen | LIVE 2026-12-05 | `/api/version`, `/api/tags`, `/api/show`, `/api/ps` vom App-Host |
| Embedding-Modelle geladen | bge-m3, qwen3-embedding:0.6b, embeddinggemma per `/api/pull` (98/56/54 s) | LIVE 2026-12-05 | `/api/tags` |
| M1.5 Ollama-Modellvergleich | – | NOT_RUN | – |
| M1.6 RAG | – | NOT_RUN | – |

## Umgebung (gesehen 05.12.2026, nicht gemessen)
Codex CLI 0.172.0, Python 3.13.16, Git, Firefox vorhanden. App-Host = Entwicklungs-PC (E24).
