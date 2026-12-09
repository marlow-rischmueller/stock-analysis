# Übergabe

Nur der Manager ändert diese Datei. Abschnitt „Aktueller Stand“ wird ÜBERSCHRIEBEN, nicht ergänzt (≤ 40 Zeilen).
Protokoll unten höchstens ~7 Tage; Älteres nach `docs/archiv/HANDOFF-<von>-bis-<bis>.md`.

## FENSTER E79 (08.12.2026 12:19 bis längstens 09.12.2026 00:00, Claude-Subagenten statt Codex)
- 12:19 Start. Abgleich: develop 67e401d sauber; `feature/M2.18a-url-secrets` a8fcd7a ungemergt (M2.18a 2 Reviews ohne Freigabe; M2.18a2 Review 1 ohne Freigabe, fix-1 ungeprüft). Einmalige Push-Freigabe E77 verfallen (nicht genutzt).
- ca. 12:25 Review 2 M2.18a2 FREIGABE → Merge e648987 (E81); volle Suite develop 22b9d28: 1123 grün. ca. 12:28 M2.14b2a Implementierung gestartet (Subagent, Worktree `.local/worktrees/M2.14b2a`).
- ca. 12:30 **Blocker M2.8:** Installation `fastapi==0.165.2 uvicorn==0.56.0 httpx==0.29.0` in `.venv` vom Berechtigungssystem abgelehnt → Nutzer muss installieren (`! .venv/Scripts/python.exe -m pip install "fastapi==0.165.2" "uvicorn==0.56.0" "httpx==0.29.0"`) oder Regel freigeben. M2.8 geparkt, Weiterarbeit M2.18b/c, M2.14b2b, M2.15.
- 12:3x–13:0x M2.14b2a: Impl., Review 1 KEINE FREIGABE, fix-1, Review 2 KEINE FREIGABE → geparkt (Tag `sicherung/M2.14b2a-nach-review-2`), Grundsatz E83 (Art/Stichtag am CompanyLink), neu geschnitten. M2.14b2c Implementierung läuft (Worktree `.local/worktrees/M2.14b2c`); danach M2.14b2a2, M2.18b (Migration 0008), M2.18c, M2.15a.
- M2.14b2c: Impl., Review 1 KEINE FREIGABE (B1 hoch: Fortbestand nur am Abschnitt geprüft), fix-1 (Tag `sicherung/M2.14b2c-vor-review-2`), Review 2 läuft.
- M2.14b2c Review 2 KEINE FREIGABE (N1 hoch) → geparkt (Tag `sicherung/M2.14b2c-nach-review-2`), Positivregel E84; M2.14b2d Implementierung läuft (Worktree `.local/worktrees/M2.14b2d`).
- M2.14b2d: Review 1 KEINE (B1/B2 aus Auftragstext → E85), fix-1, Review 2 FREIGABE → Merge 375f119 (E87), Suite 1187 grün. Nächstes: M2.14b2a2.
- M2.14b2a2 Review 1 FREIGABE → Merge fcb3e25 (E89), Suite 1264 grün. M2.18b gestartet.
- 14:4x Nutzer E90: Installation freigegeben → fastapi/uvicorn/httpx installiert, gepinnt (pyproject, tools/requirements-lock.txt); M2.8 entblockt. F16 Pflicht vor Automatisierung (M2.14b2e).
- M2.18b: Impl. + Nachtrag (Version 1.2, retire ab valid_to) committet b1d2586, E91; Review 1 ca. 15:xx gestartet, durch Nutzungslimit bis 17:10 unterbrochen, 17:11 fortgesetzt (Worktree sauber).
- M2.18b Review 1 KEINE FREIGABE (B1 mittel retroactive-Kennzeichen, B2 niedrig valid_to) → E92, fix-1 läuft.
- M2.18b fix-1, Review 2 FREIGABE → Merge f6413ff (E93), Suite 1288 grün; F17. Nächstes M2.18c (+F17).
- M2.18c Impl. 733097f (E94); Review 1 KEINE FREIGABE (B1 Steuerzeichen, B2 localhost/interne Namen) → E95, fix-1 läuft.
- M2.18c fix-1, Review 2 FREIGABE → Merge a4ff296 (E96), Suite 1435 grün; F18. 18:3x M2.14b2e (F16) gestartet.
- ca. 18:50 M2.14b2e-Implementierung durch **Wochenlimit** abgebrochen (Stand im Worktree uncommittet, Fortsetzung per Resume). Fenster E79 damit faktisch beendet.

