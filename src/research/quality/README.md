# M2.6 – Datenqualität v1

`QUALITY_VERSION = "1.0.0"`. Reine, deterministische Prüfungen; frozen
Pydantic-Verträge mit `extra="forbid"`. Keine Korrektur, Speicherung, Settings,
`.env`, Netzwerkzugriffe oder neuen Abhängigkeiten. M2.4/M2.5 und die
Speicherverträge bleiben unverändert. Data Quality ist **separat** von Quality,
Investment Score und Bewertung (03, 05, 10). Gewichte und Heuristiken sind
**unvalidierte, konfigurierbare Vorschläge**, keine Fehlerwahrscheinlichkeit.

```python
from research.quality import QualityConfig, evaluate

quality = evaluate(
    normalized,
    config=QualityConfig(),
    prices=selected_prices,
    actions=selected_actions,
    security_id="issuer-common",
)
```

`normalized` kommt aus M2.4. Eine Firma und ein UTC-Stichtag sind verbindlich;
fremde Firmen oder später eingereichte Fakten werden zurückgewiesen. Kurse und
Actions liefert der Aufrufer bereits revisionsbereinigt, etwa über
`Repository.prices_as_of(..., basis=...)` und `corporate_actions_as_of(...)`.
Der Kern öffnet keine Datenbank. Zusätzlich werden spätere Handelstage,
Ex-Tage und Abrufzeitpunkte ausgeschlossen. `security_id` grenzt eine
Aktienklasse ein; ohne eindeutige Security erklären Splits keinen Aktienzahlsprung.
M2.5-Plausibilitätsregeln werden unverändert aufgerufen, einschließlich des
injizierbaren Börsenkalenders (Standard Montag–Freitag, keine erfundenen Feiertage).

Jeder Befund enthält Regel-ID, Schwere, Prüfstatus, Kennzahl, Periode, Messwerte,
Toleranz (bei nichtnumerischen Regeln `None`), Begründung und Quellennachweise.
`passed`-Befunde dokumentieren erfolgreiche Abgleiche. Fehlende Evidenz wird
`not_assessable`, abweichende Definition `not_comparable`; beides zählt nicht
als erfolgreicher oder fehlgeschlagener Abgleich. Originalwerte bleiben erhalten.

## Regeln und Standardparameter

Alle Parameter stehen in `QualityConfig` und vollständig im Ergebnis/Bericht.
Die Quellen sind offline dokumentiert, in diesem Auftrag nicht online geprüft.

|Regel|Standard / Bedeutung|Quelle / Begründung|
|---|---|---|
|`balance`|`abs(A − L − E_inkl_NCI) <= abs(A) * 0.005`; Überschreitung critical|Auftrag M2.6, 03 Qualität; Bilanzidentität, 0,5 % vorläufige Rundungs-/Abgrenzungstoleranz|
|Bilanzableitung|Nur berichtet oder exakte Addition `equity + noncontrolling_interest` ohne Annahmen; L aus L&SE−EK und EK ohne Minderheitenbeleg nicht prüfbar|E52, M2.4-Formeln; keine Selbstbestätigung einer Gleichung oder Annahme|
|`unit`, `currency`, `per_share_unit`|critical bei gemischten/falschen Einheiten, Währung erwartet USD; EPS USD/shares|M2.4 versioniertes Mapping, E44/E52; keine automatische Währungsumrechnung|
|`negative`|revenue, assets, shares_outstanding, weighted_shares_diluted < 0: critical|Auftrag M2.6; Größen definitionsgemäß nichtnegativ; Verlust/Eigenkapital dürfen negativ sein|
|`capex_sign`|positive_outflow; negativer Capex warning, keine Umkehrung|M2.4-Tags `PaymentsToAcquirePropertyPlantAndEquipment`/`PaymentsToAcquireProductiveAssets`, FASB-Taxonomie; M2.4 erhält Originalvorzeichen; negative_outflow alternativ konfigurierbar|
|`conflict`|Abweichende normalisierte Werte derselben Periode nach As-of: critical|Auftrag M2.6, E44; Revisionen vor der Auswahl sind keine Konflikte|
|`quarter_sum`|Q1–Q4 gegen FY; relative Toleranz 0,005; Überschreitung warning|Auftrag M2.6; gleiche Definition/Einheit, lückenloser Zeitraum; nur vier berichtete Quartale und berichtetes FY; EPS/Aktien-Durchschnitte sind nicht additiv|
|`missing_quarters`, `year_gap`|fehlende diskrete Quartale bis zum letzten bekannten Slot (bei abgeschlossenem FY alle vier) bzw. innere Jahreshistorienlücken: warning|03: zehn Jahre anstreben, Lücken anzeigen; keine Nullergänzung oder Warnung vor zukünftigen Quartalen|
|`outlier`|größerer Absolutwert > 10 × kleinerer, oder Vorzeichenwechsel konfigurierter stabiler Größen: warning|Auftrag M2.6, vorläufige Plausibilitätsheuristik; beide Richtungen, Null→Nichtnull eingeschlossen; nie Korrektur|
|Jahresvergleich|gleiche Einheit, aufeinanderfolgende Geschäftsjahre, Enddaten 350–380 Tage auseinander|E52/M2.4-FY-Fenster; Zwischenstände nicht mit Jahresendständen vergleichen|
|`shares_split`|absolute relative Änderung >= 0,5 ohne Split derselben Security im Intervall: warning|Auftrag M2.6/M2.5-Sprungheuristik; auch unterjährige Instant-Stände; Splitbeleg erklärt nur das Vorhandensein einer Kapitalmaßnahme, keine exakte Verwässerungszerlegung|
|`source_difference`|SEC vs. explizit vergleichbare Zweitquelle; `abs(SEC − other) <= abs(SEC) * 0.01`|03 Quellenhierarchie, Auftrag M2.6; 1 % vorläufige Abgleichstoleranz für Rundung; Definitionen/Einheiten/Perioden müssen passen|
|`price.*`|M2.5 `plausibility`: 5 fehlende Handelstage, Sprung >= 0,5, OHLC/positive Kurse|M2.5-Auftrag/README; keine duplizierte Prüfung|

