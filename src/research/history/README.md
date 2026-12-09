# M2.14b2b – Faktenreihen je Historienreihe (`HISTORY_VERSION` 1.0.0)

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
  können Filing-Agenten sein, E80). Kommt eine CIK in mehreren Reihen vor, entscheidet der
  am Einreichungstag (`filed_at`, UTC-Datum) aktive Abschnitt. Fakten ohne zuordenbaren
  Abschnitt stehen in `unassigned` (sichtbar, nicht verworfen). Eine CIK mit mehreren
  `company_id` ist ein Fehler (wie `normalize`).
- **Verbundene Reihe (z. B. XOM-Redomiciliation, E80):** Fakten aller CIKs werden
  zusammengeführt. Tragen sie verschiedene `company_id`, erhält jede Reihenfakt-Kopie die
  Reihen-ID `series:<issuer_id>:<series>`; damit fallen gleiche Schlüssel (Taxonomie, Tag,
  Einheit, Periode) zusammen und gelten als **Revisionen**: spätere Einreichung gewinnt,
  bei Gleichstand höhere Accession (`facts_as_of`, Stichtagsprinzip unverändert). Das gilt
  für Vergleichszahlen des neuen CIK zu Perioden vor dem Wechsel ebenso wie für
  Restatements. Nur `company_id` wird in der Kopie ersetzt; Accession, `filed_at` und
  Provenienz bleiben. `HistorySeries.origin_of(fakt)` liefert je Reihenfakt (z. B. aus
  `NormalizedValue.inputs`) den unveränderten Originalfakt mit `company_id` und die CIK.
- **Unverändert (Regression):** Haben alle Fakten einer Reihe dieselbe `company_id`
  (insbesondere Emittent ohne Wechsel), bleiben sie unverändert und in Eingabereihenfolge;
  das Ergebnis ist identisch zum direkten Aufruf. Ausnahme: Kommt eine CIK in mehreren
  Reihen vor, erhält jede betroffene Reihe ihre Reihen-ID, damit die Ergebnisse
  unterscheidbar bleiben.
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
- `HistoryContinuity` nur zusammen mit beiden Abschnitten.

Die Identitätstabellen (Migration 0005/0007) speichern keinen Erfassungszeitpunkt. Ohne
`recorded_at` dient daher die fachliche Gültigkeit als Näherung (Belege wie 8-K12B entstehen
am Wirkungstag). Mit `recorded_at` (Abbildung Eintrag → Erfassungszeitpunkt) zählt jeder
Eintrag zusätzlich erst ab Erfassung; Einträge **ohne** Zeitpunkt gelten als unbekannt
(konservativ: getrennte Reihe, sichtbarer Bruch). **Abweichung vom Auftrag „sonst
konservativ (Bruch)“, Restrisiko bis F21:** ohne `recorded_at` wirkt eine erst später
erfasste Vergleichbarkeitsbestätigung bei Wiederholung historischer Läufe bereits ab dem
Wechseltag (Rückschau; XOM: Beleg 10-Q vom 2026-11-03 wirkt ab 2026-07-01). Behebung mit
Erfassungszeitpunkt der Identitätseinträge (F21, vor M2.10).
