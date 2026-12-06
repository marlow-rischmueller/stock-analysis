-- Operational jobs use the same owning writer as research data.
CREATE TABLE job_record (id VARCHAR PRIMARY KEY, payload VARCHAR NOT NULL);
CREATE TABLE job_company (id VARCHAR PRIMARY KEY, payload VARCHAR NOT NULL);
CREATE TABLE job_schedule (
    kind VARCHAR NOT NULL, job_key VARCHAR NOT NULL, payload VARCHAR NOT NULL,
    PRIMARY KEY (kind, job_key)
);
CREATE TABLE job_circuit (provider VARCHAR PRIMARY KEY);
CREATE TABLE job_daily (
    company_id VARCHAR NOT NULL, trading_day DATE NOT NULL,
    PRIMARY KEY (company_id, trading_day)
);
CREATE TABLE job_universe (company_id VARCHAR PRIMARY KEY);
CREATE TABLE job_control (id VARCHAR PRIMARY KEY, approved BOOLEAN NOT NULL);
