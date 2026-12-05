# Übergabe

Nur der Manager ändert diese Datei. Abschnitt „Aktueller Stand“ wird ÜBERSCHRIEBEN, nicht ergänzt (≤ 40 Zeilen).
Protokoll unten höchstens ~7 Tage; Älteres nach `docs/archiv/HANDOFF-<von>-bis-<bis>.md`.

## Aktueller Stand (2026-12-05)
- Branch `develop` (abgezweigt vom initialen Commit auf `main`). Noch kein Code; volle Suite: NOT_RUN.
- **Läuft:** nichts (keine Codex-Session, keine Hintergrundaufgaben).
- **Nächster Schritt:** nach Startfreigabe W0.1 (Hook-Anpassung) und W0.2 (Projektgerüst), dann W0.3 Codex-Praxistest; danach M1.1/M1.3/M1.4 (IR-PDFs).
- **Wartet auf Nutzer:**
  1. Startfreigabe für Implementierung und Codex-Sessions (ausdrücklich, noch nicht erteilt).
  2. SEC-Kontaktadresse in lokaler `.env` (`SEC_USER_AGENT`) + Freigabe → erst dann M1.2 / SEC-Zugriffe (E23).
- **Ollama-PC:** Windows mit Ollama-App, läuft nur bei angemeldetem Nutzer; am 05.12.2026 bereit gemeldet. Vor M1.5 kurz nachfragen bzw. Erreichbarkeit prüfen, da Bereitschaft nicht dauerhaft gilt.
- **Blocker/Limits:** keine.
- Offene Worktrees/Branches: keine.
- Lokal (nicht in Git): `.env` mit Ollama-Adresse und SEC-Platzhalter; Entwurf `.local/berichte/vorgehen-entwurf.html`.

## Protokoll
- 2026-12-05 W0.0: Dokumente und Workflow gesichtet, Vorgehen als HTML vorgelegt, Nutzerfreigabe mit Anpassungen (E21–E29) und Manager-Entscheidungen (E30, E31) in 08. 14 neu gefasst; 07, 13, README, CHANGELOG (0.5.0) angepasst; PLAN, STATUS, BEREINIGUNG, `.env.example` angelegt; Workflow nach `docs/workflow/`, Skripte nach `tools/workflow/`. Initialer Commit auf `main`, Branch `develop`.
