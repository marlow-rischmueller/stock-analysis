# Aktienresearch

> **Status: in Entwicklung – kein fertiges Produkt.** Abgeschlossen: v0.1 (Machbarkeit). In Arbeit: v0.2
> (zuverlässige Datenbasis, erste lokale Oberfläche). Keine Anlageberatung; Ergebnisse sind noch nicht für
> Entscheidungen geeignet. Aktueller Stand: [docs/PLAN.md](docs/PLAN.md), Änderungen: [docs/CHANGELOG.md](docs/CHANGELOG.md).

Privates, lokales Research-System für **langfristige fundamentale Aktienanalyse** (Anlagehorizont 5+ Jahre):
offizielle Finanzdaten (SEC EDGAR), nachvollziehbare Kennzahlen und Bewertungsmodelle, später lokale KI (Ollama) mit
Belegpflicht. Keine Pflichtabos, keine Cloud-KI, keine öffentlichen Ports, keine Handelsfunktionen.
Fachkonzept und Entscheidungen: [docs/](docs/README.md).

> **Stand 10.12.2026:** Software **v0.1** liegt auf `main` (Tag `v0.1`); die Vorabversion **`v0.2.0-alpha.1`** (09.12.)
> zeigt den Zwischenstand von v0.2. Auf `develop` sind Datenbasis mit Stichtagstreue, lokale API (Loopback) und eine erste
> Streamlit-Oberfläche umgesetzt; offen sind u. a. Belegsichtbarkeit, Live-Import der Testliste (M2.10) und das Gesamtreview.
> Die Entwicklung ist **pausiert** bis zur erneuten Startfreigabe des Nutzers.

## Funktionsumfang und Entwicklungsstand

Status: **getestet** = umgesetzt, mit Fixtures getestet, unabhängig reviewt und gemergt · **umgesetzt, ungeprüft** = Code
vorhanden, Review fehlt · **geplant** = nur Konzept/Plan.

| Bereich | Inhalt | Status |
|---|---|---|
| Datenverträge (M2.1) | Typisierte, unveränderliche Modelle für Firma, Wertpapier, Filing, Fakt, Kurs, Kapitalmaßnahme, Quelle/Provenienz | getestet |
| Speicher (M2.2) | DuckDB mit Migrationen, ein koordinierter Writer, Rohdatenarchiv (gzip, SHA-256), Revisionen, Stichtagsabfrage (as-of) | getestet |
| SEC-Adapter (M2.3) | Ticker→CIK, submissions, companyfacts; Ratenbegrenzung, Cache, Backoff; Kontaktadresse maskiert | getestet |
| XBRL-Normalisierung (M2.4, M2.12) | Tag-Ketten je Kennzahl und Periode, Quartal/YTD/Q4/TTM, 52/53-Wochen-Jahre, Restatements, gekennzeichnete Ableitungen | getestet |
| Kursdaten (M2.5) | yfinance: Kurse, Splits, Dividenden; unbereinigt und bereinigt getrennt, Revisionshistorie | getestet |
| Datenqualität (M2.6, M2.12) | Prüfregeln, Qualitätsindikator 0–100 mit Rechenweg, Bewertungssperre bei fehlenden kritischen Werten | getestet |
| Secret-Schutz (W0.2–W0.5) | Commit-Sperre und Leak-Scan für vertrauliche `.env`-Werte | getestet |
| Jobs und Freigaben (M2.7, M2.16) | Persistente Aufträge ohne Duplikate, Wiederholung, Nachholen beim Start, Testlisten-/Freigabesperren | getestet |
| Abweichende GJ-Enden, Identitätsmodell, Aktienklassen (M2.13–M2.15) | Fristen bei 52/53 Wochen; CIK-/Ticker-Historie mit Erfassungszeit und Nachfolge (XOM); Aktienzahl je Klasse, Bewertungssperre bei mehrklassigen Firmen ohne Beleg | getestet (SEC-Nachfolgebeleg: Sichtbarkeitsprüfung noch ungeprüft, geparkt) |
| Lokale API (M2.8, M2.19), IR-Registry (M2.9, M2.18) | FastAPI `/api/v1` nur Loopback (Vertrag 1.1.0: Firmen, Fakten, Wertpapiere, Kurse, Datenqualität, Jobs zum Stichtag); IR-Quellen mit Stichtag | getestet |
| Datenansicht Streamlit (M2.11) | Reiner, nur lesender API-Client: Status, Firmen, Fakten mit Provenienz, Kurse, Datenqualität, IR-Quellen, Jobs | getestet |
| Testlisten-Import (M2.10) | Live-Import der 16 Testfirmen, Stichprobe gegen Originalberichte | geplant (v0.2) |
| Kennzahlen, Multiples, Sektorprofile, Scores | 60–80 Kennzahlen, historische Perzentile, Banken/Versicherer/REITs gesondert | geplant (v0.3) |
| Bewertung | Einfache Methoden, Buffett/Owner Earnings, DCF mit Szenarien, Reverse DCF, EPV, Analyse-Snapshots, LAN-Oberfläche | geplant (v0.4, MVP) |
| Analysten, Dokumente/RAG, qualitative KI, Screener, Automatisierung | | geplant (v0.5–v0.9), US-Plattform v1.0, Europa v2.0 |

Gemessene Machbarkeit (v0.1, Details in [STATUS](docs/STATUS.md)): SEC-Abruf der Testliste (16 US-Firmen), yfinance-Feldmatrix,
Dokumentkonvertierung (HTML MarkItDown, PDF pypdf), Ollama-Modellvergleich und RAG-Spike (Hybridsuche BM25 + Embeddings).

