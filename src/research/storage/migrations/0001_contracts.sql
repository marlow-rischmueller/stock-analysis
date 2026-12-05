CREATE SEQUENCE storage_order START 1;

CREATE TABLE company (
    seq BIGINT NOT NULL UNIQUE DEFAULT nextval('storage_order'),
    id VARCHAR PRIMARY KEY, name VARCHAR NOT NULL, cik VARCHAR NOT NULL UNIQUE,
    reporting_currency VARCHAR NOT NULL, lei VARCHAR UNIQUE, sector VARCHAR
);
CREATE TABLE security (
    seq BIGINT NOT NULL UNIQUE DEFAULT nextval('storage_order'),
    id VARCHAR PRIMARY KEY, company_id VARCHAR NOT NULL, share_class VARCHAR NOT NULL,
    trading_currency VARCHAR NOT NULL, isin VARCHAR UNIQUE, mic VARCHAR
);
CREATE TABLE ticker_assignment (
    seq BIGINT NOT NULL UNIQUE DEFAULT nextval('storage_order'),
    security_id VARCHAR NOT NULL, ticker VARCHAR NOT NULL, exchange VARCHAR NOT NULL,
    valid_from DATE NOT NULL, valid_to DATE,
    PRIMARY KEY (ticker, exchange, valid_from),
    CHECK (valid_to IS NULL OR valid_to > valid_from)
);
CREATE TABLE company_link (
    seq BIGINT NOT NULL UNIQUE DEFAULT nextval('storage_order'),
    predecessor_id VARCHAR NOT NULL, successor_id VARCHAR NOT NULL, reason VARCHAR NOT NULL,
    origin VARCHAR NOT NULL CHECK (origin IN ('official_filing', 'manual_confirmed')),
    PRIMARY KEY (predecessor_id, successor_id), CHECK (predecessor_id <> successor_id)
);
CREATE TABLE source_snapshot (
    seq BIGINT NOT NULL UNIQUE DEFAULT nextval('storage_order'),
    id VARCHAR PRIMARY KEY, provider VARCHAR NOT NULL, endpoint VARCHAR NOT NULL,
    fetched_at TIMESTAMPTZ NOT NULL, sha256 VARCHAR NOT NULL, byte_count VARCHAR NOT NULL,
    raw_path VARCHAR NOT NULL, status VARCHAR NOT NULL, library_version VARCHAR, http_status INTEGER
);
CREATE TABLE filing (
    seq BIGINT NOT NULL UNIQUE DEFAULT nextval('storage_order'),
    accession VARCHAR PRIMARY KEY, cik VARCHAR NOT NULL, form VARCHAR NOT NULL,
    period_end DATE NOT NULL, filed_at TIMESTAMPTZ NOT NULL, primary_document VARCHAR NOT NULL,
    url VARCHAR NOT NULL, sha256 VARCHAR
);
CREATE TABLE financial_fact (
    seq BIGINT NOT NULL UNIQUE DEFAULT nextval('storage_order'),
    record_id VARCHAR PRIMARY KEY, company_id VARCHAR NOT NULL, taxonomy VARCHAR NOT NULL,
    concept VARCHAR NOT NULL, value VARCHAR, unit VARCHAR NOT NULL, currency VARCHAR,
    period_start DATE, period_end DATE NOT NULL, fiscal_year VARCHAR NOT NULL,
    fiscal_period VARCHAR NOT NULL, form VARCHAR NOT NULL, accession VARCHAR NOT NULL,
    filed_at TIMESTAMPTZ NOT NULL, provenance VARCHAR NOT NULL,
    missing_reason VARCHAR CHECK (missing_reason IN ('not_reported', 'not_applicable', 'source_error')),
    CHECK ((value IS NULL) <> (missing_reason IS NULL)),
    CHECK (period_start IS NULL OR period_start <= period_end)
);
CREATE INDEX fact_series ON financial_fact
    (company_id, taxonomy, concept, unit, period_start, period_end, filed_at);
CREATE TABLE price_bar (
    seq BIGINT NOT NULL UNIQUE DEFAULT nextval('storage_order'),
    record_id VARCHAR PRIMARY KEY, security_id VARCHAR NOT NULL, trading_day DATE NOT NULL,
    open VARCHAR, high VARCHAR, low VARCHAR, close VARCHAR, volume VARCHAR,
    price_basis VARCHAR NOT NULL CHECK
        (price_basis IN ('unadjusted', 'split_adjusted', 'split_and_dividend_adjusted')),
    currency VARCHAR NOT NULL, delayed BOOLEAN NOT NULL, provenance VARCHAR NOT NULL
);
CREATE TABLE corporate_action (
    seq BIGINT NOT NULL UNIQUE DEFAULT nextval('storage_order'),
    record_id VARCHAR PRIMARY KEY, security_id VARCHAR NOT NULL,
    kind VARCHAR NOT NULL CHECK (kind IN ('split', 'cash_dividend')), ex_date DATE NOT NULL,
    split_numerator VARCHAR, split_denominator VARCHAR, dividend VARCHAR, currency VARCHAR,
    provenance VARCHAR NOT NULL,
    CHECK ((kind = 'split' AND split_numerator IS NOT NULL AND split_denominator IS NOT NULL
            AND dividend IS NULL AND currency IS NULL)
        OR (kind = 'cash_dividend' AND split_numerator IS NULL AND split_denominator IS NULL
            AND dividend IS NOT NULL AND currency IS NOT NULL))
);
