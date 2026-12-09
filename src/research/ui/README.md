# research.ui (M2.11a, M2.11b)

Streamlit-Datenansicht als reiner, lesender Client der lokalen API (Vertrag 1.x). Keine Geschäftslogik, kein DB-/SQL-/Ollama-Zugriff,
keine Finanzformeln (E06); Importgrenzen per AST-Test geprüft.

- Start: `python -m research.ui [--api-url http://127.0.0.1:8000] [--port 8501] [--host 127.0.0.1]`. Startet Streamlit mit
  `--server.address 127.0.0.1`, `--server.headless true`, `--browser.gatherUsageStats false` (keine Telemetrie, kein Browserstart).
  Die API muss separat laufen (`research.api.serve`).
- Bereiche: Status (Versionen, Massenaufnahme nur Anzeige), Firmen, Fakten (Stichtag UTC, Konzeptfilter, Provenienz),
  IR-Quellen (as_known_at / as_valid_on, Kennzeichen "nachträglich"), Jobs sowie (M2.11b, API 1.1.0) Kurse und Datenqualität.
- Kurse: Wertpapierwahl der Firma (Hinweis bei mehreren, Meldung bei keinem), Kursbasis per Umschalter nur aus den drei
  API-Basen (`unadjusted` Standard, `split_adjusted`, `split_and_dividend_adjusted`; nie gemischt), Stichtag (UTC, Tagesende
  23:59:59.999999, heute = API-Uhr, nie in der Zukunft), optional Von/Bis (Handelstage). Tabelle mit Open/High/Low/Close/Volume
  als exakte Strings, Basis, Verzögert, Quelle/Abrufzeit/Snapshot/Originalfeld. Bewusst kein Linienchart: er bräuchte eine
  Umwandlung in Gleitkommazahlen (E06, Decimal bleibt String); die Tabelle bleibt die einzige Darstellung.
- Datenqualität (`/companies/{id}/quality`): Bewertungssperre mit allen Sperrgründen (rot) bzw. "Keine Bewertungssperre",
  Befunde (Regel, Schwere, Status, Metrik, Periode, Messwerte, Toleranz, Text, Belege), Komponenten, Reihen, Versionen
  (Dienst/Normalisierung/Qualität/Historie), Kennzeichen `lookback_risk` und `recorded_unknown` als Warnung. Die UI berechnet nichts.
- Fehler 404/409/422 der API erscheinen als generischer deutscher Text (409: "Identität mehrdeutig, bitte prüfen.").
- Sicherheit: API-Adresse nur `http://127.0.0.1|localhost|[::1]:<Port>`, UI-Host nur 127.0.0.1/::1, nur GET, keine Schreibaktionen,
  keine Umleitungen, keine Proxy-Umgebung. Fehler als generischer deutscher Text (ohne URL, Query, Stacktrace, Serverdetails).
- Decimal-Werte bleiben Strings (nie float). Die Spalte "Wert" ist Text: Klicksortierung ist lexikografisch ("9" > "10"), keine
  numerische Sortierung (Streamlit 1.68 kann Sortierung je Spalte nicht sperren); die UI wandelt bewusst nicht in Zahlen um.
- Vertragsheader `X-API-Contract-Version` Hauptversion 1 Pflicht.