## FENSTER E97 (08.12.2026 ca. 19:50 bis 10.12.2026 07:00, Abschluss ab 06:00)
- 19:55 Abgleich: develop ae1853e sauber, Suite 1435 grün (`.local/verify-ae1853e`), origin/develop f1a7374 (93 Commits zurück), main = origin/main 8c53a62 (v0.1). Freigabe E97, Nutzungsmaßnahmen E98. Zwischenbericht 06.
- ca. 20:15 Zwischenbericht 06 (`.local/berichte/zwischenbericht-06.html`, Firefox): Push develop empfohlen (Nutzer), kein main-Merge. M2.14b2e fortgesetzt (Opus, nur gezielte Tests); M2.15a parallel gestartet (Opus, Worktree `.local/worktrees/M2.15a`, eigenes Modul `src/research/shares/`, disjunkt).
- ca. 20:2x drei parallele Subagenten (E97, disjunkte Worktrees): M2.15a Impl. (Opus), M2.14b2e Review 1 (paket-reviewer, Opus; Impl. d7d84b9, Worktree-Suite 1617 grün), M2.8 Impl. (paket-implementierer, Sonnet).
- ca. 20:4x M2.15a Impl. fertig (040dfb1), M2.8 Impl. Sonnet fertig (9a58d6b; 93 Tsd. Token/5 min vs. Opus-Impl. 108–229 Tsd.); Reviews M2.14b2e, M2.8, M2.15a laufen parallel (paket-reviewer, Opus). F19.
- ca. 21:0x Review 1 M2.15a KEINE FREIGABE (B1 hoch Teilsumme bei übersprungenem Klassenfakt; B2/B3 niedrig), Review 1 M2.14b2e KEINE FREIGABE (HOCH: Selektor-Escapes, implizite body/tbody, popover/Shadow DOM, noscript, CSS-Nesting/color-scheme, Geometrie; MSFT −5 % Hängeeinzug). fix-1 beide per Resume (Opus) laufen; M2.8 Review 1 läuft. Suite M2.15a-Worktree 1496 grün.
- M2.8 Review 1 KEINE FREIGABE (B1 mittel /facts ohne as_of = ganze Historie; B2 schwache Fixtures, 15/28 Mutationen überleben; B3 UTC-Tag). fix-1 (Sonnet, Resume) läuft. Drei fix-1 parallel.
- ca. 20:30 M2.8 Review 2 FREIGABE → Merge 709c2c7 (E100), Suite 1503 grün; F20. M2.15a Review 2 KEINE FREIGABE → geparkt (Tag), Neuschnitt M2.15a2 (E101, Opus) läuft. M2.14b2e fix-1 läuft.
- ca. 20:40 M2.14b2b Impl. gestartet (Opus, Worktree `.local/worktrees/M2.14b2b`); aktiv: M2.14b2e fix-1, M2.15a2, M2.14b2b (3).
- ca. 20:5x M2.14b2e fix-1 committet (bda1268 Tests, 189ec9c Impl., Version 1.1.0; Abweichung: overflow-Box nur bei geschätzter Überschreitung, sonst Workiva-Seiten gelöscht); Review 2 (letztes, E26) läuft.
- ca. 21:0x M2.15a2 Impl. committet (1c5fd0a Tests, cb9b3bd Impl.; TR4+TR5, Namensraum-Stack, mapping_mismatch); Review 1 läuft. Aktiv: M2.14b2e R2, M2.15a2 R1, M2.14b2b Impl.
- **ca. 21:1x Nutzungslimit erreicht:** Manager hat alle drei Subagenten gestoppt. M2.14b2e Review 2 und M2.15a2 Review 1 abgebrochen ohne Ergebnis → neu starten (Aufträge `.local/prompts/M2.14b2e-review-2.md`, `M2.15a2-review-1.md`); Worktrees vor Start auf Reviewer-Reste prüfen (git status/diff leer, tmp/r* löschen). M2.14b2b Implementierung abgebrochen, Teilstand uncommittet im Worktree `.local/worktrees/M2.14b2b` (ungeprüft) → per Resume fortsetzen oder neu starten (Auftrag `.local/prompts/M2.14b2b-impl-1.md`). develop sauber (M2.8 gemergt, Suite 1503 grün).
- 09.12. 00:51 nach Limit-Reset fortgesetzt: M2.14b2e Review 2 und M2.15a2 Review 1 frisch gestartet (Reste entfernt), M2.14b2b per Resume fortgesetzt.
- ca. 00:5x M2.14b2b Impl. committet (a543b96 Tests, 0f5c04c Impl.; E102, F21), Review 1 läuft. Aktiv: M2.14b2e R2, M2.15a2 R1, M2.14b2b R1.
- ca. 01:00 M2.15a2 Review 1 FREIGABE → Merge e19e052, Suite 1593 grün (E103, F22). M2.14b2e Review 2 KEINE FREIGABE → geparkt (Tag), Neuschnitt M2.14b2e2 „geschlossene Welt“ (Opus) läuft. M2.14b2b fix-1 committet (4a26027/466e9c0), Review 2 läuft.
- ca. 01:1x M2.14b2b Review 2 FREIGABE → Merge 8475808 (E104, F23), Suite läuft. M2.15b geteilt; M2.15b1 (Opus, Migration 0008, Worktree `.local/worktrees/M2.15b1`) läuft. Aktiv: M2.14b2e2 Impl., M2.15b1 Impl.
- ca. 01:3x Zwischenbericht 07 (Firefox; Push develop empfohlen, 17 Commits vor origin 23da61a). M2.15b1 Impl. committet (5fb6bf5 Tests, 5db8fa1 Impl.; Migration 0008, SHARES_VERSION 1.1.0), Review 1 läuft. Aktiv: M2.14b2e2 Impl., M2.15b1 R1.
- ca. 01:5x M2.15b1 Review 1 KEINE FREIGABE (B1 Neuvalidierung ungetestet; H1 Filing-Datum), fix-1 committet (e909c3c/400e1ef), Review 2 (letztes) läuft. M2.14b2e2 Impl. läuft. Kein drittes Paket: F21 braucht Migration 0009 erst nach Merge 0008 (keine parallelen Migrationen).
- ca. 02:0x M2.15b1 Review 2 FREIGABE → Merge 99a9ea6 (E105), Suite läuft. M2.14b2f (F21 Migration 0009 + F23, Opus, Worktree `.local/worktrees/M2.14b2f`) gestartet. Aktiv: M2.14b2e2 Impl., M2.14b2f Impl.
- ca. 02:3x Suite develop 99a9ea6: 1674 grün. M2.14b2e2 Impl. committet (fd0160c Tests, e54ff40 Impl.; Sichtbarkeit 2.0.0 Positivliste; Korpus −1,22 %, MSFT −11 % wegen display:flex → bewusst verborgen, F24), Review 1 läuft. Aktiv: M2.14b2e2 R1, M2.14b2f Impl.
- ca. 02:4x M2.14b2f Impl. committet (3090128 Tests, e145811 Impl.; Migration 0009 recorded_at, as_of-Lesen, lookback_risk, F23), Review 1 läuft. Aktiv: M2.14b2e2 R1, M2.14b2f R1.
- **09.12. nachts: unerwarteter PC-Neustart** – Session, M2.14b2e2 R1 und M2.14b2f R1 ohne Ergebnis abgebrochen; Code vollständig committet, kein Verlust.
- 13:4x Wiederaufnahme (E106): Abgleich sauber, Suite develop dbf04dc 1674 grün (`.local/verify-dbf04dc`; 1. Lauf von Windows-Anwendungssteuerung blockiert). Modell-/Effort-Strategie `docs/workflow/modellstrategie-e97.md`. Aktiv: M2.14b2e2 R1 (Opus/high), M2.14b2f R1 (Opus/medium), Haiku-Metriksammlung. Nächstes: Ergebnisse → Merge/fix; dann M2.15b2 (nach b2e2), F20/M2.11 (Sonnet), M2.10.
- ca. 13:5x Zwischenbericht 08 + Agentenbericht (Firefox). Streamlit 1.68.0 installiert (E107), M2.11 geteilt (M2.11a/M2.19/M2.11b). M2.11a Impl. läuft (Sonnet/medium, Worktree `.local/worktrees/M2.11a`). Aktiv (3): M2.14b2e2 R1, M2.14b2f R1, M2.11a Impl. Bei Abbruch: Reviews/Impl. neu starten (Aufträge `.local/prompts/`), Worktree vorher auf Reste prüfen.
- ca. 13:5x M2.11a Impl. committet (43b5c73 Tests, 51b2483 Impl.; Sonnet, 78 Tsd., 84 UI-Tests), Review 1 läuft (Sonnet/high). Aktiv: M2.14b2e2 R1, M2.14b2f R1, M2.11a R1.
- ca. 14:xx M2.14b2f Review 1 FREIGABE → Merge 66fa3ba (E108, F25), Suite 1693 grün; tzdata gepinnt. M2.14b2e2 Review 1 KEINE FREIGABE (E109) → fix-1 Opus/high (neue Sitzung) läuft. M2.11a Review 1 (Sonnet/high) KEINE FREIGABE (3 mittel) → fix-1 per Resume läuft. M2.19 (Opus/medium, Worktree `.local/worktrees/M2.19`) startet.
- ca. 14:xx M2.11a fix-1 (Resume, Sonnet, 96 Tsd.) committet b9455bb/a9e7ccc, Tag `sicherung/M2.11a-vor-review-2`, Review 2 (letztes) Opus/medium läuft. M2.19 Impl. läuft (Basis 6a8ebfa). Aktiv: b2e2 fix-1, M2.19 Impl., M2.11a R2.
- ca. 14:xx M2.11a Review 2 KEINE FREIGABE (nur Importgrenzen-Test, relative Importe) → geparkt, Neuschnitt M2.11a2 (E110) per Resume Sonnet läuft auf demselben Branch.
- ca. 14:xx M2.11a2 Review 1 FREIGABE → Merge 44b6b01 (E111, F26), Suite 1812 grün. Aktiv: M2.14b2e2 fix-1 (Opus/high), M2.19 Impl. (Opus/medium). Danach: b2e2 Review 2 (letztes), M2.19 Review, M2.15b2 (nach b2e2), M2.11b.
- ca. 14:xx M2.19 Impl. committet (62d2755 Tests, 1c32de4 Impl.; Opus/medium, 219 Tsd., 14 min; API 1.1.0), Review 1 Opus/medium läuft. Aktiv: M2.14b2e2 fix-1, M2.19 R1. M2.11b wartet auf M2.19-Merge (Vertrag).
- 14:25 (Systemzeit, MEZ) Korrektur: Zeitangaben 09.12. nachmittags waren geschätzt und zu spät angesetzt; alle Ereignisse seit Wiederaufnahme lagen zwischen 13:43 und 14:25. Ab jetzt Zeiten aus `Get-Date`.
- 14:3x M2.15b2 (ohne F19 → M2.15b3) Impl. Opus/medium gestartet, Basis 01ab8ca. Aktiv (3): M2.14b2e2 fix-1, M2.19 R1, M2.15b2 Impl.
- 14:36 M2.19 Review 1 KEINE FREIGABE (E112, Identität ohne Erfassungszeit in Familien-/CIK-Auswahl), fix-1 per Resume läuft. Aktiv: b2e2 fix-1, M2.19 fix-1, M2.15b2 Impl.
- ca. 14:4x **5-Stunden-Limit**: alle drei Agenten (b2e2 fix-1, M2.19 fix-1, M2.15b2 Impl.) abgebrochen, Teilstände uncommittet in den Worktrees; Sicherung `.local/sicherung/*-wip-20261209-1831.*`. 18:31 Reset, alle drei per Resume fortgesetzt.
- Nutzerwunsch (18:3x): nächster Zwischenbericht mit Tabelle „Aufgabe → tatsächlich genutzter Agent (Modell/Effort) → Ergebnis“ und Änderungen am Auswahlprozess.
- 18:4x M2.15b2 Impl. fertig, committet f175ad0 (Tests)/1ff7ef2 (Impl.); Review 1 (Opus/medium, Auftrag geschrieben) startet, sobald nur noch ≤1 Opus-Agent läuft (Regel Opus-Parallelität ≤2).
- 18:5x M2.14b2e2 fix-1 fertig (Opus/high, 244 Tsd.), committet 5153d82/8956ccf, Tag `sicherung/M2.14b2e2-vor-review-2`; Korpus −0,62 %, 0 unklar, XOM −11,8 % (Kontrastregel, Pflichtauszug sichtbar). Review 2 (letztes, Opus/high) startet. M2.15b2-Review wartet (Opus ≤2).
- 18:5x M2.19 fix-1 fertig (Opus/medium, 258 Tsd., 9 min; Orakel 0/350), committet 3411c46/005ab9a, Tag `sicherung/M2.19-vor-review-2`. Gestartet: Review 2 b2e2 (Opus/high) und Review 2 M2.19 (Opus/high, letztes). M2.15b2 Review 1 wartet (Opus ≤2).
- 19:1x M2.14b2e2 Review 2 KEINE FREIGABE → geparkt (E113), Neuschnitt M2.14b2e3 (Auftrag geschrieben, Worktree `.local/worktrees/M2.14b2e3`), startet nach M2.19 R2 (Opus ≤2). Jetzt gestartet: M2.15b2 Review 1 (Opus/medium).
- 18:56 M2.19 R2 FREIGABE → Merge 9e68659 (E114, F28); Suite läuft (`.local/verify-9e68659`). Gestartet: M2.14b2e3 Impl. (Opus/high), M2.11b Impl. (Sonnet/medium, Worktree `.local/worktrees/M2.11b`). Läuft: M2.15b2 R1 (Opus/medium).
- 19:0x M2.15b2 R1 KEINE FREIGABE (E115), Tag `sicherung/M2.15b2-vor-fix-1`, fix-1 per Resume (Opus/medium). Aktiv: b2e3 Impl. (Opus/high), M2.15b2 fix-1 (Opus/medium), M2.11b Impl. (Sonnet/medium), Suite 9e68659.
- 19:1x Suite 9e68659 grün (1877). Zwischenbericht 09 (Agenteneinsatz-Tabelle, Änderungen Auswahlprozess) in Firefox geöffnet. M2.15b2 fix-1 fertig (225 Tsd. kum.), committet e369322/5330283, Tag `sicherung/M2.15b2-vor-review-2`, Review 2 (letztes, Opus/high) läuft. Aktiv: b2e3 Impl. (Opus/high), M2.15b2 R2 (Opus/high), M2.11b Impl. (Sonnet/medium).
- 19:2x M2.11b Impl. fertig (Sonnet/medium, 100 Tsd., 7,7 min, 6/6 Mutationen), committet ffa0842/e2505ad; Review 1 (Opus/medium, Auftrag geschrieben) startet bei freiem Opus-Platz.
- 19:3x M2.15b2 R2 KEINE FREIGABE → geparkt (E116, Positivregel), Neuschnitt M2.15b2b (Worktree `.local/worktrees/M2.15b2b`, Auftrag geschrieben) startet bei freiem Opus-Platz. Gestartet: M2.11b R1 (Opus/medium). Aktiv: b2e3 Impl., M2.11b R1. Nutzerwunsch: Berichte immer mit Legende aller Abkürzungen (Bericht 09 ergänzt).
- 19:4x Nutzer E117: develop-Push durch Manager erlaubt (sinnvolle Zeitpunkte); main-Merge weiter freigabepflichtig, Vorschlag v0.2.0-alpha.1 nach M2.11b. Push develop → 9718505. README-Statushinweis „in Entwicklung“.
- ca. 20:3x erneut 5-h-Limit (b2e3 Impl., M2.11b R1 abgebrochen); 23:31 Reset, b2e3-Teilstand gesichert (`.local/sicherung/M2.14b2e3-wip-*`), beide per Resume fortgesetzt. Nutzer E118: einmaliger main-Merge v0.2.0-alpha.1 nach M2.11b-Merge + Suite; Feature-Branches dürfen gepusht werden, beim Aufräumen auch remote löschen.
- 23:3x M2.11b R1 KEINE FREIGABE (Importgrenze Aliase, recorded_unknown-Text irreführend; 2 Muss, klein), Tag `sicherung/M2.11b-vor-fix-1`, fix-1 per Resume (Sonnet/medium). Remote-Branch feature/M2.7-jobs gelöscht (in develop enthalten, E118). M2.15b2b Neuschnitt gestartet (Opus/high). Aktiv: b2e3 (Opus/high), M2.15b2b (Opus/high), M2.11b fix-1 (Sonnet).
- 23:5x M2.11b fix-1 fertig (Sonnet, 122 Tsd. kum., 4,7 min; 333 passed), committet 0aae4ec/08be0df, Tag `sicherung/M2.11b-vor-review-2`; Review 2 (letztes, Opus/high, Auftrag geschrieben) startet beim ersten freien Opus-Platz – Vorrang vor allem anderen (Pfad zu main-Merge alpha).
- 23:4x M2.14b2e3 Impl. fertig (Opus/high, 155 Tsd.; 714 passed, Korpus unverändert 0 unklar), committet fb6d01a/5be6606, Tag `sicherung/M2.14b2e3-vor-review`; Review 1 (Opus/high, Auftrag geschrieben) wartet auf Opus-Platz. Gestartet: M2.11b R2 (Opus/high). Aktiv: M2.15b2b Impl., M2.11b R2.
- 23:4x M2.15b2b Impl. fertig (Opus/high, 142 Tsd., 9 min; 480 passed, 16/16 Mutationen), committet 8d25cdb/35e172e, Tag `sicherung/M2.15b2b-vor-review`; Review 1 (Opus/high, Auftrag geschrieben) wartet. Gestartet: M2.14b2e3 R1 (Opus/high). Aktiv: M2.11b R2, M2.14b2e3 R1.
- 23:5x M2.11b R2 FREIGABE → Merge 5cc53b5 (E119, F29); Suite 1980 grün inkl. Historien-Leak-Scan (`.local/verify-5cc53b5`). **main-Merge 02c8445 + Tag `v0.2.0-alpha.1`** (E118), gepusht mit develop. Remote aufgeräumt: nur develop, main, Tags v0.1 und v0.2.0-alpha.1 (alter Remote-Tag sicherung/M2.7-vor-review gelöscht; Sicherungstags bleiben lokal). Aktiv: M2.14b2e3 R1, M2.15b2b R1 (beide Opus/high).
- 23:5x M2.15b2b R1 und M2.14b2e3 R1 KEINE FREIGABE (E120); Tags `sicherung/M2.15b2b-vor-fix-1`, `sicherung/M2.14b2e3-vor-fix-1`; beide fix-1 per Resume (Opus/high) laufen. Danach je R2 (letztes, Opus/high); bei Scheitern parken (E26) und im Abschlussbericht als offen führen.
- 00:0x M2.15b2b fix-1 fertig (Opus/high, 170 Tsd. kum.; 494 passed, 12/12 Mutationen), committet 27b50fc/99bc341, Tag `sicherung/M2.15b2b-vor-review-2`; Review 2 (letztes, Opus/high) läuft. Aktiv: M2.14b2e3 fix-1, M2.15b2b R2.
- Ursprünglich als Nächstes: Review 2 M2.18a2 (Subagent, `.local/prompts/M2.18a2-review-2.md`) → bei FREIGABE Merge, sonst parken und neu schneiden (E26) → M2.18b → M2.18c → M2.14b2 → M2.8 → M2.15 → M2.11 (M2.10 braucht Live-Import durch Manager).
- Abschluss ab 23:30, Pause 00:00.

