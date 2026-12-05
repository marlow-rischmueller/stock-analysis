# Aktienuniversum, Automatisierung und Betrieb (E09–E18)
Stand 04.12.2026. Bestätigte Anforderungen, sofern nicht als Vorschlag gekennzeichnet.

## E09 – kontrollierte Skalierung
Erste Tests ausschließlich mit der bereits besprochenen Liste: MSFT, AAPL, GOOGL, AMZN, NVDA, KO, COST, CAT, XOM, JNJ, V, F, CRM, BRK-B, JPM, O. Banken, REITs und komplexe Mischkonzerne auf Nichtanwendbarkeit prüfen. S&P 500 als geplantes Universum vormerken, aber keine automatische Massenaufnahme oder Befüllung ohne ausdrückliche Nutzerfreigabe nach Ressourcenmessung. Weitere US-Aktien über Name/Ticker auffindbar soweit Stammdaten verfügbar und einzeln manuell hinzufügbar. Später Nasdaq 100, Russell 1000/2000, Europa; historische Indexmitgliedschaft soweit verfügbar.
Für die Testliste dürfen Dokumentendownloads und KI-Analysen automatisch erfolgen. Außerhalb dieser Liste nur auf ausdrücklichen manuellen Auftrag: zusätzliche Originaldokumente herunterladen, konvertieren, indexieren und KI-analysieren. Strukturierte SEC-Finanzdaten und Filing-Metadaten dürfen regulär aktualisiert werden; falls ein Originaldownload zur Klärung erforderlich ist, Bedarf anzeigen statt stillschweigend herunterladen. Watchlist-Zugehörigkeit allein ist keine Freigabe. Vorschlag: pro Firma klar sichtbarer Testlistenstatus und getrennte manuelle Aktionen für Download und KI.
Vor Freigabe der 500: tatsächliche Bytes für Rohdaten, DB, Originale, Markdown, Index und Backup; Import-/Analysezeiten, CPU/RAM, GPU/VRAM, API-Aufrufe, Fehlerquoten und inkrementelle Aktualisierung messen. Hochrechnung getrennt nach Basisdaten und optionalen Dokumenten/KI, mit Unsicherheit; keine automatische Skalierung.

## E10 – Laufzeit und Catch-up
Scheduler ausschließlich während laufender App/Backend, niemals eigenständig bei beendeter App. Browser geschlossen bedeutet bei weiter laufendem Backend nicht automatisch App beendet (Auslegung, noch zu bestätigen). Kein separater dauerhaft laufender Fetch-Dienst. Beim Start überfällige Aufgaben zusammenfassen, deduplizieren, nach Priorität und Anbieterlimits nachholen; keine Wiederholung jedes verpassten Intervalls. Letzter Erfolg, Versuch, nächster Termin und Fehler sichtbar. Manuelle Aktualisierung möglich.

| Daten | Standardintervall (konfigurierbar) |
|---|---|
| Kurse | täglich nach Börsenschluss, bei Bedarf |
| Dividenden/Splits, FX | täglich |
| Stammdaten | monatlich |
| Analystenratings, Ziele, Schätzungen | täglich, nur validierte Provider |
| Nachrichten | alle 2–4 Stunden |
| SEC-Filing-Metadaten | stündlich |
| IR-Veröffentlichungsübersicht | täglich |
| Finanzkennzahlen | bei neuen Finanzdaten |
| Makrodaten | nach Veröffentlichung |
| Indexzugehörigkeiten | wöchentlich |

## E11 – Auslöser und Berechnung
Kursabhängige Bewertungen nicht bei jedem neuen Kurs neu berechnen. Automatisch höchstens einmal täglich je Unternehmen aus Kursänderungen; manuelle Neuberechnung jederzeit. Öffnen der Detailansicht kann optional eine Neuberechnung auslösen, sofern der Tageslauf noch fehlt (Vorschlag, kein zweiter automatischer Tageslauf). Kursanzeige darf aktueller sein als Bewertung; beide Zeitstempel zeigen. Neue Fundamentaldaten, Guidance, Korrekturen und Regeländerungen lösen gezielt betroffene Berechnungen aus; Tageslimit bezieht sich auf kursgetriebene Berechnungen. Analystenänderungen aktualisieren nur externe Analyse. KI/Dokumente unterliegen immer E09; Warteschlange bei Ollama-Ausfall, keine Cloud. Schnell = Kennzahlen/einfache Bewertung, Standard = quantitative Vollanalyse, Tief = zusätzlich ausdrücklich angeforderte Dokumente/RAG/KI. Persistente deduplizierte Jobs, UI bleibt bedienbar.

