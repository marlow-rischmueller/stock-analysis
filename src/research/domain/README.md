# Datenverträge 1.2.0 (M2.1, Identität M2.14a, Strukturereignisse M2.14b2d)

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
  ersten bis zum Stichtag sichtbaren Schlüssel. Sichtbar sind Fakten mit
  `filed_at <= as_of` und `provenance.retrieved_at <= as_of` (E143).
  Unter diesen gewinnt das größte `filed_at`, dann die lexikografisch größte
  Accession (festes Format), dann der letzte Eingabeeintrag.
  `revisions` sortiert aufsteigend nach Zeitpunkt und Accession; bei identischen
  Paaren bleibt die Eingabereihenfolge erhalten. Auch eine fehlende Revision
  ersetzt eine ältere Zahl sichtbar.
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

## Identitätsmodell (M2.14a, E63; Strukturereignisse M2.14b2d, E83/E84)

Version 1.1.0 war eine additive Minor-Erweiterung (`Company.cik` bleibt als Stammdatum
erhalten); 1.2.0 ergänzt additiv `CompanyLink.kind` und `CompanyLink.effective_on`
(Migration 0007, Altzeilen erhalten `NULL` = unbekannt). 1.1.0-JSON bleibt ladbar.

- `IssuerCikLink`: CIK eines Emittenten (`issuer_id` = `Company.id`) im halboffenen
  Zeitraum `[valid_from, valid_to)`, Herkunft `official_filing` oder
  `manual_confirmed`, Beleg (`evidence`) immer Pflicht. `validate_issuer_cik_links`
  verbietet je Emittent überlappende Zeiträume (eine CIK zur Zeit) und dieselbe
  CIK gleichzeitig bei zwei Emittenten; eine Weitergabe nach Ablauf ist zulässig.
- `CompanyLink`: belegter Übergang Vorgänger p → Nachfolger s. `kind` ∈ `merger`,
  `spin_off`, `split_up`, `absorption`, `reorganization`, `other` oder `None`
  (unbekannt); `effective_on` = Stichtag oder `None`. Art und Stichtag werden
  ausdrücklich und belegt erfasst, nie aus Zeiträumen geraten (E83). Identische
  Wiederholungen zählen einmal; abweichende Links für dasselbe Paar sind ein Fehler.
- `HistoryContinuity`: Vergleichbarkeit zweier CIK-Abschnitte (gleicher Emittent oder
  Vorgänger/Nachfolger) mit `comparable`, den Kriterien `same_reporting_entity` und
  `no_structural_break` (keine Abspaltung/Fusion mit Bruch), Grund und Pflichtbeleg.
  `comparable=True` erfordert beide Kriterien. Ohne Eintrag gilt: nicht vergleichbar.
  Wiederholt sich dasselbe gerichtete CIK-Paar in der Abschnittsfolge eines Emittenten,
  ist sein Beleg für alle diese Übergänge mehrdeutig (`ambiguous_continuation`, E145).
  Stichtagsabfragen zählen nur Abschnitte, die zum Stichtag bekannt und begonnen sind.
- Reine Abfragen: `cik_at`, `issuer_for_cik`, `ticker_at` (alle am Tag gültigen
  Listings einer Security, sortiert nach Börse/Ticker), `security_for_ticker`
  (Ticker-Wiederverwendung zeitlich getrennt) und `history_segments`.

### `history_segments`: Positivregel (E84, präzisiert E85)

Liefert die CIK-Abschnitte des Emittenten und seiner transitiven `CompanyLink`-Vorgänger
chronologisch (Beginn, Emittent, CIK) als `HistorySegment`; gleiche `series` = eine
Reihe. Die Regel ist positiv formuliert: verbunden wird nur, was alle Bedingungen
erfüllt; alles andere beginnt eine neue Reihe (eine fehlende Verbindung ist sichtbar
und korrigierbar, eine falsche verfälscht Reihen).

1. **Strukturelle Kandidaten** (unabhängig von `comparable`): (A) aufeinanderfolgende
   Abschnitte desselben Emittenten; (B) je `CompanyLink` p→s ein Übergang X→Y am
   **Wirkort** Y.
2. **Wirkort**: mit `effective_on` D der Abschnitt von s, der genau an D beginnt; ohne
   D nur dann, wenn s genau einen Abschnitt hat, dieser (E85(1)). X = letzter Abschnitt
   von p, der vor Y.von (bzw. D) beginnt.
