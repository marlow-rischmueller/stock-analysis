# Stock Analysis

> Personal Project · Financial Data Engineering · Data Quality · Python, DuckDB, FastAPI

A local research system that collects company filings and market data, normalises them into comparable financial facts and makes their origin and quality visible.

**Status:** Personal research project under ongoing development, focused on financial data integration, data quality and local AI-assisted analysis.

> **Disclaimer:** Personal research and educational project. Not investment advice.

---

## Motivation

Fundamental analysis is only as good as its data. Company filings use different tags, periods and fiscal calendars, and values are restated later. This project builds a traceable data foundation first: for every number it should be clear where it came from, when it was retrieved and whether it is plausible. Valuation and AI-assisted analysis are meant to build on that.

---

## Key Features

- **SEC EDGAR integration:** retrieves filings and XBRL company facts with rate limiting and caching
- **Normalisation:** maps XBRL tags to common metrics and derives quarterly and trailing-twelve-month values, including restatements
- **Price data:** imports prices, splits and dividends via yfinance
- **Data quality:** checks plausibility and completeness, explains the resulting score and never treats missing values as zero
- **Point-in-time queries:** stores revisions, so data can be viewed as it was known on a given date
- **Local API and data view:** a FastAPI service and a read-only Streamlit interface

Financial metrics and scores, valuation models and document analysis with local language models are planned. Local models (Ollama) and retrieval methods have so far only been evaluated in separate experiments.

---

## How It Works

![SEC EDGAR and yfinance data pass through provider adapters, a raw archive, XBRL normalisation and data-quality rules into DuckDB. A local FastAPI service feeds a read-only Streamlit view. Local language models and retrieval are planned.](docs/images/data-pipeline.svg)

Raw responses are archived unchanged with a checksum, so every derived value can be traced back to its source and recalculated. The interface contains no business logic and only talks to the API.

---

## Repository Structure

```
├── src/research/
│   ├── providers/        # SEC EDGAR and yfinance adapters
│   ├── normalization/    # XBRL mapping, periods and derived values
│   ├── quality/          # Data-quality rules and score
│   ├── storage/          # DuckDB schema, migrations and raw archive
│   ├── api/              # Local FastAPI service
│   └── ui/               # Streamlit client
├── spikes/               # Experiments, e.g. local LLMs and retrieval
├── tests/                # Offline tests with synthetic fixtures
└── docs/                 # Requirements, architecture and decisions (German)
```

---

## Technologies

| Category | Tools |
|---|---|
| Data & storage | DuckDB, SEC EDGAR / XBRL, yfinance |
| Backend & UI | Python 3.13, FastAPI, Pydantic, Streamlit |
| Experiments | Ollama, BM25 and embedding-based retrieval |
| Quality | pytest, mypy, Ruff, pre-commit |

---

## Setup & Usage

Requires Python 3.13 and Git Bash; developed and tested on Windows 11.

```bash
python -m venv .venv
.venv/Scripts/python -m pip install -e ".[dev,ui]"
cp .env.example .env      # local settings, never committed
bash tools/check.sh       # linting, type checks and offline tests
```

Live SEC requests require a contact address in `.env`. The system covers US companies only and does not yet offer a complete end-to-end analysis workflow.

**Data sources:** SEC EDGAR is used according to its fair-access policy. yfinance is an unofficial interface to Yahoo Finance and is used for personal research only; no Yahoo data is redistributed here.

---

## Documentation & Development

The detailed documentation is in German. Good starting points are the [documentation overview](docs/README.md), the [architecture](docs/02_Architektur.md) and the [current plan](docs/PLAN.md).

Development is specification-driven: requirements and acceptance criteria are written first, AI coding agents support the implementation, and changes are reviewed and tested before integration.

---

## License

© 2026 Marlow Rischmueller. All rights reserved. The source code is published for viewing; see [LICENSE](LICENSE). Dependencies and data sources keep their own licenses and terms; see [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
