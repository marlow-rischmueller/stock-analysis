# research.services – Lesedienst Datenbasis (`SERVICE_VERSION` 1.0.3)

Reine Orchestrierung vorhandener Module, keine neue Fachlogik oder Formel, kein Netz, kein
Schreiben in die DB. Grundlage für API (`/companies/{id}/quality`) und spätere UI/M2.10.

```python
from research.services import company_overview, security_prices

overview = company_overview(repository, "xom", date(2026, 9, 30))
```

## Ablauf `company_overview(repository, company_id, as_of, *, security_id=None, price_basis=UNADJUSTED, quality_config=None, normalization_config=None, schedule_config=None)`

1. **Stichtag:** Datum = ganzer UTC-Tag (`23:59:59.999999`), Zeitpunkt muss zonenbehaftet sein
   (gleiche Konvention wie Normalisierung/Historie). Effektives `as_of` steht im Ergebnis.
   Die Firma muss bis einschließlich zum Stichtag erfasst sein, sonst `CompanyNotFound`.
   Stammdaten mit unbekannter Erfassungszeit sind bei Stichtagsabfragen ausgeblendet.
2. **Identität (nur zum Stichtag bekannte Einträge):** `CompanyLink` des Emittenten und
   transitiv seiner Vorgänger, `IssuerCikLink` dieser Familie und der direkten Nachfolger
   (Kontext für Aufspaltung/Erbe in `history_segments`), `HistoryContinuity` der Familie.
   Bekannt = gleiche Regel wie `build_series(recorded_at=...)`: Erfassungszeit ≤ Stichtag
   (inklusiv) oder ohne Erfassungszeit (Altzeile NULL: fachliche Gültigkeit als Näherung,
   gekennzeichnet über `lookback_risk`/`recorded_unknown`, F21/F25(3)). Später erfasste
   Einträge bestimmen weder Familie noch CIK-Auswahl noch Fakten und lösen keinen
   `IdentityConflict` aus (fix-1: geprüft gegen eine Orakel-DB nur mit bis zum Stichtag
   erfassten Einträgen, `tests/unit/services/test_overview_oracle.py`). Gelesen wird ohne
   `as_of`, gefiltert über `identity_recorded_at`, weil die `as_of`-Leser Altzeilen ausblenden.
   Vorgänger kommen ab `effective_on` in die Familie. Ein undatierter Link setzt dafür einen
   bereits sichtbaren Nachfolgerabschnitt voraus.
3. **Fakten je CIK** (`facts_as_of(include_revisions=True)` zum Stichtag): gespeichert unter einer `Company` mit dieser
   CIK, die bis zum Stichtag erfasst wurde, oder unter `sec:<cik>` (SEC-Import ohne
   Company-Zeile). Fakten einer CIK unter zwei
   IDs → `IdentityConflict` (wie `build_series`, keine stille Auswahl). Nur CIKs aus bis zum
   Stichtag begonnenen Abschnitten der Familie.
   Alle bis zum Stichtag eingereichten und abgerufenen Revisionen gehen in die Reihenbildung.
4. **Reihen und Qualität:** `build_series` → aktuelle (jüngste) Reihe (E102) → `normalize` →
   `schedule_assessment` (Einreichungsplan, Grund bei „nicht bewertbar“ in `schedule_note`) →
   `evaluate(..., prices, actions, security_id, expected_filings, source_facts, history)`.
   Nicht aktuelle Reihen werden nur strukturell ausgewiesen (Abschnitte, Brüche, Faktenzahl).
   Die Faktenzahl zählt die gültigen Revisionen je Quellfirma innerhalb der jeweiligen Reihe.
5. **Ohne bekannten eigenen CIK-Abschnitt** (keine `IssuerCikLink` des Emittenten, die zum
   Stichtag erfasst oder Altbestand ist): Stammdaten-Modus `identity_basis="company_master"`
   – Fakten der `company_id` direkt, wie die bisherige Berichtspipeline (M2.6). Hat der
   Emittent Abschnitte, aber keinen am Stichtag beginnenden: `quality=None`,
   `quality_note="no_cik_section_at_as_of"`.
6. **Wertpapier:** ausdrücklich `security_id` (muss zur Firma gehören, sonst
   `SecurityNotFound`); sonst das einzige Wertpapier; bei mehreren oder keinem keines
   (`security_note` = `multiple_securities`/`no_security`, keine Kurse, Splits erklären keinen
   Aktienzahlsprung). Kein geratenes „Hauptwertpapier“.
   Seit 1.0.1 (M2.14b3) stehen für die Auswahl bis einschließlich zum Stichtag
   erfasste Wertpapiere zur Verfügung. Für Kurse und Kapitalmaßnahmen gilt weiterhin
   der Abrufzeitpunkt `retrieved_at`.
7. **Kursbasis** Standard `unadjusted` (konfigurierbar): Die M2.5-Plausibilität nimmt Sprünge an
   Split-Tagen aus und ist damit für unbereinigte Kurse ausgelegt; Yahoo speichert
   `unadjusted` und `split_and_dividend_adjusted` (Basis nie gemischt).

Ergebnis `CompanyOverview` (frozen, `extra=forbid`): Versionen (Dienst, Normalisierung,
Qualität, Historie), Reihen mit Abschnitten/Brüchen, `unassigned_fact_count`, Kennzeichnung
Rückschau, Wertpapier/Kursbasis/Anzahlen, `QualityResult` (Befunde, Sperrgründe) oder Grund.
Deterministisch: gleicher DB-Stand und Stichtag → byteidentisches `model_dump_json()`.
SIC-Code liegt nicht in der DB → Normalisierung ohne Sektorprofil (offen).

`security_prices(repository, security_id, as_of, *, basis, start=None, end=None)`: Kurse einer
Basis zum Stichtag (`prices_as_of`), optional Handelstage `[start, end]` inklusiv.
`find_security(repository, security_id, as_of=...)` verlangt, dass Firma und
Wertpapier zum Stichtag sichtbar sind. Fehlt eines davon, meldet auch
`security_prices` einen `SecurityNotFound`. Ohne Stichtag durchsucht
`find_security` den gesamten Bestand.