3. **Sperre**: Ist der Wirkort nicht eindeutig, wird kein Übergang in einen Abschnitt
   von s verbunden (Grund `inconsistent_event`, auch am ersten Abschnitt von s). Nicht
   eindeutig: D trifft keinen Abschnittsbeginn von s (Lücke, mitten im Abschnitt,
   außerhalb); kein X (p ohne Abschnitte oder p beginnt erst ab Y.von, d. h. s bestand
   schon vorher); ohne D hat s mehrere (oder keine) Abschnitte – unabhängig davon, ob p
   fortbesteht (E85(1)).
4. **Ausgehende Kandidaten von X**: eigener nächster Abschnitt plus jeder Link mit
   diesem X, auch ohne eindeutigen Wirkort – außer `kind=spin_off` (Vorgänger besteht
   ausdrücklich fort; trennt nur den Nachfolger). Links ohne Art zählen immer
   (Form-10-Vorlauf ist ohne Art nicht von Umstrukturierung unterscheidbar, E83).
   Zusätzlich mehrdeutig (`ambiguous_continuation`): alle ausgehenden Übergänge eines
   Emittenten p, der einen Link ohne bestimmbares X hat (E85(2)), sowie jeder Übergang
   X→Y aus p, wenn ein weiterer undatierter Link aus p (nicht `spin_off`) zu einem
   Nachfolger führt, der spätestens bei Y.von besteht (Wirkort auf p unbestimmt, E86).
5. **Verbinden X→Y nur, wenn alle gelten**: Kandidat (A oder B); Y hat genau einen
   eingehenden und X genau einen ausgehenden Kandidaten (keine Verzweigung); keine
   Art `merger`/`spin_off`/`split_up`/`absorption`; bei (B) hat p keinen Abschnitt
   aktiv am/nach Y.von (damit ist X beendet und X.bis ≤ Y.von); s nicht gesperrt;
   keine trennende Art zwischen den Emittenten von X und Y (beide Richtungen) und in
   Y's Emittenten weder ohne Stichtag noch mit Stichtag in [X.von, Y.bis) (E85(3));
   `comparable=True` genau für (X, Y). Dann `continued`, `reason` = Beleg.
6. **Gründe** (nachrangig, in dieser Reihenfolge): ausdrückliche trennende Art
   (`boundary` = Art); mehrere Link-Vorgänger → `merger`; ein Vorgänger mit mehreren
   ausgehenden Link-Kandidaten → `split_up`; Vorgänger besteht fort → `spin_off`;
   mehrere Kandidaten oder Mehrdeutigkeit nach 4. → `ambiguous_continuation`; gesperrt →
   `inconsistent_event`; trennende Art im Zeitraum nach 5. → Art; kein Eintrag →
   `no_continuity`; `comparable=False` → `not_comparable` (Grund aus dem Eintrag).
   Ohne Kandidat: `start`.
7. `gap_days` = Kalendertage zwischen dem spätesten Ende der Kandidaten-Vorgänger und
   Y.von, wenn alle beendet sind, sonst 0. Eine Lücke trotz `comparable=True` bleibt
   eine Reihe. Überlappende CIKs desselben Emittenten und mehrdeutige Einträge je Paar
   bleiben Fehler; Zyklen terminieren (ein Zyklus sperrt mindestens einen Emittenten).

Grenzen: Die Regel trennt konservativ; reale Fortsetzungen brauchen ggf. einen
ergänzten Stichtag oder eine Art; ein undatierter Link (außer `spin_off`) zu einem
früh bestehenden Nachfolger sperrt alle späteren Übergänge des Vorgängers, eine
trennende Art mit Stichtag am Beginn von X auch den folgenden eigenen Übergang. Ein
Link zu einem Emittenten außerhalb der Vorgängerkette zählt nur über seine Wirkung auf
X (Aufspaltung), dessen Abschnitte erscheinen nicht. Absicherung:
erschöpfende Prüfung kleiner Universen und deterministische Stichprobe gegen ein
unabhängig aus dem Regeltext geschriebenes Orakel und eine Invariantenprüfung je
Verbindung direkt aus E84/E85 ohne Wirkortlogik (`tests/unit/domain/test_history_rule.py`).

- Aktienklassen bleiben eigene Securities; hier wird nichts zusammengeführt.
- Keine stille Rückfüllung: bestehende `Company`-Zeilen erhalten keine implizite
  `IssuerCikLink`; ohne Verknüpfung liefert `cik_at` `None`.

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
