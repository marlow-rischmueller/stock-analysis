# M2.7/M2.16 – Jobs und Freigaben (JOBS_VERSION 1.0)

Der Backend-Prozess besitzt genau einen `WriterService` und einen `Scheduler`.
`JobStore(writer)` verwendet ausschließlich dessen serialisierte Transaktionen.
Migration `0003_jobs.sql` ergänzt operative Tabellen; 0001/0002 bleiben unverändert.
Migration `0004_job_columns.sql` (M2.16, additiv) spiegelt `kind`, `job_key` und
`status` aus dem JSON in Spalten (Backfill vorhandener Zeilen, Index auf
`(kind, job_key)`) und ergänzt `job_control.changed_at`. Weil DuckDB frisch
aktualisierte Zeilen nicht in derselben Transaktion indexieren kann, baut 0004
`job_record` einmalig in Einfügereihenfolge (rowid) neu auf; die Historie bleibt
vollständig erhalten (E61). `status` bleibt unindiziert, damit Updates in place
erfolgen und die rowid-Reihenfolge (FIFO, Historie je Schlüssel) stabil bleibt.
Die vorhandene Migrationserkennung prüft LF-kanonisierte SHA-256-Prüfsummen.
Versionierte, eingefrorene Pydantic-Verträge liegen als JSON in DuckDB und bleiben
der Vertrag; Abfragen offener Jobs, Claim, Wiederherstellung und `status(kind, key)`
filtern in SQL statt die gesamte Historie zu parsen. Ausgelegt für das kontrollierte
MVP-Universum, keine Skalierungszusage für 500 Firmen.

## Verwendung und Lebenszyklus

1. `JobStore.set_company(Company(id=..., ticker=..., download=False, ai=False))`
   speichert die vertrauenswürdige Firmenzuordnung und getrennte Freigaben.
2. `enqueue([JobRequest(...)], config=...)` reiht atomar ein.
   Identität: `(kind, key)`, Firma und Provider müssen dabei übereinstimmen.
   Höhere numerische Priorität gewinnt, der früheste Termin bleibt erhalten;
   `data_change` bleibt beim Zusammenführen erhalten. Eine abgeschlossene Arbeit
   kann erneut eingereiht werden.
   **Folgeauftrag (M2.16, E11):** Läuft der Schlüssel gerade (`running`), bleibt der
   laufende Job unverändert und es wird genau ein wartender Folgejob (`queued` bzw.
   `blocked`) angelegt; weitere Einreihungen während des Laufs werden in diesen
   Folgejob zusammengeführt. Je Schlüssel gibt es höchstens einen laufenden und
   einen wartenden Job. Der Folgejob wird erst nach Abschluss des laufenden Jobs
   beansprucht und unterliegt Freigaben, Massenaufnahme-Sperre, Provider-Circuit und
   der E11-Tagesgrenze wie jeder Job. Endet der laufende Job mit einem Fehler, der
   sonst wiederholt würde, übernimmt der Folgejob die Wiederholung (ein offener Job,
   Termin frühestens nach dem Backoff, höhere Priorität und `data_change` bleiben).
   Findet die Wiederherstellung nach Neustart einen `running`-Job mit Folgejob, endet
   der unterbrochene Lauf `failed/interrupted` und der Folgejob übernimmt ihn
   (Termin spätestens jetzt, höhere Priorität, `data_change` bleibt).
3. Optional `schedule(request, interval=..., config=...)` registriert einen
   persistenten Termin. Ohne Intervall gelten nur die unten genannten Standards.
4. `Scheduler(store, handlers, clock=..., config=...).start()` stellt unterbrochene
   Läufe wieder her und fasst überfällige Termine pro Schlüssel zu einem Job
   (`catch_up`) zusammen. Danach ruft allein die laufende App `tick()` auf.
   Der nächste Termin liegt nach dem aktuellen Zeitpunkt; ausgefallene Intervalle
   werden nicht einzeln wiederholt. Reguläre Folgetermine heißen `schedule`.
5. `stop()` verhindert weitere Claims; bereits beanspruchte synchrone Handler
   dürfen fertiglaufen. Die App wartet auf laufende `tick()`-Aufrufe und schließt
   danach den Writer. Es gibt keinen eigenen Thread, Dienst, Browser oder Adapter.
   Stop/Start derselben Scheduler-Instanz stellt aktive Handler nicht erneut zu.

