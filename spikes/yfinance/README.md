# M1.3 – yfinance-Spike

Nur Machbarkeit, keine Produktivintegration. Python aus der gemeinsamen `.venv`
verwenden; Extra `spikes` pinnt die dort offline ermittelte Version 1.8.0.
Keine Installation durch dieses Skript. Nur der Manager startet Live-Abrufe.

```bash
python -m spikes.yfinance.collect --out var/spikes/yfinance/tag1
python -m spikes.yfinance.collect --out var/spikes/yfinance/tag2 --tickers MSFT BRK-B
python -m spikes.yfinance.matrix var/spikes/yfinance/tag1 var/spikes/yfinance/tag2 --out var/spikes/yfinance/vergleich
```

Jeder Ausgabeordner muss neu sein. Die Standardliste entspricht 13/E09.
`manifest.json` enthält nach jedem Endpunkt einen Zwischenstand; je Ticker liegen
die zurückgegebenen Python-Daten als JSON bzw. DataFrame/Series als CSV mit Index
vor. Dies sind yfinance-Antworten, keine originalen HTTP-Bytes. Unveränderte
Spalten, Index, Einheiten und JSON-Werte erhalten; keine Schätzung fehlender Werte.
Der yfinance-Cache liegt ebenfalls unter dem Ausgabeordner. Kein `.env`-Zugriff.

16 Attribute je Ticker: tägliche Jahreskurse (explizit `auto_adjust=False`,
einschließlich von yfinance gelieferter Adjusted-Close-Spalte), Splits, Dividenden,
info, je drei Jahres-/Quartalsabschlüsse, Empfehlungen und Zusammenfassung,
Ratingänderungen, Kurszielkonsens, EPS- und Umsatzschätzungen. Währung und Börse
bleiben in `info`, Ratinghäuser und Originalratings im Ereignis-CSV. Keine
Zuordnung von Konsenszielen zu Banken; Einzelziele nur bei tatsächlich gelieferten
Spalten. Fehlende Attribute/Antworten und leere Antworten werden unterschieden.

Mindestens eine Sekunde Pause nach einer Attributanfrage; HTTP-Sitzung drosselt
zusätzlich interne Cookie-/Crumb-/Daten-Anfragen. Bei 429/Netzfehlern mindestens
30 Sekunden Pause; höchstens eine Attributwiederholung und höchstens zwei
fehlgeschlagene HTTP-Aufrufe derselben Methode/URL pro Endpunkt. Interne
konfigurierbare yfinance-Netzretries sind aus. Die HTTP-Sitzung verwendet das
von yfinance bereits benötigte curl_cffi; die TLS-Impersonation startet keinen
Browser. Exceptions werden nur als Typ gespeichert, ohne Meldung oder User-Agent.
Fehlerquote = endgültig fehlerhafte Endpunkte / erfasste Endpunkte; leere/fehlende
Antworten ohne Exception zählen separat über den Status. Laufzeit enthält Pausen.

Matrix: Endpunktzeilen plus Einzelfelder (Spalten/JSON-Schlüssel), Vereinigungsmenge
aller Läufe und erwartete Kursziel-/Ratingfelder. Schemaänderung bedeutet andere
Spalten-/Schlüsselmengen; Wertänderung bei Kurszielkonsens/Empfehlungen bedeutet
andere archivierte Werte (Spalten-/Schlüsselreihenfolge ignoriert).
Vergleich in zeitlicher Reihenfolge der Läufe.
Alle Zeilen bleiben `unverifiziert`. Unbekanntes Datenalter wird ausdrücklich
ausgewiesen, niemals durch das Abrufdatum ersetzt. Datumsachsen der Abschlüsse
sind Periodenenden, kein Beleg für das Veröffentlichungsdatum. Relative
Schätzperioden (`0q`, `+1y`) sind kein Publikationsdatum.

Vorläufige Schwellen, Quelle: M1.3-Auftrag (keine empirisch validierten Regeln):
`--prices-days 5` toleriert Wochenenden/kurze Feiertagslücken;
`--quarterly-days 120` toleriert Quartalsabstand mit Berichtsverzug;
`--analyst-days 180` markiert lange unbeobachtete Ziele/Ratings vorsichtig.
Älter als die Schwelle heißt `veraltet`; undatierte Daten erhalten kein
Aktualitätsurteil. Jahreszahlen und historische Splits/Dividenden haben bewusst
keine pauschale Aktualitätsschwelle. Alle drei Schwellen sind konfigurierbar.

Nutzungsrahmen gemäß bereits dokumentierter Manager-Prüfung E38 vom 05.12.2026:
privat, lokal, nicht kommerziell; keine Weitergabe von Yahoo-Rohdaten. yfinance
ist inoffiziell, keine Vollständigkeits-/Verfügbarkeitsgarantie; offizielle Quellen
bleiben primär. Referenzen aus E38 (hier nicht erneut online geprüft):
https://pypi.org/project/yfinance/ und
https://github.com/ranaroussi/yfinance/blob/main/README.md.
Aktueller Wortlaut der Yahoo-Datenrechte bleibt nach E38 nicht im Detail geprüft.

Offen für den Manager: Live-Läufe an mindestens drei Tagen, reale Coverage,
429-Verhalten, Schema-Stabilität, Ressourcen/Laufzeit und manueller Abgleich
mit datierten Originalmeldungen. Ohne diese Belege keine Providereignung ableiten.
