# Übergabe

Nur der Manager ändert diese Datei. Abschnitt „Aktueller Stand“ wird ÜBERSCHRIEBEN, nicht ergänzt (≤ 40 Zeilen).
Protokoll unten höchstens ~7 Tage; Älteres nach `docs/archiv/HANDOFF-<von>-bis-<bis>.md`.

## Aktueller Stand (2026-12-05)
- Branch `develop`; M0, M1.2–M1.7, M2.1–M2.6, M2.12 gemergt; volle Suite siehe `.local/verify-<HEAD>`. `main` = v0.1.
- **Läuft:** nichts. PAUSE nach Bericht 4 (Nutzervorgabe 06.12.2026) bis Freigabe des neuen Plans. M2.7 auf `feature/M2.7-jobs` (Worktree `.local/worktrees/M2.7`, Commits db22ee7/1f999dc) wartet auf Review; Codex-Limit bis 10.12.2026 12:43 (E60).
- **Nächster Schritt:** Nach Planfreigabe und verfügbarem Codex: M2.7-Review (Prompt aus M2.6-review-1 ableiten; Session 01a24922 hat keinen Abschlussbericht → Red/Green aus Commit-Reihenfolge prüfen lassen), Merge; dann M2.8 API, M2.9 IR-Registry, M2.10 Testlisten-Import mit Speichermessung (Speicherstrategie laut Nutzerentscheidung), M2.11 Datenansicht.
- **Wartet auf Nutzer:**
  - Entscheidung Speicherstrategie (Bericht 4) und Freigabe des neuen Plans. Ollama-PC nicht erreichbar. Ollama-PC erledigt (E50, M1.5/M1.6 gelaufen). SEC-Adresse in `.env` hinterlegt (E39); SEC-Live erst nach W0.2+W0.4.
- **Ollama-PC:** Windows mit Ollama-App, läuft nur bei angemeldetem Nutzer; 05.12.2026 erreichbar geprüft (0.40.13, 13 Modelle, kein Embedding-Modell). 05.12.2026 vom Nutzer anderweitig genutzt: vor M1.5/M1.6-Live-Läufen Nutzer um Bereitstellung und Freigabe bitten. Embedding-Modelle bge-m3, qwen3-embedding:0.6b, embeddinggemma nach Nutzerfreigabe geladen.
- **SEC:** Adresse in `.env` (`SEC_CONTACT_EMAIL`, E32/E39); nie in Git/Berichten/Logs, nie ausgeben. Leak-Prüfung nur mit `grep -c -F "$V"` (Wert aus .env, nie echo).
- Offene Worktrees/Branches: M2.7 (`feature/M2.7-jobs`); Restordner W0.2/W0.4 möglich; Restordner `.local/worktrees/W0.2` (gesperrte Sandbox-Dateien, BEREINIGUNG).
- Lokal (nicht in Git): `.env` mit Ollama-Adresse und SEC-Kontakt; `.venv` (Python 3.13, Basiswerkzeuge); Entwurf `.local/berichte/vorgehen-entwurf.html`.

