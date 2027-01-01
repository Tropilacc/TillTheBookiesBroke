-- Results correction, dead heat, and verification checks. All data rolls back.
BEGIN;

INSERT INTO tracker.venues (venue_id, data_scope, venue_code, venue_name, country_code)
VALUES ('00000000-0000-4000-8000-000000000302', 'TEST_SAMPLE', 'TTBB_RESULT_TEST', 'Sample venue', 'AU');
INSERT INTO tracker.meetings (
    meeting_id, data_scope, venue_id, racing_code, meeting_date, meeting_timezone
)
VALUES ('00000000-0000-4000-8000-000000000303', 'TEST_SAMPLE', '00000000-0000-4000-8000-000000000302', 'THOROUGHBRED', '2026-01-01', 'Australia/Brisbane');
INSERT INTO tracker.races (race_id, data_scope, meeting_id, race_number)
VALUES ('00000000-0000-4000-8000-000000000304', 'TEST_SAMPLE', '00000000-0000-4000-8000-000000000303', '1');

SET LOCAL ROLE ttbb_app;
INSERT INTO tracker.runs (run_id, mode, data_scope, alert_source_code)
VALUES ('00000000-0000-4000-8000-000000000301', 'TEST', 'TEST_SAMPLE', 'TAB');
INSERT INTO tracker.source_venues (
    source_venue_id, data_scope, source_code, racing_code, source_venue_key,
    source_venue_name, first_seen_run_id, last_seen_run_id, first_seen_at, last_seen_at
)
VALUES ('00000000-0000-4000-8000-000000000305', 'TEST_SAMPLE', 'TABFORM', 'THOROUGHBRED', 'TTBB_RESULT_TEST',
        'Sample venue', '00000000-0000-4000-8000-000000000301', '00000000-0000-4000-8000-000000000301', now(), now());
INSERT INTO tracker.source_meetings (
    source_meeting_id, data_scope, source_venue_id, external_meeting_key,
    first_seen_run_id, first_seen_at
)
VALUES ('00000000-0000-4000-8000-000000000306', 'TEST_SAMPLE', '00000000-0000-4000-8000-000000000305', '2026-01-01', '00000000-0000-4000-8000-000000000301', now());
INSERT INTO tracker.source_races (
    source_race_id, data_scope, source_meeting_id, external_race_key,
    first_seen_run_id, first_seen_at
)
VALUES ('00000000-0000-4000-8000-000000000307', 'TEST_SAMPLE', '00000000-0000-4000-8000-000000000306', 'R1', '00000000-0000-4000-8000-000000000301', now());
INSERT INTO tracker.source_runners (
    source_runner_id, data_scope, source_race_id, external_runner_key,
    first_seen_run_id, first_seen_at
)
VALUES
    ('00000000-0000-4000-8000-000000000308', 'TEST_SAMPLE', '00000000-0000-4000-8000-000000000307', '1', '00000000-0000-4000-8000-000000000301', now()),
    ('00000000-0000-4000-8000-000000000309', 'TEST_SAMPLE', '00000000-0000-4000-8000-000000000307', '2', '00000000-0000-4000-8000-000000000301', now()),
    ('00000000-0000-4000-8000-000000000310', 'TEST_SAMPLE', '00000000-0000-4000-8000-000000000307', '3', '00000000-0000-4000-8000-000000000301', now());

-- Original report: runner 1 wins. Later correction: two runners tie first.
INSERT INTO tracker.result_snapshots (
    result_snapshot_id, data_scope, run_id, source_race_id,
    observed_at, result_status, source_reported_official, coverage_status
)
VALUES
    ('00000000-0000-4000-8000-000000000311', 'TEST_SAMPLE', '00000000-0000-4000-8000-000000000301', '00000000-0000-4000-8000-000000000307', '2026-01-01 10:05+00', 'DECLARED', TRUE, 'FULL'),
    ('00000000-0000-4000-8000-000000000312', 'TEST_SAMPLE', '00000000-0000-4000-8000-000000000301', '00000000-0000-4000-8000-000000000307', '2026-01-01 10:10+00', 'AMENDED', TRUE, 'FULL');

INSERT INTO tracker.runner_results (
    data_scope, result_snapshot_id, source_race_id, source_runner_id,
    finishing_position, finish_status, dead_heat
)
VALUES
    ('TEST_SAMPLE', '00000000-0000-4000-8000-000000000311', '00000000-0000-4000-8000-000000000307', '00000000-0000-4000-8000-000000000308', 1, 'FINISHED', FALSE),
    ('TEST_SAMPLE', '00000000-0000-4000-8000-000000000311', '00000000-0000-4000-8000-000000000307', '00000000-0000-4000-8000-000000000309', 2, 'FINISHED', FALSE),
    ('TEST_SAMPLE', '00000000-0000-4000-8000-000000000312', '00000000-0000-4000-8000-000000000307', '00000000-0000-4000-8000-000000000308', 1, 'FINISHED', TRUE),
    ('TEST_SAMPLE', '00000000-0000-4000-8000-000000000312', '00000000-0000-4000-8000-000000000307', '00000000-0000-4000-8000-000000000309', 1, 'FINISHED', TRUE);
INSERT INTO tracker.result_dividends (
    dividend_id, data_scope, result_snapshot_id, source_race_id,
    external_dividend_key, market_type_code, source_market_name,
    combination_label, dividend_status, dividend_amount, currency_code, unit_stake
)
VALUES ('00000000-0000-4000-8000-000000000313', 'TEST_SAMPLE', '00000000-0000-4000-8000-000000000312', '00000000-0000-4000-8000-000000000307', 'exacta-1-2', 'EXACTA',
        'Exacta', '1 then 2', 'DECLARED', 12.50, 'AUD', 1);
