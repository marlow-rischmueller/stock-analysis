-- M2.14b3 (F28b): capture time of company and security rows.
-- The writer timestamps new rows. Existing rows keep NULL (unknown).
ALTER TABLE company ADD COLUMN recorded_at TIMESTAMPTZ;
ALTER TABLE security ADD COLUMN recorded_at TIMESTAMPTZ;
