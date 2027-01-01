-- Run only after migration 001, as the administrator.
-- These synthetic rows and all changes are rolled back.
BEGIN;

INSERT INTO tracker.venues
    (venue_id, data_scope, venue_code, venue_name, country_code)
VALUES
    ('00000000-0000-4000-8000-000000000001', 'PRODUCTION',
     'TTBB_SCHEMA_TEST', 'Schema test venue', 'AU');

SET LOCAL ROLE ttbb_app;

INSERT INTO tracker.runs (run_id, mode, data_scope, alert_source_code)
VALUES
    ('00000000-0000-4000-8000-000000000002', 'COLLECTION', 'PRODUCTION', 'TAB'),
    ('00000000-0000-4000-8000-000000000003', 'TEST', 'TEST_REAL', 'TAB'),
    ('00000000-0000-4000-8000-000000000004', 'TEST', 'TEST_SAMPLE', 'TAB');

DO $$
BEGIN
    BEGIN
        INSERT INTO tracker.runs (mode, data_scope, alert_source_code)
        VALUES ('TEST', 'PRODUCTION', 'TAB');
        RAISE EXCEPTION 'TEST cannot use production scope: check failed';
    EXCEPTION WHEN check_violation THEN
        NULL;
    END;

    BEGIN
        UPDATE tracker.runs SET status = 'STOPPED'
        WHERE run_id = '00000000-0000-4000-8000-000000000003';
        RAISE EXCEPTION 'Ended run requires end time: check failed';
    EXCEPTION WHEN check_violation THEN
        NULL;
    END;
END
$$;

-- The same external key can occur in production, real test and sample test.
INSERT INTO tracker.source_venues (
    data_scope, source_code, racing_code, source_venue_key,
    source_venue_name, first_seen_run_id, last_seen_run_id,
    first_seen_at, last_seen_at
)
SELECT data_scope, 'TAB', 'GREYHOUND', 'TTBB_SCHEMA_TEST',
       'Schema test venue', run_id, run_id, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP
FROM tracker.runs
WHERE run_id IN (
    '00000000-0000-4000-8000-000000000002',
    '00000000-0000-4000-8000-000000000003',
    '00000000-0000-4000-8000-000000000004'
);

DO $$
BEGIN
    IF (SELECT count(*) FROM tracker.production_source_venues
        WHERE source_venue_key = 'TTBB_SCHEMA_TEST') <> 1 THEN
        RAISE EXCEPTION 'Production view includes test records';
    END IF;
    IF (SELECT count(*) FROM tracker.unmapped_source_venues
        WHERE source_venue_key = 'TTBB_SCHEMA_TEST') <> 3 THEN
        RAISE EXCEPTION 'Unmapped records were lost';
    END IF;

    BEGIN
        INSERT INTO tracker.source_venues (
            data_scope, source_code, racing_code, source_venue_key,
            source_venue_name, first_seen_run_id, last_seen_run_id,
            first_seen_at, last_seen_at
        )
        VALUES ('TEST_REAL', 'TAB', 'GREYHOUND', 'TTBB_BAD_SCOPE',
                'Invalid', '00000000-0000-4000-8000-000000000002',
                '00000000-0000-4000-8000-000000000002',
                CURRENT_TIMESTAMP, CURRENT_TIMESTAMP);
        RAISE EXCEPTION 'Cross-scope run reference allowed';
    EXCEPTION WHEN foreign_key_violation THEN
        NULL;
    END;

    BEGIN
        UPDATE tracker.source_venues
        SET venue_id = '00000000-0000-4000-8000-000000000001'
        WHERE source_venue_key = 'TTBB_SCHEMA_TEST';
        RAISE EXCEPTION 'Tracker account can approve mappings';
    EXCEPTION WHEN insufficient_privilege THEN
        NULL;
    END;
END
$$;

RESET ROLE;

DO $$
BEGIN
    BEGIN
        UPDATE tracker.source_venues
        SET venue_id = '00000000-0000-4000-8000-000000000001'
        WHERE data_scope = 'TEST_REAL'
          AND source_venue_key = 'TTBB_SCHEMA_TEST';
        RAISE EXCEPTION 'Cross-scope venue mapping allowed';
    EXCEPTION WHEN foreign_key_violation THEN
        NULL;
    END;

    UPDATE tracker.source_venues
    SET venue_id = '00000000-0000-4000-8000-000000000001'
    WHERE data_scope = 'PRODUCTION'
      AND source_venue_key = 'TTBB_SCHEMA_TEST';

    IF (SELECT count(*) FROM tracker.unmapped_source_venues
        WHERE source_venue_key = 'TTBB_SCHEMA_TEST') <> 2 THEN
        RAISE EXCEPTION 'Approved production mapping was not removed from queue';
    END IF;
END
$$;

ROLLBACK;
SELECT 'Foundation constraints and permissions: OK' AS result;
