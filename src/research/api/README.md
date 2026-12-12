# research.api (M2.8, Erweiterung M2.19)

Dünne FastAPI-Schicht, nur Loopback. Keine Geschäftslogik, kein SQL, keine Formeln: ruft injizierte Services
(`Services(repository, jobs, ir, clock)`) auf und bildet auf eigene, geschlossene Antwortmodelle ab.

- Vertrag `API_CONTRACT_VERSION = "1.1.1"`, Pfad `/api/v1`, Header `X-API-Contract-Version`; Schema unter `/api/v1/openapi.json`.
  Vertragsänderungen nur bewusst (Snapshot in `tests/unit/api/test_api_contract.py`).
- Decimal als Festkomma-String, Zeitpunkte ISO 8601 mit Zone, Provenienz und `recorded_at` unverändert.
- GET: `/health`, `/companies`, `/companies/{id}`, `/companies/{id}/facts?concept=&as_of=`,
  `/companies/{id}/ir-sources?day=&mode=&include_unverified=`, `/jobs`, `/jobs/status?kind=&key=`, `/mass-intake`.
  POST: `/mass-intake/approve|revoke`.
- 1.1.0 (M2.19): `GET /companies/{id}/securities`; `GET /securities/{id}/prices?basis=&as_of=&from=&to=`
  (`basis` Pflicht: `unadjusted|split_adjusted|split_and_dividend_adjusted`, nie gemischt; Kurse als
  Decimal-String, Provenienz; `from`/`to` Handelstage inklusiv, `from > to` → 422; unbekannt → 404
  `security_not_found`); `GET /companies/{id}/quality?as_of=` (Ausgabe von
  `research.services.company_overview`: Reihen mit Brüchen, `lookback_risk`/`recorded_unknown`,
  Qualität der jüngsten Reihe mit Befunden – Regel, Schwere, Status, Text, Messwerte, Beleg –,
  Sperrgründen, Versionen; widersprüchliche Identitätsdaten → 409 `data_conflict`).
- 1.1.1 (M2.14b3) begrenzt die Stammdaten auf den Stichtag. Fakten, Qualität und IR-Quellen
  melden 404, wenn die Firma zum Stichtag noch nicht erfasst war oder ihre Erfassungszeit
  unbekannt ist. Bei Kursen müssen Firma und Wertpapier sichtbar sein. Die Qualitätsantwort
  zieht stichtagsfeste Stammdaten für Faktenzuordnung und Wertpapierwahl heran.
  Bei IR-Quellen gilt für die Firma das angefragte UTC-Tagesende in beiden Modi.
  Die Firmenliste, Firmendetails und Wertpapierliste liefern weiterhin den aktuellen Bestand.
- Stichtage (F20): `as_of` ohne Angabe = Uhr (UTC); muss zonenbehaftet sein und in UTC in den
  Jahren 1–9999 liegen, sonst 422 (statt 500). Für alle `as_of`-Endpunkte (facts, prices, quality)
  gilt zudem eine Obergrenze: höchstens 2 Tage nach der injizierten Uhr (UTC, inklusiv), sonst 422
  generisch. Grund: Ein Stichtag in der Zukunft hat keinen Erkenntniswert und lässt den
  Einreichungsplan bis ins Jahr 9999 laufen (DoS); die UI sendet höchstens das heutige Tagesende.
  Ein ausdrückliches `as_of` braucht damit ebenfalls die Uhr. `day` der IR-Quellen ≤ 9999-12-30 (Tagesende =
  Folgetag 00:00 UTC, E91). Eine naive Uhr (ohne Zone) ist ein Fehler (500 generisch), nie stille
  Lokalzeit; auch POST ruft den Job-Dienst dann nicht auf.
- HEAD und OPTIONS sind nicht unterstützt: 405 `method_not_allowed` (generisch, mit Vertragsheader);
  Host-Prüfung gilt davor.
- Sicherheit: `serve()` bindet nur 127.0.0.1/::1 (Option `allow_non_loopback`, Standard aus); Host-Header-Prüfung
  (DNS-Rebinding); kein CORS; POST nur mit `X-Requested-With`, JSON-Body oder ohne Body, fremder `Origin` abgelehnt
  (Browser-Formulare können den Header nicht setzen). Fehler generisch (`{"error":{"code","message"}}`), ohne Stacktrace,
  Pfade, SQL, Konfiguration, Kontaktadresse (E32); 404 unbekannte Firma, 422 ohne Echo der Eingabe.
