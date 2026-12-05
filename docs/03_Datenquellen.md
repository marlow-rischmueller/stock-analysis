# Datenbeschaffung und Qualität

## Quellenhierarchie
| Daten | Primär | Ergänzung |
|---|---|---|
| US-Finanzzahlen | SEC EDGAR XBRL / eingereichte Berichte | offizielle IR, Yahoo zur Gegenprüfung |
| Originalberichte | SEC Filings und offizielle IR | manueller Upload bei Abruffehler |
| Kurse, Splits, Dividenden | Yahoo via yfinance (MVP) | weiterer zulässiger Kursanbieter später |
| Analysten | yfinance Konsens/Ratingänderungen | zulässige öffentliche Bank-/Nachrichtenmeldungen, Finnhub/FMP nach Tarifprüfung |
| Zinsen / FX | FRED / EZB | alternative offizielle Quellen |
| Europa (Phase 2) | ESEF, nationale Register, offizielle IR | XBRL International filings.xbrl.org, Yahoo |

Yahoo ist keine offizielle unterstützte Finanz-API; keine garantierte Vollständigkeit oder Verfügbarkeit. Nutzungsbedingungen und private Nutzung prüfen. Kein Umgehen von Zugangsbeschränkungen. Finnhub, FMP, MarketScreener, finanzen.net nur nach Prüfung von Nutzungsrecht, Schnittstelle und Limits; keine Garantie kostenloser Einzelkursziele. Vollständige Bankstudien oft nicht frei verfügbar.

## USA: SEC-Adapter
Ticker zu CIK zuordnen (SEC ticker mapping; Sonderfälle/Share Classes prüfen). `https://data.sec.gov/submissions/CIK##########.json` für Filings, `https://data.sec.gov/api/xbrl/companyfacts/CIK##########.json` für Facts. 10-K, 10-Q, 8-K samt relevanten Exhibits und Amendments; 20-F/6-K bei passenden ausländischen Emittenten später berücksichtigen. Original-HTML/iXBRL samt Accession Number speichern. Identifizierender User-Agent aus `SEC_APP_NAME` und `SEC_CONTACT_EMAIL` (lokale `.env`; Adresse vertraulich, nie in Git, Berichten, Logs, Fehlermeldungen oder gespeicherten Request-Metadaten – E32; fehlt sie, sind SEC-Live-Abrufe gesperrt, Offline-Entwicklung läuft weiter), globales Limit konservativ unter SEC-Maximum von 10/s (Vorschlag 2/s), Cache und Backoff für 429/403/5xx; keine Sperren umgehen.

XBRL-Normalisierung: US-GAAP Tags, Custom Tags, Dimensions, Einheiten, Geschäftsjahr, Periodenbeginn/-ende, Filing-Datum und Restatements explizit berücksichtigen. Quartalswerte nicht mit YTD verwechseln; Q4 ggf. FY minus Q1–Q3 nur bei konsistenten Daten. TTM aus vier diskreten Quartalen. Companyfacts deckt nicht sämtliche individuellen Tags/Details ab; bei Bedarf Filing-iXBRL prüfen. Keine Vermischung von revidierten und zum Stichtag bekannten Daten. Zehn Jahre Historie anstreben, Lücken anzeigen.

## IR-Adapter
Offizielle IR-URL je Unternehmen verifizieren, Registry pflegen. RSS/Sitemap/Report-Index oder dokumentierte Schnittstelle bevorzugen; Firmenadapter nur bei erlaubtem Abruf. Titel, Datum, Typ, URL und Dateihash speichern; Quartalsberichte, Earnings Releases, Präsentationen, Guidance; Transkripte nur soweit legal zugänglich. Kein universeller zuverlässiger Scraper vorausgesetzt. Fehlgeschlagene Abrufe und manuelle Ergänzungen sichtbar.

## Yahoo-Adapter
`yf.Ticker(symbol)`; `history`, `income_stmt`, `balance_sheet`, `cashflow`, `recommendations`, `analyst_price_targets`, `upgrades_downgrades`, Schätzungen nach Verfügbarkeit. Rohantworten und Bibliotheksversion speichern. Preisbasis (adjustiert/unadjustiert) explizit setzen; Total Return und aktuelles Kursniveau unterscheiden. Zeitstempel, Handelsplatz, Währung, verzögerte Kurse anzeigen. Keine zehn Jahre Fundamentaldaten aus zehn Jahren Kurshistorie ableiten.

## Datenmodell (logisch)
security(id, ticker, exchange, currency, CIK, ISIN, issuer_id); issuer(id, name, IR_url, sector); filing(id, issuer_id, accession, type, period_end, published_at, url, hash); fact(id, issuer_id, metric, value, unit, period_start, period_end, filed_at, source_id, original_tag, version); price(security_id, timestamp, close, adjusted_close, currency, source); analyst_event(... siehe 06); document/chunk/evidence; analysis_run(as_of, input_hash, config_version, model_tag, status); job(status, attempts, next_run); source_snapshot(raw_path, fetched_at, hash, status).

## Qualität
Prüfe Bilanzgleichung mit Toleranz, Einheiten, Währungen, Vorzeichen, Duplikate, Periodenkonsistenz, Aktiensplits, Ausreißer und Quellenabweichungen. Nicht vergleichbare Definitionen nicht als Fehler gleichsetzen. Fehlend ≠ 0. Bei Konflikten offizielle Quelle bevorzugen, beide Werte und Begründung erhalten. Harte Sperre für Bewertung bei fehlenden kritischen Inputs. Qualitätsindikator vorgeschlagen: Vollständigkeit 30%, Quellenqualität 25%, Aktualität 20%, Abgleich 15%, Historie 10%; separate Abdeckung und Warnungen. Gewichte unvalidiert.

## Aktualisierung
Verbindliche Regeln E09–E11 siehe 13: nur bei laufender App, Catch-up bei Start, kursgetriebene Neuberechnung höchstens täglich (manuell jederzeit). Außerhalb der Testliste keine automatischen zusätzlichen Originaldownloads oder KI-Analysen. Rohdaten unverändert erhalten; Anbieterfehler löschen keine vorhandenen Daten.
