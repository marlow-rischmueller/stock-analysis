# M1.2 – SEC-EDGAR-Spike (nicht produktiv)

Status: **OFFLINE GETESTET**, Live-Ergebnisse stehen aus. Keine zusätzlichen
Abhängigkeiten; HTTP ausschließlich über `urllib`. Kein Browser, keine Datenbank,
keine Produktiv-Provider und kein iXBRL-Parsing.

Der Manager startet aus dem Repository mit installiertem Projekt bzw. `PYTHONPATH=src`:

```bash
python -m spikes.sec.collect --env-file <pfad> --out var/spikes/sec/lauf-1 --filings 2
python -m spikes.sec.analyze var/spikes/sec/lauf-1 --out var/spikes/sec/lauf-1/bericht.md
```

Nur der explizite `--env-file`-Pfad wird an `Settings(_env_file=...)` übergeben;
der Spike sucht keine `.env`. Umgebungsvariablen haben gemäß Settings Vorrang.
Ohne plausiblen Kontakt scheitert die Initialisierung vor HTTP und Archivzugriff.
Der User-Agent entsteht ausschließlich durch `Settings.sec_user_agent()`.
Kein Logging von Requests, Headers oder fremden Exceptions; auch argparse-Fehler
bleiben generisch. Erkannte Kontakt-Echos (auch Großschreibung, URL-Kodierung,
UTF-16 und gzip) werden vollständig gesperrt, statt Rohbelege zu verändern.
Das ist die notwendige Ausnahme von der Roharchivierung; im Manifest steht nur
ein generischer Sperrgrund. Es gibt keine Garantie für beliebige fremde Kodierungen.

`--tickers MSFT BRK-B JPM O` beschränkt auf einen Teil der freigegebenen Testliste
aus `docs/13_Betrieb_Automatisierung.md`. Standard: alle 16 Ticker. `--filings 0`
überspringt HTML; sonst die neuesten N 10-K/10-Q **insgesamt pro Ticker** nach
Filing-Datum aus `filings.recent` (Standard 2). Keine historischen Submissions-
Shards, Amendments oder zusätzlichen Originaldokumente herunterladen.
Accession Number bleibt im Submissions-Beleg, Download-URL und HTML-Dateipfad.

Archiv: `company_tickers.json`, `<ticker>/submissions.json`,
`<ticker>/companyfacts.json`, `<ticker>/filings/<accession>/<primaryDocument>`,
`manifest.json`, `mapping.json`. Alle HTTP-Antwortkörper werden unverändert
einschließlich gzip gespeichert, SHA-256 bezieht sich auf diese Bytes. Auch
HTTP-Fehlerantworten erhalten separate Belege (`.http-<Versuchsindex>`), sofern
sie keinen erkannten vertraulichen Inhalt enthalten. Metadaten pro Versuch:
URL, UTC-Zeit, Status, Content-Type/-Encoding, Größe, Laufzeit, Hash und generischer
Fehler. Vorhandene Rohdateien werden nie überschrieben oder erneut abgerufen;
Cache-Lesen benötigt einen erfolgreichen Manifest-Eintrag und passenden Hash.
Bei unvollständigem/defektem Cache einen neuen Zielordner verwenden.
Unterbrochene Läufe sind kein transaktionales Archiv.

Ein Collector drosselt **sämtliche** Anfragen des sequenziellen Laufs, einschließlich
Ticker-Mapping, HTML und Wiederholungen. Standard 2/s über
`SEC_MAX_REQUESTS_PER_SECOND`, gültig `>0` bis hart `<=10`. Keine parallelen Läufe.
Für 403/429/5xx maximal zwei Wiederholungen mit 10/20 Sekunden Wartezeit;
der Cooldown gilt auch für den nächsten Endpunkt nach endgültigem Fehlschlag.
Timeout aus `HTTP_TIMEOUT_SECONDS` (Settings-Standard 30 s).
Redirects sind gesperrt, damit der Kontakt-Header nicht weitergereicht wird.
Transportfehler werden ohne Wiederholung generisch protokolliert.

## Analyse v1 und vorläufige Parameter

