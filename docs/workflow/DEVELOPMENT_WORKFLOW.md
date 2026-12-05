# DEVELOPMENT_WORKFLOW – Claude als Manager, Codex als Implementierer und Reviewer

Projektunabhängiger Entwicklungsworkflow, abgeleitet aus einem mehrwöchigen, real durchgeführten Projekt (rund 1.500 Commits,
140 Paket-Merges, über 300 Codex-Aufträge, viele Sessionwechsel und Kontextkomprimierungen). Er beschreibt, was sich
bewährt hat, und – ebenso wichtig – welche Fehler gemacht wurden und wie die Regeln daraus entstanden sind.

> **Projekt Aktienresearch:** Abweichungen und Ergänzungen stehen verbindlich in `docs/14_Agenten_Workflow.md` und haben Vorrang
> (u. a. Review für alle Codepakete, keine ungeprüften Restkorrekturen, 08 statt DECISIONS.md, Skripte unter `tools/workflow/`).

Kennzeichnung in diesem Dokument:

| Marke | Bedeutung |
|---|---|
| **[PFLICHT]** | Verbindliche Regel. Abweichung nur auf ausdrückliche Anweisung des Nutzers. |
| **[EMPFOHLEN]** | Bewährtes Vorgehen; begründete Abweichung ist zulässig und wird dokumentiert. |
| **[PROJEKT]** | Projektspezifisch festzulegen (Beispiele, keine Vorgabe). |

Bestandteile dieses Pakets:

```
DEVELOPMENT_WORKFLOW.md          dieses Dokument
templates/CLAUDE.md              Projektregeln für den Manager (Gerüst)
templates/AGENTS.md              Projektregeln für Codex (Gerüst)
templates/PLAN.md                Arbeitsplan mit Paketen und Status
templates/HANDOFF.md             Übergabedatei
templates/DECISIONS.md           Entscheidungsprotokoll
templates/AUFTRAG_IMPLEMENTIERUNG.md
templates/AUFTRAG_REVIEW.md
templates/AUFTRAG_NACHBESSERUNG.md
templates/ZWISCHENBERICHT.md
scripts/codex-run.sh             Codex starten / Review / fortsetzen, mit Protokoll und Session-ID
scripts/codex-status.sh          Ergebnis, Session-ID und Limitmeldung eines Laufs auswerten
scripts/wt-new.sh                Paket-Worktree anlegen (optional mit geteilten venv-Junctions)
scripts/wt-done.sh               Paket mergen und Worktree/Branch sicher entfernen
```

---

## 1. Grundprinzipien

1. **[PFLICHT] Getrennte Rollen.** Claude plant, delegiert, prüft, integriert, dokumentiert und entscheidet technisch.
   Codex implementiert und reviewt. Wer implementiert, gibt die eigene Änderung nie selbst frei.
2. **[PFLICHT] Einfachster tragfähiger Ansatz zuerst.** Zusatzmechanik nur mit Nachweis, dass der einfache Ansatz nicht
   reicht. Erfahrung: Mehrere Pakete wuchsen über viele Reviewrunden zu komplexen Lösungen, die später wieder
   vereinfacht werden mussten. „Unnötige Komplexität bringt uns nichts.“
3. **[PFLICHT] Prüfaufwand nach Risiko** (Abschnitt 8): Kritisches unabhängig reviewen, Normales per Tests und
   Manager-Diff, Doku nur durch den Manager.
4. **[PFLICHT] Alles Wichtige sofort aufschreiben** (Handoff, Entscheidungen). Limits, Abstürze und
   Kontextkomprimierung kommen immer ungelegen.
5. **[PFLICHT] Eigenständig weiterarbeiten.** Der Nutzer ist oft stundenlang abwesend. Ein Zwischenbericht ist keine
   Aufforderung, anzuhalten. Fragen nur in den Fällen aus Abschnitt 11.
6. **[PFLICHT] Ehrliche Zahlen.** Keine Messwerte ohne Messung; Status kennzeichnen (Abschnitt 9.5). Stichproben nie
   als vollständige Prüfung darstellen.

---

## 2. Rollen und Verantwortung

| Rolle | Aufgaben | Darf nicht |
|---|---|---|
| **Nutzer** | Ziele, Produktentscheidungen, Freigaben (Hardware, Löschungen, Netzwerk, Kosten), Abnahmetests | – |
| **Manager (Claude, z. B. Opus, mittlerer Effort)** | Plan pflegen, Pakete schneiden, Aufträge schreiben, Codex starten und überwachen, Ergebnisse prüfen (Diff, Tests), Review-Befunde gewichten, mergen, Doku und Berichte, technische Entscheidungen | Selbst großflächig implementieren, wenn Codex verfügbar ist; Tests abschwächen; eigenmächtig geschützte Aktionen |
| **Codex Implementierung** (eigene Session, eigener Worktree) | genau den Auftrag umsetzen, Tests zuerst, kleine Commits, Bericht | mergen, pushen, Doku-Steuerdateien ändern, sich selbst freigeben |
| **Codex Review** (frische Session, read-only) | Diff gegen Vorgaben prüfen, gezielte Tests, Befunde mit Schwere | Code ändern, committen |
| **Claude-Subagenten** | **[PROJEKT]** nur nach Nutzerentscheidung (z. B. wenn Codex dauerhaft gesperrt ist) | ohne Freigabe Codex ersetzen |

**[PFLICHT]** Nur der Manager ändert die Steuerdateien `PLAN.md`, `HANDOFF.md`, `DECISIONS.md` (und ggf. `STATUS.md`,
`TASKS.md`). Grund: Parallele Agenten überschreiben sich sonst gegenseitig.

