# Kennzahlen und Score-Profile
E01/E02/E03 bestätigt; konkrete Gewichte und Grenzwerte unvalidierte Vorschläge.
## Kennzahlenkatalog (Ziel 60–80, nicht alle im Score)
- Wachstum: Umsatz, EBIT, EPS, FCF, FCF/Aktie, Eigenkapital, organisch, Segmentumsatz, Aktienzahl; 1/3/5/10 Jahre je Eignung.
- Profitabilität: ROIC, ROCE, ROE, ROA, ROIC-WACC, Brutto-, EBITDA-, EBIT-, Netto-, FCF-Marge, Incremental ROIC.
- Stabilität: Nettoschulden, Net Debt/EBITDA, Net Debt/FCF, Zinsdeckung, Eigenkapitalquote, Current/Quick Ratio, Cash, Fälligkeiten, Zinsaufwand, Pensionen, Goodwill/Eigenkapital, Altman Z.
- Cashflow: CFO, FCF, FCF/Aktie, Cash Conversion, Capex/Umsatz, Capex/Abschreibung, Working Capital, SBC/Umsatz, SBC/FCF, Gewinn/CFO, Accruals.
- Kapitalallokation: Dividendenrendite, Payout, Buybacks, Netto-Buybacks, verwässerte Aktien, Capex, F&E, Akquisitionen, Goodwill-Abschreibung, Shareholder Yield, Reinvestitionsrate.
- Bewertung: KGV, Forward-KGV, KUV, KBV, EV/EBITDA, EV/EBIT, konsistentes EV/FCF, FCF-/Earnings Yield, PEG, historische Perzentile, DCF, Reverse DCF.
- Planbarkeit: Schwankung Wachstum/Marge/FCF, profitable Jahre, positive FCF-Jahre, maximaler Gewinnrückgang, Krisenumsatz, Guidance-Treue.
Jede Metrik erhält ID, Formel, Einheit, Inputs, Quellenpriorität, Zeitbasis, Sonderfälle, Gültigkeit, Version, Testfälle. Rohdaten und Originalberichte möglichst vollständig erhalten, auch wenn derzeit nicht verwendet; neue Metriken nachberechenbar. Keine negative CAGR-Basis erzwingen. Nicht verfügbares und nicht anwendbares getrennt.
## Score-Parameter
Quality: Kapitalrendite/Profitabilität 30, Cashflow 25, Finanzstabilität 20, Kapitalallokation 15, Stabilität 10.
Growth: Umsatz 20, EBIT 20, FCF/Aktie 25, EPS 15, Incremental ROIC 10, Beständigkeit 10.
Valuation: DCF 30, Reverse DCF 15, Historie 15, Peers 15, FCF-Rendite 15, Renditeprojektion 10. Korrelation und Doppelgewichtung prüfen.
Investment (optional): Quality 30, Value 30, Growth 15, Moat 10, Management 10, Predictability 5. Alternativen Quality 40/20/10/15/10/5; Value 25/45/10/5/10/5; Growth 25/20/35/10/5/5. Gewichtung anpassbar und versioniert.
Zusätzlich Financial Health, Risk (hoch = riskant), Data Quality, AI Confidence (Belegbarkeit, keine Wahrscheinlichkeit), Analyst Sentiment separat. Externe Meinungen nicht in Investment Score. Warnungen bei kritischem Risiko. Quality rein mathematisch. Absolute/Peer/Historie 50/30/20 als Vorschlag, kontinuierliche Funktionen. Datenabdeckung >=95% sehr vollständig, 85–<95 normal, 70–<85 eingeschränkt, <70 kein vollständiger Score; kritische Pflichtfelder können ihn unabhängig davon verhindern. Keine fehlenden Werte als Null; effektive Gewichte anzeigen.
## Sektoren
Eigene Zuordnung zu den üblichen 11 Sektoren: Energie, Grundstoffe, Industrie, zyklischer Konsum, Basiskonsum, Gesundheit, Finanzen, IT, Kommunikation, Versorger, Immobilien. SIC und Yahoo-Sektor/Industrie plus Segmente, manuelle Korrektur; keine lizenzpflichtige Klassifikationsdatenbank voraussetzen. Unterprofile bei Bedarf: SaaS (ARR/NRR/SBC/Rule of 40), Halbleiter (F&E/Capex/Lager), Industrie (Backlog/Book-to-Bill), Handel (Same-store sales), Konsum (organisches Wachstum/Preise), Pharma (Patente/Pipeline), Energie (Reserven/Förderkosten), Versorger (RAB), Telekom (ARPU/Churn), Auto, Zahlungsdienste, Plattformen. Banken (CET1/NIM/ROTCE), Versicherungen (Combined Ratio/Solvenz), REIT (FFO/AFFO/NAV), Biotech (Runway/Pipeline) später mit eigenem Modell. Peer-Auswahl nach Sektor, Geschäftsmodell, Größe, Geografie, Wachstum, Kapitalintensität, manuell korrigierbar. Keine erzwungenen Scores bei ungeeignetem Modell.
