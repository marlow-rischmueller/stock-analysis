# M2.5 – Yahoo-Kursadapter v1

Nur private, lokale, nicht kommerzielle Nutzung gemäß E38; keine Weitergabe oder
Exportfunktion. Quellenhinweis in jedem archivierten Antwortumschlag:
**Yahoo via yfinance, inoffiziell**. Vertragsversion 1.0.0 bleibt unverändert.
Import und Konstruktion führen weder Abrufe noch `.env`-Zugriffe aus.

`PriceSource` liefert je Ticker und exklusivem Datumsintervall `history`, `splits`
und `dividends`. `YahooPriceSource(cache_dir=...)` ist die explizite Live-Grenze;
nur dort wird yfinance importiert. Die Standardimplementierung verwendet für
alle drei Endpunkte zeitlich begrenzte `history`-Antworten, mit
`auto_adjust=False`, `actions=True`, `repair=False`, `interval="1d"` und
`raise_errors=True`. So erzwingen die Action-Endpunkte keinen zusätzlichen
unbegrenzten `period=max`-Abruf. Jede Antwort wird vollständig als CSV mit Index
serialisiert, bevor die Normalisierung beginnt. Das sind Bibliotheksantworten,
keine originalen HTTP-Bytes. Der JSON-Umschlag bewahrt den CSV-Text unverändert
sowie Ticker, Anfragezeitraum und die gelieferten skalaren Metadaten Währung,
Börse und Börsenzeitzone. Lazy `tradingPeriods` wird nicht aufgelöst, weil dies
zusätzliche Intraday-Abrufe auslösen kann. `SourceSnapshot` enthält UTC-Abrufzeit,
Endpoint und Bibliotheksversion. Kurs-/Action-Herkunft verweist auf diesen Snapshot
und die Originalspalte(n); `PriceBar` besitzt vertragsgemäß nur ein Provenance-Feld.

Unbereinigte OHLC/Volumen erhalten `UNADJUSTED`; ausschließlich die gelieferte
Adjusted Close erhält `SPLIT_AND_DIVIDEND_ADJUSTED`, ohne OHLC oder Volumen.
Keine eigene Bereinigung. Eine vorhandene Adjusted-Close-Spalte mit NaN erzeugt
einen fehlenden Close-Wert; eine fehlende Spalte erzeugt keine zusätzliche Basis.
Währung wird niemals aus der Security übernommen oder durch USD ersetzt.
Fehlende Währung/Börsenmetadaten ergeben archivierte Antworten und eine sichtbare
Lücke ohne neue Kurse/Actions. Datumszuordnung erfolgt in der Börsenzeitzone;
naive CSV-Indizes sind lokale Börsenzeit. Heutige Tageswerte und Intraday-Werte
werden als verzögert gekennzeichnet. Die Standardquelle liefert nur Tageswerte.

