# Referenzprojekte (E66)

Externe Open-Source-Projekte dienen nur als technische Referenz. Sie ändern weder Anforderungen noch Architektur,
Investmentphilosophie oder Roadmap. Für jede Übernahme gilt: vorher Quellcode prüfen, Tests zuerst (TDD), unabhängiges
Review, Herkunft eintragen (Tabelle „Übernahmen“). Die Softwarelizenz deckt nicht die Nutzungsbedingungen der Datenquellen ab:
diese werden getrennt geprüft (z. B. E38 für yfinance).

## daily_stock_analysis

| Feld | Wert |
|---|---|
| Repository | https://github.com/ZhuLinsen/daily_stock_analysis |
| Gesichteter Stand | Commit `c70a4a528dd73d828e909f8ce8f188526f3a976d` (06.12.2026), flacher Klon, nur gelesen, kein Code ausgeführt |
| Lizenz | MIT (Copyright 2026 ZhuLinsen). Teile unter `src/services/screening/` stammen aus AlphaSift (Apache-2.0, eigene LICENSE, siehe `THIRD_PARTY_NOTICES.md`); diese nur unter Apache-2.0-Auflagen verwenden |
| Schwerpunkt | Tägliche Analyse mit Technik, Kursdaten und Handelssignalen, vorwiegend CN/HK, auch US; viele inoffizielle Datenquellen (akshare, efinance, tushare u. a.), Cloud-LLMs über LiteLLM, Bots und Benachrichtigungen, React-Web-UI |
| Abgrenzung | Unser Schwerpunkt bleibt die langfristige Fundamentalanalyse mit offiziellen Daten (SEC) und nachvollziehbaren Modellen. Kein Cloud-KI-Zwang, keine Handelsfunktionen |

### Sichtung je Bereich

