-- M2.14a: issuer identity (additive). Time-bounded CIK links per issuer and
-- documented history comparability. Existing company rows get no implicit link.
CREATE TABLE issuer_cik_link (
    seq BIGINT NOT NULL UNIQUE DEFAULT nextval('storage_order'),
    issuer_id VARCHAR NOT NULL, cik VARCHAR NOT NULL,
    valid_from DATE NOT NULL, valid_to DATE,
    origin VARCHAR NOT NULL CHECK (origin IN ('official_filing', 'manual_confirmed')),
    evidence VARCHAR NOT NULL,
    PRIMARY KEY (issuer_id, valid_from),
    CHECK (valid_to IS NULL OR valid_to > valid_from)
);
CREATE TABLE history_continuity (
    seq BIGINT NOT NULL UNIQUE DEFAULT nextval('storage_order'),
    from_issuer_id VARCHAR NOT NULL, from_cik VARCHAR NOT NULL,
    to_issuer_id VARCHAR NOT NULL, to_cik VARCHAR NOT NULL,
    comparable BOOLEAN NOT NULL, same_reporting_entity BOOLEAN NOT NULL,
    no_structural_break BOOLEAN NOT NULL, reason VARCHAR NOT NULL, evidence VARCHAR NOT NULL,
    PRIMARY KEY (from_issuer_id, from_cik, to_issuer_id, to_cik),
    CHECK (NOT comparable OR (same_reporting_entity AND no_structural_break))
);
