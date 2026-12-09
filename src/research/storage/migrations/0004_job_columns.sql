-- M2.16: queryable job columns (additive). The JSON payload stays the contract.
-- DuckDB cannot index freshly updated rows in one transaction, so the table is
-- rebuilt once in insertion (rowid) order with backfilled columns.
CREATE TABLE job_record_v4 (
    id VARCHAR PRIMARY KEY, payload VARCHAR NOT NULL,
    kind VARCHAR NOT NULL, job_key VARCHAR NOT NULL, status VARCHAR NOT NULL
);
INSERT INTO job_record_v4
SELECT id, payload, json_extract_string(payload, '$.kind'),
       json_extract_string(payload, '$.key'), json_extract_string(payload, '$.status')
FROM job_record ORDER BY rowid;
DROP TABLE job_record;
ALTER TABLE job_record_v4 RENAME TO job_record;
-- Identity columns never change. Status stays unindexed so updates keep rowid order.
CREATE INDEX job_record_identity ON job_record (kind, job_key);
-- Explicit, revocable mass intake approval. Legacy approvals keep an unknown time.
ALTER TABLE job_control ADD COLUMN changed_at TIMESTAMPTZ;
