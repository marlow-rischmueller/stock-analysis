-- Preserve legacy rows/record IDs; expose observation identity and retrieval time.
ALTER TABLE price_bar ADD COLUMN snapshot_id VARCHAR;
ALTER TABLE price_bar ADD COLUMN retrieved_at TIMESTAMPTZ;
CREATE UNIQUE INDEX price_observation ON price_bar
    (security_id, trading_day, price_basis, snapshot_id);
UPDATE price_bar SET
    snapshot_id = json_extract_string(provenance, '$.snapshot_id'),
    retrieved_at = CAST(json_extract_string(provenance, '$.retrieved_at') AS TIMESTAMPTZ);

ALTER TABLE corporate_action ADD COLUMN snapshot_id VARCHAR;
ALTER TABLE corporate_action ADD COLUMN retrieved_at TIMESTAMPTZ;
CREATE UNIQUE INDEX action_observation ON corporate_action
    (security_id, kind, ex_date, snapshot_id);
UPDATE corporate_action SET
    snapshot_id = json_extract_string(provenance, '$.snapshot_id'),
    retrieved_at = CAST(json_extract_string(provenance, '$.retrieved_at') AS TIMESTAMPTZ);
