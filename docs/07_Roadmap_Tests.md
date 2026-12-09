# Roadmap und Abnahme

## P0 – Machbarkeit
Ollama-Modellliste und LAN-Verbindung, App-Host-Daten, yfinance-Schema, SEC-Zugriff mit Kontakt, MarkItDown-Qualität testen. Kleine Stichprobe echter 10-K/10-Q und IR-PDF. Keine vollständige App vor diesem Spike. Ergebnisse in Entscheidungen dokumentieren.

E28: Ollama-, MarkItDown- und RAG-Spikes prüfen neben der technischen Funktion auch Ergebnisqualität, Quellenzuordnung, Geschwindigkeit, Stabilität und Ressourcenverbrauch. Vorhandene KI-Modelle werden mit identischen, vergleichbaren Aufgaben und Testset verglichen (Qualität, Zitattreue, Enthaltung, Latenz/Durchsatz, Fehler-/Timeoutquote bei Wiederholung, VRAM/RAM/GPU). Messwerte mit Status und Beleg in `docs/STATUS.md`. Paketplanung in `docs/PLAN.md`.

## P1 – US-Datenfundament
Git, Python-Umgebung, Provider-Interfaces, Datenbank/Migration, SEC/Yahoo, IR-Registry, Validierung, Rohdatenarchiv, Jobs. Start mit der bestätigten kurzen Testliste gemäß 13; S&P 500 erst nach Ressourcenmessung und ausdrücklicher Nutzerfreigabe. Banken/REIT als explizite Nicht-Abdeckung testen.

## P2 – Quantitatives MVP und UI
Kennzahlen, historische Trends, Quality/Value/Risk/Confidence, DCF/Reverse DCF, Szenarien, Streamlit Dashboard, Quellenanzeige, Handy/Laptop-Zugriff. Analystenkonsens und Ratingereignisse nach Machbarkeitstest als nächster Meilenstein ergänzen. Finanzlogik getrennt von UI.

## P3 – KI und offizielle Dokumente
IR-Adapter ausbauen, MarkItDown plus Seitenbezug, lokaler Index, Ollama strukturierte Outputs, Belegprüfung, qualitative Module. Einzelkursziele aus zulässigen Quellen ergänzen, soweit verfügbar.

## P4 – US-Stabilisierung
Watchlist, automatische Updates, Peer-Vergleich, Screener, Export, Backtesting-Machbarkeit, Analystenhistorie; Monitoring und Backup. EU erst nach US-Abnahme.

## P5 – Europa
IFRS/ESEF-Adapter, nationale Register/IR, ISIN, Mehrwährung, abweichende Berichtsfrequenzen, branchenspezifische Regeln. Keine direkte Übertragung aller US-GAAP-Tags.

## P6 – Ideen
Weltweit, kurzfristige/technische Analyse, Portfolio, Alarme, breitere Datenanbieter. Keine Verpflichtung.

## Abnahmekriterien (Vorschläge)
- SEC/Yahoo-Beispieldaten nachvollziehbar und mit Quelle; für Testfirmen ausgewählte Umsatz-, Gewinn-, Cashflow- und Bilanzwerte manuell gegen Original prüfen; Abweichung erklären oder als Fehler markieren.
- Unit-Tests mit fixen Fixtures für Quartal/YTD, Restatement, Split, Währung, fehlenden Input, DCF (bekannter Referenzwert), Reverse DCF und Score-Grenzen.
- Provider-Ausfall/429/Timeout: Cache bleibt, Status sichtbar, Wiederholung begrenzt; kein stilles Nullsetzen.
- Wiederholte identische Jobs erzeugen keine Duplikate; neue Filings lösen nur nötige Neuberechnungen aus.
- KI-Zitate auf tatsächliche Textstellen rückführbar; fehlende Belege/Prompt-Injection führen nicht zu erfundenen Aussagen oder Aktionen. Modellvergleich auf gleichem Testset, Qualität und Laufzeit protokollieren.
- Analysten-Konsens und Einzelereignisse korrekt getrennt; fehlende Einzelziele sichtbar.
- Browser auf Handy/Laptop erreichbar, gleichzeitige Sessions ohne Schreibkonflikte, Neustart/Backup/Restore getestet. Kein öffentlicher Port.
- US-Phase abgeschlossen erst wenn diese Kernprüfungen erfüllt sind und bekannte Einschränkungen dokumentiert wurden; Backtesting nur bei ausreichenden Point-in-time-Daten als belastbar ausgeben.