| Bereich (Pfad) | Befund im Quellcode | Bewertung für uns | Paket |
|---|---|---|---|
| Datenanbieter `data_provider/base.py` (5330 Zeilen) | `BaseFetcher` (ABC: `_fetch_raw_data`, `_normalize_data`) und `DataFetcherManager` mit Prioritätsliste, Fallback über mehrere Quellen, Zustand je Quelle und Markt (Erfolg/Fehler), Sperre je Fetcher, Fehlerklassen `DataFetchError`/`RateLimitError`/`DataSourceUnavailableError` | Fehlerklassen und Gesundheitszustand je Quelle sind brauchbare Muster für Jobs/Wiederholung (M2.7) und den späteren Kursanbieterwechsel. **Nicht** übernehmen: automatischer Fallback auf eine andere Quelle ohne Kennzeichnung, Normalisierung zu einem einzigen Datenrahmen. Bei uns bleibt jede Zahl ihrer Quelle zugeordnet (E53, 03) | M2.8 (Status-API), v0.9 |
| yfinance `yfinance_fetcher.py`, `yfinance_fundamental_adapter.py` | Ticker-Umsetzung nach Börsensuffix; Kennzahlen aus `info` und Abschlussreihen über Zeilen-Schlüssellisten („Total Revenue“, „Net Income Common Stockholders“ …); Vorjahresvergleich über Datumsabgleich (±45 Tage) statt Position, Begründung: Saisonalität; Fehler werden als Text gesammelt, nichts wird geworfen („fail-open“); Hinweis: Abschlusswährung (`financialCurrency`) kann von Handelswährung abweichen | Erfahrungen passen zu unseren Spikes (M1.3, M2.5). Übernehmenswert als **Testfälle**: Währungsabweichung Abschluss/Handel, fehlende Quartale, NaN-Werte, Vorjahresabgleich über Datum. Nicht übernehmen: yfinance-Fundamentaldaten als Primärquelle (bei uns SEC, 03); Fehlertexte mit Rohinhalt ins Ergebnis (bei uns M2.12: keine Rohfehlertexte) | v0.5 (Analysten), M2.6-Folgeregeln bei Bedarf |
| AnalysisContextPack `src/schemas/analysis_context_pack.py`, `src/services/analysis_context_builder.py`, `docs/analysis-context-pack.md` | Versionierte Hülle (`pack_version` 1.0): Subjekt, Blöcke (Kurs, Fundamentaldaten, Nachrichten …) mit Feldern je `status` (`available`, `missing`, `not_supported`, `fallback`, `stale`, `estimated`, `partial`, `fetch_failed`), `source`, `timestamp`, `missing_reason`, `warnings`; Datenqualität 0–100 mit Stufen und bis zu 5 „Limitations“; an das LLM geht nur eine Zusammenfassung ohne Rohwerte plus ein Abschnitt „Data Limitations“; Zeitstempel getrennt nach `fetched_at` und `provider_timestamp` | **Sehr passend** für v0.7 (qualitative KI): ein versionierter Analysekontext aus unseren vorhandenen Bausteinen (Fakten mit Herkunft, Qualitätsindikator M2.6, Sperren, Zeitbegriffe E64). Statusvokabular und „Datenlimits im Prompt“ als Vorlage. Eigene Umsetzung mit unseren Datenverträgen (M2.1), keine Kopie; Gewichte dort technisch motiviert, bei uns gelten 03/M2.6 | v0.7 (Vorschlag: eigenes Paket „Analysekontext“), Bezug E64 |
| ResearchArtifact `api/v1/schemas/research_artifact.py`, `src/services/research_artifact_service.py`, `docs/research-artifact.md` | Versioniertes Schema (`research-artifact-v1`): These (Richtung, Zusammenfassung, Gründe, Risiken, Konfidenz), Belege mit `freshness` und `quality_level`, **mindestens eine** `invalidation_condition` (Kategorie, Auslöser, Kennzahl, Schwelle, Schwere, Fälligkeit), nächste Schritte; `as_of` nur aus Anbieterzeit, nie aus Abrufzeit. Im Referenzprojekt noch nicht beim Erzeugen eingefroren, sondern nachträglich aus Berichten abgeleitet | **Passend** zu unseren Analyse-Snapshots (11, M4.6) und zur Belegpflicht (v0.7). Für uns: These mit Belegen und überprüfbaren Ungültigkeitsbedingungen (fundamental: z. B. Bruttomarge < X über 2 Jahre, Verschuldung > Y, Bewertungssperre), beim Erzeugen eingefroren. Die laufende **Überwachung** der Bedingungen ist eine neue Funktion → Vorschlag im Backlog. Preis-Stop-Loss/Take-Profit nicht übernehmen (Handelsfunktion) | M4.6 (Schemafeld vorsehen), v0.7, Backlog „Thesen-Überwachung“ |
| KI-Backends `src/llm/` (`generation_backend.py`, `backend_registry.py`, `litellm_backend.py` …) | Protokoll `GenerationBackend` mit Fähigkeiten, Ergebnis- und Fehlercodes; Registry/Factory; viele Cloud-Transporte (OpenAI, Anthropic, Gemini, Vertex), lokales CLI-Backend; JSON-Reparatur (`json-repair`) | Protokoll + Fehlercodes als Muster für unseren Ollama-Adapter (02, 12; D18 alternative Laufzeiten). Cloud-Transporte nicht relevant (D10). JSON-Reparatur nicht übernehmen: bei uns wird ungültige strukturierte Ausgabe abgelehnt und protokolliert (Belegpflicht) | v0.5–v0.7 |
| Nachrichten `src/services/intelligence_service.py` | Quellenliste mit Typen `rss`/`atom`/`newsnow`, u. a. SEC-Pressemitteilungs-RSS; Speicher in eigenem Repository | Muster für E15 (offizielle Quellen zuerst). Nur offizielle Feeds und solche mit geklärten Nutzungsbedingungen; MarketWatch-Feed nicht | v0.9 |
| Benachrichtigungen `src/notification*.py` | Getrennte Verträge, Routing, Fähigkeiten je Kanal, Rauschunterdrückung (`notification_noise.py`) | Struktur (Kanalfähigkeiten, Routing, Entprellung) als Vorlage für E16 | v0.9 |
| Chat mit Tool Calling (`src/agent/`), technische Analyse, React-Frontend (`apps/dsa-web`) | vorhanden | Nur Referenz für spätere Ausbaustufen (Backlog: Unternehmenschat D17, alternative Web-Oberfläche E06; technische Analyse P6) | Backlog |
| Tests und API (`tests/`, 369 Dateien; `api/v1/`) | pytest, FastAPI mit versionierten Schemas, Doku-Tests (z. B. `test_analysis_context_pack_docs.py` prüft Doku gegen Schema) | Doku-gegen-Schema-Tests als Idee für unsere Datenverträge; API-Versionierung `v1` entspricht M2.8 | M2.8 |

### Übernahmen
| Datum | Komponente/Idee | Quelle (Pfad, Commit) | Lizenz | Eigenes Paket/Review |
|---|---|---|---|---|
| – | bisher keine Code-Übernahme | – | – | – |

Ideen ohne Codekopie werden beim betreffenden Paket im Auftrag genannt und hier eingetragen, sobald sie umgesetzt sind.
