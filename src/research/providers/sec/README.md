# M2.3 – SEC-Adapter

HTTP ausschließlich über urllib; Unit-Tests verwenden Fake-Transporte und sperren
Socket-Erstellung. Keine implizite `.env`-Suche und keine automatischen Abrufe
beim Erzeugen von Client oder Service. Kein Live-Smoketest implementiert.

## Verwendung und Speicher

`SecClient(settings, repository, archive)` nutzt Repository/WriterService und
RawArchive aus M2.2 unverändert. `fetch(url, offline=True)` liest ausschließlich
erfolgreiche, hashgeprüfte Snapshots, auch wenn sie abgelaufen sind. Online werden
frische erfolgreiche Snapshots wiederverwendet. gzip-Erkennung erfolgt anhand
der Magic Bytes; Archiv, Größe und Hash beziehen sich auf unveränderte Rohbytes.
Jede archivfähige HTTP-Antwort erhält einen Snapshot, auch Fehlerantworten.
Netzfehler ohne Antwort haben keinen Snapshot.

Kontakt-Echos werden vor dem Archivieren gesperrt: unabhängig von Schreibweise,
auch prozentkodiert, UTF-8/UTF-16 und gzip. Beliebige proprietäre Kodierungen sind
nicht abgedeckt. Header und fremde Transportfehlermeldungen werden weder geloggt
noch gespeichert. Der Adapter loggt selbst nichts. Für Anwendungslogger den
vorhandenen `ContactRedactionFilter(settings)` gemäß `research.config` verwenden.

## Konfigurierbare Parameter und Quellen

Alle Standardclients teilen einen threadsicheren Prozess-Ratenbegrenzer; für
Tests einen gemeinsamen RateLimiter mit Fake-Uhr/Sleep injizieren. Unterschiedliche
injizierte Limiter sind ausschließlich für getrennte Tests gedacht. Jeder Request,
auch Retry, verwendet `Settings.sec_user_agent()` und die konfigurierte Rate
(Standard 2/s, harte Obergrenze 10/s). Ausschließlich HTTPS auf den beiden SEC-Hosts,
keine Queries, Fragmente, Zugangsdaten, fremden Ports oder Pfadtraversierung.
Redirects sind vollständig gesperrt, damit Kontakt-Header nicht weitergereicht werden.
Timeout aus Settings (30 s); urllib-Antwortlimit 100 MB, im Transport konfigurierbar.

Retry gemäß Auftrag: vier Gesamtversuche; exponentiell 1/2/4 Sekunden;
Maximum aus Backoff und Retry-After (Sekunden oder HTTP-Datum), Deckel 60 Sekunden.
Alle Parameter über SecClient konfigurierbar. Retry nur bei 429, 5xx und Netzfehlern.
403 sperrt den Client sofort für seine Laufzeit, ohne Retry; auch Archivfehler
verdrängen die generische Zugriffsmeldung nicht. Sonstige HTTP-Fehler brechen ab.

Frische gemäß M2.3-Auftrag / docs/13: Ticker-Mapping 24 h, Submissions einschließlich
expliziter Shards 1 h, Companyfacts 24 h, unveränderliche Filing-Dokumente unbegrenzt.
`freshness` überschreibt Kategorien oder einzelne Endpoint-URLs in Sekunden;
`None` bedeutet unbegrenzt. Cache-Schlüssel ist die genaue URL. Snapshot-IDs
identifizieren Abrufbeobachtungen; Rohbytes werden über ihren Hash dedupliziert.

## Parser und Import

Parser arbeiten rein auf JSON-Bytes. Companyfacts lesen Integer und Dezimalzahlen
als Decimal; alle Accessions und Originalfelder bleiben erhalten. Keine fachliche
Normalisierung, Periodenableitung oder Revisionsauswahl. Submissions bevorzugen
acceptanceDateTime, sonst filingDate um 00:00 UTC; naive Zeitstempel gelten als UTC.
Die Mitternachtsregel repräsentiert ein Datum und behauptet keine genaue
Veröffentlichungsuhrzeit. Fehlende Pflichtwerte werden gezählt und übersprungen.
Standardformfilter: 10-K/10-Q/8-K/20-F/6-K einschließlich Amendments.

