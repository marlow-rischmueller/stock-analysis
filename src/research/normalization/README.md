# M2.4 – XBRL-Normalisierung v1

`normalize(facts, as_of, sic=None, config=None, mapping=None)` verarbeitet die
`FinancialFact`-Verträge einer Firma. `date` schließt den ganzen UTC-Tag ein,
`datetime` verlangt eine Zeitzone. `facts_as_of` berücksichtigt die bis zum
Stichtag eingereichten und abgerufenen Fakten (E143). Es gewinnt das letzte
`filed_at`, dann die höchste Accession, dann der letzte Eingabeeintrag.
Fakten mit künftigem Periodenende bleiben ausgeschlossen. Die Ausgabe enthält
Stichtag, vollständiges Mapping, Konfiguration und `NORMALIZATION_VERSION=1.1.1`.
Alle Ergebnis- und Konfigurationsmodelle sind frozen, `extra=forbid`; enthaltene
Sammlungen sind Tupel. Domain-Verträge bleiben 1.0.0; keine Speicherung/Migration.
Nur `load_mapping` liest eine Datei; der übrige Kern benötigt keine Infrastruktur.

```python
from datetime import date
from research.normalization import normalize, NormalizationConfig

result = normalize(
    facts, date(2025, 12, 31), sic=3571, config=NormalizationConfig(derive_gross_profit=True)
)
revenue = next(m for m in result.metrics if m.metric == "revenue")
```

## Perioden und Geschäftsjahre

Die vorläufigen, konfigurierbaren Fenster übernehmen den fachlichen Vorschlag
aus `spikes/sec/analyze.py` (kein Laufzeitimport): inklusive Tage Q 75–105,
H1 160–200, 9M 250–290, FY 350–380. Sie schließen Kalenderquartale und
52/53-Wochen-Jahre ein und sind disjunkt validiert. `fy`/`fp` werden nie zur
Klassifikation verwendet. Unpassende Dauern erhalten `unsupported_period`.

FY-Spannen stammen ausschließlich aus am Stichtag bekannten 10-K/10-K/A-Fakten
mit FY-Dauer, auch aus Vergleichszahlen. Das Geschäftsjahr heißt nach dem
Kalenderjahr seines Endes, außer bei einem Ende **1.–7. Januar**: Dann gehört
es zum Vorjahr, in dem die Periode fast vollständig liegt (52/53-Wochen-Konvention
aus Review M2.4-review-1). `fiscal_year_january_cutoff_day` steuert den letzten
Januartag dieser Regel (Standard 7; 0 deaktiviert sie; 0–31 konfigurierbar).
Ein Ende am 31. Januar oder 1. Februar bleibt somit im Kalenderjahr des Endes.
Unterschiedliche FY-Spannen mit derselben Kennung werden niemals zusammengeführt
oder nach Häufigkeit ausgewählt: Beide erhalten `ambiguous_fiscal_year`,
unbekannte GJ-/Quartalskennungen und begründete Wertlücken. Identische Spannen
mehrerer Tags sind dieselbe Periode. Das gilt auch für widersprüchliche
Projektionen. Beobachtete Spannen haben Vorrang. Quartalsnummern folgen der
kumulierten Dauer seit Geschäftsjahresbeginn; H1/9M müssen genau dort beginnen.

