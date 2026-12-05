# Bewertungsmodell (Hypothesen, nicht validiert)

Ziel: langfristige Unternehmensqualität und Preisattraktivität getrennt messen. Zusätzlich Risiko, Wachstum und Datenqualität separat zeigen. Externer Konsens nicht in unabhängigen Score einrechnen.

## Kennzahlen
Historie möglichst 10 Jahre plus Quartale/TTM: Umsatz, EBIT, EPS, FCF, 3/5/10-Jahres-CAGR (nur bei sinnvollen Basen), ROIC, ROCE, ROE, Brutto-/EBIT-/FCF-Marge, CFO, Capex, Cash Conversion, Net Debt/EBITDA, Zinsdeckung, Liquidität, Eigenkapitalquote, Goodwill, Buybacks, Dividenden, SBC, verwässerte Aktienzahl, Margen-/Gewinnstabilität, KGV/KUV/KBV/EV-EBIT/EV-EBITDA/FCF-Rendite. Definitionen versionieren. ROIC = NOPAT / durchschnittliches investiertes Kapital; Kapital- und Steuerdefinition festlegen. FCF = CFO minus Capex (Hebel-/SBC-Effekte separat). Negative Nenner als nicht sinnvoll markieren. Einmaleffekte transparent normalisieren, Original behalten.

## Historische Ausgangsgewichtung (durch E02 ersetzt; nicht implementieren)
| Kategorie | Gewicht |
|---|---:|
| Profitabilität | 20% |
| Bewertung | 20% |
| Wachstum | 15% |
| Finanzstabilität | 15% |
| Cashflow-Qualität | 10% |
| Wettbewerbsvorteile | 10% |
| Management | 5% |
| Vorhersagbarkeit | 5% |

Beispiel ROIC: unter 5% = 0, ab 5% = 25, ab 10% = 50, ab 15% = 70, ab 20% = 85, über 25% = 100. Grenzen vor Implementierung finalisieren. Absolute Werte, Branchenperzentile und eigene Historie kombinieren; keine willkürliche doppelte Gewichtung korrelierter Kennzahlen. Fehlende Kriterien als unbekannt, Abdeckung offenlegen; Mindestabdeckung definieren und bei Unterschreitung keinen Gesamtscore ausgeben. Bank-/Versicherungs-/REIT-Modelle getrennt; zunächst nicht in allgemeines Ranking aufnehmen. Gewichtung in Konfiguration, Sensitivität und historische Validierung. Quality, Value, Risk (Richtung klar definieren), Confidence/Data Quality getrennt anzeigen. Piotroski F-Score und GARP optional.

## Bewertung
FCFF-DCF: Umsatz/Margen, Steuern, Reinvestitionen, Working Capital, WACC, Terminalwachstum; EV zu Eigenkapital über Cash/Schulden und weitere Ansprüche; verwässerte Aktienzahl. WACC > terminales Wachstum zwingend. Szenarien Bear/Base/Bull, Sensitivität WACC/g, normalisierte Margen und Reinvestitionsannahmen. Reverse DCF löst eine explizit ausgewählte Variable bei fixierten übrigen Annahmen; keine eindeutige implizite Prognose behaupten. Historische und Peer-Multiples mit konsistenten Definitionen, Earnings Power Value, DDM für geeignete Unternehmen optional. Keine Mittelung unpassender Modelle.

Sicherheitsmarge = 1 - Kurs/Fair Value (positiver Fair Value); Kurspotenzial = Fair Value/Kurs - 1. 5-/10-Jahres-Rendite als Szenarioprojektion inkl. Dividenden, Verwässerung und Exit-Multiple; keine Garantie. Cashflow-IRR oder klar definierte Total-Return-Annahme. Analysten-12-Monats-Ziele nicht mit langfristigem DCF gleichsetzen.

## Validierung
Historische Point-in-time-Daten, verfügbare Veröffentlichungszeitpunkte, Delistings, Dividenden, Splits, FX, Transaktionskosten falls Strategietest; Walk-forward/Out-of-sample, Benchmarks und Sensitivitäten. Keine Optimierung und Erfolgsmessung auf demselben Datensatz. Kostenlose Daten reichen möglicherweise nicht für unverzerrtes historisches Backtesting; Einschränkungen offenlegen.

## Bestätigte Modellrichtung E01–E04
Aktuelle Score-Struktur und vorläufige Parameter siehe 10_Kennzahlen_Scores.md; diese ersetzen die alte Gewichtung oben. 10-Jahres-FCFF-DCF: Detailjahre 1–5, Übergang 6–10, Terminal ab 11. Historisch-fundamentales Szenario, zusätzlich Guidance-Szenario, Analystenschätzungen als separates Vergleichsszenario. Bear/Base/Bull, Sensitivität, Reverse DCF, Renditeprojektionen 3/5/10 Jahre (5/10 im Fokus), EPV, historische/Peer-Multiples; DDM bei Eignung, SOTP und Residual Income später. Monte Carlo vorerst nicht vorgesehen.
## Einfache Bewertung (konkrete Vorschläge)
KGV und Gewinnrendite = EPS/Kurs (bei positivem nachhaltigem EPS), FCF-Rendite = FCF/Marktkapitalisierung, Dividendenrendite, historischer Median-KGV-Fair-Value = normalisiertes EPS × historischer Median-KGV; alternative Multiples bei Eignung. Gewinnrendite, FCF-Rendite und KGV nicht als unabhängige Stimmen doppelt zählen. Einfache 5-Jahres-Projektion aus EPS-Wachstum, Exit-KGV und separaten Dividenden. Eingabewerte, Formel, Zeitraum, Grenzen direkt anzeigen. Optional Graham Number für geeignete substanzorientierte Unternehmen (nicht allgemeines Fair-Value-Modell).
## Buffett-inspiriertes Modul (Anforderung bestätigt, konkrete Ausgestaltung vorgeschlagen)
Keine universelle veröffentlichte Buffett-Formel behaupten. Quellen: Berkshire-Briefe 1986 (Owner Earnings) und 1994 (Intrinsic Value). Owner Earnings ≈ Nettogewinn + Abschreibungen und geeignete nicht zahlungswirksame Posten − nachhaltiger Erhaltungs-Capex − zusätzlich erforderliches Working Capital. SBC wirtschaftlich berücksichtigen; nicht blind addieren. Erhaltungs-Capex meist nicht separat bekannt: Bandbreite, dokumentierter Proxy (z.B. gesamter Capex konservativ), manuelle Eingabe, keine KI-Zahl ohne Evidenz. Bei CFO-basierter Näherung Working Capital nicht doppelt abziehen. Konsistente Eigenkapital-Cashflows und Eigenkapitalkostensatz/gewünschte Rendite verwenden; Schulden-/Cash-Brücke nicht doppelt rechnen. Diskontierung mit Szenarien und Sicherheitsmarge, einfache No-growth-Näherung Owner Earnings je Aktie / Renditeanforderung nur bei stabilen nachhaltigen Erträgen. Qualitative Checkliste: verständliches Geschäftsmodell (persönlicher Kompetenzkreis manuell), dauerhafter Moat, gute Kapitalrenditen, geringe problematische Verschuldung, Kapitalallokation, vernünftiger Kaufpreis. Keine Behauptung, Buffett würde kaufen. Nicht zusätzlich als unabhängiges DCF-Signal gewichten. Alle Annahmen offen und veränderbar.
