# M2.6 – Datenqualität v1

`QUALITY_VERSION` (aktuell 1.5.1 mit Faktenstichtag nach E143; 1.1.0: Reviewkorrekturen: Periodenauswahl, Sperrumfang,
Quartalshistorie und Originalbelege). Reine, deterministische Prüfungen; frozen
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
|`missing_quarters`, `year_gap`|Quartalslücken höchstens zweimal je Kennzahl zusammengefasst (info/warning), bis zum letzten bekannten Slot; bei abgeschlossenem FY vier Quartale. Innere Jahreshistorienlücken warning|03: zehn Jahre anstreben, Lücken anzeigen; keine Nullergänzung oder Warnung vor zukünftigen Quartalen|
|`outlier`|größerer Absolutwert > 10 × kleinerer, oder Vorzeichenwechsel konfigurierter stabiler Größen: warning|Auftrag M2.6, vorläufige Plausibilitätsheuristik; beide Richtungen, Null→Nichtnull eingeschlossen; nie Korrektur|
|Jahresvergleich|gleiche Einheit, aufeinanderfolgende Geschäftsjahre, Enddaten 350–380 Tage auseinander|E52/M2.4-FY-Fenster; Zwischenstände nicht mit Jahresendständen vergleichen|
|`shares_split`|absolute relative Änderung >= 0,5 ohne Split derselben Security im Intervall: warning|Auftrag M2.6/M2.5-Sprungheuristik; auch unterjährige Instant-Stände; Splitbeleg erklärt nur das Vorhandensein einer Kapitalmaßnahme, keine exakte Verwässerungszerlegung|
|`source_difference`|SEC vs. explizit vergleichbare Zweitquelle; `abs(SEC − other) <= abs(SEC) * 0.01`|03 Quellenhierarchie, Auftrag M2.6; 1 % vorläufige Abgleichstoleranz für Rundung; Definitionen/Einheiten/Perioden müssen passen|
|`price.*`|M2.5 `plausibility`: 5 fehlende Handelstage, Sprung >= 0,5, OHLC/positive Kurse|M2.5-Auftrag/README; keine duplizierte Prüfung|

FASB-Referenz des vorhandenen Mappings: https://xbrl.fasb.org/us-gaap/2025/ .
Schwellen sind inklusive, außer dem ausdrücklich **größer als** definierten
Ausreißerfaktor. Bei Nullbasis beträgt die relative Abgleichstoleranz absolut
Null; beide Nullwerte bestehen den Abgleich.

Quartalslücken vor `quarter_xbrl_start` (Standard 15.06.2009, frühester Start
der gestaffelten US-XBRL-Pflicht) oder vor dem ersten **berichteten** diskreten
Quartal einer Kennzahl sind `info`. Abgeleitete Quartale begründen keinen
früheren Beobachtungsbeginn. Quelle: SEC Final Rule 33-9002,
https://www.sec.gov/rules/final/2009/33-9002.pdf (offline dokumentiert).
Spätere Phasen 2010/2011 bzw. ein belegter firmenspezifischer Start sind
konfigurierbar; der heutige Filer-Status wird nicht rückwirkend unterstellt.
Ohne bekannte Quartalsgrenze im Startjahr gilt konservativ info. Innerhalb
der danach beobachteten Serie bleibt eine Lücke warning. Zwei Zusammenfassungen
je Kennzahl erhalten getrennte Schweregrade, Anzahl, Jahr/Quartal-Liste und
`affected_periods`; fehlende Daten werden nicht ergänzt.

M2.4 enthält bei `unit_conflict` unter Umständen weder Wert noch Originalinputs.
`evaluate(..., source_facts=parsed.facts)` ergänzt ausschließlich die Evidenz
für denselben Tag und dieselben Periodengrenzen. SEC-As-of-Auswahl wird über
die vorhandene Domain-Funktion angewandt. Konfliktwerte, Einheiten, Währung,
Tag, Accession und Filing-Datum bleiben nachvollziehbar; das M2.4-Ergebnis
wird nicht verändert. Die CLI übergibt die Parser-Fakten immer. Ohne Originale
wird die fehlende Evidenz ausdrücklich genannt, nicht rekonstruiert.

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