`SecIngestService(client).ingest(ticker_or_cik)` sammelt Snapshots, Filings und Fakten
und schreibt genau einen Repository-Batch. Historische Shards erfordern
`include_historical=True`. Keine impliziten Dokumentdownloads. Bei Fehlern bleiben
Datenbankänderungen aus; bereits archivierte Bytes können als unreferenzierte,
unveränderte Belege verbleiben. Wiederholungen sind über M2.2 idempotent.

Vertrag 1.0.0 verlangt Berichtswährung für Company sowie Aktienklasse,
Handelswährung und historischen Zuordnungsbeginn für Security/TickerAssignment.
Mapping/Submissions belegen diese Angaben nicht vollständig. Der Service meldet
`gaps`, lässt unvollständige Entitäten aus und akzeptiert ausdrücklich belegte
Vertragsobjekte über `company`, `securities`, `assignments`. Company-ID standardmäßig
`sec:<zehnstellige CIK>`. Keine erfundenen USD-, Aktienklassen- oder Datumswerte.
Keine Vorgängerverknüpfungen aus Tickerähnlichkeit oder formerNames ableiten:
`formerNames` belegt nur eine Namensänderung derselben CIK, keine Nachfolge, und wird
höchstens als Namenshistorie ausgewiesen. E44 verlangt offizielle Belege oder manuelle
Bestätigung (siehe Nachfolge unten). HTTP ohne neue Abhängigkeit (E49).

`download_document(filing, ticker=..., test_list=...)` prüft Mitgliedschaft,
Ticker/CIK-Zuordnung und kanonische Filing-URL vor dem Download. Kein Parsing und
keine KI. `BRK.B`/`BRK-B` normalisieren nur die Schreibweise, keine Aktienklassen.

Parameterquellen: M2.3-Auftrag, docs/03_Datenquellen.md,
docs/13_Betrieb_Automatisierung.md, spikes/sec/README.md (nur Referenz, kein Import).
Keine externen Quellen im Offline-Auftrag abgerufen. Für M2.4 offen: Tag-/Periodenwahl,
YTD/diskrete Quartale und As-of-Revisionsregeln; Originalwerte und Statistik erhalten.

## Nachfolge (M2.14b2a/M2.14b2a2, E44/E63/E80/E83)

`succession.py` ist rein bis auf `confirm_succession`, das ausschließlich über die
Repository-Schnittstelle in einem Batch schreibt. `parse_succession_submissions`
liest Hauptdatei oder Shard (alle Formulare, `filingDate`, `reportDate`, `formerNames`;
Zeitstempel wie oben). `derive_succession_candidates` erzeugt je 8-K12B/8-K12G3 einen
Vorschlag (`proposed`); spätere `/A` werden dem vorherigen Ereignis als Amendment
zugeordnet. Vorgänger-CIK nur aus benannten Signalen: (a) `accession_prefix`:
Accession-Präfix einer übergebenen bekannten Emittenten-CIK bei 10-K/10-Q/8-K (inkl. /A)
des Nachfolgers vom Ereignistag bis vor das nächste Ereignis (unbekannte Präfixe, etwa
Filing-Agenten, nie); (b) `periodic_reports_ended`: übergebene Vorgänger-submissions
enthalten einen periodischen Bericht vor dem Ereignis und keinen für eine Periode, die
nach Ereignis + Toleranz endet. Periodisch sind 10-K, 10-Q, die Übergangsberichte 10-KT
und 10-QT (Geschäftsjahreswechsel) sowie deren `/A`; maßgeblich ist das Periodenende
(`reportDate`, fehlt es: Filing-Tag), daher beendet ein späteres Amendment für eine
frühere Periode die Reihe nicht, eines für eine spätere Periode zeigt ihr Fortbestehen. Toleranz Standard 7 Tage (`period_tolerance_days`): 52/53-Wochen-Perioden
enden bis zu sechs Tage neben dem Kalenderstichtag (M2.13); ein nach dem Ereignis
eingereichter Bericht für eine vorher abgeschlossene Periode beendet die Berichtsreihe
nicht. Zusätzlich liegt das letzte Periodenende höchstens `max_predecessor_gap_days`
(Standard 200: Berichte mindestens quartalsweise, über zwei Quartale Lücke = Berichtsende
früher) vor dem Ereignis und nicht vor einem früheren Nachfolgeereignis desselben
Nachfolgers (kein erneuter Vorschlag eines bereits beendeten Vorgängers). Reine
Jahresberichts-Reihen (kein 10-Q/10-QT inkl. `/A` mit Periodenende innerhalb von
`max_annual_gap_days` vor dem Ereignis) nutzen stattdessen `max_annual_gap_days`
(Standard 465 = Geschäftsjahr 365 + längste reguläre 10-K-Frist 90 Tage für
non-accelerated filer, Form 10-K General Instruction A, + 7 Tage 52/53-Wochen-Toleranz,
aufgerundet), damit ein Nur-10-K-Filer nicht systematisch fehlt; ein Quartalsfiler mit
länger zurückliegendem letzten Periodenende bleibt bei 200 Tagen. Mehrere mögliche Vorgänger → `ambiguous`, keine Auswahl; keine → Vorschlag ohne
Vorgänger. `formerNames` nur als `name_history`.