Für anschließende/vorangehende, noch nicht vollständig berichtete Jahre wird das
Enddatum höchstens ein Jahr fortgeschrieben (`fiscal_projection_years`, 0–2).
Ein anschließendes Jahr beginnt am Tag nach dem beobachteten FY-Ende; ein
vorangehendes endet am Tag vor dem beobachteten FY-Beginn. Kalenderjahre erhalten
Monat/Tag bzw. Monatsende, bei beobachteten 364/371 Tagen den gleichen Wochentag
am nächsten Jahrestag (Abstand höchstens drei Tage). Nur Jahre mit tatsächlichen
Fakten werden zugeordnet; Projektionen erzeugen keine berichteten FY-Werte.
Der zukünftige 53-Wochen-Kalender ist damit nicht verbindlich bekannt.
Projektionen dürfen bekannte volle FY-Spannen und Rumpfjahre nicht überlagern.
Ein Rumpfjahr wird konservativ erkannt durch eine positive Lücke kürzer als
das FY-Mindestfenster zwischen zwei vollständigen FY-Spannen oder durch einen
kürzeren 10-K/10-K/A unmittelbar an einer bekannten FY-Grenze; explizite kurze
10-KT/10-KT/A gelten ebenfalls als Übergangsperioden. Kurze Vergleichsperioden
innerhalb bekannter vollständiger Geschäftsjahre gelten nicht als Rumpfjahr.
Betroffene Originalwerte bleiben sichtbar, tragen aber im Periodenfeld
`calendar_issue` den Grund `fiscal_year_change`; GJ- und Quartalsnummer bleiben
unbekannt. Keine Quartals- oder Q4-Ableitung verwendet diese Übergangsperioden,
keine Vierquartalskette darf sie überbrücken. Am neuesten Stichtagsquartal
betroffene TTM-Werte bleiben Lücken mit diesem Grund. Eine spätere explizite
Kalenderquelle kann Umstellungen weiter aufklären. Ohne FY-Anker bleiben Geschäftsjahr und
TTM unbekannt (`fiscal_calendar_unknown`), vorhandene Originalperioden sichtbar.

## Auswahl, Formeln und Vorzeichen

`mapping_v1.json` enthält geordnete Tag-Ketten, Einheitstyp und Periodenart.
USD / USD/shares / shares / pure sind die einzigen v1-Einheiten; keine
Währungsumrechnung. Pro exakter Start-/Endperiode gewinnt das erste Tag mit
passendem numerischem Wert und passender Einheit/Währung. Einheitenkonflikte
ergeben eine begründete Lücke. Die Tag-Kette ist eine Auswahl, keine Addition:
insbesondere Debt-Varianten und Abschreibungsdefinitionen unterscheiden sich
inhaltlich; der gewählte Originaltag bleibt sichtbar. Eigenkapital mit und ohne
Minderheiten sind getrennte Kennzahlen; ihre zulässigen Ableitungen stehen unten.

Tag-Referenz: FASB US-GAAP Financial Reporting Taxonomy,
<https://xbrl.fasb.org/us-gaap/2025/>; ältere Companyfacts verwenden auch
historische US-GAAP-Tags (z. B. `SalesRevenueNet`), siehe FASB-Taxonomiearchiv
<https://www.fasb.org/page/PageContent?pageId=/projects/fasb-taxonomies.html>.
`dei:EntityCommonStockSharesOutstanding` stammt aus SEC DEI, siehe
<https://www.sec.gov/info/edgar/edgartaxonomies.shtml>.
Diese Referenzen wurden im Offline-Auftrag nicht abgerufen; Prioritäten sind
vorläufige fachliche Auswahlregeln gemäß Auftrag/E44, keine FASB-Empfehlung.

Direkt berichtete Quartale haben Vorrang. Sonst Q2 = H1 − Q1,
Q3 = 9M − H1, Q4 = FY − 9M oder FY − (Q1 + Q2 + Q3). Alle Inputs müssen
dieselbe Kennzahl, Einheit und gewählte Tag-Familie besitzen; v1 definiert eine
Familie konservativ als identische gewählte Tags (bei Formeln das identische
Tag-Tupel). Der gemeinsame YTD-Start, lückenlose Anschlüsse und eine verbleibende
Quartalsdauer sind Pflicht. Unterschiedliche Filings sind erlaubt: jeder Input
ist seine letzte zum Stichtag bekannte Revision, nicht zwingend dasselbe Filing.
Keine Quartalsdifferenzbildung für per_share, shares oder instant. TTM erfordert vier
lückenlose diskrete Quartale derselben Familie im neuesten bekannten
Unternehmensquartal; ältere vollständige Ketten werden nicht als aktuell
ausgegeben. Die Suche prüft alle angrenzenden Periodenvarianten rückwärts und
wählt die jüngste gültige Kette. Zusätzliche unpassende Varianten dürfen eine
gültige Kette nicht verdrängen, auch wenn sie innerhalb desselben Quartals ein
späteres Enddatum haben. Die Ausgabe nennt das tatsächliche Enddatum der Kette.
EPS-TTM summiert ausschließlich vier direkt berichtete Quartale;
Aktienzahlen werden nie summiert. Instant liefert den letzten Stand; ein neuerer
Einheitenkonflikt bleibt eine Lücke, statt einen älteren USD-Wert zurückzugeben.

