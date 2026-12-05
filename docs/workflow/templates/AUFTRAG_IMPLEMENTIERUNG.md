Paket <ID> – <Titel>. Klasse <KRITISCH|normal> (<warum>). Deutsch. Keine Hardware, kein Push/Merge, keine neuen
Abhängigkeiten, nichts aus dem Netz. <Projektverbote>. Einfachste tragfähige Lösung, Tests zuerst, kleine Commits.
Worktree: dieser (Branch `<branch>`, Basis `<integrationsbranch>`).
Verbindlich: `<spezifikation>` Abschnitt <n>; Muster/Vorbild: `<datei>`.
Ziel: <2–6 Sätze, konkret, mit Einstiegspunkten (Datei:Funktion)>.
Erwartungswerte/Fixtures (unabhängig festgelegt): <Referenzwerte, Quelle, Fixture-Pfad>.
Fachliche Details (E25): anerkannte Methoden/Parameter selbst wählen, begründen, konfigurierbar machen, im Bericht mit Quelle nennen.
Invarianten: <was gelten muss / sich nicht ändern darf>.
Nicht im Umfang: <Abgrenzung>.
Zusätzlich (eigener Commit, mit Test): <Restpunkt aus Review des Vorgängerpakets, falls vorhanden>.
Tests (<Shell>): `<TEMP setzen>` (KEIN --basetemp); <gezielte Testdateien>; <UI-/Browserdateien seriell, Firefox>.
Normale Tests ohne Netzwerk; Live-Tests nur mit Marker `live` (nicht ausführen).
Nicht committen (E40); Worktree-Änderungen liegen lassen.
Bericht ≤ 12 Zeilen: Commit-Aufteilung (Dateien + Nachricht, Tests zuerst), Red/Green-Nachweis (Befehl + Kurzausgabe), Testzahlen, Abweichungen, gewählte Parameter mit Quelle, offene Punkte.
