# Anweisungen für Codex und andere Coding-Agenten
Lies `docs/README.md` und die Fachdateien unter `docs/`. Implementiere nur das beauftragte Paket aus `docs/PLAN.md`. Bestätigte Anforderungen in 08 haben Vorrang. Offene Entscheidungen explizit kennzeichnen; keine ungefragten kostenpflichtigen APIs, Cloud-KI, öffentliche Ports oder Handelsfunktionen. Keine Zugangsdaten committen. Nutze Provider-Interfaces, typisierte Datenverträge und versionierte Berechnungen. Offizielle Quellen für Finanzzahlen bevorzugen; Quellen-/Zeitmetadaten erhalten. Fehlende Daten nicht erfinden. Rohdaten und KI-Belege unverändert nachvollziehbar halten. Schreibe Tests mit Fixtures; Live-Tests getrennt und opt-in. Kein echtes Netzwerk oder Produktionsdaten voraussetzen; Konfiguration über Platzhalter (`.env.example`). Keine Quellenbeschränkungen umgehen.

## TDD und Architektur (verbindlich)
Red–Green–Refactor: zuerst fachlich unabhängige Tests/Fixtures mit erwarteten Ergebnissen erstellen, erwarteten Fehlschlag nachweisen, minimal implementieren, refactoren und Tests erneut ausführen. Erwartungswerte nie aus der eigenen Implementierung ableiten. Bei Bugs zuerst Regressionstest. Keine Testabschwächung (kein Lockern, kein xfail, kein Löschen). UI ist austauschbarer Client; keine Geschäftslogik, DB- oder Ollama-Zugriffe in UI. Backend unabhängig testbar. Keine Monte-Carlo-Implementierung. Siehe E01–E08, 10 und 11.

## Fachliche Detailentscheidungen (E25)
Anerkannte Finanzformeln, Methoden, vorläufige Standardparameter und Schwellenwerte dürfen gewählt werden, wenn sie begründet, getestet, konfigurierbar und mit Quelle dokumentiert sind (im Bericht benennen; der Manager trägt sie in 08 ein). Keine Änderung bestätigter Anforderungen, der Bewertungsphilosophie oder des Funktionsumfangs.

## Rolle im Workflow (E19, 14)
- Claude ist Manager. Bearbeite genau den übergebenen Auftrag (Implementierung oder Review) im genannten Worktree.
- Implementierung gibt sich nie selbst frei. Review: nur lesen und gezielte Tests, nichts ändern oder committen.
- Einfachster tragfähiger Ansatz zuerst, Tests zuerst, kleine Commits mit sprechender Nachricht (Paket-ID).
- Kein Push, kein Merge, keine neuen Abhängigkeiten außer im Auftrag genannten, keine Netzwerkzugriffe, keine Hardware.
- Commits: In der Windows-Sandbox nicht möglich (E40). Nicht committen versuchen; im Bericht eine Commit-Aufteilung angeben (Dateien + Nachricht, Tests vor Implementierung). Der Manager committet.
- Nicht ändern: `docs/PLAN.md`, `docs/HANDOFF.md`, `docs/STATUS.md`, `docs/BEREINIGUNG.md`, `docs/08_Entscheidungen.md`, `CLAUDE.md`, `AGENTS.md` (nur der Manager).
- Nie ändern/löschen: `var/` (Rohdaten, Datenbank), `.env`. `.env` nie lesen, ausgeben oder in Tests verwenden; Tests nutzen Platzhalterwerte.
- `SEC_CONTACT_EMAIL` und daraus gebildete User-Agents nie loggen, in Berichte, Fehlermeldungen, Rohdaten-Metadaten oder Fixtures schreiben (E32); Konfiguration maskiert sie.
- Testtemp: den im Auftrag genannten `TEMP`/`TMP` verwenden, kein eigenes `--basetemp`.
- Browser: nur Firefox; nie Edge/Chrome/Chromium starten (Windows-Kontosperre). Eine Instanz je Testsitzung.
- Bericht kurz laut Auftrag: Commits, Red/Green-Nachweis (Befehl + Kurzausgabe), Testzahlen, Abweichungen, gewählte Parameter mit Quelle, offene Punkte.

## E09–E31
13 und 14 sind verbindlich. Keine S&P-500-Massenaufnahme ohne Nutzerfreigabe, keine automatischen Zusatzdokumente/KI außerhalb Testliste, kein Abruf bei beendeter App. Keine parallelen Codex-Sessions oder Subagenten. yfinance-Spike vor Analystenmodul.