**[EMPFOHLEN] Modellwahl:** Manager mit mittlerem Effort; Codex-Standard mittlerer Effort, hoher Effort nur begründet
(Zustandsmaschinen, Sicherheit, Datenintegrität, schwierige Ursachenanalysen). Keine Modellbenchmarks auf Projektkosten.

---

## 3. Steuerdateien und Projektstruktur

| Datei | Inhalt | Pflege |
|---|---|---|
| `CLAUDE.md` | Arbeitsregeln für den Manager (kurz, aktuell; Altfassungen ins Archiv) | Manager, bei Regeländerung |
| `AGENTS.md` | Regeln für Codex (Rolle, Verbote, Testbefehle) | Manager |
| `docs/PLAN.md` | **einziger gültiger Plan**: Pakete mit ID, Inhalt, Risikoklasse, Status, Merge-Commit | Manager, nach jedem Paket |
| `docs/HANDOFF.md` | laufender Stand für die Wiederaufnahme | Manager, nach jedem wichtigen Schritt |
| `docs/DECISIONS.md` | Entscheidungen mit Nummer, Datum, Grund, verworfenen Alternativen | Manager, sofort |
| `docs/STATUS.md` | gemessener Stand (Tests, Messwerte mit Datenreferenz) | Manager, nach Verifikation |
| `docs/BEREINIGUNG.md` | entfernte Branches/Worktrees/Dateien, nicht löschbare Reste | Manager |
| `docs/archiv/` | überholte Pläne, alte Handoff-Abschnitte, alte Regelfassungen | Manager |
| `.local/` (nicht in Git) | Aufträge, Protokolle, Berichte, Worktrees, Diagnosen | Manager und Agenten |

**[PFLICHT]** Überholtes wandert ins Archiv statt neben dem Aktuellen zu stehen. Zwei konkurrierende Pläne haben im
Projekt mehrfach zu falschen Annahmen geführt.

**[EMPFOHLEN] `.local/`-Struktur:**

```
.local/
  prompts/<paket>-impl-1.md, <paket>-review-1.md, <paket>-fix-1.md …
  reviews/<paket>-impl-1.log/.out, <paket>-review-1.log/.out …   (Protokoll + Schlussbericht von Codex)
  worktrees/<paket>/                                               (Paket-Worktrees)
  verify-<stand>/                                                  (Ausgaben voller Testläufe)
  berichte/                                                        (HTML-/MD-Zwischenberichte)
  claude-handoffs/                                                 (optionale Kontextsicherung, Abschnitt 7)
```

`.local/` gehört in `.gitignore`. Wiederverwendbare Werkzeuge gehören dagegen versioniert ins Repo.

---

## 4. Planung und Zerlegung in Arbeitspakete

**[PFLICHT]** Jedes Paket hat in `PLAN.md`: ID (z. B. `A1`, `F3.4`), Ziel in einem Satz, Risikoklasse (kritisch/normal/
Doku), Abhängigkeiten, Status (`offen` / `läuft` / `FERTIG <commit>` / `geparkt: <Grund>`).

**[EMPFOHLEN] Paketgröße:** Ein Paket ist so klein, dass Codex es in einer Session (typisch 10–40 min) umsetzen und ein
Reviewer den Diff in einer Runde überblicken kann. Faustregel aus dem Projekt: Wenn nach zwei Reviews keine Freigabe
erreicht ist, war der Auftrag zu groß oder zu ungenau.

**[EMPFOHLEN] Zerlegung:**
- Vertrag/Tests zuerst, dann Kernlogik, dann Oberfläche, dann Bereinigung – jeweils eigene Commits im selben Paket.
- Schnittstellen explizit nennen (Funktionen, Endpunkte, Datenformate), damit Pakete unabhängig bleiben.
- Bei Produktideen mit offener Ausgestaltung: zuerst ein Entwurfsdokument (z. B. Regelblatt, Spezifikation), Nutzer
  entscheidet, dann Umsetzungspakete. Freigaben mit Anmerkungen des Nutzers wörtlich in die Spezifikation übernehmen.
- Reihenfolge nach Risiko und Abhängigkeit; Hardware-/Nutzertests als feste Termine einplanen und davor die Hauptlinie
  vollständig verifizieren.

**[EMPFOHLEN] Nutzervorschläge sammeln:** Wenn der Manager Ideen für weitere Funktionen hat, kurz als Liste mit
Nutzen/Aufwand vorschlagen; freigegebene Punkte als Pakete in den Plan, abgelehnte mit Grund in `DECISIONS.md`.

---

## 5. Codex-Aufträge formulieren

**[PFLICHT] Inhalt jedes Implementierungsauftrags** (Vorlage `templates/AUFTRAG_IMPLEMENTIERUNG.md`):
1. Paket-ID, Ziel, **Risikoklasse**, Sprache des Berichts.
2. **Verbote**: kein Push/Merge, keine neuen Abhängigkeiten, keine Hardware, keine geschützten Daten, keine
   Netzwerkzugriffe, projektspezifische Verbote (z. B. bestimmte Browser).