`critical_basis="annual"` verwendet für **Stromgrößen** das jüngste FY mit
bekannter Geschäftsjahreszuordnung (oder gemeldeter Kalenderunsicherheit),
ersatzweise den M2.4-TTM-Status. Ein fremder rollierender Zwölfmonatszeitraum
ohne FY-Zuordnung ist kein neues Geschäftsjahr. Fehlende diskrete Quartale
verdecken keinen Jahreswert. `ttm` wählt M2.4-TTM; `latest` wählt den jüngsten
kalendermäßig zugeordneten FY-/Q-/YTD-Slot. FY-/TTM-Lücken dürfen nicht mit
einem berichteten 9M-Wert gefüllt werden. Kein Rückgriff auf ein älteres FY,
wenn das maßgebliche neuere FY für diese Kennzahl tatsächlich fehlt.

**Bestandsgrößen** werden bei jeder Basis am jüngsten belegten Bilanzstichtag
(Assets, Liabilities, Equity, Equity inkl. Minderheiten oder L&SE) geprüft.
Eine spätere eigene Beobachtung der Kennzahl, etwa DEI-Aktienzahl auf dem
Filing-Deckblatt, darf ihren eigenen späteren Stichtag verwenden. Leere Slots
anderer Kennzahlen an diesem Deckblatt-Stichtag sind keine fehlende Bilanz.
Eine Aktienzahl von 2010/2011 ersetzt hingegen keine am aktuellen Bilanzstichtag
fehlende Aktienzahl. `valuation_input` weist für **jeden** Pflichtinput den
verwendeten Wert, Status, Grund, FY-/TTM-/Instant-Zeitraum und Herkunft aus;
auch Sperrgründe nennen die maßgebliche Periode.

`not_reported` oder critical bei einer Pflichtkennzahl sperrt die Bewertung
mit Gründen. Ein Bilanzkonflikt betrifft alle kritischen Bilanzinputs.
Standard `block_historical_critical=False`: Nur kritische Befunde der tatsächlich
ausgewählten Periode sperren. Bei TTM zählen auch darin verwendete Quartals- und
Originalinput-Perioden; Bilanzbefunde gelten für die Bilanzinputs desselben
Stichtags. Historische kritische Befunde behalten ihre Schwere und Evidenz,
senken den Abgleich und schließen betroffene Kennzahljahre aus dem nutzbaren
Historienanteil aus. Sie sperren aktuelle valide Inputs nicht. Begründung:
Ein alter Datenfehler macht einen unabhängig berichteten aktuellen Wert nicht
fehlend oder kritisch. `True` aktiviert weiterhin die konservative Sperre
über die gesamte Historie. Kein Löschen/Abschwächen historischer Befunde.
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
|Historie|10|100 × nutzbare Kennzahljahre ohne kritische Befunde / (bewertete Pflichtkennzahlen × 10); rollendes Fenster bis letztem beobachteten Jahr, Instant je GJ einmal; ausgeschlossene kritische Kennzahljahre separat gezählt; ohne Jahresdaten nicht bewertbar|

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

Die CLI leitet den Einreichungsplan seit 1.3.0 aus beobachteten Periodenenden
ab (M2.13, siehe unten); kein offizieller Einreichungsplan. Für exakte
Fälligkeiten liefert der Aufrufer weiterhin einen expliziten Plan. 45/90 bei
unbekanntem Status bleibt offener Validierungspunkt.

Handfixtures: `tests/fixtures/quality/`, Tests offline ohne Sockets; keine
Live-/Produktionsdaten nötig. Änderungen dieses Pakets benötigen unabhängiges Review.

## Diagnose der gemeldeten Bilanzabweichungen (nur gelesen)

BRK-B 31.12.2020, Werte in Mio. USD: Assets 873729, Liabilities 422393,
ausgewähltes berichtetes Equity inkl. NCI 444908 → Differenz **6428** (0,736 %).
Der inklusive Tag hatte ursprünglich 451336 (Filing 01.03.2021), später 444908
(Filing 26.02.2024). Parent Equity 443164 + MinorityInterest 8172 = **451336**
und passt zu Assets − Liabilities. Das belegt einen tag-/restatementabhängigen
Abgrenzungskonflikt; es ist kein fehlender Minderheitenanteil, den man zum bereits
inklusiven Wert nochmals addieren dürfte. M2.4 wählt je Tag korrekt den letzten
As-of-Wert; M2.6 ersetzt diesen nicht durch den rechnerisch passenden älteren Wert.

