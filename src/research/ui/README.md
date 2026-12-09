# research.ui (M2.11a)

Streamlit-Datenansicht als reiner, lesender Client der lokalen API (Vertrag 1.x). Keine Geschäftslogik, kein DB-/SQL-/Ollama-Zugriff,
keine Finanzformeln (E06); Importgrenzen per AST-Test geprüft.

- Start: `python -m research.ui [--api-url http://127.0.0.1:8000] [--port 8501] [--host 127.0.0.1]`. Startet Streamlit mit
  `--server.address 127.0.0.1`, `--server.headless true`, `--browser.gatherUsageStats false` (keine Telemetrie, kein Browserstart).
  Die API muss separat laufen (`research.api.serve`).
- Bereiche: Status (Versionen, Massenaufnahme nur Anzeige), Firmen, Fakten (Stichtag UTC, Konzeptfilter, Provenienz),
  IR-Quellen (as_known_at / as_valid_on, Kennzeichen "nachträglich"), Jobs. Kurse und Datenqualität: Hinweis, folgen mit M2.19/M2.11b.
- Sicherheit: API-Adresse nur `http://127.0.0.1|localhost|[::1]:<Port>`, UI-Host nur 127.0.0.1/::1, nur GET, keine Schreibaktionen,
  keine Umleitungen, keine Proxy-Umgebung. Fehler als generischer deutscher Text (ohne URL, Query, Stacktrace, Serverdetails).
- Decimal-Werte bleiben Strings (nie float). Die Spalte "Wert" ist Text: Klicksortierung ist lexikografisch ("9" > "10"), keine
  numerische Sortierung (Streamlit 1.68 kann Sortierung je Spalte nicht sperren); die UI wandelt bewusst nicht in Zahlen um.
- Decimal-Werte bleiben Strings (nie float); Vertragsheader `X-API-Contract-Version` Hauptversion 1 Pflicht.