Zahlenregel v1: yfinance liefert float; `to_csv()` erhält dessen dezimale
Stringdarstellung, anschließend `Decimal(str(value))`, Quantisierung auf sechs
Nachkommastellen mit `ROUND_HALF_EVEN`. Keine Binär-float-zu-Decimal-Konvertierung.
Quelle für sechs Stellen: Auftrag M2.5/E53; Wahl Half-even: Python-Decimal-Dokumentation
(https://docs.python.org/3/library/decimal.html#rounding-modes), symmetrisches
Runden von Gleichständen. NaN/leere Felder werden `None`, niemals Null.
Volumen wird vor jeder Quantisierung als endliche, nicht negative ganze Zahl
geprüft. Splits werden unabhängig von der Preisrundung exakt über
`Fraction(str(factor))` in Zähler/Nenner zerlegt (Python-Standardbibliothek:
https://docs.python.org/3/library/fractions.html); ungültige/nicht endliche
Faktoren sind Fehler, keine angenäherten Brüche. Nach dem Kürzen dürfen Zähler
und Nenner jeweils höchstens 1000 sein (Quelle: M2.5-review-1). Konfigurierbar
über `split_ratio(..., max_component=...)` bzw. `PriceIngestService` mit
`split_max_component=...`. `0.3333333` wird abgelehnt, niemals zu 1/3 gerundet.

Ein gemeinsamer Prozess-Limiter begrenzt standardmäßig Endpunkt- und interne
HTTP-Anfragen auf mindestens 1 s Abstand; konfigurierbar auf größere Werte.
429/Netzfehler setzen mindestens 30 s Pause, auch vor der nächsten Anfrage nach
endgültigem Fehlschlag. Höchstens eine Endpunktwiederholung; yfinance-Netzretries
sind abgeschaltet. Nach einem transienten HTTP-Fehler blockiert `HttpGate`
weitere interne HTTP-Aufrufe desselben Versuchs. Neue Versuche teilen den Limiter.
Quelle: M2.5-Auftrag und M1.3-Spike-README. curl_cffi verwendet lediglich TLS-
Impersonation, startet keinen Browser. Die yfinance-Singleton-Nutzung ist
prozessintern serialisiert; Sessions werden auch bei Fehlern geschlossen.
Fehlermeldungen des Ingest enthalten ausschließlich Exception-Typen.

`PriceIngestService(source, repository, archive, assignment=...).update(security)`
ist ein expliziter Backend-Aufruf. Die TickerAssignment wird benötigt, da
Security vertragsgemäß keinen Ticker enthält. Default: zehn Jahre beim ersten
Lauf, danach zehn gespeicherte Handelssitzungen vor dem letzten Handelstag.
Bei zu kurzer Historie wird anhand `is_trading_day(date)` zurückgezählt, mindestens
bis zum ersten gespeicherten Tag. Defaultkalender ist Montag–Freitag; Feiertage
werden nicht erfunden. Für exakte Feiertagslücken und kurze Bestände muss der
Aufrufer einen Börsenkalender als reine Funktion injizieren. `overlap_days`,
`history_years` und ein expliziter `start` sind konfigurierbar. Quelle: M2.5-Auftrag.

Alle Snapshots, Preise und Actions eines erfolgreichen Updates gelangen in
einen Writer-Batch. Migration 0002 ergänzt die Beobachtungsidentität: jeder neue
Snapshot erzeugt eine eigene Kurs-/Action-Revision, auch bei identischem Wert
oder Rückkehr auf einen früheren Wert. Identische Wiederholung desselben
Snapshots bleibt idempotent. `prices(..., basis=...)` und `corporate_actions`
liefern den zuletzt abgerufenen Stand je Tag/Basis bzw. Ex-Tag/Action-Art;
`prices_as_of`/`corporate_actions_as_of` den Stand bis einschließlich Abrufstichtag.
`price_revisions`/`corporate_action_revisions` liefern die Beobachtungshistorie.
Details und Gleichstandsregel im Speicher-README. Bei Provider-/Normalisierungsfehlern
vom Typ `PriceError` werden bereits empfangene Snapshots in einem einzelnen Batch
gespeichert, ohne Teilmengen von Preisen oder Actions zu schreiben.

`plausibility` ist rein und verändert keine Daten. Ergebnis: Warnungen mit Code,
Security und Handelstag. Regeln: High ≥ Open/Close, Low ≤ Open/Close, Preise > 0;
mehr als fünf fehlende Handelstage zwischen Beobachtungen; Close-Sprung ≥ ±50 %
ohne Split am Tag. Die beiden Schwellen und der Kalender sind konfigurierbar,
Quelle: M2.5-Auftrag. Vergleiche trennen Securities und Preisbasen; bei Revisionen
wird die letzte Beobachtung des Tages verwendet. Kein Ersatz fehlender Werte.

Kein eigener Scheduler: Der spätere App-Job ruft den Service täglich nach
Börsenschluss gemäß 13/E10 auf; M2.7 verantwortet Laufzeit/Catch-up.
Offline-Tests verwenden ausschließlich handgeschriebene Fixtures/Fakes und
blockieren Python-Sockets. Optionaler Manager-Smoke: `pytest -m live
tests/live/test_yahoo_prices.py` (MSFT, fünf Kalendertage), niemals im Standardlauf.
Alle Quellenangaben oben sind offline dokumentiert, nicht neu online geprüft.

M2.12: Während des serialisierten Adapterabrufs werden `yfinance` und vorhandene
Unterlogger deaktiviert und auf ein Niveau oberhalb CRITICAL gesetzt. Die
Einstellungen werden auch bei Exceptions wiederhergestellt; neu erzeugte
Unterlogger erben währenddessen das sichere Niveau. Keine Änderung des
Root-Loggers, anderer Bibliotheken oder der bereinigten Service-Exceptions.
