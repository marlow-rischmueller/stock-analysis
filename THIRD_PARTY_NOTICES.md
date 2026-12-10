# Third-party notices

This repository does not include third-party source code. Dependencies are declared and pinned in `pyproject.toml`
and installed from PyPI; each keeps its own license.

| Package | Used for | License |
|---|---|---|
| duckdb | embedded database | MIT |
| fastapi, starlette, uvicorn | local API | MIT / BSD-3-Clause / BSD-3-Clause |
| pydantic, pydantic-settings | data contracts, configuration | MIT |
| python-dotenv | local `.env` configuration | BSD-3-Clause |
| tzdata | time zone data | Apache-2.0 |
| yfinance | price data from Yahoo Finance | Apache-2.0 (the library; see data terms below) |
| streamlit, httpx (optional `ui`) | data view | Apache-2.0 / BSD-3-Clause |
| markitdown, pypdf, pdfplumber (optional `spikes`) | document conversion experiments | MIT / BSD-3-Clause / MIT |
| PyMuPDF (optional `spikes`) | PDF conversion experiment | AGPL-3.0 or commercial license – only in the optional spike extra, not used by the application |
| pytest, coverage, ruff, mypy, pre-commit (development) | quality tooling | MIT / Apache-2.0 / MIT / MIT / MIT |

## Data sources

- **SEC EDGAR** (U.S. Securities and Exchange Commission): public filings, retrieved according to the SEC's
  fair-access policy. Retrieved filings are not stored in this repository; the local-LLM spike
  (`spikes/ollama/tasks/`) uses a few short text excerpts from public annual reports as test inputs, with their source
  noted.
- **Yahoo Finance** via yfinance: unofficial access, intended for personal, non-commercial use under Yahoo's terms.
  No Yahoo data is stored or redistributed in this repository; test fixtures are synthetic.

All product names belong to their respective owners.