Zwei abschaltbare Fallbacks (Auftrag):
`liabilities = liabilities_and_equity - equity_including_noncontrolling` und
`gross_profit = revenue - cost_of_revenue`, ausschließlich identische Perioden
und Einheiten. Keine Ersetzung der Minderheiten durch null. `derived`, Formel
und unveränderte Eingangsfakten einschließlich Tag, Accession, filed und
Snapshot-Provenienz machen jede Ableitung nachvollziehbar. Decimal-Arithmetik
richtet alle Nachkommastellen aus und ist unabhängig vom Aufrufer-Kontext (E49).

Eigenkapital-Fallbacks nach Manager-Befund AMZN/CAT (`derive_equity`, abschaltbar):
Berichtetes `equity_including_noncontrolling` hat je Periode Vorrang. Sonst wird
es aus berichtetem `equity + noncontrolling_interest` berechnet;
`noncontrolling_interest` verwendet `us-gaap:MinorityInterest`. Umgekehrt darf
`equity = equity_including_noncontrolling - noncontrolling_interest` nur aus
zwei berichteten Werten berechnet werden. Beide Formeln verlangen dieselbe
Periode und Einheit; abgeleitete Gegenstücke werden nicht als Inputs eingesetzt.

Fehlt der Minderheitenwert, darf berichtetes `equity` nur dann als inklusives
Eigenkapital übernommen werden, wenn **kein bis zum Stichtag veröffentlichter
Eingangsfakt der Firma** einen konfigurierten Minderheiten-Tag enthält, auch
nicht in einer anderen Periode oder Einheit. Auch ein berichteter Nullwert
sperrt diese Annahme; erst später veröffentlichte Tags beeinflussen frühere
Stichtage nicht. Die konfigurierbare Liste `noncontrolling_interest_tags` enthält
standardmäßig `MinorityInterest`,
`StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest`,
`NetIncomeLossAttributableToNoncontrollingInterest`,
`ComprehensiveIncomeNetOfTaxAttributableToNoncontrollingInterest` und
`RedeemableNoncontrollingInterestEquityCarryingAmount`, jeweils mit `us-gaap:`.
Zusätzlich sperren die Tags der aktiven Mappings für inklusives Eigenkapital
und Minderheiten die Annahme. Individuelle Tags lassen sich ausdrücklich in
die Liste aufnehmen. Diese Übernahme bleibt `derived`; die Formel benennt
`no_noncontrolling_interest_reported`, ebenso das Herkunftsfeld `assumptions`.
Die Annahme wird an Folgeableitungen wie `liabilities` weitergegeben.
Es wird kein numerischer Minderheitenwert null erzeugt. Grundlage ist die
beobachtete Tag-Abdeckung der übergebenen Fakten, kein Nachweis fehlender
Minderheitsbeteiligungen in sämtlichen Originalberichten.

Vorzeichen bleiben unverändert, auch Verluste und negative Capex. US-GAAP
`PaymentsTo...` ist normalerweise ein positiver Zahlungsabfluss: bei späterem
FCF ist dieser abzuziehen. Hier erfolgt keine `abs`- oder Vorzeichenkorrektur;
abweichende negative Quellwerte bleiben prüfbar, spätere Qualitätsregeln M2.6.

## Sektoren und Lücken

