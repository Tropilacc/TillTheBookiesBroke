-- Migration 008: private, append-only schedule observations from saved HTML.
-- A row is capture-local, not a verified meeting; a status is displayed only.
BEGIN;

DO $$
BEGIN
    IF current_database() <> 'till_the_bookies_broke' THEN
        RAISE EXCEPTION 'Wrong database';
    END IF;
    IF NOT EXISTS (SELECT 1 FROM tracker.schema_migrations WHERE version = 7) THEN
        RAISE EXCEPTION 'Apply migration 007 first';
    END IF;
END
$$;

CREATE TABLE tracker.rendered_schedule_imports (
    import_id uuid PRIMARY KEY,
    data_scope text NOT NULL DEFAULT 'TEST_REAL' CHECK (data_scope = 'TEST_REAL'),
    run_id uuid NOT NULL UNIQUE,
    source_code text NOT NULL REFERENCES tracker.sources (source_code)
        CHECK (source_code = 'SPORTSBET_TEMP'),
    capture_sha256 text NOT NULL CHECK (capture_sha256 ~ '^[0-9a-f]{64}$'),
    captured_at timestamptz CHECK (captured_at IS NULL),
    imported_at timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (source_code, capture_sha256),
    FOREIGN KEY (data_scope, run_id) REFERENCES tracker.runs (data_scope, run_id)
);

CREATE TABLE tracker.rendered_schedule_entries (
    import_id uuid NOT NULL REFERENCES tracker.rendered_schedule_imports (import_id),
    racing_code text NOT NULL CHECK (racing_code IN ('THOROUGHBRED', 'GREYHOUND', 'HARNESS')),
    meeting_name text NOT NULL CHECK (btrim(meeting_name) <> ''),
    region text NOT NULL CHECK (btrim(region) <> ''),
    meeting_path text NOT NULL CHECK (
        meeting_path ~ '^/(horse|greyhound|harness)-racing/[a-z0-9-]+/[a-z0-9-]+$'
    ),
    schedule_row text NOT NULL CHECK (
        schedule_row ~ '^(horse|greyhound|harness)-racing-section-row-[0-9]+$'
    ),
    race_number integer NOT NULL CHECK (race_number > 0),
    source_race_key text NOT NULL CHECK (source_race_key ~ '^[1-9][0-9]*$'),
    race_url text NOT NULL CHECK (
        race_url = 'https://www.sportsbet.com.au' || meeting_path ||
            '/race-' || race_number::text || '-' || source_race_key
    ),
    title text NOT NULL CHECK (btrim(title) <> ''),
    displayed_text text NOT NULL,
    status_hint text NOT NULL CHECK (status_hint IN (
        'DISPLAYED_TIME', 'DISPLAYED_OVERDUE', 'DISPLAYED_CLOSED',
        'DISPLAYED_ABANDONED', 'DISPLAYED_RESULT', 'UNKNOWN'
    )),
    fixed_odds_indicator boolean NOT NULL,
    PRIMARY KEY (import_id, source_race_key),
    UNIQUE (import_id, schedule_row, race_number),
    CHECK (
        (racing_code = 'THOROUGHBRED' AND meeting_path LIKE '/horse-racing/%'
            AND schedule_row LIKE 'horse-racing-section-row-%')
        OR (racing_code = 'GREYHOUND' AND meeting_path LIKE '/greyhound-racing/%'
            AND schedule_row LIKE 'greyhound-racing-section-row-%')
        OR (racing_code = 'HARNESS' AND meeting_path LIKE '/harness-racing/%'
            AND schedule_row LIKE 'harness-racing-section-row-%')
    )
);

CREATE INDEX rendered_schedule_race_history
    ON tracker.rendered_schedule_entries (source_race_key, import_id);

GRANT SELECT, INSERT ON tracker.rendered_schedule_imports,
    tracker.rendered_schedule_entries TO ttbb_app;

INSERT INTO tracker.schema_migrations (version, description)
VALUES (8, 'Isolated TEST_REAL rendered schedule history');

COMMIT;
