(per `codex exec resume <impl-session-id>`)
Unabhängiges Review zu <ID>: keine Freigabe. [Der Manager hat gewichtet;] NUR diese Punkte beheben, minimal, Tests zuerst
(Befund vor dem Fix reproduzieren), eigene Commits:
1) <SCHWERE> <Datei:Zeile>: <Befund>. Lösung: <Grundregel/Invariante statt Einzelfall>.
2) <…>
Bitte EINFACH und robust lösen statt Einzelfälle zu flicken.
Restrisiko (nicht beheben, nur kurzer Code-Kommentar): <Punkte>.
Danach folgt eine weitere unabhängige Review (E26).
Tests wie zuvor (<TEMP>); <betroffene UI-Datei seriell>. Bericht ≤ 6 Zeilen.
