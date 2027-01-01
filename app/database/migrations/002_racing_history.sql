-- Migration 002: racing identities and append-only observations.
BEGIN;

DO $$
BEGIN
    IF current_database() <> 'till_the_bookies_broke' THEN
        RAISE EXCEPTION 'Wrong database';
    END IF;
    IF NOT EXISTS (SELECT 1 FROM tracker.schema_migrations WHERE version = 1) THEN
        RAISE EXCEPTION 'Apply migration 001 first';
    END IF;
END
$$;

-- Canonical identities. A meeting slot distinguishes split meetings held
-- at the same venue, on the same day, for the same racing code.
CREATE TABLE tracker.meetings (
    meeting_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    data_scope text NOT NULL,
    venue_id uuid NOT NULL,
    racing_code text NOT NULL
        CHECK (racing_code IN ('GREYHOUND', 'THOROUGHBRED', 'HARNESS')),
    meeting_date date NOT NULL,
    meeting_timezone text NOT NULL CHECK (btrim(meeting_timezone) <> ''),
    meeting_slot text NOT NULL DEFAULT '1' CHECK (btrim(meeting_slot) <> ''),
    created_at timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (data_scope, meeting_id),
    UNIQUE (data_scope, meeting_id, venue_id, racing_code),
    UNIQUE (data_scope, venue_id, racing_code, meeting_date, meeting_slot),
    FOREIGN KEY (data_scope, venue_id)
        REFERENCES tracker.venues (data_scope, venue_id)
);

CREATE TABLE tracker.races (
    race_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    data_scope text NOT NULL,
    meeting_id uuid NOT NULL,
    race_number text NOT NULL CHECK (btrim(race_number) <> ''),
    created_at timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (data_scope, race_id),
    UNIQUE (data_scope, meeting_id, race_id),
    UNIQUE (data_scope, meeting_id, race_number),
    FOREIGN KEY (data_scope, meeting_id)
        REFERENCES tracker.meetings (data_scope, meeting_id)
);

-- A runner is an entry in one race, not the permanent identity of an animal.
-- Numbers and names are attributes; do not merge by number alone.
CREATE TABLE tracker.runners (
    runner_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    data_scope text NOT NULL,
    race_id uuid NOT NULL,
    runner_name text NOT NULL CHECK (btrim(runner_name) <> ''),
    runner_number text,
    created_at timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (data_scope, runner_id),
    UNIQUE (data_scope, race_id, runner_id),
    FOREIGN KEY (data_scope, race_id)
        REFERENCES tracker.races (data_scope, race_id)
);

-- Preserve source identities even if their canonical match is unknown.
-- Adapters must supply stable keys, scoped by their parent identities.
ALTER TABLE tracker.source_venues
    ADD CONSTRAINT source_venue_canonical_identity
    UNIQUE (data_scope, source_venue_id, venue_id, racing_code);

CREATE TABLE tracker.source_meetings (
    source_meeting_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    data_scope text NOT NULL,
    source_venue_id uuid NOT NULL,
    external_meeting_key text NOT NULL CHECK (btrim(external_meeting_key) <> ''),
    venue_id uuid,
    racing_code text,
    meeting_id uuid,
    first_seen_run_id uuid NOT NULL,
    first_seen_at timestamptz NOT NULL,
    UNIQUE (data_scope, source_meeting_id),
    UNIQUE (data_scope, source_meeting_id, meeting_id),
    UNIQUE (data_scope, source_venue_id, external_meeting_key),
    FOREIGN KEY (data_scope, source_venue_id)
        REFERENCES tracker.source_venues (data_scope, source_venue_id),
    FOREIGN KEY (data_scope, source_venue_id, venue_id, racing_code)
        REFERENCES tracker.source_venues (data_scope, source_venue_id, venue_id, racing_code),
    FOREIGN KEY (data_scope, meeting_id, venue_id, racing_code)
        REFERENCES tracker.meetings (data_scope, meeting_id, venue_id, racing_code),
    FOREIGN KEY (data_scope, first_seen_run_id)
        REFERENCES tracker.runs (data_scope, run_id),
    CHECK ((meeting_id IS NULL) = (venue_id IS NULL)),
    CHECK ((meeting_id IS NULL) = (racing_code IS NULL))
);