3. **Worktree und Branch** („Worktree: dieser“).
4. **Verbindliche Quellen** (Spezifikation, Abschnitt, Muster-Dateien als Vorbild).
5. **Konkrete Einstiegspunkte** (Dateien, Funktionen, Zeilen), damit Codex nicht suchen muss.
6. **Abnahmekriterien und Invarianten** (was muss gelten, was darf sich nicht ändern).
7. **„Einfachster tragfähiger Ansatz zuerst, Tests zuerst, kleine Commits.“**
8. **Testbefehle** inkl. Umgebungsvariablen, welche Tests gezielt, welche seriell, welche nicht.
9. **Berichtsform**: höchstens 6–10 Zeilen, Commits, Testzahlen, Abweichungen, offene Punkte.

**[PFLICHT] Kosten im Blick:** Aufträge so genau formulieren, dass Codex kein Limit für Suchen und breite Testläufe
verbrennt. Erfahrungen: Einzelläufe mit über 500k Tokens entstanden durch vage Aufträge und wiederholte Komplettläufe.
- Nur gezielte Testdateien, die volle Suite läuft beim Manager.
- Reviews auf den Diff begrenzen (`git diff <basis>...<branch>`).
- Kleine Reste nicht in einer neuen Runde, sondern per Manager-Diff erledigen.

**[EMPFOHLEN] Muster:**
- Kurze Aufträge (15–25 Zeilen) als Datei in `.local/prompts/`, per stdin an Codex.
- Ähnliche Pakete aus vorhandenen Aufträgen ableiten (z. B. `sed` auf den Review-Auftrag des Vorgängerpakets) – aber
  das Ergebnis immer lesen, bevor es gestartet wird.
- Restpunkte aus dem Review des Vorgängerpakets als „eigener Commit, mit Test“ in den nächsten Auftrag aufnehmen,
  statt eine eigene Runde zu starten.
- Bei Nutzerentscheidungen, die Codex kennen muss, den Wortlaut zitieren.

---

## 6. Codex-Sessions starten, verwalten, fortsetzen

### 6.1 Befehle

```bash
# Implementierung (aus dem Paket-Worktree, im Hintergrund)
codex exec -m <modell> -s workspace-write -c model_reasoning_effort="medium" \
  -o ../../reviews/<paket>-impl-1.out - < ../../prompts/<paket>-impl-1.md > ../../reviews/<paket>-impl-1.log 2>&1

# Review (frische Session, nur lesend)
codex exec -m <modell> -s read-only -c model_reasoning_effort="medium" \
  -o ../../reviews/<paket>-review-1.out - < ../../prompts/<paket>-review-1.md > ../../reviews/<paket>-review-1.log 2>&1

# Nachbesserung in DERSELBEN Implementierungs-Session
codex exec resume <session-id> -c model_reasoning_effort="medium" -o ../../reviews/<paket>-fix-1.out "<Befunde + Auftrag>" \
  > ../../reviews/<paket>-fix-1.log 2>&1

# Session-ID aus dem Protokoll
grep -m1 -o "session id: [0-9a-f-]*" .local/reviews/<paket>-impl-1.log
```

Die Skripte `scripts/codex-run.sh` und `scripts/codex-status.sh` kapseln das.

### 6.2 Regeln

- **[PFLICHT] Höchstens eine Codex-Session gleichzeitig** (Rechner- und Kontingentschonung; auf schwächeren Rechnern
  führten parallele Sessions plus Tests zu Speicherabbrüchen).
- **[PFLICHT] Als Hintergrundbefehl starten, dessen Prozessende den Manager benachrichtigt.** Nie mit `nohup … &` und
  einer Warteschleife auf eine Ausgabedatei: Bei einem Limit-Abbruch entsteht keine Ausgabedatei, die Schleife läuft
  endlos. (Im Projekt gingen so 90 Minuten vor einer Nutzerfrist verloren.)
- **[PFLICHT] Review in einer anderen, frischen Session** als die Implementierung; nur der Manager startet Reviews.
- **[PFLICHT] Nachbesserungen per `resume` in der Implementierungs-Session** – sie kennt den Code bereits.
- **[PFLICHT] Session-IDs, Auftrag, Protokolldatei und Ergebnis im Handoff festhalten.**
- **[EMPFOHLEN]** Ein Lauf ist erst fertig, wenn `.out` einen Bericht enthält **und** `git log <basis>..<branch>` die
  Commits zeigt **und** der Worktree sauber ist. Sonst Protokollende lesen (`tail -c 1500`).

### 6.3 Limits und Abbrüche

| Ereignis | Vorgehen |
|---|---|
| **5-Stunden-Limit** (Protokoll: „usage limit … try again at HH:MM“) | Zwischenstand prüfen (Commits, uncommittete Änderungen bleiben im Worktree), Resetzeit im Handoff vermerken, Wartezeit für Manager-Arbeiten nutzen (volle Testsuite, Doku, Planung), danach **dieselbe Session** per `resume` fortsetzen. Ein Hintergrundbefehl „bis HH:MM warten, dann resume“ ist zulässig. |
| **Wochenlimit** | Stand sichern (WIP-Commit im Paket-Worktree, nichts Ungeprüftes mergen), Bericht an den Nutzer (fertig/teilweise/offen, Tests, nächste Schritte). Der Nutzer entscheidet, ob Ersatzagenten arbeiten. Kostenfreie Resets nie selbst einlösen. |
| **Speicherschutz beendet einen Lauf** | Stand sichern, Ursache kurz prüfen, Last senken, ohne Rückfrage fortsetzen. Speicherschutz nie abschalten. |
| **Nutzer ändert Meinung mitten im Lauf** | Lauf stoppen (Task beenden, Restprozesse prüfen), Branch ungemergt liegen lassen und im Handoff/DECISIONS begründen. Nicht erzwungen löschen. |

---

## 7. Kontextmanagement und Wiederaufnahme

