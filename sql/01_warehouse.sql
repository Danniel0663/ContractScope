CREATE SCHEMA IF NOT EXISTS warehouse;

CREATE TABLE IF NOT EXISTS warehouse.contract (
    contract_id text PRIMARY KEY,
    signed_on date NOT NULL,
    entity text NOT NULL,
    department text NOT NULL,
    modality text NOT NULL,
    contract_type text NOT NULL,
    status text NOT NULL,
    contracted_cop numeric(26, 2) CHECK (contracted_cop >= 0),
    reported_paid_cop numeric(26, 2) CHECK (reported_paid_cop >= 0)
);

CREATE INDEX IF NOT EXISTS contract_period_region_idx
    ON warehouse.contract (signed_on, department);

CREATE TABLE IF NOT EXISTS warehouse.snapshot (
    singleton boolean PRIMARY KEY CHECK (singleton),
    start_on date NOT NULL,
    end_before date NOT NULL CHECK (end_before > start_on),
    source_revision bigint NOT NULL,
    source_rows integer NOT NULL CHECK (source_rows > 0),
    loaded_rows integer NOT NULL CHECK (loaded_rows = source_rows),
    snapshot_sha256 text NOT NULL CHECK (length(snapshot_sha256) = 64),
    invalid_amount_fields integer NOT NULL CHECK (invalid_amount_fields >= 0),
    loaded_at timestamptz NOT NULL DEFAULT clock_timestamp()
);