CAT 31.12.2008, Mio. USD: Assets 67782 − Liabilities 61068 − Equity inkl. NCI
6190 = **524** (0,773 %). Parent Equity 6087 + MinorityInterest 103 = 6190;
reguläre Minderheiten sind enthalten. Zusätzlich ist
`us-gaap:TemporaryEquityRedemptionValue` mit **524** berichtet (unter anderem
Filing 23.05.2011). Die diagnostische Erweiterung um dieses temporäre Eigenkapital
ergibt Restbetrag 0. Das erklärt den Unterschied zur vereinfachten Identität;
der ursprüngliche kritische Bilanzbefund samt unveränderter Differenz bleibt.

Quelle beider Prüfungen: lokale unveränderte SEC-companyfacts aus
`var/spikes/sec/lauf-1/{BRK-B,CAT}/companyfacts.json`, As-of 05.12.2026;
keine Netzabfrage. `balance` gibt diese Zusatzwerte und Originalprovenienzen aus.
Temporäre Eigenkapital-/redeemable-NCI-Tags sind über `temporary_equity_tags`
konfigurierbar; sie werden nur diagnostisch und einzeln betrachtet, nie summiert
oder als Ersatz für das inklusive Eigenkapital eingesetzt.

## M2.12 – Qualitätsregeln 1.2.0

Aktienzahlsprünge ab `shares_jump_fraction` (unverändert 0,5) werden gegen das
Produkt aller Splitfaktoren Zähler/Nenner derselben Security im Intervall geprüft.
`abs(observed_factor - expected_factor) > shares_jump_fraction` warnt; ohne
Split bleibt die bisherige Sprungwarnung bestehen. Beide Faktoren stehen im
Befund. Quelle: Auftrag M2.12 und Definition des Splitverhältnisses aus M2.5;
kein neuer Schwellenwert. Die Toleranz bleibt konfigurierbar.

Bei jüngerem `fiscal_year_change` wird eine von M2.4 ausgewiesene aktuelle TTM-Basis
im dort konfigurierten FY-Dauerfenster gewählt; fehlt sie, entsteht eine Lücke mit
„Rumpfjahr – Basis prüfen“. Das ältere FY ersetzt diese Basis nicht. Der Befund
nennt den Übergang. Ein späteres vollständiges FY wird wieder regulär ausgewählt.
Kursbelege und Messwerte werden unabhängig von der Eingabereihenfolge sortiert.

## M2.13 – Einreichungsplan aus beobachteten Periodenenden (1.3.0)

`report.schedule_assessment` (bzw. `expected_schedule`) bildet ab dem letzten
eindeutigen FY-Wert mit 10-K-Beleg (Anker, Herkunft `observed_fiscal_year_end`)
die erwarteten 10-Q/10-K-Perioden bis zum Stichtag. Jede Einreichung
(Accession, inkl. `/A`) ist ein Kandidat mit dem spätesten Ende ihrer berichteten
Dauerwerte; Stichtags-/Deckblatt-Instants (z. B. Aktienzahl) zählen nur ersatzweise.
Nominales nächstes Ende: Vorgänger + 3 Monate (Monatsende bleibt Monatsende),
bei 52/53-Wochen-Jahren (Anker 364/371 Tage, Konvention nach ASC 270/Regulation S-X
Rule 3-01 ff. „52-53 week fiscal year“) Vorgänger + `weekly_quarter_days` = 91
Tage (13 Wochen); Geschäftsjahresenden über die M2.4-Jahrestagsregel
(`normalization.periods.anniversary`, nächster gleicher Wochentag). Zugeordnet
wird die nächstliegende Einreichung gleicher Formart im Fenster
±`match_window_days` = 14 Tage (`ScheduleConfig`), Herkunft
`observed_period_end`; das beobachtete Ende ist Basis der nächsten Projektion.
Original und `/A` derselben Periode zählen einmal mit der frühesten Einreichung;
jede Accession höchstens einer Erwartung.