### 7.1 Handoff-Datei

**[PFLICHT]** `docs/HANDOFF.md` wird nach **jedem** Paket, wichtigen Commit, Review, Blocker, jeder Grundsatzentscheidung
und vor längeren Arbeiten aktualisiert – nicht erst am Sessionende. Inhalt je Eintrag (eine bis drei Zeilen):
- Paket, Session-ID(s), Commits (`a..b`), Testzahlen, Review-Ergebnis (FREIGABE / KEINE FREIGABE + Kernbefund).
- Was **läuft** gerade (Codex-Session, Hintergrundtest, Worktree).
- Nächster Schritt.

**[PFLICHT] Kompakt halten.** Erfahrung: Trotz der Vorgabe „≤ 120 Zeilen“ wuchs die Datei auf über 700 Zeilen, weil
Einträge nur angehängt wurden. Daher: oben ein Abschnitt **„Aktueller Stand“** (wird überschrieben, nicht ergänzt),
darunter ein **Protokoll der letzten Tage**; Älteres regelmäßig nach `docs/archiv/HANDOFF-<von>-bis-<bis>.md`.
Vorlage: `templates/HANDOFF.md`.

### 7.2 Entscheidungen

**[PFLICHT]** Jede Entscheidung sofort in `DECISIONS.md` mit fortlaufender Nummer (`E-<n>`), Datum, Auslöser (Nutzer
oder Manager), Inhalt, Grund, **verworfene Alternativen**. Nutzerwünsche wörtlich zitieren, wenn sie Regeln setzen.
Entscheidungen, die nur in der Unterhaltung stehen, gehen bei der nächsten Komprimierung verloren.

### 7.3 Nach einer Kontextkomprimierung

**[PFLICHT]**
1. Zusammenfassung mit dem Abschnitt „Aktueller Stand“ in `HANDOFF.md` abgleichen; bei Widerspruch gelten Git und Dateien.
2. Laufende Hintergrundbefehle und Codex-Prozesse prüfen, **bevor** etwas neu gestartet wird.
3. Entscheidungen aus der Zusammenfassung, die nicht in `DECISIONS.md`/`HANDOFF.md` stehen, sofort nachtragen.
4. Das alte Transkript nur gezielt durchsuchen, nicht komplett lesen.

**[EMPFOHLEN] Automatische Kontextsicherung per Hooks** (in Claude Code `.claude/settings.json`):

| Hook | Wirkung |
|---|---|
| `PreCompact` | technischer Snapshot nach `.local/claude-handoffs/…`: Git-Status, Diff je Worktree (Patch), letzte Commits, unmerged Branches, laufende Prozesse (codex/claude/python/node/git), Codex-Protokolle der letzten 24 h mit Session-ID und „Bericht vorhanden?“, Kopien der Steuerdateien; Ausgabe auf stdout wird zur Anweisung an die Zusammenfassung („undokumentierte Entscheidungen markieren“) |
| `PostCompact` | Zusammenfassung speichern |
| `SessionStart` (`compact`, `startup`) | Wiederaufnahmehinweis (< 10.000 Zeichen) mit Snapshotpfad, Branch, offenen Branches, Prozessen und Handoff-Auszug als zusätzlicher Kontext |

Bewährte Eigenschaften: nur Standardbibliothek, Git nur lesend (`GIT_OPTIONAL_LOCKS=0`) mit Zeitgrenzen, Exitcode immer 0
(eine Sicherung blockiert nie die Komprimierung), nie etwas überschreiben oder löschen, Fehler in einem Protokoll.
`autoCompactWindow` projektweit festlegen (z. B. 300.000 Tokens), damit die Komprimierung planbar ist.

**[EMPFOHLEN] Richtwerte:** ab ca. 150k Tokens Handoff vorbereiten, ab ca. 200k einen Sessionwechsel empfehlen.

### 7.4 Sessionwechsel

**[PFLICHT]** Ein Sessionwechsel wird nur vom Nutzer ausgelöst (z. B. eigener Befehl `/handoff`). Der Manager bereitet vor:
Handoff aktualisieren, Steuerdateien committen, Kurzauftrag für die Nachfolge schreiben (Ziel, laufende Aufgaben „nicht
neu starten“, uncommittete Änderungen „nicht anfassen“, nächster Schritt). Optional startet ein Skript die neue Session
mit gleichem Modell/Effort/Rechtemodus und beendet die alte erst nach bestätigtem Start und wenn keine Hintergrundaufgaben
mehr laufen.

---

## 8. Implementierung, Review, Nachbesserung

### 8.1 Risikoklassen

| Klasse | Beispiele | Prüfung |
|---|---|---|
| **kritisch** | Zustandsmaschinen, Buchungen/Transaktionen, Datenintegrität, Sicherungen, Sicherheit, Hardware-/Geräteverwaltung, Kernalgorithmen | Tests zuerst + **unabhängiges Codex-Review** (frisch, read-only) |
| **normal** | UI, Werkzeuge, verhaltensneutrale Bereinigung, reine Teständerungen | Tests + **Manager-Diff** |
| **Doku** | Steuerdateien, Berichte, Regelblätter | Manager |

**[PFLICHT]** Verhaltensneutrale Bereinigung per Test-/Replayvergleich belegen (Zählung vorher = nachher).

### 8.2 Ablauf eines Pakets