## Verbindlicher TDD-Prozess (E08)
Vor Produktionscode Akzeptanzkriterien und unabhängige erwartete Werte festlegen. Red: Test schreiben und nachweisen, dass er aus dem erwarteten Grund fehlschlägt. Green: minimale Implementierung bis Test besteht. Refactor: Struktur verbessern, alle Tests erneut ausführen. Tests und Implementierung gemeinsam versionieren, keine Tests abschwächen oder löschen nur um grün zu werden. Bei Fehlerkorrektur zuerst Regressionstest. Test-Fixtures aus archivierten, manuell überprüften Berichten; Live-Tests getrennt und opt-in. Externe Dienste mocken; reale RAG/LLM-Evaluation separat, nicht durch exakte Textgleichheit. Beide Coding-Agenten nutzen gleiche Verträge, Tests und CI; kleine überprüfbare Commits. P0 explorative Spikes sind Ausnahme, nicht produktiv übernehmen ohne Tests. Abnahme zusätzlich: Frontend austauschbar ohne Domain-Änderung, einfache Bewertung und Buffett-Modul mit nachvollziehbaren Annahmen, Datenstichtage und Revisionen, Sektorprofile und Nichtanwendbarkeit, Risiken/Red Flags und Piotroski/Altman/Beneish nur bei Eignung. Backtesting später; Monte Carlo aus Planung entfernen.

E27: Volle Testsuite spätestens bei Abschluss jedes Meilensteins und vor jedem Merge nach `main` erfolgreich; übrige Testläufe nach Ermessen des Managers. Ablauf und Reviewregeln siehe 14.

## Kombinatorische und eigenschaftsbasierte Prüfung (Erfahrung M2.14b2d, 08.12.2026)
Für kritische Regelkomponenten (Klasse K: Identität/Historien, Stichtagslogik, Normalisierung, Score-Aggregation, Belegprüfung) wird bei jedem Auftrag geprüft, ob zusätzlich zu Handbeispielen eine Invariantenprüfung sinnvoll ist: Invarianten direkt aus der Entscheidung (08) formulieren, ohne die Implementierungslogik zu übernehmen; Fallraum erschöpfend für kleine Größen, darüber Zufallsstichprobe mit festem Seed (reproduzierbar); Gegenprobe gegen einen bekannt fehlerhaften Stand, dass der Prüfer Verstöße findet; Reviewer schreibt einen eigenen unabhängigen Prüfer. Ohne neue Abhängigkeit (Standardbibliothek); Laufzeit im Normallauf begrenzen (Sekunden), größere Läufe opt-in.

## Spätere Erweiterung: Unternehmenschat (D17)
Nach stabiler Dokumentensuche und strukturierten Datenabfragen: interaktiver Chat mit Quellen, Firmen- und Stichtagsfilter, sicheren Backend-Funktionen. Separates kleines Modell auf App-PC oder optional Desktop-Client prüfen. Tests für korrekte Belege, Zahlen, Enthaltung und Betrieb ohne dedizierten Ollama-PC. Kein MVP-Bestandteil.

## Bestätigte Meilensteine E20 (Softwareversionen, nicht Dokumentversionen)
v0.1 Machbarkeit (inkl. yfinance-Analystenspike, Ollama, MarkItDown, RAG, SEC); v0.2 Daten; v0.3 Fundamentalanalyse; v0.4 quantitatives MVP mit einfachen Methoden, Buffett, DCF/Reverse DCF, Szenarien, Renditeprojektionen, Quellen, Historie, LAN-UI und Tests; v0.5 Analysten; v0.6 Dokumente/RAG; v0.7 qualitative KI; v0.8 Screener/Watchlists; v0.9 Automatisierung/Benachrichtigungen/QA; v1.0 US-Plattform; v2.0 Europa. Chat, lokale Alternativmodelle, Backtesting, Analystentrefferquote, Portfolio, Welt und kurzfristige Analyse später.
Zusätzliche Abnahme: Testlistenmessung und explizite Freigabesperre; kein automatischer Dokument-/KI-Auftrag außerhalb Testliste; keine Abrufe nach App-Stopp; Catch-up ohne Duplikate; maximal ein kursgetriebener automatischer Bewertungslauf täglich pro Firma; manuelle Ausnahme; verifizierte yfinance-Feldmatrix; Backup/Restore; E19-Reviewprotokoll.
