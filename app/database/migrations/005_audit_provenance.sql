-- Migration 005: append-only log events and source-fetch provenance.
BEGIN;

DO $$
BEGIN
    IF current_database() <> 'till_the_bookies_broke' THEN
        RAISE EXCEPTION 'Wrong database';
    END IF;
    IF NOT EXISTS (SELECT 1 FROM tracker.schema_migrations WHERE version = 4) THEN
        RAISE EXCEPTION 'Apply migration 004 first';
    END IF;
END
$$;

-- Event UUIDs are generated locally and retained during replay.
-- Controller/startup events may precede a worker run and have no run ID.
CREATE TABLE tracker.audit_events (
    event_id uuid PRIMARY KEY,
    occurred_at timestamptz NOT NULL,
    data_scope text CHECK (data_scope IN ('PRODUCTION', 'TEST_REAL', 'TEST_SAMPLE')),
    run_id uuid,
    level text NOT NULL
        CHECK (level IN ('DEBUG', 'INFO', 'WARNING', 'ERROR', 'CRITICAL')),
    component text NOT NULL,
    event_code text NOT NULL,
    process_id integer CHECK (process_id > 0),
    details jsonb NOT NULL DEFAULT '{}' CHECK (jsonb_typeof(details) = 'object'),
    FOREIGN KEY (data_scope, run_id) REFERENCES tracker.runs (data_scope, run_id),
    CHECK (run_id IS NULL OR data_scope IS NOT NULL)
);

CREATE INDEX audit_event_time ON tracker.audit_events (occurred_at);
CREATE INDEX audit_run_history ON tracker.audit_events (data_scope, run_id, occurred_at);
CREATE INDEX audit_event_code ON tracker.audit_events (event_code, occurred_at);

-- Record each authorized source request attempt, including failures.
-- endpoint_label is a static adapter label, not a URL, query or credential.
-- Never store raw HTTP headers, account content, private tokens or passwords.
CREATE TABLE tracker.source_fetches (
    fetch_id uuid PRIMARY KEY,
    data_scope text NOT NULL,
    run_id uuid NOT NULL,
    source_code text NOT NULL REFERENCES tracker.sources (source_code),
    endpoint_label text NOT NULL CHECK (btrim(endpoint_label) <> ''),
    started_at timestamptz NOT NULL,
    completed_at timestamptz NOT NULL,
    fetch_status text NOT NULL CHECK (
        fetch_status IN ('OK', 'HTTP_ERROR', 'TIMEOUT', 'RATE_LIMITED',
                         'NETWORK_ERROR', 'PARSE_ERROR', 'OTHER_ERROR')
    ),
    http_status integer CHECK (http_status BETWEEN 100 AND 599),
    response_bytes bigint CHECK (response_bytes >= 0),
    records_observed integer CHECK (records_observed >= 0),
    error_code text,
    sanitized_payload_sha256 text CHECK (sanitized_payload_sha256 ~ '^[0-9a-f]{64}$'),
    details jsonb NOT NULL DEFAULT '{}' CHECK (jsonb_typeof(details) = 'object'),
    UNIQUE (data_scope, run_id, fetch_id),
    FOREIGN KEY (data_scope, run_id) REFERENCES tracker.runs (data_scope, run_id),
    CHECK (completed_at >= started_at)
);

CREATE INDEX source_fetch_history ON tracker.source_fetches
    (data_scope, source_code, started_at);

-- Link observed facts to the fetch that provided them where available.
-- Existing and generated sample observations may lack an HTTP fetch.
ALTER TABLE tracker.meeting_observations
    ADD COLUMN fetch_id uuid,
    ADD FOREIGN KEY (data_scope, run_id, fetch_id)
        REFERENCES tracker.source_fetches (data_scope, run_id, fetch_id);

ALTER TABLE tracker.race_observations
    ADD COLUMN fetch_id uuid,
    ADD FOREIGN KEY (data_scope, run_id, fetch_id)
        REFERENCES tracker.source_fetches (data_scope, run_id, fetch_id);

ALTER TABLE tracker.runner_observations
    ADD COLUMN fetch_id uuid,
    ADD FOREIGN KEY (data_scope, run_id, fetch_id)
        REFERENCES tracker.source_fetches (data_scope, run_id, fetch_id);

ALTER TABLE tracker.market_snapshots
    ADD COLUMN fetch_id uuid,
    ADD FOREIGN KEY (data_scope, run_id, fetch_id)
        REFERENCES tracker.source_fetches (data_scope, run_id, fetch_id);

ALTER TABLE tracker.result_snapshots
    ADD COLUMN fetch_id uuid,
    ADD FOREIGN KEY (data_scope, run_id, fetch_id)
        REFERENCES tracker.source_fetches (data_scope, run_id, fetch_id);

CREATE OR REPLACE VIEW tracker.production_meeting_observations AS
    SELECT * FROM tracker.meeting_observations WHERE data_scope = 'PRODUCTION';

CREATE OR REPLACE VIEW tracker.production_race_observations AS
    SELECT * FROM tracker.race_observations WHERE data_scope = 'PRODUCTION';

CREATE OR REPLACE VIEW tracker.production_runner_observations AS
    SELECT * FROM tracker.runner_observations WHERE data_scope = 'PRODUCTION';

CREATE OR REPLACE VIEW tracker.production_market_snapshots AS
    SELECT * FROM tracker.market_snapshots WHERE data_scope = 'PRODUCTION';

CREATE OR REPLACE VIEW tracker.production_result_snapshots AS
    SELECT * FROM tracker.result_snapshots WHERE data_scope = 'PRODUCTION';

CREATE VIEW tracker.production_audit_events AS
    SELECT * FROM tracker.audit_events WHERE data_scope = 'PRODUCTION';
CREATE VIEW tracker.production_source_fetches AS
    SELECT * FROM tracker.source_fetches WHERE data_scope = 'PRODUCTION';

GRANT SELECT ON tracker.audit_events, tracker.source_fetches,
    tracker.production_audit_events, tracker.production_source_fetches TO ttbb_app;
GRANT INSERT ON tracker.audit_events, tracker.source_fetches TO ttbb_app;

INSERT INTO tracker.schema_migrations (version, description)
VALUES (5, 'Append-only audit events and provenance');

COMMIT;