FASB-Referenz des vorhandenen Mappings: https://xbrl.fasb.org/us-gaap/2025/ .
Schwellen sind inklusive, außer dem ausdrücklich **größer als** definierten
Ausreißerfaktor. Bei Nullbasis beträgt die relative Abgleichstoleranz absolut
Null; beide Nullwerte bestehen den Abgleich.

`SecondarySource` ist das optionale Adapter-Protokoll; dessen `values(company_id,
as_of)` liefert `SecondaryValue`. Der Aufrufer übergibt die Werte als `secondary=`.
Kein Adapterabruf im reinen Kern. `comparable` und `definition` sind verpflichtend:
Ein Quellenname allein belegt keine vergleichbare Definition. Beide Werte,
Einheiten, Provenienzen und Begründung bleiben im Befund; SEC bleibt führend.

## Bewertungssperre

`critical_inputs` enthält Listen je Modul; Standardmodul `general`: revenue,
net_income, cfo, capex, **shares_outstanding**, equity, assets. Der Vorschlag
„shares“ wird damit auf die bestehende M2.4-Kennzahl abgebildet. Andere Module
können ausdrücklich weighted_shares_diluted verlangen. `module=` wählt die Liste;
bei nur einem konfigurierten Modul ist dieses der Standard, sonst `general`.
Unbekannte Module werden abgelehnt.

`critical_basis="annual"` verwendet den neuesten FY-/Instant-Wert, ersatzweise
den neuesten vorhandenen Periodenslot. Fehlende diskrete Quartale verdecken keinen
berichteten Jahreswert. `latest` berücksichtigt alle Slots, `ttm` verwendet
M2.4-TTM einschließlich dessen fehlend/nicht-anwendbar-Status. Kein Rückgriff von
einem neueren fehlenden Jahreswert auf einen älteren vorhandenen Jahreswert.

`not_reported` oder critical bei einer Pflichtkennzahl sperrt die Bewertung
mit Gründen. Ein Bilanzkonflikt betrifft alle kritischen Bilanzinputs.
Auch historische kritische Befunde sperren konservativ, bis sie geprüft sind.
`not_applicable` sperrt nicht und wird aus der Vollständigkeit ausgeschlossen;
`sector_model` fordert ein Sektormodell. Ein solcher Hinweis ist keine
Freigabe für allgemeines Ranking oder allgemeine Bewertungsmodelle (05/E03).

## Erklärbarer Indikator

