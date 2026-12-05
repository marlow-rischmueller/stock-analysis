# Anforderungen

## Bestätigter Rahmen
- Lokale Python-Anwendung, voraussichtlich Windows als App-Host; Browserzugriff über Heimnetz von Laptop und Handy erwünscht.
- Vorhandener separater Ollama-PC: RTX 3090 Ti, 32 GB RAM, Qwen bereits getestet; genaue Modell-Tags unbekannt. Keine verpflichtenden KI-API-Kosten.
- Nutzer kennt Python; Implementierung primär durch Claude Code und Codex.
- Zunächst USA, Europa erst nach erfolgreicher US-Phase. Weltweit nur spätere Idee.
- Anlagehorizont mindestens fünf Jahre; kurzfristige/technische Analyse erst später.
- Offizielle IR-Seiten und SEC als bevorzugte Quellen für Originalberichte. Yahoo Finance als interessante ergänzende Datenquelle. MarkItDown als zu prüfender Konverter.
- Externe Analystenratings, Kaufempfehlungen, Kursziele und soweit zugänglich Begründungen großer Banken anzeigen.

## Funktionale Anforderungen (vorgeschlagen)
| ID | Funktion | Priorität |
|---|---|---|
| F01 | Suche nach Firma/Ticker, eindeutige Wertpapierzuordnung | MVP |
| F02 | Kurse, Splits, Dividenden, Finanzdaten, offizielle Dokumente abrufen und speichern | MVP |
| F03 | Kennzahlen, historische Trends, Datenqualität und Quellen anzeigen | MVP |
| F04 | DCF, Reverse DCF, relative Bewertung, Szenarien | MVP |
| F05 | Analystenkonsens, Einzelratings und verfügbare Kursziele getrennt anzeigen | MVP |
| F06 | Lokale KI-Analyse mit überprüfbaren Quellen und Gegenargumenten | MVP-Ausbau |
| F07 | Watchlist, Screener, Wettbewerbsvergleich, automatisierte Aktualisierung | Ausbau |
| F08 | Historische Analystenbewertung, Backtesting, Excel/PDF-Export | Ausbau |
| F09 | Portfolioanalyse, technische Analyse, Weltabdeckung | später |

## Oberfläche
Übersicht (Kurs, Stand, Scores, Fair-Value-Band), Fundamentaldaten (GuV, Bilanz, Cashflow, Trends), Bewertung (Parameter/Sensitivität), Analysten (Konsens, Historie, Einzelmeldungen), KI (Geschäftsmodell, Burggraben, Management, Gegenargumente), Risiken, Wettbewerber, Nachrichten, Screener, Watchlist, Datenqualität und Einstellungen. Auf Handy Karten und einklappbare Details statt breiter Tabellen; keine Kaufautomatik. Jede Kennzahl zeigt Zeitraum, Einheit, Quelle und Aktualität. Analyse und externe Meinung bleiben getrennt. Fehlerzustände und fehlende Daten sichtbar.

## Nichtfunktional
Reproduzierbare Berechnungen, lokale Speicherung, modularer Anbieterwechsel, keine erfundenen Daten, keine öffentliche Freigabe, keine Handelsausführung. Offline Anzeige zuletzt gespeicherter Werte mit Alter; neue Abrufe brauchen Internet. Kostenfreiheit meint keine Pflichtabos, nicht Strom oder Wartung.

## Bestätigte Erweiterungen (E01–E08)
Breite Rohdatenhaltung unabhängig von aktuell angezeigten Kennzahlen; 60–80 Kennzahlen als Zielumfang, 10 Jahre soweit verfügbar, Quartale/TTM. Einfache Bewertungsansicht zusätzlich zur Detailansicht, Buffett-inspirierte Methode. Sektoren mit bedarfsabhängigen Unterprofilen. Kein Monte Carlo in der geplanten Ausbaustufe. RAG als empfohlene konkrete Umsetzung der KI-Module. Backend und Frontend zwingend unabhängig; UI zunächst gemäß E06, Feinschliff nach klickbarem MVP. TDD verbindlich für Claude Code und Codex. Übergeordnetes Prinzip: jede Bewertung erklärbar, jede Kennzahl überprüfbar, jede KI-Aussage belegbar, jede historische Analyse möglichst reproduzierbar.

## Bestätigte spätere Erweiterung
Unternehmenschat mit RAG und strukturierten Finanzdaten, Quellen und Stichtagen. Nicht Teil des MVP. Optional kleines Modell ohne dedizierten Ollama-PC; konkrete Umsetzung offen.

## Bestätigte Betriebsgrenzen E09–E20
Siehe 13 und 14. Testliste zuerst, S&P 500 nur nach Freigabe, manuelles Hinzufügen, Zusatzdokumente/KI nur manuell außer Testliste, Datenabrufe nur während laufender App, kursabhängige Neuberechnung höchstens täglich oder manuell. FastAPI/Streamlit im MVP, offizielle Nachrichten bevorzugt, yfinance-Prüfung vor Analystenmodul, TDD und sequenzieller Manager-/Reviewprozess.
