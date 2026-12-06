# Bereinigung

Entfernte Branches/Worktrees/Dateien und nicht löschbare Reste. Nur der Manager pflegt diese Datei.

| Datum | Objekt | Aktion | Bemerkung |
|---|---|---|---|
| 2026-12-05 | `docs/scripts/`, `docs/templates/`, `docs/DEVELOPMENT_WORKFLOW.md` | verschoben nach `tools/workflow/` bzw. `docs/workflow/` | E30, vor dem ersten Commit |

- `.local/worktrees/{W0.2,W0.4,W0.5,M1.2,M1.3,M1.5,M1.5b,M1.4,M1.6,W0.6,M2.1,M2.2,M2.3,M2.4,M2.5,M2.6,M2.12}`: Restordner nach Merge (von Codex-Sandbox gesperrte Dateien, `rm -rf` 05.12.2026 erfolglos); Branches gelöscht. Bei Gelegenheit manuell (z. B. nach Neustart) löschen, nicht erzwingen.
