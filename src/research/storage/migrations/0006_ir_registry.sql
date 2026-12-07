-- M2.9: manually curated IR source registry (additive). Append-only event rows;
-- every status change is a new row, so the full history is kept (E61).
CREATE TABLE ir_source_event (
    seq BIGINT NOT NULL UNIQUE DEFAULT nextval('storage_order'),
    company_id VARCHAR NOT NULL,
    url VARCHAR NOT NULL,
    status VARCHAR NOT NULL
        CHECK (status IN ('unverified', 'verified', 'broken', 'retired')),
    recorded_at TIMESTAMPTZ NOT NULL,
    payload VARCHAR NOT NULL
);
CREATE INDEX ir_source_event_company ON ir_source_event (company_id, url);
