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
Keine Vorgängerverknüpfungen aus Tickerähnlichkeit oder formerNames ableiten;
E44 verlangt offizielle Belege oder manuelle Bestätigung. E49 fehlt im gelieferten
Entscheidungsstand (endet bei E48).

`download_document(filing, ticker=..., test_list=...)` prüft Mitgliedschaft,
Ticker/CIK-Zuordnung und kanonische Filing-URL vor dem Download. Kein Parsing und
keine KI. `BRK.B`/`BRK-B` normalisieren nur die Schreibweise, keine Aktienklassen.

Parameterquellen: M2.3-Auftrag, docs/03_Datenquellen.md,
docs/13_Betrieb_Automatisierung.md, spikes/sec/README.md (nur Referenz, kein Import).
Keine externen Quellen im Offline-Auftrag abgerufen. Für M2.4 offen: Tag-/Periodenwahl,
YTD/diskrete Quartale und As-of-Revisionsregeln; Originalwerte und Statistik erhalten.
