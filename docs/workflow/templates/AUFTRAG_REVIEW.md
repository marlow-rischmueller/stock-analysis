Unabhängiges Review (du hast den Code nicht geschrieben), Deutsch. NUR lesen und gezielte Tests; nichts ändern/committen.
Paket <ID> <Titel> (<KRITISCH: Grund>). Diff: `git diff <integrationsbranch>...<branch>`. Vorgaben: `<auftrag>`, `<spezifikation>`.
[Nur Runde 2:] REVIEW 2 nach Fixrunde (Commits <a..b>). Runde 1 bemängelte: <Befunde>. Prüfe zuerst deren Behebung und ob die
Korrektur neue Fehler bringt; danach die übrigen Punkte.
Prüfe vorrangig: (1) <realistisches Fehlerbild 1> (2) <…> (3) <…> (4) keine Regression in <Nachbarbereich>.
Prüfe immer: TDD-Nachweis (Test-Commits vor Implementierung, Erwartungswerte unabhängig), keine abgeschwächten Tests, fehlend ≠ 0,
keine erfundenen Daten, Quellen-/Zeitmetadaten, keine Logik/DB/Ollama im UI, kein Netzwerk in normalen Tests.
Je Befund: Einstufung realistisch/selten + Folge. Nur realistische, schwere Befunde blockieren; Randfälle als Restrisiko.
Tests (<Shell>): `<TEMP setzen>` (KEIN --basetemp); neue/geänderte Nicht-Browser-Tests, <Vertragstests>. Keine Browsertests.
Ausgabe ≤ 12 Zeilen: Urteil (FREIGABE / KEINE FREIGABE), Befunde Datei:Zeile + Schwere, Testzahlen.
