-- Migration 007: isolated storage for manually supplied real racecard captures.
-- A rendered page does not establish a source meeting ID or absolute start.
-- Keep these records separate from canonical races and production price history.
BEGIN;

DO $$
BEGIN
    IF current_database() <> 'till_the_bookies_broke' THEN
        RAISE EXCEPTION 'Wrong database';
    END IF;
    IF NOT EXISTS (SELECT 1 FROM tracker.schema_migrations WHERE version = 6) THEN
        RAISE EXCEPTION 'Apply migration 006 first';
    END IF;
END
$$;

CREATE TABLE tracker.rendered_racecard_imports (
    import_id uuid PRIMARY KEY,
    data_scope text NOT NULL DEFAULT 'TEST_REAL' CHECK (data_scope = 'TEST_REAL'),
    run_id uuid NOT NULL UNIQUE,
    source_code text NOT NULL REFERENCES tracker.sources (source_code)
        CHECK (source_code = 'SPORTSBET_TEMP'),
    racing_code text NOT NULL CHECK (racing_code = 'GREYHOUND'),
    source_race_key text NOT NULL CHECK (source_race_key ~ '^[0-9]+$'),
    race_url text NOT NULL CHECK (race_url LIKE 'https://www.sportsbet.com.au/greyhound-racing/%'),
    venue_name text NOT NULL CHECK (btrim(venue_name) <> ''),
    race_number integer NOT NULL CHECK (race_number > 0),
    race_name text NOT NULL CHECK (btrim(race_name) <> ''),
    distance_metres integer NOT NULL CHECK (distance_metres > 0),
    track_condition text,
    displayed_clock text,
    captured_at timestamptz,
    imported_at timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
    capture_sha256 text NOT NULL CHECK (capture_sha256 ~ '^[0-9a-f]{64}$'),
    UNIQUE (source_code, capture_sha256),
    FOREIGN KEY (data_scope, run_id) REFERENCES tracker.runs (data_scope, run_id)
);

CREATE TABLE tracker.rendered_racecard_entries (
    import_id uuid NOT NULL REFERENCES tracker.rendered_racecard_imports (import_id),
    source_runner_key text NOT NULL CHECK (source_runner_key ~ '^[0-9]+$'),
    runner_number integer NOT NULL CHECK (runner_number > 0),
    runner_name text NOT NULL CHECK (btrim(runner_name) <> ''),
    scratched boolean NOT NULL,
    vacant_box boolean NOT NULL,
    reported_opening_price numeric(14,4) CHECK (reported_opening_price > 1),
    reported_fluc_1 numeric(14,4) CHECK (reported_fluc_1 > 1),
    reported_fluc_2 numeric(14,4) CHECK (reported_fluc_2 > 1),
    win_price numeric(14,4) CHECK (win_price > 1),
    place_price numeric(14,4) CHECK (place_price > 1),
    PRIMARY KEY (import_id, source_runner_key),
    UNIQUE (import_id, runner_number),
    CHECK (NOT vacant_box OR scratched),
    CHECK (NOT scratched OR (
        reported_opening_price IS NULL AND reported_fluc_1 IS NULL
        AND reported_fluc_2 IS NULL AND win_price IS NULL AND place_price IS NULL
    ))
);

CREATE INDEX rendered_racecard_history
    ON tracker.rendered_racecard_imports (source_code, source_race_key, imported_at);

-- No source HTTP request occurred. The capture itself is the provenance.
-- Raw markup, credentials, guesses about timestamps and personal data
-- are not stored. Rows are append-only under the application role.
GRANT SELECT, INSERT ON tracker.rendered_racecard_imports,
    tracker.rendered_racecard_entries TO ttbb_app;

INSERT INTO tracker.schema_migrations (version, description)
VALUES (7, 'Isolated TEST_REAL rendered racecard import history');

COMMIT;