Konfigurierbare `SectorProfile`-Tabelle: Banken 6020–6029/6035–6036, REIT 6798,
Versicherer 6311–6399 einschließlich BRK 6331. SIC-Referenz:
<https://www.sec.gov/info/edgar/siccodes.htm>; das Kennzahlenprofil folgt E44
und dem Auftrag, nicht einer Klassifikationsempfehlung der SEC. Fehlende
operating_income, capex, gross_profit und current_assets/current_liabilities
sind hier `not_applicable`; sie werden nicht geschätzt. Explizit berichtete
Werte bleiben `reported`. Sonst fehlend: `not_reported`, niemals null als Zahl.
SIC muss separat übergeben werden; M2.3 liefert es nicht im typisierten Ergebnis.
Je Kennzahl enthält `values` Originalperioden, diskrete Quartale und begründete
Lücken; fehlende Quartalsgrenzen bleiben `None`. `ttm` enthält die aktuelle
Vierquartalssumme, den letzten Instant-Stand oder eine Lücke. Gesamtstatus
priorisiert vorhandene `reported`, dann `derived`, dann sektorale Anwendbarkeit.

## Abdeckungsbericht (nur lokale Eingaben)

```text
python -m research.normalization.report --companyfacts <folder> --sic <sic.json> --as-of 2025-12-31 --out <new.md|csv>
```

Der Ordner enthält je Ticker genau eine `companyfacts.json` oder
`companyfacts.json.gz` (gzip-Erkennung anhand Magic Bytes). Optionales SIC-JSON:
Ticker → SIC-Zahl oder Ziffernfolge aus Submissions. Der M2.3-Parser wird direkt
verwendet; übersprungene Fakten werden als Statistik ausgewiesen. Status,
FY-Anzahl, ältestes/neuestes FY und Tag-Wechsel zählen vorhandene FY-Werte;
Instant zählt ausschließlich Stände an bekannten FY-Enden. Tag-Historie enthält
bei Ableitungen alle verwendeten Tags. Keine belegten FY-Werte bedeutet null
Abdeckung, nicht null als Finanzwert. Berichte enthalten keine Rohantworten.
Die Ausgabe wird exklusiv neu angelegt, vorhandene Dateien nie überschrieben;
Elternverzeichnis muss existieren. Fehler liefern CLI-Exitcode 2 ohne Rohdaten.
Keine Settings, Speicherverbindungen, Downloads oder Kontaktinformationen.

Offene Parser-Grenze (Manager-Echtdatenbefund): M2.3 überspringt Fakten ohne `fy`
als `missing_fy`, vor allem 8-K-Neudarstellungen, DEF 14A und
424B2-Gebührentabellen. Die Normalisierung erhält diese Fakten daher nicht;
8-K-Recasts fehlen auch bei passendem Stichtag in der Revisionsauswahl.
Ältere, eingelesene 10-K/10-Q-Werte bleiben maßgeblich, bis eine eingelesene
Revision vorliegt. Ebenso ist die Minderheiten-Tag-Prüfung auf die eingelesenen
Fakten begrenzt. Das erfordert später eine ausdrückliche Parser-/Vertragsentscheidung;
M2.3 und seine Überspringstatistik bleiben in diesem Paket unverändert.

Offen für spätere Pakete: Dimensionen/Aktienklassen und individuelle Tags über
Filing-iXBRL, Fremdwährungen, belastbare Kalender bei Umstellungen, Persistenz
(Entscheidung M3). Companyfacts ohne konsolidierte EPS ergeben `not_reported`.

## M2.12 – Mapping 1.1.0

Standard ist `mapping_v1_1.json`; `mapping_v1.json` bleibt unverändert und ist
über `load_mapping(Path(...))` explizit ladbar. Die Rechenverträge bleiben 1.0.0;
die Mapping-Version steuert die zusätzlichen Regeln. Quelle: Manager-Befund aus
Companyfacts/10-K im Auftrag M2.12 (CAT/F/V), US-GAAP-Tags gemäß obigen Referenzen;
kein Netzwerkabruf im Paket.

`net_income = profit_loss - net_income_noncontrolling` verwendet ProfitLoss und
NetIncomeLossAttributableToNoncontrollingInterest nur bei exakt gleicher Periode,
USD-Einheit und Währung; NetIncomeLoss hat Vorrang. Fehlende NCI sind keine Null.
Formel, beide Originalfakten und Tags bleiben erhalten, Decimal-Differenz ist exakt.
Die beiden zusätzlichen Inputmetriken sind im Mapping sichtbar.