|Teilbereich|Gewicht|Formel / fehlende Evidenz|
|---|---:|---|
|Vollständigkeit|30|100 × vorhandene Pflichtinputs / anwendbare Pflichtinputs; keine anwendbaren Inputs → nicht bewertbar|
|Quellenqualität|25|Mittelwert der schlechtesten Providerpunkte je vorhandenem Pflichtinput: SEC/IR 100, Yahoo/manuell 50; ohne bekannte Quelle nicht bewertbar|
|Aktualität|20|100 × bis Stichtag eingegangene fällige Einreichungen / fällige Einreichungen; vor erster Frist 100, ohne Einreichungsplan nicht bewertbar|
|Abgleich|15|100 × bestandene / tatsächlich vergleichbare Bilanz-, Quartals- und Quellenabgleiche; ohne Abgleich nicht bewertbar|
|Historie|10|100 × vorhandene Kennzahljahre / (bewertete Pflichtkennzahlen × 10); rollendes Fenster bis letztem beobachteten Jahr, Instant je GJ einmal; ohne Jahresdaten nicht bewertbar|

Gewichte: 03 „Qualität“, unvalidiert. Providerpunkte und binäre Fristerfüllung
sind transparente vorläufige Operationalisierungen der Quellenhierarchie und
Aktualität, keine empirisch kalibrierten Modelle. Fehlende Werte werden niemals
in Finanzzahlen oder nicht bewertbaren Teilwerten zu Null. Ein bekannter fehlender
Pflichtinput senkt hingegen die messbare Vollständigkeit.

Gesamt = Summe(Teilwert × Originalgewicht) / Summe(bewertbarer Gewichte).
Abdeckung = Summe(bewertbarer Gewichte) in Prozent; effektives Gewicht =
Originalgewicht / Abdeckung. Ohne bewertbaren Bereich: Gesamt `None`, Abdeckung 0.
Ein Teilindikator mit geringer Abdeckung ist kein vollständiger Investment Score.
Jeder Teilbereich liefert Formel, Inputs, Gewicht, effektives Gewicht und Grund.
Decimal-Rechnung im lokalen Kontext, Ausgabe mit 28 signifikanten Stellen;
keine float-Konvertierung. Parameter und Semantik sind mit QUALITY_VERSION versioniert.

## Einreichungsfristen und Offline-Bericht

`expected_filings=` akzeptiert explizite `FilingExpectation` mit Periodenende,
Form, optional tatsächlichem Einreichungszeitpunkt und Planherkunft. Frist ab
Periodenende: large accelerated 10-Q **40**, 10-K **60** Tage; accelerated
**40/75**; non-accelerated **45/90**. Unbekannter Filer-Status wird ausdrücklich
als `unknown` markiert und konservativ mit **45/90** behandelt. Alle Fristen sind
konfigurierbar. Quelle: offizielle Formularanweisungen
https://www.sec.gov/files/form10-q.pdf und https://www.sec.gov/files/form10-k.pdf .
Keine feste 120-Tage-Altersgrenze, kein Schluss vom Abrufdatum auf Aktualität.
Fristtag selbst ist eingeschlossen; spätere Einreichungen erfüllen frühere
Stichtage nicht. Feiertags-/Wochenendverlängerungen und Sondergenehmigungen sind
im vorläufigen Kalendertagmodell nicht modelliert; offiziellen Plan injizieren.

```text
python -m research.quality.report --companyfacts <ordner> --sic <json> --as-of <datum> --out <neu.md>
```

Wie M2.4: `<ordner>/<ticker>/companyfacts.json` oder `.json.gz`; SIC-JSON ist
Ticker → SIC-Zahl/Zifferntext. Nur lesen, eine neue Markdown-Datei exklusiv
anlegen, kein Überschreiben und keine Quell-Symlinks. Parser-Auslassungen sind
sichtbar, Dateihash und Dateizeit dienen als Offline-Snapshot-Metadaten.
Kurs-/Zweitquellendaten werden durch diese CLI nicht erfunden oder abgerufen.

Die CLI projiziert ab dem letzten eindeutigen FY bei Monatsendkalendern
Quartals-/Jahresenden bis zum Stichtag. Herkunft ausdrücklich
`assumed_calendar_month_end_from_latest_FY`, kein offizieller Einreichungsplan.
Ohne zuverlässigen Anker, bei 52/53-Wochen- oder unsicherem Kalender bleibt
Aktualität nicht bewertbar. Für solche Firmen bzw. exakte Fälligkeiten liefert
der Aufrufer einen expliziten Plan. Diese Projektion und 45/90 bei unbekanntem
Status sind offene Validierungspunkte für den Manager; Echtdatenlauf durch ihn.

Handfixtures: `tests/fixtures/quality/`, Tests offline ohne Sockets; keine
Live-/Produktionsdaten nötig. Änderungen dieses Pakets benötigen unabhängiges Review.
