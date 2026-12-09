# Handerwartungen M2.6

`cases.json` enthält manuell gewählte Werte, keine aus dem Qualitätskern
generierten Erwartungen. Weitere Einzelwerte/Statuskombinationen entstehen
explizit in `tests/unit/quality/conftest.py` und `test_quality.py`.
Die dateibasierten Erwartungen und dieses README werden für die Tests als
LF- und CRLF-Kopien im pytest-Temp-Verzeichnis geprüft. Die Berichtstests
verwenden zusätzlich LF-/CRLF-companyfacts (auch gzip) und SIC-JSON.

- Bilanz 1000 = 600 + 400; absolute Toleranz 5. Abweichung 4,99 und 5 bestehen,
  5,01 scheitert. Gleiche Bilanz mit aus der Gleichung abgeleiteten Inputs
  oder Minderheitenannahme bleibt nicht prüfbar.
- Umsatz −1 ist kritisch, Capex −8 weicht von positivem Auszahlungsbetrag ab.
- Quartale 10 + 20 + 30 + 40 = 100 gegen FY 120: Abweichung 20, warning.
- Jahreswerte 10 → 101 überschreiten Faktor 10; 10 → 100 besteht.
- Aktien 100 → 200 ohne Split warning, mit 2:1 derselben Security im Intervall
  kein Splitwarnbefund. Eine andere Security erklärt keinen Sprung.
- SEC 100 gegen Zweitquelle 110: Abweichung 10 > Toleranz 1; bei abweichender
  Definition nicht vergleichbar. Beide Zahlen bleiben erhalten.
- Fehlender Capex blockiert das Modul, Capex `not_applicable` bei Bank nicht;
  Sektormodellhinweis erforderlich. Ein alter Wert verdeckt keinen fehlenden neuen FY.
- Indikator bei einem berichteten Umsatzjahr und alleiniger Pflicht revenue:
  Vollständigkeit 100, Quellenqualität 100, Historie 10, ohne Plan/Abgleich
  die anderen Teile nicht bewertbar. Abdeckung 30+25+10 = 65;
  (3000+2500+100)/65 = 86,15384615384615384615384615.
- Fristprüfung separat anhand von Handdaten: 31.12.2024 bis 01.03.2025 =
  60 Tage; 40/45-Tage-Frist überfällig, 60/75/90-Tage-Frist nicht überschritten.
