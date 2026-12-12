Paket <ID> – <Titel>. Klasse <KRITISCH|normal> (<warum>). Deutsch. Keine Hardware, kein Push/Merge, keine neuen
Abhängigkeiten, nichts aus dem Netz. <Projektverbote>. Einfachste tragfähige Lösung, Tests zuerst, kleine Commits.
Worktree: dieser (Branch `<branch>`, Basis `<integrationsbranch>`).
Verbindlich: `<spezifikation>` Abschnitt <n>; Muster/Vorbild: `<datei>`.
Ziel: <2–6 Sätze, konkret, mit Einstiegspunkten (Datei:Funktion)>.
Erwartungswerte/Fixtures (unabhängig festgelegt): <Referenzwerte, Quelle, Fixture-Pfad>.
Fachliche Details (E25): anerkannte Methoden/Parameter selbst wählen, begründen, konfigurierbar machen, im Bericht mit Quelle nennen.
Invarianten: <was gelten muss / sich nicht ändern darf>.
Nicht im Umfang: <Abgrenzung>.
Abnahme (prüfbar, E129): <nummerierte Kriterien, jedes mit Test oder Messung belegbar>.
Fallstricke / verworfene Ansätze: <bekannte Fehlerbilder früherer Schnitte mit Grund; was NICHT erneut versucht wird>.
Abbruch: <wann anhalten und melden statt weiterbauen, z. B. Umfang wächst über das Ziel hinaus, Kriterium nicht erfüllbar>.
Zusätzlich (eigener Commit, mit Test): <Restpunkt aus Review des Vorgängerpakets, falls vorhanden>.
Tests (<Shell>): `<TEMP setzen>` (KEIN --basetemp); <gezielte Testdateien>; <UI-/Browserdateien seriell, Firefox>.
Nur die gezielten Tests ausführen, keine volle Suite (die läuft beim Manager, C10). Normale Tests ohne Netzwerk; Live-Tests nur mit Marker `live` (nicht ausführen).
Nicht committen (E40); Worktree-Änderungen liegen lassen.
Bericht ≤ 12 Zeilen: Commit-Aufteilung (Dateien + Nachricht, Tests zuerst), Red/Green-Nachweis (Befehl + Kurzausgabe), Testzahlen, Abweichungen, gewählte Parameter mit Quelle, offene Punkte.
