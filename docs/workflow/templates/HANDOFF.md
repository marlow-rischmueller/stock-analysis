# Übergabe

Nur der Manager ändert diese Datei. Abschnitt „Aktueller Stand“ wird ÜBERSCHRIEBEN, nicht ergänzt (≤ 40 Zeilen).
Protokoll unten höchstens ~7 Tage; Älteres nach `docs/archiv/HANDOFF-<von>-bis-<bis>.md`.

## Aktueller Stand (<DATUM UHRZEIT>)
- Integrationsbranch `<BRANCH>` @ `<commit>`; letzte volle Suite: `<stand>` → <bestanden>/<skip>/<rot> (`.local/verify-<stand>/`).
- **Läuft:** <Paket> – Codex `<session-id>` (Auftrag `.local/prompts/<x>.md`, Protokoll `.local/reviews/<x>.log`), Worktree `.local/worktrees/<p>`.
- **Nächster Schritt:** <konkret>.
- **Wartet auf Nutzer:** <Entscheidung/Test, mit Datei>.
- **Blocker/Limits:** <z. B. Codex-Limit bis HH:MM>.
- Offene Worktrees/Branches: <Liste mit Grund>.

## Protokoll
- <DATUM> <Paket> impl `<session>` (`a..b`; Tests). Review `<session>` FREIGABE/KEINE (<Kernbefund>). Merge `<commit>`.
