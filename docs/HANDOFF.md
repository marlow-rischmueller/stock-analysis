# Übergabe

Nur der Manager ändert diese Datei. Abschnitt „Aktueller Stand“ wird ÜBERSCHRIEBEN, nicht ergänzt (≤ 40 Zeilen).
Protokoll unten höchstens ~7 Tage; Älteres nach `docs/archiv/HANDOFF-<von>-bis-<bis>.md`.

## Aktueller Stand (2026-12-05)
- Branch `develop` (abgezweigt vom initialen Commit auf `main`). Noch kein Code; volle Suite: NOT_RUN.
- **Läuft:** M1.4 Livelauf Konvertierung (`var/spikes/docs/run-*`; danach `python -m spikes.docs.compare var/spikes/docs/ --out var/spikes/docs/vergleich-1.md --checks var/spikes/ir/checks-1.json`).
- **Nächster Schritt:** M1.5b Review → Merge; Ollama-Livelauf sobald Nutzer PC freigibt (`python -m spikes.ollama.run --base-url <aus .env> --models … --tasks spikes/ollama/tasks/sec-v1.json --repeat 3 --think both --out var/spikes/ollama/lauf-1`); parallel M1.4 MarkItDown (SEC-HTML in `var/spikes/sec/lauf-1/*/filings`, gzip), M1.6 RAG-Harness; yfinance Tag 2/3 an Folgetagen.
- **Wartet auf Nutzer:**
  - Bereitstellung + Freigabe Ollama-PC für M1.5-Livelauf (angefragt 05.12.2026). SEC-Adresse in `.env` hinterlegt (E39); SEC-Live erst nach W0.2+W0.4.
- **Ollama-PC:** Windows mit Ollama-App, läuft nur bei angemeldetem Nutzer; 05.12.2026 erreichbar geprüft (0.40.13, 13 Modelle, kein Embedding-Modell). 05.12.2026 vom Nutzer anderweitig genutzt: vor M1.5/M1.6-Live-Läufen Nutzer um Bereitstellung und Freigabe bitten. Embedding-Modelle bge-m3, qwen3-embedding:0.6b, embeddinggemma nach Nutzerfreigabe geladen.
- **SEC:** Adresse in `.env` (`SEC_CONTACT_EMAIL`, E32/E39); nie in Git/Berichten/Logs, nie ausgeben. Leak-Prüfung nur mit `grep -c -F "$V"` (Wert aus .env, nie echo).
- **Blocker/Limits:** keine.
- Offene Worktrees/Branches: keine aktiven; Restordner W0.2/W0.4 möglich; Restordner `.local/worktrees/W0.2` (gesperrte Sandbox-Dateien, BEREINIGUNG).
- Lokal (nicht in Git): `.env` mit Ollama-Adresse und SEC-Kontakt; `.venv` (Python 3.13, Basiswerkzeuge); Entwurf `.local/berichte/vorgehen-entwurf.html`.

## Protokoll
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
