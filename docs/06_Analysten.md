# Externe Analysten und Kursziele

Eigener Reiter, unabhängig vom eigenen Scoring. Zielhäuser u. a. Goldman Sachs, JPMorgan, Morgan Stanley, UBS, Deutsche Bank, Barclays, Citi, BofA, HSBC, Jefferies, Berenberg, Bernstein. Keine garantierte Abdeckung.

## MVP-Daten
Yahoo/yfinance: `recommendations` für Verteilung, `analyst_price_targets` für current/low/high/mean/median, `upgrades_downgrades` für datierte Firmen-/Ratingänderungen. Einzelkursziele je Bank und Begründungen sind nicht als stabil verfügbare Felder vorauszusetzen; tatsächliches Schema je Version testen. Niemals Konsensziel einem Haus zuordnen. Optional zulässige Meldungen und manuelle Quellenimporte, Finnhub/FMP erst nach Prüfung kostenloser Endpunkte. Keine Paywall-Umgehung.

## Ereignisschema
security_id, firm_raw, firm_normalized, analyst_name nullable, published_at, fetched_at, rating_raw, rating_normalized nullable, previous_rating, target_old, target_new, currency, horizon nullable, action, price_at_publication nullable, source_url, source_id, rationale_summary nullable, evidence, validation_status. Originalrating behalten; Buy/Overweight etc. nach dokumentierter hausabhängiger Zuordnung normalisieren, Unklarheit stehen lassen. Dubletten anhand Firma/Wertpapier/Datum/Aktion/Ziel plus Quelle prüfen; Korrekturen versionieren. Währung und Share Class vor Potenzialberechnung abgleichen. Nur ausdrücklich genannten Horizont speichern.

## Oberfläche
Konsens mit Anzahl (falls verfügbar), Verteilung Strong Buy bis Strong Sell, Mittelwert/Median/Min/Max, Datum, Streuung, Verlauf. Tabelle Haus/Datum/Rating/alt-neu/Ziel/Restpotenzial/Begründung/Quelle. Filter nach Haus und Alter; aktuelle letzte Meldung pro Haus nicht mit allen Ereignissen vermischen. Veraltete Ziele markieren (Vorschlag 90 Tage als UI-Hinweis, keine automatische Ungültigkeit). Eigene Bewertung daneben mit anderem Zeithorizont.

Lokale KI kann öffentlich und zulässig abgerufene Meldungen in Schema überführen; jedes Rating und Ziel mit Originalbeleg prüfen, keine fehlenden Werte ergänzen. Meldungsdatum und Abrufdatum unterscheiden. Kein erfundener Analystenname.

## Historie
Ab Tag 1 Snapshots speichern. Später Richtung, Kurszielfehler am angegebenen Horizont, benchmarkbereinigte Total Returns und Stichprobenumfang messen. Unbekannte Horizonte separat; Revisionen nicht rückwirkend überschreiben; keine Auswahl nur erfolgreicher Empfehlungen. 12-Monats-Kursziel und zwischenzeitliches Erreichen getrennt auswerten. Vollständige historische Bankdaten kostenlos nicht garantiert.

## Verpflichtender Machbarkeitstest E17
Vor Implementierung mit Testliste: yfinance-Version, Endpunkte, tatsächlich verfügbare Felder, Coverage je Ticker, Zeitstempel/Alter, Währung, Ratinghaus, altes/neues Ziel, Konsens und Schätzungen erfassen. Stichproben gegen datierte öffentliche Originalmeldungen bzw. zulässige unabhängige Quellen abgleichen; fehlende Vergleichsdaten als nicht verifiziert markieren. Wiederholte Abrufe an unterschiedlichen Tagen, Fehler/429, Schemaänderungen und Laufzeit protokollieren. Ergebnis als Feldmatrix mit verifiziert/unverifiziert/fehlend/veraltet dokumentieren; danach Entscheidung über weitere Provider. Keine erfundenen Einzelziele oder als aktuell bezeichnete undatierte Werte.

## Zeitbegriffe (E64, bestätigt 06.12.2026)
Jeder Analystenwert trägt getrennt: **Abrufzeitpunkt** (`fetched_at`, immer bekannt), **Veröffentlichungszeitpunkt** (`published_at`, nur wenn die Quelle ihn liefert, z. B. yfinance `upgrades_downgrades`) und den Zustand **Aktualität unbekannt**, wenn kein Veröffentlichungsdatum vorliegt (Konsens, Kursziele, `info`). Die Abrufzeit ersetzt nie das Veröffentlichungsdatum. Undatierte Momentaufnahmen werden ab v0.5 als eigene Snapshot-Historie gespeichert; Änderungen zwischen zwei Abrufen belegen nur „spätestens bis Abrufzeit veröffentlicht“ (E57).
