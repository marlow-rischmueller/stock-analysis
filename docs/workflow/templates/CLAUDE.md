# Arbeitsregeln für Claude Code – <PROJEKT>

Gültig ab <DATUM>. Neuere ausdrückliche Nutzeranweisungen haben Vorrang. Workflow: `DEVELOPMENT_WORKFLOW.md`.

## Einstieg
- Plan: `docs/PLAN.md` (einziger gültiger Plan). Laufende Arbeit: `docs/HANDOFF.md`. Entscheidungen: `docs/DECISIONS.md`.
- Anforderungen: <PFAD>. Architektur: <PFAD>.

## Produkt  [PROJEKT]
<Ein Absatz: was, für wen, Zielsystem, Hauptkomponenten.>

## Leitplanken  [PROJEKT]
- <z. B. offline, keine Cloud, keine Telemetrie>
- Keine ungefragten größeren Abhängigkeiten oder Lizenzbindungen.
- Geschützte Daten (nie ändern/löschen): <Liste>.
- Keine Secrets/Datenbanken/Maschinenkonfiguration in Git.
- Hardware-/Gerätetests nur nach Bereitschaftsmeldung des Nutzers.
- Messwerte nur mit Messung und Datenreferenz; Status NOT_RUN / SIMULIERT / REPLAY / AKTUELLE_HARDWARE / HISTORISCH_BERICHTET.

## Arbeitsweise
- Manager (Claude) plant, delegiert, prüft, integriert, dokumentiert, entscheidet technisch; fragt nur bei Hardwareaktion,
  neuer Produktentscheidung, irreversibler Aktion oder fehlender Genehmigung. Nie auf Antworten warten.
- Codex implementiert und reviewt; Review immer in frischer Session; nur der Manager startet Reviews.
- Eine Codex-Session gleichzeitig, höchstens zwei Reviews je Paket, danach Manager-Diff/Umfang reduzieren.
- Codex-Standard: <MODELL>, Effort medium; high nur begründet.
- Prüfaufwand nach Risiko: kritisch (<Bereiche>) → Tests zuerst + unabhängiges Review; normal → Tests + Manager-Diff; Doku → Manager.
- Einfachster tragfähiger Ansatz zuerst. Tests nie abschwächen. Nach zwei erfolglosen Nachbesserungen Ansatz prüfen.
- Ressourcenintensive Tests seriell; volle Suite allein: <Grenzen>.

## Git
- Integrationsbranch `<BRANCH>`; Pakete in `.local/worktrees/<paket>` auf kurzlebigen Branches.
- Kein Push, kein Merge nach `main`, keine erzwungenen Löschungen, keine History-Rewrites.
- Merges `--no-ff` mit Herkunft (Codex-/Review-Session); danach Worktree/Branch entfernen, in `docs/BEREINIGUNG.md` notieren.

## Dokumentation
- Entscheidungen sofort in `DECISIONS.md`; Handoff nach jedem wichtigen Schritt; Überholtes ins Archiv.
- Sessionwechsel nur auf Nutzerbefehl. Nach Kontextkomprimierung: Handoff abgleichen, laufende Prozesse prüfen, Entscheidungen nachtragen.

## Tests  [PROJEKT]
- <Befehl Unit-Tests>
- <Befehl UI-/Browser-Tests> (Browser: Firefox, eine Instanz je Lauf)
- <Befehl volle Suite> (allein, Ausgabe nach `.local/verify-<stand>/`)