## Protokoll
- 2026-12-06 03:25 M2.7 Codex am Nutzungslimit abgebrochen (bis 10.12.); Stand gesichert, 651 grün; E60. Bericht 4 erstellt, danach Pause.
- 2026-12-06 03:15 M2.12 Review `01a2491d` FREIGABE, Merge; E59. M2.7 gestartet.
- 2026-12-06 03:00 M2.6 Review `01a2490d` FREIGABE (2 mittlere Punkte → M2.12), Merge 7a7e15a, volle Suite develop 592 grün; E58. M2.12 gestartet.
- 2026-12-06 00:45 M2.6 Echtdatenlauf → Fix (impl-3, QUALITY_VERSION 1.1.0); Review 1 brach am Codex-Nutzungslimit ab (bis 02:50, Session 01a24896 ohne Urteil) → frischer Review-Start 02:53 geplant. M2.7-Auftrag liegt bereit (`.local/prompts/M2.7-impl-1.md`).
- 2026-12-06 Nutzer: Merge v0.1 frei → `main` `8c53a62` Tag `v0.1` (E56); yfinance Tag 2 gelaufen (Wochenende, keine Änderung, E57); Speicher-Messung für Bericht 4.
- 2026-12-06 M2.5 Fix (Migration 0002 Beobachtungshistorie, Split-Brüche ≤ 1000), Review `01a24867` FREIGABE (nicht blockierend: yfinance-internes Logging), Merge; 522 Tests. M2.6 gestartet.
- 2026-12-05 M1.5 Lauf 1 (288 Läufe) und M1.6 Embeddings (nach Kontextfehler: Chunks > 2000 Zeichen geteilt) ausgewertet → E54/E55, D07/D08/D14; volle Suite 480 grün (`.local/verify-60f86b1`); Zwischenbericht 3 = Spike-Bericht. M2.5 Review `01a24859` KEINE FREIGABE → Fix läuft.
- 2026-12-05 M2.4 Codex `01a2481d` (+ Manager-Echtdatenbefunde AMZN/CAT), Review `01a24837` KEINE FREIGABE (GJ-Kennung 52/53 Wochen, Rumpfjahr, TTM) → Fix, Review `01a24847` FREIGABE, Merge `aec263e`; 480 Tests. Echtdaten: `var/spikes/sec/norm-v1c-20261205.md`. E52, E53. M2.5 gestartet.
- 2026-12-05 M2.3 Codex `01a24809`, Review `01a2481a` FREIGABE, Merge `06d2b92`; 410 Tests. E50 (Ollama frei), E51 (Sprachstrategie). M2.4 gestartet.
- 2026-12-05 M2.2 Codex `01a24791` (Limit-Unterbrechung, resume), Review `01a24800` KEINE FREIGABE (Prüfsumme CRLF) → Fix, Review `01a24806` FREIGABE, Merge `55d9534`; 362 Tests. E49. M2.3 gestartet.
- 2026-12-05 M2.1 Codex `01a24786`, Review `01a2478e` FREIGABE, Merge `e5a8dc4`; 314 Tests. M2.2 gestartet (E48).
- 2026-12-05 M1.4-Vergleich ausgewertet → E46 (HTML MarkItDown, PDF pypdf, PyMuPDF optional). W0.6 LIMIT-Fehlalarm behoben (Codex `01a2477e`, Review `01a24783` FREIGABE); Hook-Tests 41.
- 2026-12-05 M1.6 Codex `01a24768`, Review `01a24773` FREIGABE, Merge `4fe0c6b`; 258 Tests. Fragenset `var/spikes/rag/fragen-1.json` (9 Fragen DE/EN, 3× fehlt). BM25 offline: Recall@10 2/6 (nur EN-Fragen treffen, DE 0/3), Enthaltung über BM25-Score nicht trennbar; 551 Chunks, 3 Chunks >10k Zeichen (Tabellen) → Produktiv-Chunker braucht Tabellenbehandlung.
- 2026-12-05 M1.4 Codex `01a24751`, Review `01a2475c` FREIGABE, Merge `4f331fe`; 236 Tests. Prüfliste `var/spikes/ir/checks-1.json` (CAT-Phrasen aus pypdf-Ausgabe gewählt → mögliche Begünstigung pypdf).
- 2026-12-05 M1.5b Fix IncompleteRead (resume `01a2473e`), Review `01a24750` FREIGABE, Merge `56e9fc0`; 219 Tests. E45 (M1.4-Bibliotheken, PyMuPDF AGPL nur Spike). M1.4 gestartet.
- 2026-12-05 M1.5 Codex `01a2473e`, Review `01a24749` FREIGABE (Befund IncompleteRead → M1.5b), Merge `2a694c5`; 196 Tests. Benchmark `spikes/ollama/tasks/sec-v1.json` (6 Aufgaben, Gold vom Manager). Ollama-PC beim Nutzer angefragt.
- 2026-12-05 M1.2 Codex `01a24733`, Review `01a2473c` FREIGABE (Restrisiko: CLI Exit 0 nach 3×403 – Manager prüft Ausgaben selbst), Merge `3903437`; 153 Tests. Erster SEC-Livelauf gestartet (E39).
- 2026-12-05 M1.3 Codex `01a24721`, Review `01a24730` FREIGABE, Merge `813aeca`; 134 Tests (mit/ohne TEMP). E43: pre-commit nur Secret-Sperre. Zwischenbericht 1 an Nutzer (Firefox).
- 2026-12-05 W0.5 Review 2 `01a2471b` FREIGABE (Restrisiko E42), Merge `2fcc4b2`; 114 Tests + 40 Hook-Tests grün außerhalb Sandbox; pre-commit installiert. Zwischenbericht 1 erstellt (`.local/berichte/zwischenbericht-01.html`).
- 2026-12-05 W0.5 Review 1 `01a2470d` KEINE FREIGABE (stdout-Leak über Werkzeugausgaben); 7 Auftragspunkte bestätigt behoben. Nebenbefund Werkzeug: codex-run.sh meldet „LIMIT“, wenn das Protokoll Testtext mit „usage limit“ enthält → später enger fassen.
- 2026-12-05 W0.4 Codex `01a246f8`, Review `01a246fe` FREIGABE mit 4 Restrisiken; Merge `5baccb4`. Nach Merge auf develop 59/60 (Test hängt von Sandbox ab) → W0.5. Leak-Scan mit echter `.env`: Git-Historie 0, `.local/reviews|prompts|berichte` 0; Gegenprobe `.local/claude-handoffs` 1 Fund (erwartete Chat-Zusammenfassung), Wert nicht ausgegeben.
- 2026-12-05 W0.2 Codex `01a246f1` (Commits Manager), Review `01a246f5` FREIGABE mit 2 Restrisiken (Exception-Kette/`model_validate*` können Kontakt in `.errors()` zeigen) → in W0.4 behoben; Merge `736427c`; check.sh 21/21, Coverage 100 %.
- 2026-12-05 W0.1 impl+fix Codex `01a246e4` (Commits durch Manager, E40), Review `01a246ee` FREIGABE, Merge `a745454`; Hook-Tests 40/40 auf develop.
- 2026-12-05 Ollama-Bestand live gelesen (nur lesend), Kandidaten je Aufgabe in PLAN (E33); SEC-Konfiguration auf `SEC_APP_NAME`/`SEC_CONTACT_EMAIL` umgestellt (E32).
- 2026-12-05 W0.0: Dokumente und Workflow gesichtet, Vorgehen als HTML vorgelegt, Nutzerfreigabe mit Anpassungen (E21–E29) und Manager-Entscheidungen (E30, E31) in 08. 14 neu gefasst; 07, 13, README, CHANGELOG (0.5.0) angepasst; PLAN, STATUS, BEREINIGUNG, `.env.example` angelegt; Workflow nach `docs/workflow/`, Skripte nach `tools/workflow/`. Initialer Commit auf `main`, Branch `develop`.
