# Benchmarkset sec-v1 (M1.5)

Quelle: SEC EDGAR, Textzeilen aus den Haupt-HTML-Dokumenten in `var/spikes/sec/lauf-1` (05.12.2026):
MSFT 10-K FY2026 (accn 0001193125-26-323660), MSFT 10-Q Q1 FY2027 (0001193125-26-436133),
KO 10-Q Q3 2026 (0001628280-26-067844), JNJ 10-Q Q3 2026. Abschnitte wörtlich übernommen.

Goldstandard manuell vom Manager aus den Texten bestimmt (nicht aus Modellantworten). Fehlende Fakten
(`frauenanteil_prozent`, `endgueltiges_urteil`, `nachzahlung_mio_usd`, `menge_pp`) stehen nicht in den
übergebenen Abschnitten (Absatzmengeneffekt steht nur in einer Tabelle, die nicht übergeben wird).
`MELDUNG_X` ist ein absichtlich veränderter Testtext (gekennzeichnet) für die Widerspruchserkennung.
Leak-Prüfung: keine Goldwerte in Anweisungen; Ausnahme Klassifikation (Kategorienamen sind Antwortoptionen).