Begründung 14 Tage: deckt die Zusatzwoche des 53-Wochen-Jahres (7 Tage, z. B.
14-Wochen-Quartal) und die Abweichung von Wochen-/Wochentag-Quartalsenden
gegenüber Monatsenden (KO: 03.04./03.07./02.10.) ab und liegt weit unter einem
halben Quartal (`PeriodWindows.q_min` 75 / 2), sodass Nachbarquartale nie um
dieselbe Einreichung konkurrieren. Konfigurierbar 1–37 Tage.

Fehlt eine Einreichung, bleibt die Erwartung offen: bei Monatsendkalendern
(Anker Monatsende, kein Wochenjahr, alle 10-Q-Enden des Ankerjahres Monatsenden)
mit dem exakten Monatsende wie bisher (`projected_calendar_month_end`), sonst
konservativ mit dem spätesten Ende im Fenster (`projected_from_observed_cadence`),
damit keine Frist zu früh endet. Fristen unverändert Periodenende + 10-Q-/10-K-Tage
der Engine (SEC Form 10-Q General Instruction A.1 / Form 10-K General
Instruction A.(2): 40/45 bzw. 60/75/90 Tage je Filer-Status).

Nicht bewertbar (leerer Plan, Grund in der Berichtszeile „Einreichungsplan“),
statt zu raten: kein FY-Anker mit 10-K (`no_unambiguous_fiscal_year_anchor`),
GJ-Wechsel bzw. 10-KT/10-QT nach dem Anker (`fiscal_year_change_after_latest_FY`;
nach dem nächsten vollen FY wieder regulär), gleich weit entfernte Kandidaten
(`ambiguous_period_end`), Accession mit 10-Q und 10-K (`ambiguous_form`) sowie
Dauerperiodenenden außerhalb aller Fenster (`unexpected_period_end`, Kadenzbruch).
Versionssprung 1.2.0 → 1.3.0 (Minor): geänderte Aktualitätsergebnisse und neue
`basis`-Werte bei unveränderten Datenverträgen und Engine.

## M2.17 – Nachträge Einreichungsplan (1.3.1)

- Monatsendkalender (`projected_calendar_month_end`): nominale Quartalsenden werden
  vom Anker-Monatsende aus gebildet (Anker + 3·n Monate), nicht vom beobachteten
  Vorgängerende. Endet ein beobachtetes Quartal vor dem Monatsende (z. B. 28.03.),
  bleibt die nächste offene Erwartung das Kalenderquartalsende (30.06.) und die
  Frist damit nicht zu früh (30.06. + 45 = 14.08. statt 12.08.).
- Instant-Rückfall: Einreichungen ohne Dauerwerte erhalten ihr Periodenende nur aus
  Abschluss-Instants (nicht `dei`); das späteste davon ist der Bilanzstichtag
  (Vergleichs-Instants liegen davor). Deckblatt-Instants (`dei`, z. B.
  `EntityCommonStockSharesOutstanding`) liegen nach dem Periodenende und liefern nie
  ein Periodenende; eine Einreichung nur mit `dei`-Instants wird ignoriert (keine
  eindeutige eigene Periode).
- `normalization.periods.anniversary` ist öffentlich (alter Name `_anniversary`
  bleibt als Alias).

Versionssprung 1.3.0 → 1.3.1 (Patch): Korrekturen können Aktualitätsergebnisse in
Randfällen ändern; Datenverträge und Engine unverändert.

## M2.14b2b – Historienreihen (1.4.0)

`evaluate(..., history=segments)` nimmt die `HistorySegment`s der bewerteten Reihe
(`research.history.build_series`) entgegen; Abschnitte mehrerer Reihen werden abgelehnt.
Übergang in die Reihe mit Bruch → `history_break` (warning, `not_comparable`, Grund aus
`boundary`/`reason`), Lücke innerhalb einer belegt vergleichbaren Reihe → `history_gap`
(info). Keine Wirkung auf Score-Komponenten oder Sperre; ohne `history` ist das Ergebnis
unverändert. Versionssprung 1.3.1 → 1.4.0 (Minor): neue Befundarten und optionaler Eingang.

## M2.15b2 – Aktienzahl je Klasse (1.5.0)