CREATE TABLE tracker.source_races (
    source_race_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    data_scope text NOT NULL,
    source_meeting_id uuid NOT NULL,
    external_race_key text NOT NULL CHECK (btrim(external_race_key) <> ''),
    meeting_id uuid,
    race_id uuid,
    first_seen_run_id uuid NOT NULL,
    first_seen_at timestamptz NOT NULL,
    UNIQUE (data_scope, source_race_id),
    UNIQUE (data_scope, source_race_id, race_id),
    UNIQUE (data_scope, source_meeting_id, external_race_key),
    FOREIGN KEY (data_scope, source_meeting_id)
        REFERENCES tracker.source_meetings (data_scope, source_meeting_id),
    FOREIGN KEY (data_scope, source_meeting_id, meeting_id)
        REFERENCES tracker.source_meetings (data_scope, source_meeting_id, meeting_id),
    FOREIGN KEY (data_scope, meeting_id, race_id)
        REFERENCES tracker.races (data_scope, meeting_id, race_id),
    FOREIGN KEY (data_scope, first_seen_run_id)
        REFERENCES tracker.runs (data_scope, run_id),
    CHECK ((meeting_id IS NULL) = (race_id IS NULL))
);

CREATE TABLE tracker.source_runners (
    source_runner_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    data_scope text NOT NULL,
    source_race_id uuid NOT NULL,
    external_runner_key text NOT NULL CHECK (btrim(external_runner_key) <> ''),
    race_id uuid,
    runner_id uuid,
    first_seen_run_id uuid NOT NULL,
    first_seen_at timestamptz NOT NULL,
    UNIQUE (data_scope, source_runner_id),
    UNIQUE (data_scope, source_race_id, external_runner_key),
    FOREIGN KEY (data_scope, source_race_id)
        REFERENCES tracker.source_races (data_scope, source_race_id),
    FOREIGN KEY (data_scope, source_race_id, race_id)
        REFERENCES tracker.source_races (data_scope, source_race_id, race_id),
    FOREIGN KEY (data_scope, race_id, runner_id)
        REFERENCES tracker.runners (data_scope, race_id, runner_id),
    FOREIGN KEY (data_scope, first_seen_run_id)
        REFERENCES tracker.runs (data_scope, run_id),
    CHECK ((race_id IS NULL) = (runner_id IS NULL))
);

-- Observations are append-only. Generate observation IDs once on collection
-- and reuse them when retrying a queued write. observed_at is collection time;
-- source_updated_at is the provider's timestamp, if available.
CREATE TABLE tracker.meeting_observations (
    observation_id uuid PRIMARY KEY,
    data_scope text NOT NULL,
    run_id uuid NOT NULL,
    source_meeting_id uuid NOT NULL,
    observed_at timestamptz NOT NULL,
    source_updated_at timestamptz,
    meeting_date date,
    meeting_timezone text,
    meeting_name text,
    meeting_status text,
    details jsonb NOT NULL DEFAULT '{}' CHECK (jsonb_typeof(details) = 'object'),
    FOREIGN KEY (data_scope, run_id) REFERENCES tracker.runs (data_scope, run_id),
    FOREIGN KEY (data_scope, source_meeting_id)
        REFERENCES tracker.source_meetings (data_scope, source_meeting_id)
);

CREATE TABLE tracker.race_observations (
    observation_id uuid PRIMARY KEY,
    data_scope text NOT NULL,
    run_id uuid NOT NULL,
    source_race_id uuid NOT NULL,
    observed_at timestamptz NOT NULL,
    source_updated_at timestamptz,
    race_number text,
    race_name text,
    scheduled_start_at timestamptz,
    actual_start_at timestamptz,
    race_status text,
    distance_metres numeric CHECK (distance_metres > 0),
    track_condition text,
    details jsonb NOT NULL DEFAULT '{}' CHECK (jsonb_typeof(details) = 'object'),
    FOREIGN KEY (data_scope, run_id) REFERENCES tracker.runs (data_scope, run_id),
    FOREIGN KEY (data_scope, source_race_id)
        REFERENCES tracker.source_races (data_scope, source_race_id)
);

