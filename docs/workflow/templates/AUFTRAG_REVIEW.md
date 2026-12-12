Unabhängiges Review (du hast den Code nicht geschrieben), Deutsch. NUR lesen und gezielte Tests; nichts ändern/committen.
Paket <ID> <Titel> (<KRITISCH: Grund>). Diff: `git diff <integrationsbranch>...<branch>`. Vorgaben: `<auftrag>`, `<spezifikation>`.
[Nur Runde 2:] REVIEW 2 nach Fixrunde (Commits <a..b>). Runde 1 bemängelte: <Befunde>. Prüfe zuerst deren Behebung und ob die
Korrektur neue Fehler bringt; danach die übrigen Punkte.
Prüfe vorrangig: (1) <realistisches Fehlerbild 1> (2) <…> (3) <…> (4) keine Regression in <Nachbarbereich>.
Prüfe immer: TDD-Nachweis (Test-Commits vor Implementierung, Erwartungswerte unabhängig), keine abgeschwächten Tests, fehlend ≠ 0,
keine erfundenen Daten, Quellen-/Zeitmetadaten, keine Logik/DB/Ollama im UI, kein Netzwerk in normalen Tests.
[K-Pakete, E129:] Eigenen unabhängigen Referenz-/Orakelprüfer schreiben (nur temporär, außerhalb des Repos bzw. im Testtemp)
und gegen die Implementierung laufen lassen; gezielte Mutationsstichprobe an einer Kopie (nie im Worktree), Ergebnis in Zahlen.
Fallstricke früherer Schnitte: <Liste>; Nicht-Ziele (nicht bemängeln): <Liste>.
Je Befund: Eintrittswahrscheinlichkeit (realistisch/selten/konstruiert) + Folge. Blockierend: realistischer Eintritt ODER schwere
Folge für Finanzzahlen, Datenintegrität, Sicherheit, Stichtagstreue/Reproduzierbarkeit (auch wenn selten), sowie jede selbst
eingeführte Regression oder fehlender Test zu einem Abnahmekriterium. Übrige Punkte als Restrisiko/Backlog mit Begründung.
Tests (<Shell>): `<TEMP setzen>` (KEIN --basetemp); neue/geänderte Nicht-Browser-Tests, <Vertragstests>. Keine Browsertests.
Ausgabe ≤ 12 Zeilen: Urteil (FREIGABE / KEINE FREIGABE), Befunde Datei:Zeile + Schwere, Testzahlen.
