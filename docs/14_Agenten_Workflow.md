# Entwicklungsorganisation E19 – verbindlich
Stand 12.12.2026 (E21–E31, Regelbetrieb nach E127–E129). Grundlage ist der erprobte Workflow `docs/workflow/DEVELOPMENT_WORKFLOW.md`. Diese Datei legt die
projektspezifischen Abweichungen fest und hat bei Widersprüchen Vorrang vor dem allgemeinen Workflow.

## Rollen
- **Nutzer:** Ziele, grundlegende Anforderungen, Bewertungsphilosophie, Funktionsumfang, Freigaben (Live-Zugriffe außerhalb
  E23, Ollama-PC/Hardware, S&P-500-/Massenaufnahme, Merge nach `main`, Kosten/Lizenzen), Abnahmetests.
- **Manager:** Claude Code, Opus mit Effort medium (Konfiguration, keine festgeschriebene Modell-ID). Plan pflegen, Pakete
  schneiden, Aufträge mit Ziel, Akzeptanzkriterien und Grenzen formulieren, Codex-Sessions starten und überwachen, Diffs und
  Tests prüfen, Reviewbefunde gewichten, auf `develop` mergen, Doku/Entscheidungen/Changelog pflegen, Zwischenberichte.
  In der Regel keine detaillierte Implementierungsanleitung: Codex wählt den Lösungsweg innerhalb Architektur, TDD und Fachregeln.
- **Codex Implementierung:** genau ein Auftrag, Red–Green–Refactor mit Nachweis, kleine Commits, kurzer Bericht.
- **Codex Review:** frische Session, read-only, prüft Diff, Anforderungen, TDD-Nachweis, Tests und Risiken. Ändert nie Code.
- Keine Claude-Subagenten, keine parallelen Codex-Sessions, kein Parallelisieren über Worktrees.

## Eigenständige Detailentscheidungen (E25)
Fachliche und technische Detailentscheidungen treffen Manager und Codex eigenständig. Anerkannte Finanzformeln, geeignete
Berechnungsmethoden, vorläufige Standardparameter und Schwellenwerte dürfen recherchiert, begründet, getestet und dokumentiert
werden. Sie sind konfigurierbar, versioniert und später veränderbar und werden mit Quelle/Begründung in der jeweiligen
Fachdatei bzw. im Kennzahlen-/Regelkatalog und in 08 festgehalten. Nutzerfreigabe nur, wenn bestätigte Anforderungen, die
Bewertungsphilosophie, der Funktionsumfang oder andere wesentliche Rahmenbedingungen geändert würden. Erfunden werden
weiterhin keine Daten; Parameter ohne Herleitung werden als vorläufig gekennzeichnet.

## Paketklassen
| Klasse | Inhalt | Prüfung |
|---|---|---|
| K – kritisch | Provider/Normalisierung, Speicher/Versionierung/As-of, Kennzahlen, Scores, Bewertungsmodelle, Jobs/Scheduler, E09-Sperren, KI-Belegprüfung, Backup/Restore, Sicherheit | Tests zuerst + E19-Review mit Orakelprüfer und Mutationsstichprobe (E129) |
| N – normal | UI-Darstellung, Werkzeuge, Testergänzungen, verhaltensneutrale Bereinigung | Tests zuerst + E19-Review (E21: alle Codepakete) |
| S – Spike | Machbarkeit P0/v0.1 | Bericht, Messwerte, Entscheidungsvorschlag; Code nur unter `spikes/`, nicht produktiv übernommen; Manager prüft |
| D – Doku | Steuer- und Fachdateien, Berichte | Manager |

## Ablauf je Codepaket
1. Plan-Eintrag in `docs/PLAN.md`; Auftrag nach `docs/workflow/templates/AUFTRAG_IMPLEMENTIERUNG.md` in `.local/prompts/`.
   Für Rechenlogik legt der Auftrag unabhängige Erwartungswerte bzw. geprüfte Fixtures fest.
2. Ein Worktree `.local/worktrees/<ID>` auf `feature/<ID>-<kurz>` (Basis `develop`). Codex-Implementierung im Hintergrund.
3. Manager prüft Bericht, Commits, sauberen Worktree und Red/Green-Nachweis; sichert Session-ID; aktualisiert HANDOFF.
4. Review 1 in frischer read-only-Session, begrenzt auf den Diff. FREIGABE → Schritt 8.
5. Manager gewichtet Befunde (realistisch oder schwere Folge = blockierend; konstruierte Randfälle = dokumentiertes Restrisiko;
   selbst eingeführte Regressionen blockieren immer). Nachbesserung per `codex exec resume` in der Implementierungssession,
   Regressionstest zuerst. Ist Resume unmöglich: Ersatzsession mit vollständiger Übergabe, Abweichung protokollieren.