```
Plan-Eintrag → Auftrag schreiben → Worktree anlegen → Codex impl (Hintergrund)
  → Bericht + Commits + sauberer Worktree prüfen → Handoff
  → [kritisch] Review-Auftrag → Codex review (frisch, read-only) → Befunde gewichten
       FREIGABE → Merge
       KEINE FREIGABE → resume-Nachbesserung → Review 2 → Merge oder Manager-Entscheidung
  → [normal] Manager-Diff (+ gezielte Tests) → Merge
  → Worktree/Branch entfernen → PLAN/HANDOFF aktualisieren → nächstes Paket
```

### 8.3 Reviews

**[PFLICHT] Review-Auftrag** (Vorlage `templates/AUFTRAG_REVIEW.md`): „Unabhängiges Review (du hast den Code nicht
geschrieben)“, NUR lesen, Diff-Befehl, Vorgaben, **priorisierte Prüfpunkte** (die realistischen Fehlerbilder des Pakets),
„nur realistische, schwere Befunde blockieren; Randfälle als Restrisiko“, Ausgabe ≤ 12 Zeilen mit Urteil, Befunden
(Datei:Zeile + Schwere) und Testzahlen. In Runde 2: die Befunde aus Runde 1 nennen und zuerst deren Behebung prüfen lassen.

**[PFLICHT] Befunde gewichten** (Manager): Blockierend ist nur, was im realen Betrieb realistisch auftritt **oder** eine
schwere Folge hat (falsche Daten, Datenverlust, Sicherheitslücke, dauerhaft blockiertes System). Selbst eingeführte
Regressionen blockieren immer. Konstruierte Randfälle (z. B. Angreifer tauscht während des Laufs Verzeichnisse aus, nur
mit lokalem Zugriff) werden als **Restrisiko** dokumentiert – im Code als Kommentar und im Handoff.
Erfahrung: Mehrere Pakete hingen viele Runden an konstruierten Randfällen; der Nutzer stellte klar, dass das „nicht so
schlimme Fehler“ sind. Ebenso: Der Nutzer kann einen „Fehler“ als unrealistisch einstufen – dann wird der Fix verworfen
und nur der Test robust gemacht.

### 8.4 Eskalation

- **[PFLICHT] Höchstens zwei Reviewrunden je Paket.** Danach entscheidet der Manager: Befunde gewichten, Umfang reduzieren,
  kleine Restkorrektur in einer letzten `resume`-Runde ohne drittes Review und **Prüfung per Manager-Diff + gezielte Tests**.
- **[PFLICHT] Nach zwei erfolglosen Nachbesserungen** nicht weiter flicken, sondern den Ansatz grundsätzlich prüfen
  (Ursachenanalyse, ggf. mit stärkerem Modell/höherem Effort), Auftrag teilen oder neu schneiden.
- **[PFLICHT] Nachbesserungsaufträge auf Grundregeln statt Einzelfälle** formulieren: „Bitte EINFACH und robust lösen statt
  Einzelfälle zu flicken“ – z. B. eine Invariante („Puffer verfällt bei jedem anderen Befehl; Senden nur bei unveränderter
  Revision“) statt drei Sonderfallprüfungen.
- **[PFLICHT] Tests nie abschwächen, um eine Freigabe zu erreichen** (kein Lockern, kein `xfail`, keine ignorierten Befunde).

### 8.5 Manager-Diff

Der Manager liest bei normalen Paketen (und nach der zweiten Reviewrunde) den Diff der Kernlogik selbst:
`git diff <basis>...<branch> -- <kerndateien> | grep '^[+-]'`. Prüfpunkte: Invarianten aus dem Auftrag, Schreibzugriffe
(exklusiv? überschreibt etwas?), Fehlerpfade, Sperren/Threads, Schnittstellen ohne interne Pfade. Auffälligkeiten
werden als kleiner Auftrag an Codex zurückgegeben oder – nur bei trivialen Test-/Doku-Korrekturen – vom Manager selbst
behoben und als solche committet.

---

## 9. Teststrategie und Qualitätssicherung

### 9.1 Ebenen

| Ebene | Wer | Wann |
|---|---|---|
| gezielte Tests des Pakets | Codex | während der Implementierung |
| gezielte Tests + Vertragstests | Codex-Reviewer | im Review |
| gezielte Tests nach Merge | Manager | nach jedem Merge, bei kritischen Paketen |
| **volle Suite(n)** | Manager, **allein** | nach mehreren Merges, vor jedem Nutzer-/Hardwaretest, in Codex-Wartezeiten |

### 9.2 Regeln

- **[PFLICHT]** Ressourcenintensive Läufe seriell; volle Suiten und Browser-Suiten **allein** (nicht neben Codex-Tests).
  **[PROJEKT]** Grenzen festlegen, z. B. „max. zwei Testdateien parallel bei ≥ 6 GB frei“.
- **[PFLICHT]** Ausgaben voller Läufe in `.local/verify-<stand>/` umleiten; im Handoff nur Zusammenfassung und Pfad.
- **[PFLICHT]** Rote Tests nach einer vollen Suite einzeln nachfahren und die Ursache klären:
  - Test veraltet (z. B. nach Umbenennung einer Route): Test korrigieren, Commit „Test: …“ mit Grund.
  - Timing-Flake: **Wartebedingung** ergänzen (auf Zustand warten, nicht feste Zeit verlängern), dann Datei mehrfach seriell.
  - Ein „Flake“ kann ein echter Fehler sein (im Projekt: verworfene Schnelleingabe). Ursache bestimmen lassen, bevor
    der Test angepasst wird; ob der Fehler realistisch ist, entscheidet bei Unklarheit der Nutzer.