## ABBRUCH 07.12.2026 23:0x (Nutzungslimit erreicht, Fenster E68/E77)
- Entwicklung pausiert (E65). Kein Subagent aktiv (Review 2 M2.18a2 abgebrochen, ohne Ergebnis).
- `feature/M2.18a-url-secrets` (Worktree `.local/worktrees/M2.18a`, sauber) = M2.18a (2 Reviews ohne Freigabe) + M2.18a2 (Review 1 ohne Freigabe, fix-1 a8fcd7a ungeprüft); Tags `sicherung/M2.18a-nach-review-2`, `sicherung/M2.18a2-vor-review-2`. NICHT gemergt.
- Offen: Review 2 M2.18a2 (Auftrag `.local/prompts/M2.18a2-review-2.md`), volle Suite auf develop, Abschlussdoku (STATUS/CHANGELOG/README), Push (einmalige Freigabe E77 nicht ausgeübt – Voraussetzungen volle Suite/Leak-Scan nicht abgeschlossen), Zwischenbericht 06.
- develop 4586236 + dieser Commit enthält nur Doku seit 5f81494 (Suite dort 749 grün).

## Aktueller Stand (2026-12-07, PAUSE nach Ausnahmefenster E68)
- **PAUSE (E65 gilt wieder):** Ausnahmefenster E68 (07.12.2026 ab 20:25, längstens 23:00) beendet. Keine Codex-Sessions, Subagenten, Implementierungen oder produktiven Änderungen; auch nach Codex-Limit-Reset (10.12.2026 12:43) nur nach erneuter ausdrücklicher Startfreigabe. Danach wieder Codex als Implementierer/Reviewer (E19).
- **Kennzeichnung E68:** Durch **Claude-Subagenten statt Codex** implementiert und/oder geprüft: M2.7 (nur Review; Impl. Codex 01a24922), M2.13, M2.16, M2.17, M2.14a, M2.9, M2.14b1 (Impl. + Review), M2.18 (Impl. + 2 Reviews, nicht freigegeben). Belege: `.local/prompts/<ID>-*.md`, `.local/reviews/<ID>-*.out` (je Datei Kopfzeile „Claude-Subagent statt Codex, E68“), Commit-/Merge-Nachrichten.
- Branch `develop`: Code-Stand nach Merges M2.7 de59b00, M2.13 d737d25, M2.16 223ce8a, M2.17 3ddcc18, M2.14a 77fe66b, M2.9 1a43c08, M2.14b1 af0fced; volle Suite siehe STATUS (`.local/verify-<stand>`). `main` = v0.1 (`8c53a62`).
- **Geparkt:** M2.18 (`feature/M2.18-ir-followup`, Tag `sicherung/M2.18-nach-review-2`) – 2 Reviews ohne Freigabe (E26/E76); neu schneiden (Secret-Query-Erkennung eigenes Paket; Stichtag/URL-Härtung separat; Zeitpunkte E76).
- **Nächste Schritte nach Freigabe:** M2.18 neu schneiden → M2.14b2 (SEC-Ableitung formerNames/8-K12B, Anwendung auf Faktenreihen, XOM; Restbefunde E75) → M2.8 (API; Massenaufnahme-Aktion, Job-/IR-Status) → M2.15 → M2.10 → M2.11 → Abschluss v0.2.
- **Bekannte Fehler/Einschränkungen:** PLAN F1–F12 (u. a. F1 Retry-Kette Folgejob, F12 10-Q/A-Datum).
- **Migrationen:** 0001–0006 auf develop (0003/0004 Jobs, 0005 Identität, 0006 IR).
- **Git/Remote (E67):** Push durch Nutzer; Empfehlung im Zwischenbericht 5 (`.local/berichte/zwischenbericht-05.html`).
- **Wartet auf Nutzer:** erneute Startfreigabe; Push; Ollama-PC derzeit nicht erreichbar.
- **SEC:** Adresse nur in `.env` (E32/E39); nie in Git/Berichten/Logs. Leak-Prüfung nur mit `grep -c -F "$V"`.
- Offene Worktrees: `.local/worktrees/M2.18` (geparkt), `.local/worktrees/main`; erledigte Paket-Worktrees (M2.7, M2.13, M2.16, M2.17, M2.14a, M2.9, M2.14b1) können entfernt werden (BEREINIGUNG). Gesperrter Ordner `tmp/pytest-of-Darts` im M2.7-Worktree (Codex-Sandbox, WinError 5).
- Lokal (nicht in Git): `.env`, `.venv` (Python 3.13), Berichte `.local/berichte/`.