CREATE TABLE tracker.runner_observations (
    observation_id uuid PRIMARY KEY,
    data_scope text NOT NULL,
    run_id uuid NOT NULL,
    source_runner_id uuid NOT NULL,
    observed_at timestamptz NOT NULL,
    source_updated_at timestamptz,
    runner_number text,
    runner_name text,
    barrier_or_box text,
    runner_status text,
    weight_kg numeric CHECK (weight_kg > 0),
    details jsonb NOT NULL DEFAULT '{}' CHECK (jsonb_typeof(details) = 'object'),
    FOREIGN KEY (data_scope, run_id) REFERENCES tracker.runs (data_scope, run_id),
    FOREIGN KEY (data_scope, source_runner_id)
        REFERENCES tracker.source_runners (data_scope, source_runner_id)
);

CREATE INDEX meeting_history ON tracker.meeting_observations
    (data_scope, source_meeting_id, observed_at);
CREATE INDEX race_history ON tracker.race_observations
    (data_scope, source_race_id, observed_at);
CREATE INDEX runner_history ON tracker.runner_observations
    (data_scope, source_runner_id, observed_at);
CREATE INDEX source_meetings_unmatched ON tracker.source_meetings (data_scope)
    WHERE meeting_id IS NULL;
CREATE INDEX source_races_unmatched ON tracker.source_races (data_scope)
    WHERE race_id IS NULL;
CREATE INDEX source_runners_unmatched ON tracker.source_runners (data_scope)
    WHERE runner_id IS NULL;

CREATE VIEW tracker.production_meetings AS
    SELECT * FROM tracker.meetings WHERE data_scope = 'PRODUCTION';

CREATE VIEW tracker.production_races AS
    SELECT * FROM tracker.races WHERE data_scope = 'PRODUCTION';

CREATE VIEW tracker.production_runners AS
    SELECT * FROM tracker.runners WHERE data_scope = 'PRODUCTION';

CREATE VIEW tracker.production_source_meetings AS
    SELECT * FROM tracker.source_meetings WHERE data_scope = 'PRODUCTION';

CREATE VIEW tracker.production_source_races AS
    SELECT * FROM tracker.source_races WHERE data_scope = 'PRODUCTION';

CREATE VIEW tracker.production_source_runners AS
    SELECT * FROM tracker.source_runners WHERE data_scope = 'PRODUCTION';

CREATE VIEW tracker.production_meeting_observations AS
    SELECT * FROM tracker.meeting_observations WHERE data_scope = 'PRODUCTION';

CREATE VIEW tracker.production_race_observations AS
    SELECT * FROM tracker.race_observations WHERE data_scope = 'PRODUCTION';

CREATE VIEW tracker.production_runner_observations AS
    SELECT * FROM tracker.runner_observations WHERE data_scope = 'PRODUCTION';

CREATE VIEW tracker.unmatched_source_meetings AS
    SELECT * FROM tracker.source_meetings WHERE meeting_id IS NULL;
CREATE VIEW tracker.unmatched_source_races AS
    SELECT * FROM tracker.source_races WHERE race_id IS NULL;
CREATE VIEW tracker.unmatched_source_runners AS
    SELECT * FROM tracker.source_runners WHERE runner_id IS NULL;

-- The collection account writes raw identities and facts, but cannot edit
-- history or approve matches. Matching logic and approval will be separate.
GRANT SELECT ON ALL TABLES IN SCHEMA tracker TO ttbb_app;

GRANT INSERT (source_meeting_id, data_scope, source_venue_id,
    external_meeting_key, first_seen_run_id, first_seen_at)
    ON tracker.source_meetings TO ttbb_app;
GRANT INSERT (source_race_id, data_scope, source_meeting_id,
    external_race_key, first_seen_run_id, first_seen_at)
    ON tracker.source_races TO ttbb_app;
GRANT INSERT (source_runner_id, data_scope, source_race_id,
    external_runner_key, first_seen_run_id, first_seen_at)
    ON tracker.source_runners TO ttbb_app;

GRANT INSERT ON tracker.meeting_observations, tracker.race_observations,
    tracker.runner_observations TO ttbb_app;

INSERT INTO tracker.schema_migrations (version, description)
VALUES (2, 'Canonical racing identities and source observation history');

COMMIT;