- **[PFLICHT]** Nach UI-Paketen **alle** Browser-Testdateien laufen lassen, nicht nur die neue – UI-Änderungen brachen
  wiederholt ältere Tests.
- **[PFLICHT]** Temporärverzeichnisse: kein eigenes `--basetemp` je Lauf (füllte die Platte mit Dutzenden GB); einen festen
  Temp-Ordner je Agent setzen (`TEMP`/`TMP`), weil Sandboxen Ordner mit eigenen Rechten anlegen, die andere Prozesse nicht
  mehr löschen oder beschreiben können.
- **[PFLICHT]** Echte Hardware-/Gerätetests nur nach ausdrücklicher Bereitschaftsmeldung des Nutzers.

### 9.3 Browserautomatisierung unter Windows

**[PFLICHT]** Keine Chromium-Browser (Edge, Chrome, Chromium, Playwright-Chromium, WebView2) für Automatisierung unter
Windows, solange nicht verifiziert ist, dass die installierte Version unbedenklich ist. Bekannter Fehler: Chromium ruft beim
Start mit einem neuen Profil `LogonUser()` mit leerem Kennwort auf (Ereignis 4625); viele Teststarts mit frischen
Profilen sperren das Windows-Konto (Ereignis 4740). Im Projekt sperrte die eigene Testsuite das Konto 17-mal an einem Tag.
- Standard: **Firefox** (WebDriver BiDi / Playwright `firefox`).
- **Eine Browserinstanz je Testlauf**, Isolation über Kontexte; keine Retry-Schleifen um Browserstarts; nie das persönliche
  Profil.
- Technische Sperre zusätzlich zur Regel: im Testcode (Fixture überspringt ohne ausdrückliche Freigabevariable) und als
  Claude-Code-`PreToolUse`-Hook, der direkte Chromium-Starts in Shell-Befehlen blockiert.

### 9.4 Verifikation vor Nutzertests

**[PFLICHT]** Vor einem angekündigten Nutzer-/Hardwaretest: alle freigegebenen Pakete gemergt, volle Suite(n) auf der
Hauptlinie, rote Tests geklärt, Testcheckliste aktuell (neue Funktionen seit dem letzten Test ergänzt). Ab dem Termin
keine ressourcenintensiven Läufe neben dem Nutzertest, ohne ihn zu fragen.

### 9.5 Status von Messwerten

`NOT_RUN`, `SIMULIERT`, `REPLAY`, `AKTUELLE_HARDWARE`, `HISTORISCH_BERICHTET` – jede Zahl in Berichten trägt einen davon
und eine Datenreferenz (Commit, Protokollpfad).

---

## 10. Git- und Commit-Strategie

- **[PFLICHT]** Arbeit auf einem Integrationsbranch (z. B. `feature/<ziel>`); Pakete auf kurzlebigen Branches
  `feature/<paket>-<kurzname>` bzw. `fix/<kurzname>` in Worktrees unter `.local/worktrees/<paket>`.
- **[PFLICHT]** Kein Push, kein Merge nach `main`, keine erzwungenen Löschungen (`branch -D`, `push -f`, `reset --hard` auf
  fremde Arbeit), keine History-Rewrites, Sicherungstags unverändert – außer der Nutzer verlangt es.
- **[PFLICHT]** Merges mit `--no-ff` und aussagekräftiger Nachricht inkl. Herkunft:
  `Merge A3: <Inhalt> (Codex <impl-session-kurz>, Review <review-session-kurz> FREIGABE)` bzw.
  `(…; Fix 2 per Manager-Diff, Restrisiken dokumentiert)`.
- **[EMPFOHLEN] Commit-Präfixe** (aus der Praxis): `Handoff: …`, `Docs: …`, `Decisions: …`, `Test: …` (mit Grund),
  `Cleanup: …`, Paketcommits mit Paket-ID oder sprechendem Imperativ („Netzsicherung exklusiv kopieren und Zielhashes
  prüfen“). Kleine Commits: Tests/Verträge, Kernlogik, UI, Restpunkt – je ein Commit.
- **[PFLICHT]** Nach dem Merge Worktree und Branch entfernen (`git worktree remove`, `prune`, `branch -d`) und in
  `BEREINIGUNG.md` festhalten. Nicht gemergte, verworfene Branches bleiben liegen (`-d` verweigert, `-D` ist verboten) und
  werden mit Grund dokumentiert.
- **[PFLICHT]** Keine Secrets, Rohdaten, Datenbanken, Kalibrier-/Maschinenkonfiguration in Git.
- **[PROJEKT]** Unter Windows mit geteilten Python-venvs: Worktrees bekommen Junctions auf die venvs des Hauptverzeichnisses
  (`mklink /J`). **Vor** `git worktree remove` die Junctions mit `rmdir` lösen, sonst löscht das Entfernen den Inhalt der
  echten venv. `.venv/` muss in `.gitignore` stehen, sonst gilt der Worktree als unsauber (`wt-done.sh` bricht dann ab). Von Sandboxen angelegte, gesperrte Ordner (`.pytest_cache`) bleiben ggf. liegen; nicht mit Gewalt löschen,
  in `BEREINIGUNG.md` notieren.

---

## 11. Blocker und Nutzerentscheidungen

**[PFLICHT] Nur fragen bei:**
- tatsächlicher Hardware-/Geräteaktion,
- neuer grundlegender Produktentscheidung ohne einfach änderbare Vorgabe,
- fehlender Genehmigung (Löschen außerhalb des Repos, Netzwerk, Kosten, Rechte),
- irreversibler Aktion,
- nicht aus Dokumenten ableitbarem Anforderungskonflikt.