Für `equity` hat der berichtete Wert Vorrang, danach die bereits vorhandene
Differenz aus berichtetem inklusivem Eigenkapital und MinorityInterest desselben
Stichtags. Fehlt dort jeglicher konfigurierter NCI-Tag (außer dem inklusiven
Eigenkapitaltag selbst), übernimmt v1.1 den Gesamtwert mit `derived`, Formel und
`assumptions: no_noncontrolling_interest_reported`. Ein gemeldeter MinorityInterest
in falscher Einheit sperrt die Annahme. Der bestehende umgekehrte Fallback bleibt
unverändert. Handfixture `mapping_supplements.json`: 120−7=113, fehlende NCI 2023,
berichteter Gewinn 125 vor 140−9, Eigenkapital 80−3=77 sowie Annahmen 90/100.

## M2.15b2 – Aktienzahl je Klasse (Normalisierung 1.1.0)

`normalize(..., share_counts=...)` (optional, additiv) nimmt Ergebnisse von
`research.shares.economic_share_count` entgegen; der Aufrufer liest sie (z. B.
`stored_economic_share_count`), der Kern bleibt ohne I/O. `day` nach dem Stichtag → `ValueError`.
Je Stichtag (`instant`) eines `ok`-Ergebnisses:

- kein klassenloser companyfacts-Wert → `shares_outstanding` = belegter Wert, `status`
  `derived`, `method` `economic_share_classes`, Einheit shares, Formel aus `economic`,
  `selected_tags` = Konzept, `inputs` leer, Provenienz in `share_classes` (Accession, Fakt-IDs,
  Verhältnisse, Belege mit Dokument-Hash, `shares_version`). Ausgang `applied`.
- klassenloser Wert vorhanden: **nie addiert**. `|reported − economic| <= economic ×
  share_class_tolerance` (inklusiv, Standard 0,005) → berichteter Wert bleibt
  (`reported_within_tolerance`). Darüber: entspricht der berichtete Wert exakt der Stückzahl
  genau einer von mehreren Klassen **aus demselben Filing** (Accession des berichteten Fakts =
`economic.accession`, fix-1; erkennbar nur eine Klasse), ersetzt der Klassenwert ihn
  (`applied_single_class_reported`); sonst bleibt er sichtbar und die Qualität sperrt
  (`blocked_mismatch`).
- verschiedene Klassenwerte zum selben Stichtag → `conflict`, nichts angewandt; identische
  Ergebnisse zählen einmal (das jüngste nach `day`, dann `document_instant`; bei Gleichstand das
  mit mehr Klasseninformation: `class_like_skipped`, dann mehr Klassen-Member, dann unbekanntes
  Dokument, M2.15b2c; gleichrangige Ergebnisse vereinigen `class_members` und `class_like_skipped`,
  fix-1). `not_assessable` ändert keine Werte und wird mit Statuscode erklärt.

Jede Anwendung steht als `ShareClassCheck` (Ausgang, `economic`, berichteter Wert, relative
Abweichung, Toleranz, Grund) in `NormalizationResult.share_class_checks`. Ohne `share_counts`
ist das Ergebnis bis auf die Versionsnummer unverändert. Toleranz 0,5 %: gleiche vorläufige
Rundungs-/Abgrenzungstoleranz wie `balance_tolerance`/`quarter_tolerance` der Qualität (M2.6,
03 Qualität); konfigurierbar 0–1. Versionssprung 1.0.0 → 1.1.0 (Minor): neue optionale Felder
und Methode; 1.0.0 bleibt lesbar. Grenze: die CIK des Klassenergebnisses wird nicht gegen die
Firma geprüft (Aufrufer verantwortet die Zuordnung). Der Extraktionsvertrag enthält keinen
`document_sha256` des gezählten Dokuments; Belege des Klassenwerts (Accession, Fakt-IDs,
Belegobjekte mit Hash) stehen in `share_classes`.
