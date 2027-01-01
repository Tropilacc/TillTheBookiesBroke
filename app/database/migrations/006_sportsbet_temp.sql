-- Migration 006: keep the temporary Sportsbet source separate.
-- Registering a source does not enable collection or alerts.
BEGIN;

DO $$
BEGIN
    IF current_database() <> 'till_the_bookies_broke' THEN
        RAISE EXCEPTION 'Wrong database: this migration requires till_the_bookies_broke';
    END IF;
    IF NOT EXISTS (SELECT 1 FROM tracker.schema_migrations WHERE version = 5) THEN
        RAISE EXCEPTION 'Apply migration 005 first';
    END IF;
END
$$;

INSERT INTO tracker.sources (source_code, source_name, source_type)
VALUES ('SPORTSBET_TEMP', 'Sportsbet_TEMP', 'BOOKMAKER');

INSERT INTO tracker.schema_migrations (version, description)
VALUES (6, 'Separate temporary Sportsbet source registration');

COMMIT;
