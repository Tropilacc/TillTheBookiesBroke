-- Integration test after migrations 001 and 002. All rows roll back.
BEGIN;

-- Create two canonical races for parent-consistency checks.
INSERT INTO tracker.venues
    (venue_id, data_scope, venue_code, venue_name, country_code)
VALUES ('00000000-0000-4000-8000-000000000101', 'TEST_SAMPLE',
        'TTBB_RACE_TEST', 'Test only', 'AU');

INSERT INTO tracker.meetings
    (meeting_id, data_scope, venue_id, racing_code, meeting_date, meeting_timezone)
VALUES
    ('00000000-0000-4000-8000-000000000102', 'TEST_SAMPLE',
     '00000000-0000-4000-8000-000000000101', 'GREYHOUND',
     '2026-01-01', 'Australia/Brisbane'),
    ('00000000-0000-4000-8000-000000000103', 'TEST_SAMPLE',
     '00000000-0000-4000-8000-000000000101', 'GREYHOUND',
     '2026-01-02', 'Australia/Brisbane');

INSERT INTO tracker.races (race_id, data_scope, meeting_id, race_number)
VALUES
    ('00000000-0000-4000-8000-000000000104', 'TEST_SAMPLE',
     '00000000-0000-4000-8000-000000000102', '1'),
    ('00000000-0000-4000-8000-000000000105', 'TEST_SAMPLE',
     '00000000-0000-4000-8000-000000000103', '1');

SET LOCAL ROLE ttbb_app;

INSERT INTO tracker.runs (run_id, mode, data_scope, alert_source_code)
VALUES ('00000000-0000-4000-8000-000000000106', 'TEST', 'TEST_SAMPLE', 'TAB');

INSERT INTO tracker.source_venues (
    source_venue_id, data_scope, source_code, racing_code, source_venue_key,
    source_venue_name, first_seen_run_id, last_seen_run_id, first_seen_at, last_seen_at
)
VALUES ('00000000-0000-4000-8000-000000000107', 'TEST_SAMPLE', 'TAB',
        'GREYHOUND', 'TTBB_RACE_TEST', 'Test only',
        '00000000-0000-4000-8000-000000000106',
        '00000000-0000-4000-8000-000000000106', now(), now());

INSERT INTO tracker.source_meetings (
    source_meeting_id, data_scope, source_venue_id, external_meeting_key,
    first_seen_run_id, first_seen_at
)
VALUES ('00000000-0000-4000-8000-000000000108', 'TEST_SAMPLE',
        '00000000-0000-4000-8000-000000000107', 'TTBB_RACE_TEST',
        '00000000-0000-4000-8000-000000000106', now());

INSERT INTO tracker.source_races (
    source_race_id, data_scope, source_meeting_id, external_race_key,
    first_seen_run_id, first_seen_at
)
VALUES ('00000000-0000-4000-8000-000000000109', 'TEST_SAMPLE',
        '00000000-0000-4000-8000-000000000108', 'R1',
        '00000000-0000-4000-8000-000000000106', now());

INSERT INTO tracker.source_runners (
    source_runner_id, data_scope, source_race_id, external_runner_key,
    first_seen_run_id, first_seen_at
)
VALUES ('00000000-0000-4000-8000-000000000110', 'TEST_SAMPLE',
        '00000000-0000-4000-8000-000000000109', 'runner1',
        '00000000-0000-4000-8000-000000000106', now());

INSERT INTO tracker.race_observations (
    observation_id, data_scope, run_id, source_race_id, observed_at,
    scheduled_start_at, race_status
)
VALUES
    ('00000000-0000-4000-8000-000000000111', 'TEST_SAMPLE',
     '00000000-0000-4000-8000-000000000106',
     '00000000-0000-4000-8000-000000000109',
     '2026-01-01 09:00+00', '2026-01-01 10:00+00', 'OPEN'),
    ('00000000-0000-4000-8000-000000000112', 'TEST_SAMPLE',
     '00000000-0000-4000-8000-000000000106',
     '00000000-0000-4000-8000-000000000109',
     '2026-01-01 09:10+00', '2026-01-01 10:05+00', 'OPEN');

INSERT INTO tracker.runner_observations (
    observation_id, data_scope, run_id, source_runner_id, observed_at,
    runner_number, runner_name, runner_status
)
VALUES ('00000000-0000-4000-8000-000000000113', 'TEST_SAMPLE',
        '00000000-0000-4000-8000-000000000106',
        '00000000-0000-4000-8000-000000000110',
        '2026-01-01 09:10+00', '1', 'Sample runner', 'SCRATCHED');

DO $$
BEGIN
    IF (SELECT count(DISTINCT scheduled_start_at) FROM tracker.race_observations
        WHERE source_race_id = '00000000-0000-4000-8000-000000000109') <> 2 THEN
        RAISE EXCEPTION 'Race start history was lost';
    END IF;

    IF EXISTS (SELECT 1 FROM tracker.production_race_observations
        WHERE source_race_id = '00000000-0000-4000-8000-000000000109') THEN
        RAISE EXCEPTION 'Test observations leaked into production';
    END IF;

    BEGIN
        UPDATE tracker.race_observations SET race_status = 'CLOSED'
        WHERE observation_id = '00000000-0000-4000-8000-000000000111';
        RAISE EXCEPTION 'Tracker can rewrite historical observations';
    EXCEPTION WHEN insufficient_privilege THEN NULL;
    END;

    BEGIN
        UPDATE tracker.source_races
        SET race_id = '00000000-0000-4000-8000-000000000104',
            meeting_id = '00000000-0000-4000-8000-000000000102'
        WHERE source_race_id = '00000000-0000-4000-8000-000000000109';
        RAISE EXCEPTION 'Tracker can bypass mapping approval';
    EXCEPTION WHEN insufficient_privilege THEN NULL;
    END;
END
$$;

RESET ROLE;

DO $$
BEGIN
    BEGIN
        UPDATE tracker.source_meetings
        SET meeting_id = '00000000-0000-4000-8000-000000000102',
            venue_id = '00000000-0000-4000-8000-000000000101',
            racing_code = 'GREYHOUND'
        WHERE source_meeting_id = '00000000-0000-4000-8000-000000000108';
        RAISE EXCEPTION 'Unapproved venue mapping accepted';
    EXCEPTION WHEN foreign_key_violation THEN NULL;
    END;
END
$$;

UPDATE tracker.source_venues
SET venue_id = '00000000-0000-4000-8000-000000000101'
WHERE source_venue_id = '00000000-0000-4000-8000-000000000107';

UPDATE tracker.source_meetings
SET meeting_id = '00000000-0000-4000-8000-000000000102',
    venue_id = '00000000-0000-4000-8000-000000000101', racing_code = 'GREYHOUND'
WHERE source_meeting_id = '00000000-0000-4000-8000-000000000108';

DO $$
BEGIN
    BEGIN
        UPDATE tracker.source_races
        SET meeting_id = '00000000-0000-4000-8000-000000000103',
            race_id = '00000000-0000-4000-8000-000000000105'
        WHERE source_race_id = '00000000-0000-4000-8000-000000000109';
        RAISE EXCEPTION 'Wrong meeting match accepted';
    EXCEPTION WHEN foreign_key_violation THEN NULL;
    END;

    UPDATE tracker.source_races
    SET meeting_id = '00000000-0000-4000-8000-000000000102',
        race_id = '00000000-0000-4000-8000-000000000104'
    WHERE source_race_id = '00000000-0000-4000-8000-000000000109';
END
$$;

ROLLBACK;
SELECT 'Racing history and scope constraints: OK' AS result;