Alles andere entscheidet der Manager selbst und dokumentiert es. Technische Wahlmöglichkeiten mit üblichem Standard
werden nicht abgefragt.

**[PFLICHT] Nie auf eine Antwort warten.** Offene Nutzerentscheidungen werden gesammelt, das betroffene Paket geparkt,
mit dem nächsten Paket weitergemacht und die offenen Punkte im Bericht und Handoff gelistet.

**[EMPFOHLEN] Entscheidungsvorlagen:** Bei Produktfragen eine kurze Entscheidungsseite (HTML oder Markdown) mit Optionen,
Empfehlung, Folgen und einem eindeutigen Antwortformat (z. B. je Punkt `UMSETZEN` / `ÄNDERN: …` / `VERWERFEN`). Die Antwort
des Nutzers wird wörtlich in `DECISIONS.md` übernommen.

**[PFLICHT] Nutzerkorrekturen als dauerhafte Regel übernehmen** (Steuerdateien bzw. Agenten-Memory), mit dem Grund – so muss
der Nutzer dieselbe Korrektur nicht wiederholen.

---

## 12. Zwischenberichte

**[EMPFOHLEN]** Berichte an Meilensteinen und vor Nutzertests, nicht nach jedem Paket; die Arbeit läuft danach weiter.
Vorlage `templates/ZWISCHENBERICHT.md`. Bewährte Bestandteile:
1. Kernaussage in einem Satz (fertig / bereit für Test / blockiert durch …).
2. **Fortschritts-Checkliste** aller Pakete bis zur Fertigstellung (erledigt abgehakt, offen mit Rest; Hardware-/Nutzertests
   getrennt gekennzeichnet), aus `PLAN.md` abgeleitet.
3. Was seit dem letzten Bericht dazukam (Nutzersicht, nicht Codesicht).
4. Prüfstand mit Zahlen und Status (Abschnitt 9.5).
5. Restrisiken und bekannte Fehler.
6. Was der Nutzer tun/entscheiden muss (konkret, mit Antwortformat).

**[PFLICHT]** Berichte vor dem Versand gegenlesen: Im Projekt behauptete ein Bericht fälschlich, Funktionen „liefen
bereits“, und ein anderer hatte einen doppelten Kopf – beides musste korrigiert und in `DECISIONS.md` vermerkt werden.
**[EMPFOHLEN]** HTML-Berichte im Stil der Produktoberfläche; für Testtermine eine eigene Checkliste zum Abhaken.

Kurze Statusmeldungen im Chat: Ergebnis zuerst, dann was läuft, dann was der Nutzer tun muss – ohne Interna wie
Session-IDs, sofern nicht gefragt.

---

## 13. Abschlusskriterien

**Ein Arbeitspaket ist fertig, wenn:**
- [ ] die Abnahmekriterien des Auftrags erfüllt und die Commits auf dem Paketbranch sind,
- [ ] der Worktree sauber ist (keine uncommitteten Reste),
- [ ] die Prüfung entsprechend der Risikoklasse erfolgt ist (Review FREIGABE bzw. Manager-Diff; ggf. Manager-Entscheidung
      nach Runde 2 mit dokumentierten Restrisiken),
- [ ] keine Tests abgeschwächt wurden,
- [ ] es mit `--no-ff` auf den Integrationsbranch gemergt ist und gezielte Tests nach dem Merge grün sind,
- [ ] Worktree und Branch entfernt sind (oder ihr Verbleib begründet ist),
- [ ] `PLAN.md` (Status + Merge-Commit), `HANDOFF.md` und ggf. `DECISIONS.md`/Regelblätter/Anforderungsabdeckung aktualisiert sind,
- [ ] offene Nutzertests (z. B. „Vorschau bis Nutzertest“) gekennzeichnet sind.

**Ein Meilenstein / Release-Kandidat ist fertig, wenn:**
- [ ] alle Pakete des Meilensteins FERTIG sind,
- [ ] die vollen Suiten allein gelaufen sind und rote Tests geklärt sind (behoben oder begründet),
- [ ] Bericht und Testcheckliste für den Nutzer vorliegen,
- [ ] Nutzer-/Hardwaretests durchgeführt oder als offen ausgewiesen sind.

---

## 14. Fehlervermeidung – gewonnene Erkenntnisse

| Fehler im Projekt | Regel |
|---|---|
| Warteschleifen auf Ausgabedateien liefen nach Limit-Abbruch endlos | Hintergrundbefehl mit Prozessende-Meldung (6.2) |
| Komplexe Lösungen nach vielen Reviewrunden | einfachster Ansatz zuerst; max. 2 Reviews; Grundregel statt Einzelfall (1, 8.4) |
| Reviews blockierten an konstruierten Randfällen | Befunde nach Realismus und Folge gewichten (8.3) |
| Kontingent schnell verbraucht | präzise Aufträge, gezielte Tests, Reviews nur auf Diff, eine Session (5, 6.2) |
| Zwischenstände nach Limit/Absturz verloren | Handoff nach jedem Schritt, WIP-Commits, Session-IDs notieren (7.1) |
| Entscheidungen nur im Chat, nach Komprimierung weg | sofort in `DECISIONS.md` (7.2) |
| Handoff wurde riesig | „Aktueller Stand“ überschreiben, Rest archivieren (7.1) |
| Parallele Tests + Codex → Speicherabbruch | serielle schwere Läufe, Parallelitätsgrenzen (9.2) |
| Temp-Ordner füllten die Platte (25–35 GB je Gesamtprüfung) | kein `--basetemp`, fester Temp-Ordner (9.2) |
| Sandbox-Ordner mit fremden Rechten blockierten Löschen/Tests | je Agent eigener Temp-Ordner; nicht mit Gewalt löschen (9.2, 10) |
| UI-Änderung brach alte Browsertests | nach UI-Paketen alle Browserdateien (9.2) |
| Tests nach Routenumstellung zeigten auf alte Route | bei Umstellungen alle Tests mit der alten Route suchen (`grep`) |
| Edge-Testsuite sperrte das Windows-Konto | Firefox, eine Instanz, technische Sperre (9.3) |
| Bericht mit falscher Aussage | Berichte gegenlesen (12) |
| Löschversuche bei verbundenen venvs | Junctions vor `worktree remove` lösen (10) |
| Manager hielt nach jedem Paket an | eigenständig weiter, nur in definierten Fällen fragen (11) |

