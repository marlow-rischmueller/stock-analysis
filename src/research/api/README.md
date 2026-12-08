# research.api (M2.8)

Dünne FastAPI-Schicht, nur Loopback. Keine Geschäftslogik, kein SQL, keine Formeln: ruft injizierte Services
(`Services(repository, jobs, ir, clock)`) auf und bildet auf eigene, geschlossene Antwortmodelle ab.

- Vertrag `API_CONTRACT_VERSION = "1.0.0"`, Pfad `/api/v1`, Header `X-API-Contract-Version`; Schema unter `/api/v1/openapi.json`.
  Vertragsänderungen nur bewusst (Snapshot in `tests/unit/api/test_api_contract.py`).
- Decimal als Festkomma-String, Zeitpunkte ISO 8601 mit Zone, Provenienz und `recorded_at` unverändert.
- GET: `/health`, `/companies`, `/companies/{id}`, `/companies/{id}/facts?concept=&as_of=`,
  `/companies/{id}/ir-sources?day=&mode=&include_unverified=`, `/jobs`, `/jobs/status?kind=&key=`, `/mass-intake`.
  POST: `/mass-intake/approve|revoke`.
- Sicherheit: `serve()` bindet nur 127.0.0.1/::1 (Option `allow_non_loopback`, Standard aus); Host-Header-Prüfung
  (DNS-Rebinding); kein CORS; POST nur mit `X-Requested-With`, JSON-Body oder ohne Body, fremder `Origin` abgelehnt
  (Browser-Formulare können den Header nicht setzen). Fehler generisch (`{"error":{"code","message"}}`), ohne Stacktrace,
  Pfade, SQL, Konfiguration, Kontaktadresse (E32); 404 unbekannte Firma, 422 ohne Echo der Eingabe.