INSERT INTO tracker.dividend_members VALUES
    ('TEST_SAMPLE', '00000000-0000-4000-8000-000000000313', '00000000-0000-4000-8000-000000000307', 1, '00000000-0000-4000-8000-000000000308'),
    ('TEST_SAMPLE', '00000000-0000-4000-8000-000000000313', '00000000-0000-4000-8000-000000000307', 2, '00000000-0000-4000-8000-000000000309');

DO $$
BEGIN
    IF (SELECT count(*) FROM tracker.runner_results
        WHERE result_snapshot_id = '00000000-0000-4000-8000-000000000312' AND finishing_position = 1) <> 2 THEN
        RAISE EXCEPTION 'Dead heat not retained';
    END IF;
    IF NOT EXISTS (SELECT 1 FROM tracker.runner_results
        WHERE result_snapshot_id = '00000000-0000-4000-8000-000000000311' AND source_runner_id = '00000000-0000-4000-8000-000000000309'
          AND finishing_position = 2) THEN
        RAISE EXCEPTION 'Original result was lost';
    END IF;
    IF EXISTS (SELECT 1 FROM tracker.production_result_snapshots
        WHERE source_race_id = '00000000-0000-4000-8000-000000000307') THEN
        RAISE EXCEPTION 'Test results leaked into production';
    END IF;
    BEGIN
        INSERT INTO tracker.result_verifications (
            data_scope, race_id, source_race_id, result_snapshot_id,
            verification_status, verification_method, evidence_note
        ) VALUES ('TEST_SAMPLE', '00000000-0000-4000-8000-000000000304', '00000000-0000-4000-8000-000000000307', '00000000-0000-4000-8000-000000000312',
            'CONFIRMED', 'MANUAL_REVIEW', 'Sample evidence');
        RAISE EXCEPTION 'Collection account can verify results';
    EXCEPTION WHEN insufficient_privilege THEN NULL;
    END;
END
$$;

RESET ROLE;

UPDATE tracker.source_venues SET venue_id = '00000000-0000-4000-8000-000000000302'
WHERE source_venue_id = '00000000-0000-4000-8000-000000000305';
UPDATE tracker.source_meetings SET meeting_id = '00000000-0000-4000-8000-000000000303', venue_id = '00000000-0000-4000-8000-000000000302', racing_code = 'THOROUGHBRED'
WHERE source_meeting_id = '00000000-0000-4000-8000-000000000306';
UPDATE tracker.source_races SET meeting_id = '00000000-0000-4000-8000-000000000303', race_id = '00000000-0000-4000-8000-000000000304'
WHERE source_race_id = '00000000-0000-4000-8000-000000000307';

INSERT INTO tracker.result_verifications (
    data_scope, race_id, source_race_id, result_snapshot_id,
    verification_status, verification_method, verified_at, evidence_note
)
VALUES
    ('TEST_SAMPLE', '00000000-0000-4000-8000-000000000304', '00000000-0000-4000-8000-000000000307', '00000000-0000-4000-8000-000000000311', 'CONFIRMED', 'MANUAL_REVIEW',
     '2026-01-01 10:06+00', 'Sample original'),
    ('TEST_SAMPLE', '00000000-0000-4000-8000-000000000304', '00000000-0000-4000-8000-000000000307', '00000000-0000-4000-8000-000000000312', 'CONFIRMED', 'MANUAL_REVIEW',
     '2026-01-01 10:11+00', 'Sample correction');

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM tracker.current_verified_results
        WHERE race_id = '00000000-0000-4000-8000-000000000304' AND result_snapshot_id = '00000000-0000-4000-8000-000000000312') THEN
        RAISE EXCEPTION 'Latest verified correction not selected';
    END IF;
END
$$;

SET LOCAL ROLE ttbb_app;
DO $$
BEGIN
    BEGIN
        INSERT INTO tracker.runner_results (
            data_scope, result_snapshot_id, source_race_id, source_runner_id, finish_status
        )
        VALUES ('TEST_SAMPLE', '00000000-0000-4000-8000-000000000312', '00000000-0000-4000-8000-000000000307', '00000000-0000-4000-8000-000000000310', 'SCRATCHED');
        RAISE EXCEPTION 'Verified result was changed';
    EXCEPTION WHEN raise_exception THEN
        IF SQLERRM <> 'A reviewed result snapshot is immutable; capture a new version' THEN
            RAISE;
        END IF;
    END;
END
$$;
RESET ROLE;

INSERT INTO tracker.result_verifications (
    data_scope, race_id, verification_status, verification_method,
    verified_at, evidence_note
)
VALUES ('TEST_SAMPLE', '00000000-0000-4000-8000-000000000304', 'DISPUTED', 'MANUAL_REVIEW',
        '2026-01-01 10:15+00', 'Sample dispute');

DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM tracker.current_verified_results WHERE race_id = '00000000-0000-4000-8000-000000000304') THEN
        RAISE EXCEPTION 'Disputed result remains verified';
    END IF;
    IF (SELECT count(*) FROM tracker.result_verifications WHERE race_id = '00000000-0000-4000-8000-000000000304') <> 3 THEN
        RAISE EXCEPTION 'Verification history lost';
    END IF;
END
$$;

ROLLBACK;
SELECT 'Result versions, dead heat and verification: OK' AS result;