`Handler.run(job) -> Result()` meldet Erfolg; `Result(error=ErrorClass.TRANSIENT)`
meldet einen klassifizierten Fehler. Unbekannte Exceptions werden ohne Text als
`unexpected` gespeichert, falsche Rückgabetypen als `contract`. Handler müssen
wiederanlauffähig/idempotent sein: ein Prozessabbruch kann nach einer externen
Wirkung, aber vor dem gespeicherten Erfolg liegen. Keine Exactly-once-Zusage.

Beim Claim werden Versuchszahl und letzter Versuch dauerhaft erhöht. Ein beim
Prozessneustart verbliebener `running`-Job wird `queued` mit `interrupted`, ohne
den gezählten Versuch zurückzunehmen; bei ausgeschöpftem Budget wird er `failed`.
Die Wiederherstellung erfolgt einmal je Scheduler-Instanz, vor der Verarbeitung.
Keine zweite Scheduler-Instanz für denselben App-Writer betreiben.

`jobs()` zeigt die Historie; `status(kind, key)` liefert letzten Versuch/Erfolg,
offenen Status, Fehlerklasse und frühesten offenen/registrierten Termin für M2.8.
`approvals(company_id, config=...)` zeigt Testlistenstatus und effektive Freigaben.
`mass_intake()` zeigt die globale Massenaufnahme-Freigabe mit Änderungszeitpunkt.
`cancel(id)` beendet wartende/gesperrte Jobs; laufende Handler werden nicht
gewaltsam unterbrochen. `reset_circuit(provider)` ist eine bewusste Backend-Aktion.

## Konfiguration und Quellen

Für Registrierung, Einreihen und Scheduler dieselbe `JobsConfig` verwenden.
Konfiguration ist explizit; dieses Paket lädt keine `.env` und kein Netzwerk.

| Parameter | Standard | Quelle / Begründung |
|---|---|---|
| `market_close` | 16:05 America/New_York | [13, E10](../../../docs/13_Betrieb_Automatisierung.md): nach Börsenschluss; vorläufiger Puffer von 5 Minuten nach regulär 16 Uhr |
| Kurstermine | nächster Werktag ab frühestem Termin, dann täglich | E10; nur `prices`, `prices_market_schedule=True` |
| `corporate_actions_seconds` | 86400 | E10: Dividenden/Splits täglich |
| `sec_submissions_seconds` | 3600 | E10: SEC-Filing-Metadaten stündlich |
| übrige Typen | kein automatisches Intervall | SEC-Fundamentaldaten, Dokumente, KI und Bewertungen erfordern Ereignis/manuellen Auftrag oder explizites Intervall; keine künftigen Provider-Typen vorwegnehmen |
| `max_attempts` | 3 insgesamt | vorläufige technische Wahl: ein Erstversuch und zwei Wiederholungen begrenzen Providerlast |
| `backoff_seconds`, `max_backoff_seconds` | 60, 3600 | vorläufig: `min(3600, 60 × 2^(Versuche−1))`; bei Standardbudget Wartezeiten 60/120 Sekunden, keine Abrufschleife |
| `provider_limit` | 1 | Auftrag: höchstens ein laufender Job je Provider; explizite Overrides über `provider_limits=(("provider", 2),)` |
| `max_unapproved_companies` | 16 | vorläufige E09-Schutzgrenze entsprechend Größe der Testliste; keine Freigabe für S&P 500 |
| `test_tickers` | MSFT, AAPL, GOOGL, AMZN, NVDA, KO, COST, CAT, XOM, JNJ, V, F, CRM, BRK-B, JPM, O | 13, E09; konfigurierbares unveränderliches Set |
| `holidays` | leer | explizite lokale Handelsschließtage; keine Kalender-Downloads; ohne Pflege können Feiertage als Handelstage gelten |
| `tick(max_jobs=...)` | 100 | technisches Arbeitsbudget pro Aufruf, damit die App die Steuerung behält |