## E12/E13 – Regeln und Prognosen
Zentral versionierte, konfigurierbare Regeln, Schwellen, Gewichtungen, Zeiträume, Multiples, Sicherheitsmarge und Renditeanforderung. Profile Standard, Quality, Value, Growth, GARP, Buffett-inspiriert, Defensiv, benutzerdefiniert; einfache Kennzahlen separat. Exaktes Regelwerk wird von den Agenten gemäß E25 auf Basis anerkannter Formeln und Methoden recherchiert, begründet, getestet, dokumentiert und konfigurierbar umgesetzt; keine unbelegten Formeln. Änderungen der Bewertungsphilosophie oder bestätigter Anforderungen nur mit Nutzerfreigabe. Historisch-fundamentale Basis unabhängig von externen Erwartungen, getrennte Management- und Analystenszenarien; je Bear/Base/Bull. Historie 1/3/5/10 Jahre, Margen, Kapitalrenditen, Reifegrad, Zyklik, Reinvestition und nachhaltige Übergangsphase. KI darf begründete Vorschläge machen, nicht still Parameter ändern. Manuelle Überschreibung als eigene Version, Original erhalten; fehlende Schätzungen kennzeichnen.

## E14 – Watchlists
Beliebige benannte Listen, Mehrfachzuordnung, Notizen, eigene These, Wunschpreis, Mindestrendite, Sicherheitsmarge, Einschätzung, letzte Prüfung, Priorität und individuelle Regeln. Dynamische Listen aus gespeicherten Screenerfiltern. Keine automatische KI-/Dokumentfreigabe durch Watchlists.

## E15 – Nachrichten
Zunächst unkompliziert und zulässig abrufbare offizielle Unternehmensmeldungen, SEC, IR und Regulierungsbehörden priorisieren. Nutzeraussage hierzu endet unvollständig; weitere Medien als spätere/optionale Ergänzung behandeln, nicht als ausgeschlossen behaupten. Kategorien Finanzen, Guidance, Management, Strategie, Kapitalallokation, Regulierung, Wettbewerb, Risiken, Analysten. Deduplizierung, Quellen und langfristige Relevanz; keine News-Sentiment-Einrechnung in fundamentalen Score. Automatische KI nur gemäß E09; sonst Metadaten/regelbasierte Klassifikation und manuelle Analyse.

## E16 – Benachrichtigungen
In-App-Übersicht, individuell konfigurierbar: Wunschpreis, Sicherheitsmarge, Rendite, Qualitäts-/Bewertungsänderung, neue Berichte, Guidance, Analysten, Red Flags, Daten-/Systemfehler. Priorisierung, Deduplizierung, keine Flut. E-Mail/Telegram/ntfy später optional; keine Hintergrundabfragen bei beendeter App.

## E17 – Analysten
Vor ernsthafter Implementierung verpflichtender yfinance-Machbarkeitstest (siehe 06). Konsens, Einzelratings/-ziele, Schätzungen, Begründungen und Historie soweit nachweisbar verfügbar. Originalratings plus Normalisierung, externe Bewertungen unabhängig. Fehlende Felder nicht erfinden; zusätzliche zulässige Quellen und manuelle Importe erst nach Test.

## E18 – Betrieb
Windows-Installations-/Start-/Stoppskripte, venv, optional Start bei Windows-Anmeldung (startet die App selbst), lokaler Status und Logs, versionierte Migrationen, kontrollierte Git-Releases. Docker nicht erforderlich. Datenverzeichnis separat konfigurierbar, LAN-Zugriff geschützt, kein öffentlicher Port. Automatische/manuelle konsistente Backups während App-Betrieb; vorgeschlagene Aufbewahrung 7 täglich/4 wöchentlich/12 monatlich, vor Updates und Migrationen; inkrementelle Dokumentensicherung und anderer Datenträger/NAS optional. Restore praktisch testen.
