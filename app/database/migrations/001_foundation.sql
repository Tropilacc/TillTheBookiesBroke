-- Migration 001: shared tracker database, isolated data scopes.
-- Apply as the PostgreSQL administrator to the new TTBB database.
-- This entire migration succeeds or rolls back as one transaction.
BEGIN;

DO $$
BEGIN
    IF current_database() <> 'till_the_bookies_broke' THEN
        RAISE EXCEPTION 'Wrong database: this migration requires till_the_bookies_broke';
    END IF;
END
$$;

CREATE SCHEMA tracker;
REVOKE ALL ON SCHEMA tracker FROM PUBLIC;

CREATE TABLE tracker.schema_migrations (
    version integer PRIMARY KEY,
    description text NOT NULL,
    applied_at timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- A source is a named system, not a promise of working market access.
CREATE TABLE tracker.sources (
    source_code text PRIMARY KEY,
    source_name text NOT NULL,
    source_type text NOT NULL CHECK (source_type IN ('BOOKMAKER', 'RESULTS'))
);

INSERT INTO tracker.sources (source_code, source_name, source_type) VALUES
    ('TAB', 'TAB', 'BOOKMAKER'),
    ('TABFORM', 'TAB FORM', 'RESULTS'),
    ('SPORTSBET', 'Sportsbet', 'BOOKMAKER'),
    ('SPORTSBETRESULTS', 'Sportsbet Results', 'RESULTS'),
    ('LADBROKES', 'Ladbrokes', 'BOOKMAKER'),
    ('BET365', 'Bet365', 'BOOKMAKER');

-- TEST with real data and TEST with sample data are distinct scopes.
-- COLLECTION and LIVE share real production racing data.
CREATE TABLE tracker.runs (
    run_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    mode text NOT NULL CHECK (mode IN ('LIVE', 'COLLECTION', 'TEST')),
    data_scope text NOT NULL,
    alert_source_code text REFERENCES tracker.sources (source_code),
    started_at timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
    ended_at timestamptz,
    status text NOT NULL DEFAULT 'RUNNING'
        CHECK (status IN ('RUNNING', 'COMPLETED', 'STOPPED', 'FAILED')),
    UNIQUE (data_scope, run_id),
    CHECK (
        (mode IN ('LIVE', 'COLLECTION') AND data_scope = 'PRODUCTION')
        OR
        (mode = 'TEST' AND data_scope IN ('TEST_REAL', 'TEST_SAMPLE'))
    ),
    CHECK (mode <> 'LIVE' OR alert_source_code IS NOT NULL),
    CHECK (
        (status = 'RUNNING' AND ended_at IS NULL)
        OR
        (status <> 'RUNNING' AND ended_at IS NOT NULL AND ended_at >= started_at)
    )
);

-- Canonical venues can be shared across racing codes, but not data scopes.
-- Venue codes are documented, stable identifiers assigned during mapping.
CREATE TABLE tracker.venues (
    venue_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    data_scope text NOT NULL
        CHECK (data_scope IN ('PRODUCTION', 'TEST_REAL', 'TEST_SAMPLE')),
    venue_code text NOT NULL CHECK (btrim(venue_code) <> ''),
    venue_name text NOT NULL CHECK (btrim(venue_name) <> ''),
    country_code text NOT NULL CHECK (country_code ~ '^[A-Z]{2}$'),
    created_at timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (data_scope, venue_id),
    UNIQUE (data_scope, country_code, venue_code)
);

-- Preserve each external identity even when a canonical mapping is unknown.
-- The source venue key may be an ID or stable provider-specific code.
-- A NULL venue_id means the alias needs manual review.
CREATE TABLE tracker.source_venues (
    source_venue_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    data_scope text NOT NULL,
    source_code text NOT NULL REFERENCES tracker.sources (source_code),
    racing_code text NOT NULL
        CHECK (racing_code IN ('GREYHOUND', 'THOROUGHBRED', 'HARNESS')),
    source_venue_key text NOT NULL CHECK (btrim(source_venue_key) <> ''),
    source_venue_name text NOT NULL CHECK (btrim(source_venue_name) <> ''),
    source_country_code text CHECK (source_country_code ~ '^[A-Z]{2}$'),
    venue_id uuid,
    first_seen_run_id uuid NOT NULL,
    last_seen_run_id uuid NOT NULL,
    first_seen_at timestamptz NOT NULL,
    last_seen_at timestamptz NOT NULL,
    UNIQUE (data_scope, source_venue_id),
    UNIQUE (data_scope, source_code, racing_code, source_venue_key),
    FOREIGN KEY (data_scope, venue_id)
        REFERENCES tracker.venues (data_scope, venue_id),
    FOREIGN KEY (data_scope, first_seen_run_id)
        REFERENCES tracker.runs (data_scope, run_id),
    FOREIGN KEY (data_scope, last_seen_run_id)
        REFERENCES tracker.runs (data_scope, run_id),
    CHECK (last_seen_at >= first_seen_at)
);

CREATE INDEX source_venues_unmapped
    ON tracker.source_venues (data_scope, source_code)
    WHERE venue_id IS NULL;

-- Reporting and manual-review views. Production views exclude all test rows.
CREATE VIEW tracker.production_runs AS
    SELECT * FROM tracker.runs WHERE data_scope = 'PRODUCTION';

CREATE VIEW tracker.production_venues AS
    SELECT * FROM tracker.venues WHERE data_scope = 'PRODUCTION';

CREATE VIEW tracker.production_source_venues AS
    SELECT * FROM tracker.source_venues WHERE data_scope = 'PRODUCTION';

CREATE VIEW tracker.unmapped_source_venues AS
    SELECT * FROM tracker.source_venues WHERE venue_id IS NULL;

-- The tracker can read these tables and views but cannot change the schema,
-- delete history, edit the source registry or silently approve venue mappings.
GRANT USAGE ON SCHEMA tracker TO ttbb_app;
GRANT SELECT ON ALL TABLES IN SCHEMA tracker TO ttbb_app;
GRANT INSERT (run_id, mode, data_scope, alert_source_code, started_at)
    ON tracker.runs TO ttbb_app;
GRANT UPDATE (ended_at, status) ON tracker.runs TO ttbb_app;
GRANT INSERT (
    source_venue_id, data_scope, source_code, racing_code,
    source_venue_key, source_venue_name, source_country_code,
    first_seen_run_id, last_seen_run_id, first_seen_at, last_seen_at
) ON tracker.source_venues TO ttbb_app;
GRANT UPDATE (
    source_venue_name, source_country_code, last_seen_run_id, last_seen_at
) ON tracker.source_venues TO ttbb_app;

INSERT INTO tracker.schema_migrations (version, description)
VALUES (1, 'Sessions, source registry and venue mapping');

COMMIT;
