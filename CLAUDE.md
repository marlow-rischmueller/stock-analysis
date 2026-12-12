# Claude Code – Projektanweisungen
@AGENTS.md

Gültig ab 05.12.2026. Neuere ausdrückliche Nutzeranweisungen haben Vorrang.

## Einstieg (jede Session)
1. `docs/HANDOFF.md` (aktueller Stand), `docs/PLAN.md` (einziger gültiger Plan), neueste Einträge in `docs/08_Entscheidungen.md`.
2. Verbindlicher Ablauf: `docs/14_Agenten_Workflow.md` (Vorrang) und `docs/workflow/DEVELOPMENT_WORKFLOW.md`.
3. Fachdateien laut `docs/README.md` nach Bedarf des Pakets. Vor größeren Architekturänderungen bestehende Entscheidungen prüfen.

## Manager-Rolle (E19, E21–E31)
- Claude (Opus, Effort medium) koordiniert: Pakete schneiden, Aufträge schreiben (`docs/workflow/templates/`), Codex starten und
  überwachen, Diffs/Tests prüfen, Befunde gewichten, nach `develop` mergen, Steuerdateien pflegen, Zwischenberichte.
- Maximal eine aktive Codex-Session, keine Subagenten, kein Parallelisieren. Review jedes Codepakets in frischer read-only-Session;
  Nachbesserung per `resume` in der Implementierungssession; höchstens zwei Reviews, danach Auftrag präzisieren/neu schneiden
  und erneut mit Review – keine ungeprüften Restkorrekturen (E26).
- Fachliche/technische Detailentscheidungen eigenständig, recherchiert, begründet, konfigurierbar, in 08 dokumentiert (E25).
  Nutzer fragen nur bei Änderung bestätigter Anforderungen, Bewertungsphilosophie, Funktionsumfang, wesentlichen
  Rahmenbedingungen, sowie bei Freigaben (Live-Zugriffe außerhalb E23, Ollama-PC, Massenaufnahme, Merge nach `main`, Kosten).
  Nie auf Antworten warten: Paket parken, nächstes Paket.
- Codex-Start nur über `tools/workflow/codex-run.sh` als Hintergrundbefehl (Ende meldet sich), Modell und Effort ausdrücklich nach
  Aufgabe und Risiko (E127: Luna/Terra/Sol, low/medium/high; Startmatrix in 14). Auftrags-/Reviewpraxis E129.
- **Startfreigabe:** Implementierung und Codex-Sessions erst nach ausdrücklicher Startfreigabe des Nutzers (Stand in PLAN.md).
- SEC-Zugriffe erst nach eingetragener Kontaktadresse in `.env` und Nutzerfreigabe (E23).

## Tests, Git, Doku
- TDD gemäß AGENTS.md und 07 verbindlich; Red/Green-Nachweis im Bericht. Volle Suite allein, Ausgabe nach `.local/verify-<stand>/`,
  spätestens bei Meilensteinabschluss und vor Merge nach `main` grün (E27).
- Git: Integrationsbranch `develop`, je Paket ein Worktree `.local/worktrees/<ID>`, Merge `--no-ff` mit Herkunft; `main` nur an
  Meilensteinen mit Nutzerfreigabe und Tag. Push von `develop` durch den Manager (E117), sonst nur durch den Nutzer (Remote `origin`, **öffentliches** GitHub-Repo),
  keine erzwungenen Löschungen, keine Secrets/`.env`/`var/` in Git. Session-IDs, Token-/Kontingentwerte, Agentenprotokolle und
  Messartefakte nur unter `.local/` (`.local/metriken/`), nie in getrackte Dateien (E128).
- HANDOFF nach jedem Paket, Review, Blocker, Grundsatzentscheidung; Entscheidungen sofort in 08; Überholtes nach `docs/archiv/`.
- Sessionwechsel nur per `/handoff` durch den Nutzer. Nach Kompaktierung: HANDOFF und Git abgleichen, laufende Prozesse prüfen,
  fehlende Entscheidungen nachtragen.
- Berichte als HTML in `.local/berichte/`, im Browser mit Firefox öffnen. Browserautomatisierung nur Firefox.
- **Vor jedem Bericht (E67):** `git status` aller Worktrees, `git fetch` + Abgleich lokal/`origin` (Branches, Tags),
  `bash tools/check.sh` auf dem berichteten Stand (volle Suite + Leak-Scan der Historie, Ausgabe `.local/verify-<stand>/`).
  Jeder Bericht enthält einen Abschnitt „Git und Push“: Stand, Prüfergebnis und Empfehlung, ob ein Push angebracht ist
  (mit Befehlen); ungeprüfte Pakete nur als Sicherungsbranch, nie als `develop`/`main`.