Quelle/Begründung: Auftrag M1.2, `docs/03_Datenquellen.md` (SEC und
XBRL-Normalisierung), `docs/10_Kennzahlen_Scores.md` und die dort bevorzugten
offiziellen SEC-Endpunkte. Referenzen für die spätere Live-Prüfung:
[SEC EDGAR APIs](https://www.sec.gov/search-filings/edgar-application-programming-interfaces),
[SEC API-Dokumentation](https://www.sec.gov/edgar/sec-api-documentation).
Diese Links wurden im Offline-Auftrag nicht abgerufen.

Prioritäten in `analyze.TAGS`, explizit in jedem Bericht; erster Tag mit Daten
gewinnt für das gesamte Konzept, keine stille Mischung über Alternativen:

|Konzept|Priorität (Namespace `us-gaap`, außer `dei`)|
|---|---|
|Umsatz|Revenues → RevenueFromContractWithCustomerExcludingAssessedTax → RevenueFromContractWithCustomerIncludingAssessedTax → SalesRevenueNet|
|Nettoergebnis|NetIncomeLoss|
|Operatives Ergebnis|OperatingIncomeLoss|
|Verwässertes EPS|EarningsPerShareDiluted|
|Aktiva / Passiva|Assets / Liabilities|
|Eigenkapital|StockholdersEquity → StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest|
|Cash|CashAndCashEquivalentsAtCarryingValue|
|CFO|NetCashProvidedByUsedInOperatingActivities|
|Capex|PaymentsToAcquirePropertyPlantAndEquipment|
|Langfristige Schulden|LongTermDebt → LongTermDebtNoncurrent|
|Aktienzahl|dei:EntityCommonStockSharesOutstanding → us-gaap:CommonStockSharesOutstanding|

Alternativen sind **keine fachlichen Synonyme** (u.a. Steuern, Minderheiten,
Schuldenumfang und Stichtag der Aktienzahl). Der gewählte Tag bleibt sichtbar;
keine Bewertung oder sektorübergreifende Vergleichbarkeit daraus ableiten.
`--tags <json>` ersetzt die Tabelle vollständig (Objekt: Metrik-ID → geordnete
Liste von `namespace:Tag`). Eigene Tags können so untersucht werden;
Dimensions-/Share-Class-Normalisierung bleibt außerhalb des Spikes.

Inklusive Periodenlänge: Q 75–105, H1-YTD 160–200, 9M-YTD 250–290,
FY 350–380 Tage. Vorläufige tolerante Fenster um die im Auftrag vorgegebenen
90/181/273 Tage sowie 52/53-Wochen-Geschäftsjahre. Konfigurierbar über
`--windows <json>`, z.B. `{"q_min":80,"q_max":100}`; Auswahl im Bericht.
FY-Abdeckung zählt Jahresperioden aus 10-K/10-K/A; Quartale zählen nur diskrete
Perioden, YTD separat. `fy`/`fp` geben häufig das einreichende Geschäftsjahr an,
nicht das Jahr der vergleichenden Periode: Dauerfakten verwenden daher start/end.
Stichtagsfakten haben keine Periodenlänge; ihre FY-/Quartalszuordnung über `fp`
ist eine beschränkte Abdeckungsheuristik, keine produktive Normalisierung.
Zahlen werden je Einheit und Periode dedupliziert, unterschiedliche Einheiten
nicht addiert. `period_types` zählt dagegen sämtliche Belege einschließlich Revisionen.

Q4 = FY − (Q1 + Q2 + Q3) ausschließlich bei drei lückenlosen diskreten Quartalen
mit identischer Einheit, Accession und Filing-Datum wie FY; vorhandenes 9M-YTD
muss exakt zur Summe passen. Sonst „nicht ableitbar“. Vorjahreswerte werden nicht
mit später revidierten Quartalen vermischt. EPS wird wegen unterschiedlicher
gewichteter Aktienzahlen nicht additiv abgeleitet. Keine Q2/Q3-Ableitung aus YTD.
Diese konservative Regel kann reale Q4-Ableitungen verhindern; Lücken bleiben sichtbar.

Restatement-Fall = gleiche Einheit/start/end, abweichende Werte und mehrere
Accession-/Filing-Paare (keine Aussage über die Ursache, etwa Rundung oder Split).
Alle Versionsbelege bleiben erhalten; die Abdeckungsansicht wählt pro Periode
die zuletzt eingereichte Version, keine historische As-of-Sicht. CSV enthält
alle Beispiele, Werte und Filing-Bezüge. Markdown enthält Matrix, Q4-Ergebnisse,
fehlende Konzepte für JPM/O/BRK-B, Share Classes und archivierte Datenmengen.
Keine zehn Jahre Vollständigkeit unterstellen: FY-Anzahl und Periodengrenzen
zeigen die tatsächliche Abdeckung; kein Auffüllen fehlender Werte.

**BRK-B/Share Classes:** Offline-Fixture prüft exaktes SEC-Tickersymbol `BRK-B`,
CIK-Padding `0001067983` und gemeinsame Emittenten-CIK mit `BRK-A`.
Das ist **kein Live-Nachweis**. `mapping.json` und der Bericht dokumentieren
beim Manager-Lauf alle SEC-Ticker derselben CIK. Companyfacts sind Emittenten-
daten; Aktienzahl/EPS nicht ungeprüft einer Aktienklasse zuweisen.

## Offline-Prüfung

Handgeschriebene Fixtures unter `tests/spikes/test_sec.py`; injizierbare HTTP-
Funktion/Uhr, keine Netzwerkverbindung und nur reservierter synthetischer Kontakt.
Im Git Bash gemäß Auftrag:

```bash
export TEMP="$PWD/tmp" TMP="$PWD/tmp"; mkdir -p tmp
export SECRET_GUARD_ENV_FILE="$PWD/tmp/test.env"
printf '%s\n' 'SEC_CONTACT_EMAIL=kontakt.test@example.invalid' > "$SECRET_GUARD_ENV_FILE"
bash tools/check.sh
```

Live-Ausführung erfolgt ausschließlich durch den Manager, keine Live-Tests im
Offline-Lauf. Produktive Übernahme und Freigabe bleiben dem Manager vorbehalten.