6. Review 2 in neuer frischer Session; prüft zuerst die Behebung. FREIGABE → Schritt 8.
7. **Eskalation (E26):** Nach der zweiten fehlgeschlagenen Review prüft der Manager Auftrag und Fehlerursachen und formuliert den
   Auftrag präziser oder schneidet ihn neu. Danach neue Bearbeitung mit unabhängiger Review (wieder höchstens zwei Reviews).
   **Keine ungeprüften Restkorrekturen vor dem Merge.** Scheitert auch dieser Zyklus, wird das Paket geparkt und im nächsten
   Zwischenbericht mit Ursachenanalyse gemeldet; keine endlose Reparaturschleife.
8. Merge `--no-ff` nach `develop` mit Herkunft (Sessions, Review-Urteil); gezielte Tests nach Merge; Worktree/Branch entfernen;
   PLAN, HANDOFF, ggf. 08/CHANGELOG/STATUS aktualisieren.

## Modell- und Effort-Wahl (E127)
Freigegeben: Codex-Familien Luna, Terra, Sol (jeweils neueste verfügbare Version, Stand 12.12.2026 `gpt-6-luna`,
`gpt-6.1-terra`, `gpt-6.2-sol`) mit Effort low, medium oder high. Nicht freigegeben: Astra, xhigh/max/ultra. Der Manager wählt je
Auftrag nach Aufgabe und Risiko und gibt Modell und Effort immer ausdrücklich über `CODEX_MODEL`/`CODEX_EFFORT` an
`tools/workflow/codex-run.sh` (Resume behält ohne Angabe die Ursprungskonfiguration). Startmatrix (Hypothese, anpassbar):
| Aufgabenart | Umsetzung | Review |
|---|---|---|
| mechanisch, Testlücken, Texte | Luna medium | Sol medium |
| UI (reiner API-Client), Bedienbefehle | Terra medium | Sol medium |
| API-Endpunkte | Sol medium | Sol medium; mit Sicherheitsbezug Sol high |
| Datenverarbeitung, Import, Identität, Aktienklassen, Migrationen | Sol medium | Sol high |
| Finanzmathematik, Sicherheit/Angriffsfläche | Sol high | Sol high mit unabhängiger Referenz |
| Fehleranalyse unklarer Ursache | Sol high (zuerst Machbarkeit) | – |
| Nachbesserung | Resume, gleiche Konfiguration | gleiche oder eine Stufe höher |
| Gesamtreviews | – | Sol high (GR4 Sol medium) |
Eskalation: Luna → Terra → Sol medium → Sol high. Kernfehler bei Luna/Terra → Nachbesserung in neuer Session eine Stufe höher.
Herabstufung erst nach drei fehlerfreien vergleichbaren Paketen. Keine Aufträge, Reviews oder Tests nur zum Modellvergleich.

## Auftrags- und Reviewpraxis (E129, aus E97 und globaler Agentenpraxis)
- Auftrag: Ziel, prüfbare Abnahme, Nicht-Ziele, Fallstricke und verworfene Ansätze, Abbruchkriterium, gezielte Testbefehle
  (keine volle Suite bei Codex; die volle Suite läuft beim Manager). Vorlagen in `docs/workflow/templates/`.
- Review bei K-Paketen: eigener temporärer Orakel-/Referenzprüfer und Mutationsstichprobe nur an Kopien bzw. im Testtemp.
  Letztes Review eines K-Pakets (Review 2) eine Effort-Stufe höher, soweit freigegeben.
- Befundgewichtung nach Eintrittswahrscheinlichkeit und Folge: blockierend bei realistischem Eintritt oder schwerer Folge für
  Finanzzahlen, Datenintegrität, Sicherheit oder Reproduzierbarkeit (auch wenn selten), bei selbst eingeführten Regressionen und
  fehlenden Tests zu Abnahmekriterien. Rest als Restrisiko/Backlog (F-Punkt) mit Begründung.
- Testtemp (E151/E152): pytest behält nur Verzeichnisse fehlgeschlagener Tests (`tmp_path_retention_policy = "failed"`, letzte 3 Läufe);
  gleichzeitige Sitzungen schützt pytest über eigene Sperrdateien. Manager-Suite mit fester Wurzel `tmp/check` (nicht je Lauf neu),
  `check.sh` meldet am Ende `Testtemp: <Größe>`. Codex legt Mutationskopien unter `tmp/<paket>/mut` ab. Der Manager löscht
  `tmp/<paket>` (außer `test.env`) erst, wenn Bericht und Prüfnachweise unter `.local/reviews/` bzw. `.local/verify-*/` liegen und
  keine Wiederaufnahme oder Fehleranalyse davon abhängt (bei Merge oder Parken). Artefakte fehlgeschlagener oder unterbrochener
  Pakete bleiben bis Paketende. Von Windows gesperrte Restordner nie erzwungen löschen; nach regulärem Neustart erneut versuchen.
  Jeder Zwischenbericht enthält eine Speicherzeile (Projekt, `tmp`, `.local/tmp`, Worktrees).