Zeitzone: bevorzugt Standardbibliothek `ZoneInfo("America/New_York")`.
Falls Windows keine IANA-Datenbank bereitstellt, gilt ohne neue Abhängigkeit eine
begrenzte US-Regel ab 2007 (zweiter Sonntag März / erster Sonntag November;
vor 2007 expliziter Fehler). Regelquelle: [NIST, Daylight Saving Time](https://www.nist.gov/pml/time-and-frequency-division/popular-links/daylight-saving-time-dst).
Reguläre US-Handelszeit: [NYSE, Hours & Calendars](https://www.nyse.com/markets/hours-calendars).
Diese Quellen sind Regelreferenzen; das Paket ruft sie nicht ab. Verkürzte
Handelstage werden durch den konservativen 16:05-Termin erst später verarbeitet;
keine Garantie, dass der jeweilige Provider dann bereits aktuelle Daten liefert.
Catch-up darf einen bereits fälligen Werktagslauf auch am Wochenende nachholen.

## Schutzregeln

Dokumente benötigen `download`, KI benötigt `ai`, außer für die Testliste.
Unbekannte Firmen erhalten keinen Testlistenstatus allein durch ihre ID.
Watchlist-Zugehörigkeit erteilt keine Freigabe. Fehlende Freigaben erzeugen sichtbar
`blocked` / `missing_approval` / „Freigabe fehlt“. Vor jedem Claim wird erneut
geprüft; Erteilung/Widerruf wirkt beim nächsten Claim. Strukturierte SEC-Daten
und Kurse sind regulär erlaubt.

Die globale Massenaufnahme zählt verschiedene bislang eingereihte oder terminierte
Firmen ohne Testlistenstatus und ohne manuelle Aktionsfreigabe, auch über getrennte
Batches und Neustarts. Überschreitung lehnt den gesamten Auftrag mit
`MassIntakeError` ab. Die globale Nutzerfreigabe ist eine eigene, widerrufbare
Backend-Aktion: `approve_mass_intake(now)` / `revoke_mass_intake(now)` (zeitzonen-
behafteter Zeitpunkt, persistiert in `job_control`, sichtbar über `mass_intake()`).
Der frühere Nebeneffekt `mass_approved=True` in `enqueue`/`schedule` entfällt (M2.16),
damit Einreihen nie stillschweigend eine dauerhafte Freigabe erteilt. Nach Widerruf
werden neue Aufträge über der Grenze wieder abgelehnt; bereits eingereihte Jobs und
Termine bleiben bestehen. Vor 0004 erteilte Freigaben bleiben wirksam (Zeitpunkt
unbekannt). Die Freigabe hebt keine Dokument-/KI-Freigabe auf. Diese Parameter dürfen später nur über vertrauenswürdige
Backend-Aktionen nach Nutzerfreigabe gesetzt werden, ebenso die Firmenfreigaben.

`forbidden` (einschließlich HTTP 403) beendet den Job sofort und öffnet einen
persistent sichtbaren Provider-Circuit; weitere fällige Jobs werden
`blocked/provider_circuit`. `contract` und fehlende Handler enden sofort `failed`.
Andere Handlerfehler werden begrenzt wiederholt; niemals Exceptiontexte, URLs,
Header oder Secrets in das Ergebnis übernehmen. Identitätsfelder enthalten
ausschließlich interne IDs und Provider-Namen, keine URLs/Zugangsdaten.

E11 reserviert beim Claim einen Handelstag in New York je Firma, über alle
Security-Schlüssel und Neustarts. Automatische `valuation_price_driven`-Versuche
(auch Wiederholungen nach Fehler/Abbruch) zählen konservativ als Tageslauf;
ein weiterer Versuch wartet bis zum nächsten Handelstag. `valuation_manual`
und `data_change` sind ausgenommen. Ein manueller Trigger am automatischen Typ
umgeht die Grenze nicht. Neue Fundamentaldaten können gezielt über `data_change`
eingereiht werden; diese vertrauenswürdige Klassifikation ist Aufgabe des Backends.

## Prüfung

Nur Fake-Handler und temporäre Datenbanken, kein Netzwerk/Produktionsbestand.
Tests zuerst unter `tests/unit/jobs/`; `bash tools/check.sh` mit den vom Auftrag
vorgegebenen TEMP/TMP- und Secret-Guard-Testpfaden, ohne `--basetemp`.
Verbindliche Architektur-/Speicherquellen: [02](../../../docs/02_Architektur.md),
[11](../../../docs/11_Datenmodell.md), [08 E09–E11/E49](../../../docs/08_Entscheidungen.md).
