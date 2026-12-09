-- M2.14b2f (F21): capture time of identity entries (additive). New rows get the
-- writer's capture time (never backdated, E76/E91); existing rows keep NULL = unknown
-- (not invented). As-of reads filter recorded_at <= as_of and therefore hide NULL rows.
ALTER TABLE issuer_cik_link ADD COLUMN recorded_at TIMESTAMPTZ;
ALTER TABLE company_link ADD COLUMN recorded_at TIMESTAMPTZ;
ALTER TABLE history_continuity ADD COLUMN recorded_at TIMESTAMPTZ;
ALTER TABLE ticker_assignment ADD COLUMN recorded_at TIMESTAMPTZ;
