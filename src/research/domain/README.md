# Datenverträge 1.1.0 (M2.1, Identität M2.14a)

Öffentliche Modelle und reine Abfragen werden aus `research.domain` importiert.
`CONTRACT_VERSION` verwendet SemVer; jede inkompatible Änderung benötigt eine
neue Major-Version. Es gibt keine Konfigurations-, Netzwerk-, DB- oder UI-Zugriffe.
Alle Modelle sind frozen, verbieten zusätzliche Felder und enthalten ausschließlich
unveränderliche Feldtypen. Pydantic-Methoden wie `model_construct` und
`model_copy(update=...)` umgehen die Validierung; externe Daten immer über die
Konstruktoren oder `model_validate`/`model_validate_json` einlesen.

## Konventionen und Begründung

- Interne IDs sind nichtleere Strings ohne erzwungenes UUID-Format, damit spätere
  Speicheradapter die ID-Erzeugung übernehmen können. CIK akzeptiert ein bis zehn
  ASCII-Ziffern als String oder Integer und normalisiert auf zehn Stellen. Die
  Unternehmensidentität bleibt von Aktienklasse, Ticker und Handelsplatz getrennt
  (`docs/11_Datenmodell.md`, `docs/03_Datenquellen.md`, E44(2)). Ein CompanyLink
  dokumentiert Richtung, Grund und bestätigte Herkunft; er vereint keine Historien.
  Die tatsächliche Prüfung der offiziellen Belege ist Aufgabe des Importeurs.
- ISIN: Format gemäß ISO 6166 und Modulus-10-Prüfziffer nach Buchstabenexpansion
  (A=10 bis Z=35). MIC ist vierstellig, LEI zwanzigstellig; deren Registerexistenz
  und LEI-Prüfziffer werden hier nicht geprüft. Währungen verwenden die geschlossene
  ISO-4217-Codeliste in `models.py`, einschließlich dort aufgeführter historischer
  Codes. Referenzen: ISO 6166, ISO 4217, ISO 10383 und ISO 17442; im Offline-Auftrag
  nicht online abgerufen. Die Liste ist keine dynamische Registerprüfung.
- Ticker-Zeiträume sind halboffen `[valid_from, valid_to)`, ohne Enddatum offen.
  Der Endtag gehört der nächsten Zuordnung, dadurch sind direkte Wechsel möglich.
  Überlappungen werden je exaktem `(ticker, exchange)` zurückgewiesen, auch beim
  Wechsel der Security; unterschiedliche Ticker und Börsen dürfen parallel gelten.
  Schreibweisen bleiben original; Provider müssen Börsen-/Ticker-Aliase vorher
  normalisieren. Leere Intervalle werden abgelehnt.
- Alle Zeitstempel müssen timezone-aware sein und werden nach UTC normalisiert.
  Handelstage und Berichtsperioden sind reine Kalenderdaten. SEC-`filed` enthält
  häufig nur ein Datum: der Importeur muss eine explizite, dokumentierte
  Zeitkonvention wählen; diese Verträge erfinden keinen Veröffentlichungszeitpunkt.
- `fact_key` entspricht exakt dem beauftragten Tupel aus Firma, Taxonomie, Tag,
  Einheit, Beginn und Ende. `facts_as_of` liefert ein Tupel in Reihenfolge der
  ersten bis zum Stichtag sichtbaren Schlüssel. Auswahl: größtes `filed_at <= as_of`,
  dann lexikografisch größte Accession (festes Format), dann letzter Eingabeeintrag.
  `revisions` sortiert aufsteigend nach Zeitpunkt und Accession; bei identischen
  Paaren bleibt die Eingabereihenfolge erhalten. Abrufzeitpunkte haben darauf
  keinen Einfluss. Auch eine fehlende Revision ersetzt eine ältere Zahl sichtbar.
  Grundlage: `docs/11_Datenmodell.md`, E44(4), SEC-Spike-README.
- Zahlen sind endliche Decimal-Werte; float und bool werden abgelehnt.
  JSON serialisiert Decimal als String, einschließlich Nachkommastellen.
  `FinancialFact.value` erlaubt alternativ ein explizites `MissingValue` mit
  `not_reported`, `not_applicable` oder `source_error`. Es hat kein Zahlenfeld.
  Ein berichteter Nullwert bleibt Decimal(0); fehlend wird niemals zu Null
  (`docs/10_Kennzahlen_Scores.md`, E44(3)). Optionale Kursfelder dürfen `None`
  enthalten; daraus wird kein Kurs oder Volumen abgeleitet.
- `price_basis` und `delayed` sind Pflichtfelder. Adjustierungen werden weder
  angenommen noch berechnet. Splits verwenden positive ganzzahlige Zähler/Nenner,
  Bardividenden Betrag und Währung; artfremde Felder werden abgelehnt. Quelle:
  `docs/03_Datenquellen.md`, yfinance-Spike-README, Paketauftrag M2.1.
- Snapshots dokumentieren exakt einen archivierten Inhalt mit Status `success`,
  `http_error` oder `source_error`; auch Fehlerbelege benötigen Hash/Pfad/Größe.
  Fehler ohne archivierten Inhalt gehören in spätere Job-/Fehlerverträge.
  `raw_path` ist ein relativer POSIX-Pfad unter dem vom Speicheradapter gewählten
  Archiv, ohne leere, Punkt- oder Elternsegmente. Er bezeichnet keine bereits
  geprüfte Datei; Symlink- und Dateizugriffsschutz ist Sache des Speicheradapters.
