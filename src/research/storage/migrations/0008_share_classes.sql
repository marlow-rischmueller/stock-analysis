-- M2.15b1: share classes (additive, append-only; existing tables unchanged). Every row
-- carries recorded_at (capture time, never backdated; E76/E91): as-of reads filter
-- recorded_at <= as_of, business validity stays valid_from/valid_to. Decimals are text.
-- record_id is the SHA-256 content key; identical repetitions are not inserted again.
CREATE TABLE share_class_mapping (
    seq BIGINT NOT NULL UNIQUE DEFAULT nextval('storage_order'),
    record_id VARCHAR PRIMARY KEY,
    cik VARCHAR NOT NULL, class_member VARCHAR, security_id VARCHAR NOT NULL,
    valid_from DATE NOT NULL, valid_to DATE,
    origin VARCHAR NOT NULL CHECK (origin IN ('official_filing', 'manual_confirmed')),
    accession VARCHAR, excerpt VARCHAR, document_sha256 VARCHAR, note VARCHAR,
    shares_version VARCHAR NOT NULL,
    recorded_at TIMESTAMPTZ NOT NULL,
    CHECK (valid_to IS NULL OR valid_to > valid_from),
    CHECK (
        (origin = 'official_filing' AND accession IS NOT NULL AND excerpt IS NOT NULL
            AND document_sha256 IS NOT NULL AND note IS NULL)
        OR (origin = 'manual_confirmed' AND note IS NOT NULL AND accession IS NULL
            AND excerpt IS NULL AND document_sha256 IS NULL)
    )
);
CREATE INDEX share_class_mapping_cik ON share_class_mapping (cik);
CREATE TABLE share_class_equivalence (
    seq BIGINT NOT NULL UNIQUE DEFAULT nextval('storage_order'),
    record_id VARCHAR PRIMARY KEY,
    security_id VARCHAR NOT NULL, base_security_id VARCHAR NOT NULL, ratio VARCHAR NOT NULL,
    valid_from DATE NOT NULL, valid_to DATE,
    origin VARCHAR NOT NULL CHECK (origin IN ('official_filing', 'manual_confirmed')),
    accession VARCHAR, excerpt VARCHAR, document_sha256 VARCHAR, note VARCHAR,
    shares_version VARCHAR NOT NULL,
    recorded_at TIMESTAMPTZ NOT NULL,
    CHECK (security_id <> base_security_id),
    CHECK (valid_to IS NULL OR valid_to > valid_from),
    CHECK (
        (origin = 'official_filing' AND accession IS NOT NULL AND excerpt IS NOT NULL
            AND document_sha256 IS NOT NULL AND note IS NULL)
        OR (origin = 'manual_confirmed' AND note IS NOT NULL AND accession IS NULL
            AND excerpt IS NULL AND document_sha256 IS NULL)
    )
);
-- One extraction (parser result) per filing; a different result for the same accession is
-- a new revision. class_members: JSON array in document order (null = no dimension).
CREATE TABLE share_count_extraction (
    seq BIGINT NOT NULL UNIQUE DEFAULT nextval('storage_order'),
    record_id VARCHAR PRIMARY KEY,
    accession VARCHAR NOT NULL, cik VARCHAR NOT NULL, class_members VARCHAR NOT NULL,
    shares_version VARCHAR NOT NULL,
    recorded_at TIMESTAMPTZ NOT NULL
);
CREATE INDEX share_count_extraction_cik ON share_count_extraction (cik, accession);
CREATE TABLE share_class_count (
    extraction_id VARCHAR NOT NULL, position INTEGER NOT NULL,
    concept VARCHAR NOT NULL, class_member VARCHAR, class_member_namespace VARCHAR,
    instant DATE NOT NULL, value VARCHAR NOT NULL, unit VARCHAR NOT NULL,
    fact_id VARCHAR NOT NULL, context_id VARCHAR NOT NULL, hidden BOOLEAN NOT NULL,
    raw_text VARCHAR NOT NULL, format VARCHAR, scale VARCHAR NOT NULL, decimals VARCHAR,
    shares_version VARCHAR NOT NULL,
    recorded_at TIMESTAMPTZ NOT NULL,
    PRIMARY KEY (extraction_id, position)
);
CREATE TABLE share_count_skipped (
    extraction_id VARCHAR NOT NULL, position INTEGER NOT NULL,
    fact_id VARCHAR, concept VARCHAR NOT NULL, context_id VARCHAR,
    reason_code VARCHAR NOT NULL, reason VARCHAR NOT NULL, class_status VARCHAR NOT NULL,
    class_member VARCHAR, instant DATE,
    shares_version VARCHAR NOT NULL,
    recorded_at TIMESTAMPTZ NOT NULL,
    PRIMARY KEY (extraction_id, position)
);
-- fact_ids and values: JSON arrays (values as exact decimal strings).
CREATE TABLE share_count_conflict (
    extraction_id VARCHAR NOT NULL, position INTEGER NOT NULL,
    concept VARCHAR NOT NULL, class_member VARCHAR, instant DATE NOT NULL,
    fact_ids VARCHAR NOT NULL, "values" VARCHAR NOT NULL,
    shares_version VARCHAR NOT NULL,
    recorded_at TIMESTAMPTZ NOT NULL,
    PRIMARY KEY (extraction_id, position)
);