`confirm_succession` (ausdrücklicher Aufruf, Art `cik_change` oder `successor_company`)
setzt den Stichtag auf den Filing-Tag des Ereignisses (überschreibbar nur mit Begründung).
`successor_company` verlangt die Strukturart `link_kind` (merger/spin_off/split_up/
absorption/reorganization/other, kein Standard, E83) und schreibt den `CompanyLink` mit
`kind` = `link_kind` und `effective_on` = Stichtag; `cik_change` lehnt `link_kind` ab und
erzeugt nur `IssuerCikLink`s. Erneute Bestätigung mit anderer Art ist ein Fehler.
`official_filing` nur mit `DocumentEvidence`: Accession in den Nachfolger-submissions,
wörtlicher Auszug ohne Markup kommt im sichtbaren Dokumenttext vor, mindestens 20
sichtbare Zeichen ohne Leerraum. Sichtbarer Text (stdlib `html.parser`, keine Suche im
Roh-HTML): Tags durch Leerraum ersetzt, Entitäten aufgelöst, Leerraum normalisiert;
ausgeschlossen sind HTML-Kommentare (auch mit `>` im Kommentar, unbeendet bis
Dokumentende), Deklarationen und die Inhalte von `head`, `title`, `script`, `style`,
`template`, `ix:header`, `ix:hidden` sowie von Elementen mit `style` `display:none` (Groß-/
Kleinschreibung und Leerraum egal) oder Attribut `hidden`, jeweils samt Teilbaum. Nicht
geschlossene unsichtbare Elemente bleiben bis Dokumentende unsichtbar (konservativ).
Andere Verbergungen (CSS-Klassen, `visibility:hidden`, Schriftgröße 0) erkennt die
Prüfung nicht; sie bleiben Restrisiko der Bestätigung durch den Aufrufer. Ungültiger Beleg ist ein Fehler, keine stille Herabstufung; ohne Beleg
`manual_confirmed` mit Pflichtnotiz. Fehlt die alte `IssuerCikLink`, beginnt sie am
frühesten Filing-Tag der übergebenen Vorgänger-submissions (belegte Untergrenze, kein
erfundenes Datum); ohne solche submissions Fehler. Eine bestehende offene alte
Verknüpfung kann im append-only Speicher nicht beendet werden (Fehler, offener Punkt);
eine bestehende beendete mit anderem Ende als dem Stichtag ist ebenfalls ein Fehler
(keine stille Lücke oder Überlappung).
`HistoryContinuity` nur bei übergebenen Kriterien mit eigenem Beleg. Vor dem Schreiben
Prüfung gegen bestehende Einträge (`validate_issuer_cik_links`, identische Einträge
idempotent, gleicher Schlüssel mit anderem Inhalt Fehler) – kein Teilschreiben.