- Vor jedem Neuschnitt (E26) kurze Bilanz: bisheriger Aufwand, Nutzen der nächsten Runde, neue Fehlerklasse oder nur Variante?
  Machbarkeitsprüfung: gibt es mit den verfügbaren Informationen ein trennendes Merkmal? Sonst begrenzten Anwendungsfall,
  zusätzliche unabhängige Information oder Nutzerentscheidung vorlegen. Abbruchoption vorab festlegen.
- Lokale Sicherungstags `sicherung/<ID>-vor-review-2` und beim Parken `sicherung/<ID>-nach-review-2` (nicht pushen).
- Agenten- und Reviewberichte liegen als Dateien in `.local/reviews/` (codex-run.sh); HANDOFF nach jedem Schritt.

## Öffentliches Repository und Messdaten (E128)
Das GitHub-Repository ist öffentlich. In getrackte Dateien gehören Entscheidungen, Fortschritt, Erkenntnisse und Bewertungen,
nicht: Codex-Session-IDs, Token-/Cache-Werte, Kontingentstände, Agentenprotokolle, interne Messartefakte. Diese liegen nur unter
`.local/` (insbesondere `.local/metriken/`, `.local/reviews/`), das per `.gitignore` ausgeschlossen ist. Historie wird nicht
umgeschrieben; Nicht-Öffentliches wird nicht in andere getrackte Dateien verschoben (auch nicht nach `docs/archiv/`).

## Tests (E27)
TDD verbindlich (E08). Volle Testsuite spätestens bei Abschluss jedes Meilensteins und vor jedem Merge nach `main` erfolgreich;
sonst entscheidet der Manager über volle oder gezielte Läufe. Volle Läufe allein, Ausgabe nach `.local/verify-<stand>/`.
Live-Tests getrennt und opt-in; normale Tests ohne Netzwerk. Browsertests nur Firefox, eine Instanz je Lauf. Werkzeuge:
pytest, Ruff, mypy, Coverage.py, pre-commit, lokales Prüfskript (keine Remote-CI). Tests nie abschwächen.

## Netzwerk und Live-Zugriffe (E23)
Codex arbeitet ohne Netzwerk. Live-Abrufe der Spikes startet der Manager im freigegebenen Rahmen (Testliste, SEC ≤ 2 Anfragen/s
mit User-Agent, yfinance nach Prüfung der Nutzungsbedingungen, wenige IR-Beispieldokumente, Ollama-PC nur nach
Bereitschaftsmeldung). **SEC-Zugriffe erst, wenn der Nutzer die Kontaktadresse in `.env` ergänzt und freigegeben hat** (E32: Adresse nie in Git,
Berichten, Logs; die übrige Entwicklung wird dadurch nicht blockiert). Änderungen am Ollama-PC (z. B. Modelle laden) nur mit Freigabe.
Rohantworten unverändert unter `var/` (nicht in Git); daraus geprüfte kleine Fixtures. Paketinstallation (pip) durch den Manager,
nur kostenfreie Open-Source-Pakete, gepinnt; neue Abhängigkeiten im Auftrag benannt.

## Git (E22)
Initialer Stand auf `main`, Integrationsbranch `develop`. Manager und Codex dürfen auf `develop` und Paketbranches committen,
der Manager merged nach `develop`. Nach `main` nur an Meilensteinen mit Nutzerfreigabe und grüner voller Suite, Tag `v0.x`.
Push von `develop` durch den Manager (E117), sonst nur durch den Nutzer; vor jedem Bericht Prüfung und Push-Empfehlung (E67). Keine History-Rewrites, keine erzwungenen Löschungen. Keine Secrets, `.env`, Rohdaten, Datenbanken, `var/` in Git.

## Steuerdateien
`docs/PLAN.md` (einziger gültiger Plan), `docs/HANDOFF.md` (aktueller Stand, Protokoll), `docs/08_Entscheidungen.md` (einziges
Entscheidungslog, fortlaufend E21 ff.), `docs/STATUS.md` (gemessener Stand mit Status NOT_RUN / SIMULIERT / LIVE /
HISTORISCH_BERICHTET und Beleg), `docs/BEREINIGUNG.md`, `docs/archiv/`, `docs/CHANGELOG.md`. Nur der Manager ändert sie.
Lokale Arbeitsdateien unter `.local/` (prompts, reviews, worktrees, verify-*, berichte, tmp, claude-handoffs).

## Kontext und Berichte
HANDOFF nach jedem Paket, Review, Blocker und jeder Grundsatzentscheidung; Entscheidungen sofort in 08. Sessionwechsel nur per
`/handoff` durch den Nutzer; Hooks unter `.claude/hooks/` sichern den technischen Stand bei Kompaktierung. Zwischenberichte als
HTML in `.local/berichte/` (in Firefox geöffnet) bei jedem Meilenstein, vor Abnahmetests und wenn Entscheidungen anstehen;
Antwortformat `UMSETZEN / ÄNDERN: … / VERWERFEN`. Der Manager arbeitet eigenständig weiter, parkt Pakete mit offenen
Nutzerentscheidungen und fragt nicht nach delegierbaren Detailentscheidungen.