---

## 15. Sicherheits- und Datenschutzregeln (allgemein)

- **[PFLICHT]** Keine Zugangsdaten, Tokens, persönlichen Daten in Repo, Aufträgen, Berichten oder Commit-Nachrichten.
- **[PFLICHT]** Geschützte Daten (Rohdaten, bestätigte Referenzdaten, Kalibrierungen, Produktionsdatenbanken) nie ändern
  oder löschen; Prüfmengen (Holdout) nie zur Abstimmung verwenden.
- **[PFLICHT]** Netzlaufwerke/externe Speicher: nur lesen und **neu anlegen** – nie löschen, überschreiben, verschieben,
  umbenennen; Zielordner immer neu mit Zeitstempel; keine Spiegel-/Verschiebeoptionen (`/MIR`, `/PURGE`, `/MOV`).
- **[PFLICHT]** Externe Datenverzeichnisse und Benutzerdaten nicht eigenständig löschen/verschieben; Löschungen nur mit
  Freigabe des Nutzers (Freigaben gelten für die genannte Gruppe, ggf. „auch künftig nach dem Merge“ ausdrücklich).
- **[PFLICHT]** Systemsicherheit nie abschwächen (Kontorichtlinien, Protokollierung, Sandboxen, Speicherschutz, Rechte).
- **[PFLICHT]** Offline-/Datenschutzvorgaben des Produkts gelten auch für Werkzeuge und Tests.

---

## 16. Befehlsreferenz

```bash
# Worktree für ein Paket (scripts/wt-new.sh <paket> <branch> [--venv app,vision])
git worktree add -q -b feature/<paket> .local/worktrees/<paket> <integrationsbranch>
cmd //c "mklink /J .local\\worktrees\\<paket>\\app\\.venv app\\.venv"        # nur Windows + geteilte venvs

# Codex (scripts/codex-run.sh impl|review|resume …)
codex exec -m <modell> -s workspace-write -c model_reasoning_effort="medium" -o <out> - < <prompt> > <log> 2>&1
codex exec -m <modell> -s read-only      -c model_reasoning_effort="medium" -o <out> - < <prompt> > <log> 2>&1
codex exec resume <session-id> -c model_reasoning_effort="medium" -o <out> "<text>" > <log> 2>&1

# Ergebnis prüfen (scripts/codex-status.sh <name>)
cat .local/reviews/<name>.out; grep -m1 -o "session id: [0-9a-f-]*" .local/reviews/<name>.log
git log --oneline <integrationsbranch>..<paketbranch>; git -C .local/worktrees/<paket> status --short
grep -i "usage limit" .local/reviews/<name>.log

# Manager-Diff
git diff --stat <integrationsbranch>...<paketbranch>
git diff <integrationsbranch>...<paketbranch> -- <dateien> | grep '^[+-]'

# Merge und Aufräumen (scripts/wt-done.sh <paket> <branch> "<merge-nachricht>")
git merge --no-ff -q <paketbranch> -m "Merge <ID>: … (Codex …, Review … FREIGABE)"
cmd //c "rmdir .local\\worktrees\\<paket>\\app\\.venv"                     # Junction lösen
git worktree remove .local/worktrees/<paket>; git worktree prune; git branch -d <paketbranch>

# Volle Suite allein, Ausgabe umleiten
<testbefehl> > .local/verify-<stand>/suite.txt 2>&1; tail -1 .local/verify-<stand>/suite.txt
grep -E "^FAILED|^ERROR" .local/verify-<stand>/suite.txt
```

---

## 17. Einführung in einem neuen Repository

1. Ordner `templates/` und `scripts/` dieses Pakets ins Repo kopieren (Skripte z. B. nach `tools/workflow/`).
2. `templates/CLAUDE.md` → `CLAUDE.md`, `templates/AGENTS.md` → `AGENTS.md`; Abschnitte **[PROJEKT]** ausfüllen
   (Produkt, Leitplanken, Testbefehle, Risikoklassen, geschützte Daten, Hardware).
3. `docs/PLAN.md`, `docs/HANDOFF.md`, `docs/DECISIONS.md` aus den Vorlagen anlegen; `docs/archiv/` anlegen.
4. `.local/` in `.gitignore`.
5. Integrationsbranch anlegen; erste Pakete in `PLAN.md` schneiden.
6. Optional: Kontextsicherungs-Hooks (7.3) und Browser-Sperre (9.3) einrichten.
7. Globale, projektübergreifende Regeln (z. B. Browser, Netzlaufwerke) gehören in `~/.claude/CLAUDE.md` bzw.
   `~/.codex/AGENTS.md`, nicht in jedes Projekt.
