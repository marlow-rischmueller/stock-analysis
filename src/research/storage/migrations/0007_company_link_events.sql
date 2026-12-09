-- M2.14b2c: explicit structure event kind and effective date on company_link
-- (additive, E83). DuckDB cannot add columns with CHECK constraints, so the table
-- is rebuilt once in seq order; existing rows keep seq and get NULL (= unknown).
CREATE TABLE company_link_v7 (
    seq BIGINT NOT NULL UNIQUE DEFAULT nextval('storage_order'),
    predecessor_id VARCHAR NOT NULL, successor_id VARCHAR NOT NULL, reason VARCHAR NOT NULL,
    origin VARCHAR NOT NULL CHECK (origin IN ('official_filing', 'manual_confirmed')),
    kind VARCHAR CHECK (
        kind IN ('merger', 'spin_off', 'split_up', 'absorption', 'reorganization', 'other')
    ),
    effective_on DATE,
    PRIMARY KEY (predecessor_id, successor_id), CHECK (predecessor_id <> successor_id)
);
INSERT INTO company_link_v7 (seq, predecessor_id, successor_id, reason, origin)
SELECT seq, predecessor_id, successor_id, reason, origin FROM company_link ORDER BY seq;
DROP TABLE company_link;
ALTER TABLE company_link_v7 RENAME TO company_link;
