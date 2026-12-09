# Technische Referenzen
Stand 04.12.2026. Folgende öffentliche Dokumentationen wurden für die Konzeptplanung herangezogen; keine Live-API- oder Hardwaretests durchgeführt.

- Microsoft MarkItDown: https://github.com/microsoft/markitdown — Konvertierung für Textanalyse, keine Garantie layoutgetreuer Ausgabe.
- SEC EDGAR APIs: https://www.sec.gov/search-filings/edgar-application-programming-interfaces — Submissions und XBRL-Facts.
- SEC Developer Resources: https://www.sec.gov/about/developer-resources — Fair Access, maximal 10 Requests/s pro Nutzer.
- yfinance Referenz: https://ranaroussi.github.io/yfinance/reference/api/yfinance.Ticker.html und https://ranaroussi.github.io/yfinance/reference/yfinance.analysis.html — Ticker, Analystenfelder.
- yfinance Projekt/Nutzung: https://github.com/ranaroussi/yfinance — Nutzungsbedingungen vor Implementierung erneut prüfen.
- Ollama FAQ: https://github.com/ollama/ollama/blob/main/docs/faq.mdx — LAN-Bindung und lokale Konfiguration.
- Streamlit Konfiguration: https://docs.streamlit.io/develop/api-reference/configuration/config.toml — Server-Bindung und Einstellungen.

Weitere Kandidaten (noch praktisch zu prüfen): https://filings.xbrl.org/ ; https://data.ecb.europa.eu/ ; https://fred.stlouisfed.org/ ; https://finnhub.io/ ; https://financialmodelingprep.com/ ; https://docs.ollama.com/ . Verfügbarkeit, Lizenz, Limits und Version vor Einsatz erneut prüfen.

## Ergänzungen v0.2.0
- https://www.berkshirehathaway.com/letters/1986.html – Owner Earnings
- https://berkshirehathaway.com/letters/1994.html – Intrinsic Value
- https://duckdb.org/docs/stable/clients/python/overview – Python/SQL
- https://duckdb.org/why_duckdb – eingebettete analytische Datenbank
- https://duckdb.org/faq – u.a. Nebenläufigkeit
- https://github.com/ollama/ollama/blob/main/docs/capabilities/embeddings.mdx – lokale Embeddings
- https://github.com/ollama/ollama/blob/main/docs/api.md – API und strukturierte Ausgaben

## Ergänzung lokale Inferenz und Webframeworks
- https://github.com/ggml-org/llama.cpp
- https://github.com/abetlen/llama-cpp-python
- https://lmstudio.ai/docs/app
- https://github.com/ml-explore/mlx-lm
- https://fastapi.tiangolo.com/tutorial/
- https://docs.streamlit.io/get-started
- https://docs.streamlit.io/develop/concepts/architecture/architecture

## Referenzprojekte (E66)
- https://github.com/ZhuLinsen/daily_stock_analysis – MIT, gesichtet Commit `c70a4a5` (06.12.2026); Auswertung und Übernahmeregister in `15_Referenzprojekte.md`.
