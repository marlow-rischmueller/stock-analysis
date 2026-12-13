# M2.14b2b/M2.14b2f – Faktenreihen je Historienreihe (`HISTORY_VERSION` 1.1.3)

Reine, offline arbeitende Funktion `build_series`: aus Emittent, `IssuerCikLink`,
`CompanyLink`, `HistoryContinuity` und Fakten **je CIK** entstehen die Historienreihen
von `research.domain.history_segments` (gleiche `series` = eine verbundene Reihe, E84–E86).
Normalisierung (`normalize`) und Qualität (`evaluate`) laufen je Reihe, nie über eine
Reihengrenze. Keine DB-, Netz- oder Konfigurationszugriffe, keine Rohdatenänderung.

```python
from research.history import build_series
from research.normalization import normalize
from research.quality import evaluate

series_set = build_series(issuer_id, cik_links, links, continuity, facts_by_cik, as_of)
current = series_set.current  # jüngste Reihe des Emittenten → aktuelle Bewertung
normalized = normalize(current.facts, as_of)
quality = evaluate(normalized, history=current.segments)
```

## Regeln

- **Zuordnung:** Ein Fakt gehört zur Reihe, deren Abschnitt die CIK trägt, unter der er
  übergeben wurde (`facts_by_cik`; FinancialFact selbst hat keine CIK, Accession-Präfixe
  können Filing-Agenten sein, E80). Der Einreichungstag muss im Gültigkeitsintervall
  `[valid_from, valid_to)` dieses Abschnitts liegen, auch bei einer einzigen sichtbaren
  Reihe (E143). Einreichungstag (F23): trägt `filed_at` eine
  Uhrzeit, gilt der Kalendertag in US-Ostzeit (America/New_York), weil EDGAR-Annahmezeiten
  in Eastern Time geführt werden (eine Annahme 21:30 EDT = 01:30 UTC gehört zum Vortag);
  ein reiner Datumswert (00:00:00 UTC, so speichert der SEC-Provider Datumsangaben) bleibt
  unverändert. Fakten ohne zuordenbaren
  Abschnitt stehen in `unassigned`. Pro CIK und Faktenschlüssel erscheint die zum
  Stichtag gültige Revision nach derselben Auswahlregel (`facts_as_of`) wie in den
  Reihen. Eine CIK mit mehreren `company_id` ist ein Fehler
  (wie `normalize`).
- **Verbundene Reihe (z. B. XOM-Redomiciliation, E80):** Fakten aller CIKs werden
  zusammengeführt. Tragen sie verschiedene `company_id`, erhält jede Reihenfakt-Kopie die
  Reihen-ID `series:<issuer_id>:<series>`; damit fallen gleiche Schlüssel (Taxonomie, Tag,
  Einheit, Periode) zusammen und gelten als **Revisionen**: spätere Einreichung gewinnt,
  bei Gleichstand höhere Accession (`facts_as_of` in der Normalisierung). Das gilt
  für Vergleichszahlen des neuen CIK zu Perioden vor dem Wechsel ebenso wie für
  Restatements. Nur `company_id` wird in der Kopie ersetzt; Accession, `filed_at` und
  Provenienz bleiben. `HistorySeries.origin_of(fakt)` liefert je Reihenfakt (z. B. aus
  `NormalizedValue.inputs`) den unveränderten Originalfakt mit `company_id` und die CIK.
- **Unverändert (Regression):** Haben alle Fakten einer Reihe dieselbe `company_id`
  (insbesondere Emittent ohne Wechsel), bleiben sie unverändert und in Eingabereihenfolge;
  das Ergebnis ist identisch zum direkten Aufruf. Ausnahme: Kommt eine CIK oder eine
  `company_id` (F23) in mehreren Reihen vor, erhält jede betroffene Reihe ihre Reihen-ID,
  damit die Ergebnisse unterscheidbar bleiben.
- **Reihengrenze:** Fakten anderer Reihen gelangen nie in die Reihe; Wachstum, TTM und
  Vergleiche entstehen daher nur innerhalb der Reihe. Vergleichszahlen, die der neue CIK
  selbst einreicht, bleiben Teil seiner Reihe (eigene Angaben des Nachfolgers, E102).
  `evaluate(..., history=segments)` meldet den Übergang in die Reihe als `history_break`
  (warning, `not_comparable`, Messwerte `boundary`, `reason`, `issuer_id`, `cik`, `series`,
  `gap_days`; Periode = Beginn des Abschnitts) und Lücken innerhalb einer belegt
  vergleichbaren Reihe als `history_gap` (info). Score-Komponenten ändern sich dadurch nicht;
  die verkürzte Historie wirkt über die vorhandenen Werte (Historien-/Vollständigkeitsteil).
- **Aktuelle Bewertung:** `SeriesSet.current` ist die Reihe des jüngsten Abschnitts des
  angefragten Emittenten; `None`, wenn der Emittent zum Stichtag noch keinen Abschnitt hat.

## Stichtag (E76/E91-Grundsatz)

Datum = ganzer UTC-Tag (wie `normalize`). Bekannt ist zum Stichtag:

- ein Abschnitt ab `valid_from`; ein späteres `valid_to` war noch nicht bekannt
  (Abschnitt gilt als offen);
- ein `CompanyLink` mit `effective_on` ab diesem Tag; ohne Stichtag nur, wenn der
  Nachfolger bereits einen bekannten Abschnitt hat (sonst betrifft er ein späteres
  Ereignis);
- `HistoryContinuity` nur zusammen mit beiden Abschnitten. Wiederholt sich das gerichtete
  CIK-Paar in der sichtbaren Abschnittsfolge desselben Emittenten, sind alle seine
  Übergänge getrennt und der Grund ist sichtbar (E145);
- ein Finanzfakt nach Einreichung und Abruf (beide Zeitpunkte einschließlich, E143).

Erfassungszeitpunkt (F21, Migration 0009): `recorded_at` ist die Abbildung Eintrag →
Erfassungszeit, aus der DB über `DuckDBRepository.identity_recorded_at(...)`. Dann gilt je
Eintrag:

- Zeitpunkt vorhanden: bekannt erst ab Erfassung (`recorded_at <= Stichtag`, inklusiv;
  Datum = ganzer UTC-Tag). XOM: Bestätigung erfasst 2026-11-03 → Lauf zum 2026-09-30 zwei
  Reihen (Bruch `no_continuity`), Lauf zum 2026-11-30 eine Reihe.
- Eintrag fehlt in der Abbildung (nicht gespeichert): unbekannt (konservativ: getrennte
  Reihe, sichtbarer Bruch).
- Wert `None` (Altbestand vor Migration 0009): die fachliche Gültigkeit bleibt Näherung
  (Belege wie 8-K12B entstehen am Wirkungstag), damit Altbestand nicht ohne Not zerfällt.
  Ohne `recorded_at`-Abbildung gilt das für alle Einträge.

Jeder so genäherte und tatsächlich genutzte Eintrag (bekannter Abschnitt, bekannter Link,
Vergleichbarkeit mit beiden sichtbaren Abschnitten) steht in `SeriesSet.recorded_unknown`;
`SeriesSet.lookback_risk` ist dann wahr (Kennzeichnung `RECORDED_UNKNOWN` „Erfassungszeit
unbekannt“): der Lauf kann Wissen nutzen, das erst nach dem Stichtag erfasst wurde
(Rückschau; XOM-Altbestand: Beleg vom 2026-11-03 wirkt ab 2026-07-01).