## Architektur und Technik

- **Backend** Python 3.13, Paket `src/research/` (domain, storage, providers/sec, providers/yahoo, normalization, quality);
  unabhängig von der Oberfläche testbar. UI ist ein austauschbarer Client ohne Geschäftslogik.
- **Speicher** DuckDB (eingebettet) und Rohdatenarchiv unter `var/` (nicht in Git).
- **API/UI** FastAPI nur auf Loopback (`research.api`), Streamlit-Oberfläche als API-Client (`research.ui`, Extra `ui`); geplant: Ollama auf separatem PC im LAN.
- Abhängigkeiten (gepinnt in `pyproject.toml`): duckdb, pydantic, pydantic-settings, python-dotenv, yfinance, fastapi, uvicorn; Extra `ui`: streamlit, httpx; Entwicklung:
  pytest, ruff, mypy, pre-commit. Extra `spikes`: markitdown, pypdf, pymupdf (AGPL, nur Spike), pdfplumber.
- Architektur: [02](docs/02_Architektur.md), Datenmodell: [11](docs/11_Datenmodell.md).

## Voraussetzungen, Installation, Konfiguration

Windows 11 (entwickelt und getestet), Python 3.13, Git, Git Bash.

```bash
python -m venv .venv
.venv/Scripts/python -m pip install -e ".[dev,ui]"   # optional zusätzlich ".[spikes]"
cp .env.example .env                                  # lokal ausfüllen, nie committen
.venv/Scripts/pre-commit install --hook-type pre-commit --hook-type commit-msg
```

`.env` (Vorlage [.env.example](.env.example)): `DATA_DIR`, SEC (`SEC_APP_NAME`, `SEC_CONTACT_EMAIL` – vertraulich, ohne
echte Adresse sind SEC-Abrufe gesperrt), Ollama-Adresse und Modelle, Ports, Timeouts, `RUN_LIVE_TESTS`.
Details zum Schutz vertraulicher Werte: [docs/workflow/SECRET_SCHUTZ.md](docs/workflow/SECRET_SCHUTZ.md).

## Bedienung

Oberfläche: `python -m research.ui [--api-url http://127.0.0.1:8000]` (nur Loopback; braucht eine laufende API, deren
Start mit echter Datenbank mit M2.10 folgt; bis dahin Bibliotheksfunktion `research.api.server.serve`). Außerdem vorhanden sind Messskripte für Live-Abrufe, z. B.
`python -m spikes.sec.collect …` oder `python -m spikes.yfinance.collect …`. Aufrufe und Parameter stehen in
`spikes/*/README.md`. Live-Abrufe nur im vereinbarten Rahmen (Testliste, Ratenbegrenzung; E23).

## Tests

```bash
bash tools/check.sh        # Ruff, Format, mypy strict, pytest mit Coverage, Leak-Scan der Git-Historie
```

Tests laufen offline mit Fixtures. Live-Tests sind mit `-m live` getrennt und standardmäßig abgewählt. Letzter Stand: develop
606 Tests grün, M2.7-Branch 651 (siehe [STATUS](docs/STATUS.md)). Entwicklung testgetrieben (TDD, [07](docs/07_Roadmap_Tests.md)).

## Datenquellen und bekannte Einschränkungen

- **SEC EDGAR** (offiziell, primär für US-Finanzzahlen), Fair-Access-Regeln, eigener User-Agent mit Kontakt, ≤ 2 Anfragen/s.
- **Yahoo via yfinance** (inoffiziell, nur privat, E38) für Kurse/Splits/Dividenden, später Analystendaten. Keine Weitergabe der Rohdaten.
- Einschränkungen (vollständige Liste in [PLAN](docs/PLAN.md), Abschnitt „Bekannte Fehler“): Aktienzahl bei mehreren
  Aktienklassen (BRK, V, F) und XOM-Holdingwechsel sperren derzeit die Bewertung. Aktualitätsfehlalarm bei Quartalsenden
  außerhalb des Monatsendes (KO). Banken, Versicherer und REITs brauchen eigene Modelle. Qualitätsgewichte sind noch nicht
  validiert. Nur US. Nur Testliste, S&P 500 erst nach Speichermessung und Freigabe.

## Roadmap und Dokumentation

v0.1 Machbarkeit ✓ · v0.2 Daten (in Arbeit) · v0.3 Fundamentalanalyse · v0.4 quantitatives MVP · v0.5 Analysten ·
v0.6 Dokumente/RAG · v0.7 qualitative KI · v0.8 Screener · v0.9 Automatisierung · v1.0 US-Plattform · v2.0 Europa.

- [docs/PLAN.md](docs/PLAN.md) – einziger gültiger Arbeitsplan · [docs/HANDOFF.md](docs/HANDOFF.md) – aktueller Stand
- [docs/STATUS.md](docs/STATUS.md) – gemessene Werte · [docs/08_Entscheidungen.md](docs/08_Entscheidungen.md) – Entscheidungslog
- [docs/CHANGELOG.md](docs/CHANGELOG.md) – Änderungen · [docs/15_Referenzprojekte.md](docs/15_Referenzprojekte.md) – externe Referenzen
- [AGENTS.md](AGENTS.md), [CLAUDE.md](CLAUDE.md), [docs/14_Agenten_Workflow.md](docs/14_Agenten_Workflow.md) – Entwicklungsprozess (Claude als Manager, Codex)
