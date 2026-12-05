# <PROJEKT> – Regeln für Codex

Verbindliche Projektregeln: `CLAUDE.md` und `docs/DECISIONS.md`. Plan: `docs/PLAN.md`.

- Claude leitet als Manager. Bearbeite genau den übergebenen Auftrag (Tests, Implementierung oder Review) im genannten Worktree.
- Eine implementierende Session gibt ihre Änderung nie selbst frei. Reviews: nur lesen, nichts ändern oder committen.
- Einfachster tragfähiger Ansatz zuerst, Tests zuerst, kleine Commits mit sprechender Nachricht.
- Tests nie abschwächen (kein Lockern, kein xfail, keine ignorierten Prüfungen), um eine Freigabe zu erreichen.
- Kein Push, kein Merge, keine neuen Abhängigkeiten ohne Auftrag, keine Netzwerkzugriffe, keine Hardware.
- Nicht ändern: `docs/PLAN.md`, `docs/HANDOFF.md`, `docs/DECISIONS.md`, `docs/STATUS.md` (nur der Manager).
- Geschützte Daten nie ändern/löschen: <Liste>.
- Testtemp: den im Auftrag genannten `TEMP`/`TMP` verwenden, kein eigenes `--basetemp`.
- Browser: nur Firefox; nie Edge/Chrome/Chromium starten (Windows-Kontosperre). Eine Instanz je Testsitzung.
- Bericht kurz (Umfang laut Auftrag): Commits, Testzahlen, Abweichungen, offene Punkte.
