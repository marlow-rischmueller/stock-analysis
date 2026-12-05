# Übergabe

Nur der Manager ändert diese Datei. Abschnitt „Aktueller Stand“ wird ÜBERSCHRIEBEN, nicht ergänzt (≤ 40 Zeilen).
Protokoll unten höchstens ~7 Tage; Älteres nach `docs/archiv/HANDOFF-<von>-bis-<bis>.md`.

## Aktueller Stand (2026-12-05)
- Branch `develop` (abgezweigt vom initialen Commit auf `main`). Noch kein Code; volle Suite: NOT_RUN.
- **Läuft:** W0.2 Review 1 (Auftrag `.local/prompts/W0.2-review-1.md`, Protokoll `.local/reviews/W0.2-review-1.log`); Impl-Session `01a246f1-6371-7393-b796-f8858fddee85`, Commits df00150/3ad45e1 durch Manager (E40), Worktree `.local/worktrees/W0.2`.
- **Nächster Schritt:** W0.2 Review auswerten → Merge; W0.4 Secret-Schutz; dann Zwischenbericht (Secret-Schutz erklären); dann M1.3/M1.4, Spike-Skripte M1.5 offline; Ollama-PC beim Nutzer anfragen, wenn Skripte fertig.
- **Wartet auf Nutzer:**
  - nichts Blockierendes. SEC-Adresse in `.env` hinterlegt (E39); SEC-Live erst nach W0.2+W0.4.
- **Ollama-PC:** Windows mit Ollama-App, läuft nur bei angemeldetem Nutzer; 05.12.2026 erreichbar geprüft (0.40.13, 13 Modelle, kein Embedding-Modell). 05.12.2026 vom Nutzer anderweitig genutzt: vor M1.5/M1.6-Live-Läufen Nutzer um Bereitstellung und Freigabe bitten. Embedding-Modelle bge-m3, qwen3-embedding:0.6b, embeddinggemma nach Nutzerfreigabe geladen.
- **SEC:** Adresse in `.env` (`SEC_CONTACT_EMAIL`, E32/E39); nie in Git/Berichten/Logs, nie ausgeben. Leak-Prüfung nur mit `grep -c -F "$V"` (Wert aus .env, nie echo).
- **Blocker/Limits:** keine.
- Offene Worktrees/Branches: W0.2 (`feature/W0.2-geruest`).
- Lokal (nicht in Git): `.env` mit Ollama-Adresse und SEC-Kontakt; `.venv` (Python 3.13, Basiswerkzeuge); Entwurf `.local/berichte/vorgehen-entwurf.html`.

## Protokoll
- 2026-12-05 W0.1 impl+fix Codex `01a246e4` (Commits durch Manager, E40), Review `01a246ee` FREIGABE, Merge `a745454`; Hook-Tests 40/40 auf develop.
- 2026-12-05 Ollama-Bestand live gelesen (nur lesend), Kandidaten je Aufgabe in PLAN (E33); SEC-Konfiguration auf `SEC_APP_NAME`/`SEC_CONTACT_EMAIL` umgestellt (E32).
- 2026-12-05 W0.0: Dokumente und Workflow gesichtet, Vorgehen als HTML vorgelegt, Nutzerfreigabe mit Anpassungen (E21–E29) und Manager-Entscheidungen (E30, E31) in 08. 14 neu gefasst; 07, 13, README, CHANGELOG (0.5.0) angepasst; PLAN, STATUS, BEREINIGUNG, `.env.example` angelegt; Workflow nach `docs/workflow/`, Skripte nach `tools/workflow/`. Initialer Commit auf `main`, Branch `develop`.