## Protokoll
- 2026-12-07 20:25–22:xx Ausnahmefenster E68 (Claude-Subagenten statt Codex): M2.7 Review FREIGABE → Merge (E69, Nachtrag M2.16); M2.13 Impl./Review FREIGABE → Merge (E70); M2.16 (E71); M2.17 (E72); M2.14 geteilt, M2.14a (E73); M2.9 (E74); M2.14b1 (E75); M2.18 2× KEINE FREIGABE → geparkt (E76). Zwischenbericht 5, danach PAUSE.
- 2026-12-06 17:20 Nutzerantwort Bericht 4 umgesetzt (E61–E66): PLAN/08/06/09/11/README/CHANGELOG/STATUS aktualisiert, Referenzrepo gesichtet (15), M2.7 gesichert (Tag, volle Suite), Übergabebericht. Danach PAUSE bis Startfreigabe.
- 2026-12-06 03:25 M2.7 Codex am Nutzungslimit abgebrochen (bis 10.12.); Stand gesichert, 651 grün; E60. Bericht 4 erstellt, danach Pause.
- 2026-12-06 03:15 M2.12 Review `01a2491d` FREIGABE, Merge; E59. M2.7 gestartet.
- 2026-12-06 03:00 M2.6 Review `01a2490d` FREIGABE (2 mittlere Punkte → M2.12), Merge 7a7e15a, volle Suite develop 592 grün; E58. M2.12 gestartet.
- 2026-12-06 00:45 M2.6 Echtdatenlauf → Fix (impl-3, QUALITY_VERSION 1.1.0); Review 1 brach am Codex-Nutzungslimit ab (bis 02:50, Session 01a24896 ohne Urteil) → frischer Review-Start 02:53 geplant. M2.7-Auftrag liegt bereit (`.local/prompts/M2.7-impl-1.md`).
- 2026-12-06 Nutzer: Merge v0.1 frei → `main` `8c53a62` Tag `v0.1` (E56); yfinance Tag 2 gelaufen (Wochenende, keine Änderung, E57); Speicher-Messung für Bericht 4.
- 2026-12-06 M2.5 Fix (Migration 0002 Beobachtungshistorie, Split-Brüche ≤ 1000), Review `01a24867` FREIGABE (nicht blockierend: yfinance-internes Logging), Merge; 522 Tests. M2.6 gestartet.
- 2026-12-05 M1.5 Lauf 1 (288 Läufe) und M1.6 Embeddings (nach Kontextfehler: Chunks > 2000 Zeichen geteilt) ausgewertet → E54/E55, D07/D08/D14; volle Suite 480 grün (`.local/verify-60f86b1`); Zwischenbericht 3 = Spike-Bericht. M2.5 Review `01a24859` KEINE FREIGABE → Fix läuft.
- 2026-12-05 M2.4 Codex `01a2481d` (+ Manager-Echtdatenbefunde AMZN/CAT), Review `01a24837` KEINE FREIGABE (GJ-Kennung 52/53 Wochen, Rumpfjahr, TTM) → Fix, Review `01a24847` FREIGABE, Merge `aec263e`; 480 Tests. Echtdaten: `var/spikes/sec/norm-v1c-20261205.md`. E52, E53. M2.5 gestartet.
- 2026-12-05 M2.3 Codex `01a24809`, Review `01a2481a` FREIGABE, Merge `06d2b92`; 410 Tests. E50 (Ollama frei), E51 (Sprachstrategie). M2.4 gestartet.
- 2026-12-05 M2.2 Codex `01a24791` (Limit-Unterbrechung, resume), Review `01a24800` KEINE FREIGABE (Prüfsumme CRLF) → Fix, Review `01a24806` FREIGABE, Merge `55d9534`; 362 Tests. E49. M2.3 gestartet.
- 2026-12-05 M2.1 Codex `01a24786`, Review `01a2478e` FREIGABE, Merge `e5a8dc4`; 314 Tests. M2.2 gestartet (E48).
- 2026-12-05 M1.4-Vergleich ausgewertet → E46 (HTML MarkItDown, PDF pypdf, PyMuPDF optional). W0.6 LIMIT-Fehlalarm behoben (Codex `01a2477e`, Review `01a24783` FREIGABE); Hook-Tests 41.
- 2026-12-05 M1.6 Codex `01a24768`, Review `01a24773` FREIGABE, Merge `4fe0c6b`; 258 Tests. Fragenset `var/spikes/rag/fragen-1.json` (9 Fragen DE/EN, 3× fehlt). BM25 offline: Recall@10 2/6 (nur EN-Fragen treffen, DE 0/3), Enthaltung über BM25-Score nicht trennbar; 551 Chunks, 3 Chunks >10k Zeichen (Tabellen) → Produktiv-Chunker braucht Tabellenbehandlung.
- 2026-12-05 M1.4 Codex `01a24751`, Review `01a2475c` FREIGABE, Merge `4f331fe`; 236 Tests. Prüfliste `var/spikes/ir/checks-1.json` (CAT-Phrasen aus pypdf-Ausgabe gewählt → mögliche Begünstigung pypdf).
- 2026-12-05 M1.5b Fix IncompleteRead (resume `01a2473e`), Review `01a24750` FREIGABE, Merge `56e9fc0`; 219 Tests. E45 (M1.4-Bibliotheken, PyMuPDF AGPL nur Spike). M1.4 gestartet.
- 2026-12-05 M1.5 Codex `01a2473e`, Review `01a24749` FREIGABE (Befund IncompleteRead → M1.5b), Merge `2a694c5`; 196 Tests. Benchmark `spikes/ollama/tasks/sec-v1.json` (6 Aufgaben, Gold vom Manager). Ollama-PC beim Nutzer angefragt.
- 2026-12-05 M1.2 Codex `01a24733`, Review `01a2473c` FREIGABE (Restrisiko: CLI Exit 0 nach 3×403 – Manager prüft Ausgaben selbst), Merge `3903437`; 153 Tests. Erster SEC-Livelauf gestartet (E39).
- 2026-12-05 M1.3 Codex `01a24721`, Review `01a24730` FREIGABE, Merge `813aeca`; 134 Tests (mit/ohne TEMP). E43: pre-commit nur Secret-Sperre. Zwischenbericht 1 an Nutzer (Firefox).
- 2026-12-05 W0.5 Review 2 `01a2471b` FREIGABE (Restrisiko E42), Merge `2fcc4b2`; 114 Tests + 40 Hook-Tests grün außerhalb Sandbox; pre-commit installiert. Zwischenbericht 1 erstellt (`.local/berichte/zwischenbericht-01.html`).
- 2026-12-05 W0.5 Review 1 `01a2470d` KEINE FREIGABE (stdout-Leak über Werkzeugausgaben); 7 Auftragspunkte bestätigt behoben. Nebenbefund Werkzeug: codex-run.sh meldet „LIMIT“, wenn das Protokoll Testtext mit „usage limit“ enthält → später enger fassen.
- 2026-12-05 W0.4 Codex `01a246f8`, Review `01a246fe` FREIGABE mit 4 Restrisiken; Merge `5baccb4`. Nach Merge auf develop 59/60 (Test hängt von Sandbox ab) → W0.5. Leak-Scan mit echter `.env`: Git-Historie 0, `.local/reviews|prompts|berichte` 0; Gegenprobe `.local/claude-handoffs` 1 Fund (erwartete Chat-Zusammenfassung), Wert nicht ausgegeben.
- 2026-12-05 W0.2 Codex `01a246f1` (Commits Manager), Review `01a246f5` FREIGABE mit 2 Restrisiken (Exception-Kette/`model_validate*` können Kontakt in `.errors()` zeigen) → in W0.4 behoben; Merge `736427c`; check.sh 21/21, Coverage 100 %.
- 2026-12-05 W0.1 impl+fix Codex `01a246e4` (Commits durch Manager, E40), Review `01a246ee` FREIGABE, Merge `a745454`; Hook-Tests 40/40 auf develop.
- 2026-12-05 Ollama-Bestand live gelesen (nur lesend), Kandidaten je Aufgabe in PLAN (E33); SEC-Konfiguration auf `SEC_APP_NAME`/`SEC_CONTACT_EMAIL` umgestellt (E32).
- 2026-12-05 W0.0: Dokumente und Workflow gesichtet, Vorgehen als HTML vorgelegt, Nutzerfreigabe mit Anpassungen (E21–E29) und Manager-Entscheidungen (E30, E31) in 08. 14 neu gefasst; 07, 13, README, CHANGELOG (0.5.0) angepasst; PLAN, STATUS, BEREINIGUNG, `.env.example` angelegt; Workflow nach `docs/workflow/`, Skripte nach `tools/workflow/`. Initialer Commit auf `main`, Branch `develop`.
