-- Test local event replay semantics and append-only permissions. Roll back.
BEGIN;
SET LOCAL ROLE ttbb_app;

INSERT INTO tracker.audit_events (
    event_id, occurred_at, data_scope, level, component, event_code, process_id
) VALUES ('00000000-0000-4000-8000-000000000401', now(), 'TEST_SAMPLE',
          'DEBUG', 'test_worker', 'audit_example', 123);

INSERT INTO tracker.audit_events (
    event_id, occurred_at, data_scope, level, component, event_code, process_id
) VALUES ('00000000-0000-4000-8000-000000000401', now(), 'TEST_SAMPLE',
          'DEBUG', 'test_worker', 'audit_example', 123)
ON CONFLICT (event_id) DO NOTHING;

DO $$
BEGIN
    IF (SELECT count(*) FROM tracker.audit_events
        WHERE event_id = '00000000-0000-4000-8000-000000000401') <> 1 THEN
        RAISE EXCEPTION 'Audit replay duplicated an event';
    END IF;
    IF EXISTS (SELECT 1 FROM tracker.production_audit_events
        WHERE event_id = '00000000-0000-4000-8000-000000000401') THEN
        RAISE EXCEPTION 'Test log leaked into production';
    END IF;
    BEGIN
        DELETE FROM tracker.audit_events
        WHERE event_id = '00000000-0000-4000-8000-000000000401';
        RAISE EXCEPTION 'Tracker can delete log history';
    EXCEPTION WHEN insufficient_privilege THEN NULL;
    END;
END
$$;

ROLLBACK;
SELECT 'Audit replay and permissions: OK' AS result;