Liest `NormalizationResult.share_class_checks` (keine neue `evaluate`-Signatur). Befunde:
`shares_from_classes` info/passed bei angewandtem Klassenwert (Wert, Basis-Security,
Stichtag, Accession, Konzept, je Klasse Member/Security/Fakt-ID/Anzahl/Verhältnis/Produkt,
je Beleg Herkunft/Accession/Dokument-SHA-256; Begründung mit Belegtexten);
`shares_from_classes` warning bei `conflict` (failed) oder `not_assessable` (mit `reason_code`);
`shares_class_mismatch` je Vergleich mit klassenlosem companyfacts-Wert (info/passed innerhalb
Toleranz, sonst warning/failed mit berichtetem Wert, Klassenwert, Abweichung, Toleranz).

Bewertungssperre (F4): aufgehoben nur, wenn der maßgebliche `shares_outstanding`-Input ein
belegter Wert ist. Fehlt er, ergänzen `not_assessable`-Ergebnisse (und Konflikte ab dem
maßgeblichen Stichtag) eigene Sperrgründe `share_classes <statuscode> [...]: <Grund>`. Ein
`blocked_mismatch` oder Konflikt am Stichtag des maßgeblichen Inputs sperrt
(`share_classes shares_class_mismatch`); ältere Abweichungen sperren aktuelle Werte nicht.
**Positivregel für mehrklassige Firmen (M2.15b2b, E116):** Maßgeblich ist das jüngste
Klassenergebnis (größter `day`, dann Stichtag des Klassendokuments `document_instant` bzw.
`instant`) über alle Ergebnisse, gleich welcher Status (identische `ok`-Ergebnisse vertritt in
der Normalisierung das jüngste). Einklassig nur, wenn das Ergebnis ein bekanntes Dokument
(`accession`) mit höchstens einem Klassen-Member (`class_members` bzw. Klassen-Inputs) und ohne
übersprungene klassenartige Fakten (`class_like_skipped`) hat und nicht `no_count`, `ambiguous`
oder `skipped_class_fact` ist. `no_count` ohne `accession` und ohne `document_instant` gilt als
„kein Klassenergebnis“ und bestimmt das jüngste Ergebnis nicht (M2.15b2c). Alles andere (≥ 2 Member, übersprungene klassenartige Fakten,
`no_count` mit Dokument, `ambiguous`, fehlende Angaben) gilt als mehrklassig (fix-1). Dann ist ein
vorhandener `shares_outstanding`-Wert nur zulässig, wenn (a) er ein angewandter `ok`-Klassenwert
ist (`applied`/`applied_single_class_reported`) oder (b) ein `ok`-Ergebnis ihn am **selben
Stichtag** innerhalb der Toleranz bestätigt (`reported_within_tolerance`). Alles andere – älteres
`ok`, `blocked_mismatch`, `conflict`, `ambiguous`, `not_assessable`, Bestätigung an anderem
Stichtag – sperrt mit `share_classes <code>` (`reason_code`, `shares_class_mismatch`,
`conflict` oder `multi_class_unconfirmed`); Sperrgrund und Befund `shares_from_classes`
(warning/failed) nennen beide Stichtage (`class_document_instant`, `reported_instant`). Grund:
ein klassenloser dei-Wert deckt bei BRK/V/F oft nur eine Klasse ab (BRK 480476 = nur A,
Faktor ≈ 4400). Einklassige Firmen und Firmen ohne Klassenergebnis bleiben unverändert.
Identische Sperrgründe werden dedupliziert.
Quellenkomponente: Klassenwerte zählen als `sec` (Filing-iXBRL), manuell bestätigte
Zuordnung/Verhältnisse (E80) ergänzen `manual`. Klassenwerte haben keine `inputs`
(FinancialFacts), daher keine `provenance` im Befund; ihre Belege stehen in `measured` und
`share_classes`. Der Extraktionsvertrag hat keinen `document_sha256` des gezählten Dokuments
(Anker: Accession + Fakt-IDs); Hashes gibt es nur für die Belege von Zuordnung/Verhältnis. Versionssprung 1.4.0 → 1.5.0 (Minor): neue Befundarten und Sperrgründe.