- E32: Snapshot hat keine Header-/User-Agent-Felder. Endpunkte erlauben HTTP(S)-URLs
  oder symbolische Provider-Endpunkte (z. B. `Ticker.history`); sämtliche Queries,
  Fragmente und URL-Zugangsdaten werden konservativ abgelehnt. Das gilt auch für
  Filing-URLs. Provider müssen öffentliche Endpunkte liefern; vertrauliche Werte
  in beliebigen Freitexten kann der Vertrag ohne Kenntnis der Konfiguration nicht
  erkennen. Hashes werden nicht aus Dateien nachberechnet. yfinance-Snapshots
  belegen die archivierte Bibliotheksantwort, nicht originale HTTP-Bytes.

## Identitätsmodell (M2.14a, E63)

Version 1.1.0 ist eine additive Minor-Erweiterung; alle 1.0.0-Verträge bleiben
unverändert (`Company.cik` bleibt als Stammdatum erhalten).

- `IssuerCikLink`: CIK eines Emittenten (`issuer_id` = `Company.id`) im halboffenen
  Zeitraum `[valid_from, valid_to)`, Herkunft `official_filing` oder
  `manual_confirmed`, Beleg (`evidence`) immer Pflicht. `validate_issuer_cik_links`
  verbietet je Emittent überlappende Zeiträume (eine CIK zur Zeit) und dieselbe
  CIK gleichzeitig bei zwei Emittenten; eine Weitergabe nach Ablauf ist zulässig.
- `HistoryContinuity`: Vergleichbarkeit zweier CIK-Abschnitte (gleicher Emittent oder
  Vorgänger/Nachfolger) mit `comparable`, den Kriterien `same_reporting_entity` und
  `no_structural_break` (keine Abspaltung/Fusion mit Bruch), Grund und Pflichtbeleg.
  `comparable=True` erfordert beide Kriterien. Ohne Eintrag gilt: nicht vergleichbar.
- Reine Abfragen: `cik_at`, `issuer_for_cik`, `ticker_at` (alle am Tag gültigen
  Listings einer Security, sortiert nach Börse/Ticker), `security_for_ticker`
  (Ticker-Wiederverwendung zeitlich getrennt) und `history_segments`. Letztere
  liefert die CIK-Abschnitte des Emittenten und seiner Vorgänger (transitiv über
  `CompanyLink`) chronologisch als `HistorySegment`; gleiche `series` = eine Reihe.
  Paare entstehen nur entlang tatsächlicher Verknüpfungen: innerhalb eines Emittenten
  der vorherige Abschnitt, für den ersten Abschnitt eines Nachfolgers der jeweils
  letzte vorher beginnende Abschnitt jedes direkten `CompanyLink`-Vorgängers
  (ersatzweise indirekter Vorgänger, dann nie verbunden). Verbunden wird nur bei
  genau einem beendeten Vorgängerabschnitt und `comparable=True` für genau dieses
  Paar, über Emittentengrenzen zusätzlich nur mit direktem `CompanyLink`. Mehrere
  Vorgänger (`boundary` `merger`) oder ein am Übergang fortbestehender Vorgänger
  (`spin_off`) ergeben stets getrennte Reihen mit Grund, auch bei
  `comparable=True`-Eintrag; die Historie des Vorgängers selbst bleibt unverändert.
  Sonst neue Reihe mit `no_continuity` bzw. `not_comparable` und Grund. Eine
  Kalenderlücke trotz `comparable=True` bleibt eine Reihe; `gap_days` zeigt sie
  (bei fortbestehendem Vorgänger 0). Überlappende CIKs desselben Emittenten und
  mehrdeutige Einträge je Paar bleiben Fehler; Zyklen in `CompanyLink` terminieren.
  Grenze: Ein Vorgänger, der in einen schon bestehenden Abschnitt des Nachfolgers
  aufgeht (Aufnahme), erscheint als eigene Reihe ohne Bruchmarke am Nachfolger.
- Aktienklassen bleiben eigene Securities; hier wird nichts zusammengeführt.
- Keine stille Rückfüllung: bestehende `Company`-Zeilen erhalten keine implizite
  `IssuerCikLink`; ohne Verknüpfung liefert `cik_at` `None`. Die automatische
  Ableitung aus SEC submissions/8-K folgt in M2.14b.

## JSON-Schemas

`python -m research.domain.schema --out <ordner>` exportiert je konkretem Modell
ein deterministisches JSON-Schema mit `x-contract-version`. Die eingecheckten
Snapshots unter `schemas/` beschreiben das serialisierte JSON-Format (Decimal als
String). Zusätzliche semantische Prüfungen wie ISIN-Prüfziffer, Währungsregister,
UTC-Normalisierung, Perioden- und Aktionskonsistenz erfolgen in Pydantic; sie sind
nicht vollständig durch JSON-Schema ausdrückbar. Der Snapshot-Test vergleicht den
Export mit den eingecheckten Dateien und prüft den CLI-Aufruf.

Die handgeschriebenen Fixtures unter `tests/unit/domain/` sind synthetische
Vertragsfälle, keine Bestätigung der fachlichen Richtigkeit eines Live-Filings.
Keine Bewertungsparameter oder neuen fachlichen Schwellenwerte eingeführt.
E46/E47 begründen die Paketgrenze: Dokumentkonvertierung, RAG und spätere
Provider-/Speicherimplementierung gehören nicht zu M2.1.
