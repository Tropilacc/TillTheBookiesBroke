-- Migration 004: reported results, dividends and separate verification.
BEGIN;

DO $$
BEGIN
    IF current_database() <> 'till_the_bookies_broke' THEN
        RAISE EXCEPTION 'Wrong database';
    END IF;
    IF NOT EXISTS (SELECT 1 FROM tracker.schema_migrations WHERE version = 3) THEN
        RAISE EXCEPTION 'Apply migration 003 first';
    END IF;
END
$$;

-- Each result report is a new snapshot, even if a prior report exists.
-- source_reported_official records what the source says, not our verification.
CREATE TABLE tracker.result_snapshots (
    result_snapshot_id uuid PRIMARY KEY,
    data_scope text NOT NULL,
    run_id uuid NOT NULL,
    source_race_id uuid NOT NULL,
    observed_at timestamptz NOT NULL,
    published_at timestamptz,
    source_result_key text,
    source_reference text,
    result_status text NOT NULL CHECK (
        result_status IN ('PROVISIONAL', 'DECLARED', 'AMENDED', 'ABANDONED', 'VOID', 'UNKNOWN')
    ),
    source_result_status text,
    source_reported_official boolean,
    coverage_status text NOT NULL CHECK (coverage_status IN ('FULL', 'PARTIAL', 'UNKNOWN')),
    details jsonb NOT NULL DEFAULT '{}' CHECK (jsonb_typeof(details) = 'object'),
    UNIQUE (data_scope, result_snapshot_id, source_race_id),
    FOREIGN KEY (data_scope, run_id) REFERENCES tracker.runs (data_scope, run_id),
    FOREIGN KEY (data_scope, source_race_id)
        REFERENCES tracker.source_races (data_scope, source_race_id)
);

-- Finishing positions are deliberately not unique: dead heats are possible.
-- Missing positions and DNS, DNF, scratchings and disqualifications remain distinct.
CREATE TABLE tracker.runner_results (
    data_scope text NOT NULL,
    result_snapshot_id uuid NOT NULL,
    source_race_id uuid NOT NULL,
    source_runner_id uuid NOT NULL,
    finishing_position integer CHECK (finishing_position > 0),
    finish_status text NOT NULL CHECK (
        finish_status IN ('FINISHED', 'DID_NOT_FINISH', 'DID_NOT_START',
                          'SCRATCHED', 'DISQUALIFIED', 'UNKNOWN')
    ),
    dead_heat boolean,
    finish_time_seconds numeric CHECK (finish_time_seconds > 0 AND finish_time_seconds < 'Infinity'::numeric),
    beaten_margin_text text,
    starting_price_decimal numeric CHECK (
        starting_price_decimal >= 1 AND starting_price_decimal < 'Infinity'::numeric
    ),
    starting_price_text text,
    details jsonb NOT NULL DEFAULT '{}' CHECK (jsonb_typeof(details) = 'object'),
    PRIMARY KEY (data_scope, result_snapshot_id, source_runner_id),
    FOREIGN KEY (data_scope, result_snapshot_id, source_race_id)
        REFERENCES tracker.result_snapshots (data_scope, result_snapshot_id, source_race_id),
    FOREIGN KEY (data_scope, source_race_id, source_runner_id)
        REFERENCES tracker.source_runners (data_scope, source_race_id, source_runner_id)
);

-- A results feed may publish dividends without providing a pre-race market.
-- Keep each pool/variant and winning combination independently. These are
-- reported market dividends, not a user's actual bet settlement or fixed odds.
CREATE TABLE tracker.result_dividends (
    dividend_id uuid PRIMARY KEY,
    data_scope text NOT NULL,
    result_snapshot_id uuid NOT NULL,
    source_race_id uuid NOT NULL,
    external_dividend_key text NOT NULL CHECK (btrim(external_dividend_key) <> ''),
    market_type_code text NOT NULL REFERENCES tracker.market_types (market_type_code),
    source_market_name text NOT NULL,
    pool_or_variant text,
    combination_label text,
    dividend_status text NOT NULL CHECK (
        dividend_status IN ('DECLARED', 'REFUND', 'VOID', 'PROVISIONAL', 'UNKNOWN')
    ),
    dividend_amount numeric CHECK (dividend_amount >= 0 AND dividend_amount < 'Infinity'::numeric),
    currency_code text CHECK (currency_code ~ '^[A-Z]{3}$'),
    unit_stake numeric CHECK (unit_stake > 0 AND unit_stake < 'Infinity'::numeric),
    original_dividend text,
    details jsonb NOT NULL DEFAULT '{}' CHECK (jsonb_typeof(details) = 'object'),
    UNIQUE (data_scope, dividend_id, source_race_id),
    UNIQUE (data_scope, result_snapshot_id, external_dividend_key),
    FOREIGN KEY (data_scope, result_snapshot_id, source_race_id)
        REFERENCES tracker.result_snapshots (data_scope, result_snapshot_id, source_race_id)
);

CREATE TABLE tracker.dividend_members (
    data_scope text NOT NULL,
    dividend_id uuid NOT NULL,
    source_race_id uuid NOT NULL,
    member_position integer NOT NULL CHECK (member_position > 0),
    source_runner_id uuid NOT NULL,
    PRIMARY KEY (data_scope, dividend_id, member_position),
    UNIQUE (data_scope, dividend_id, source_runner_id),
    FOREIGN KEY (data_scope, dividend_id, source_race_id)
        REFERENCES tracker.result_dividends (data_scope, dividend_id, source_race_id),
    FOREIGN KEY (data_scope, source_race_id, source_runner_id)
        REFERENCES tracker.source_runners (data_scope, source_race_id, source_runner_id)
);

-- Verification is an independent audit stream for a mapped canonical race.
-- Only authenticated review or a separately verified official source may
-- authorize a CONFIRMED decision. No collection account can write decisions.
CREATE TABLE tracker.result_verifications (
    verification_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    data_scope text NOT NULL,
    race_id uuid NOT NULL,
    source_race_id uuid,
    result_snapshot_id uuid,
    verification_status text NOT NULL
        CHECK (verification_status IN ('CONFIRMED', 'DISPUTED', 'REVOKED')),
    verification_method text NOT NULL
        CHECK (verification_method IN ('MANUAL_REVIEW', 'OFFICIAL_SOURCE')),
    verified_at timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
    evidence_note text NOT NULL CHECK (btrim(evidence_note) <> ''),
    FOREIGN KEY (data_scope, race_id)
        REFERENCES tracker.races (data_scope, race_id),
    FOREIGN KEY (data_scope, source_race_id, race_id)
        REFERENCES tracker.source_races (data_scope, source_race_id, race_id),
    FOREIGN KEY (data_scope, result_snapshot_id, source_race_id)
        REFERENCES tracker.result_snapshots (data_scope, result_snapshot_id, source_race_id),
    CHECK ((source_race_id IS NULL) = (result_snapshot_id IS NULL)),
    CHECK (verification_status <> 'CONFIRMED' OR result_snapshot_id IS NOT NULL)
);

-- Once a snapshot has been cited in a verification, freeze its child
-- rows as well as its header. Corrections require a new snapshot.
CREATE FUNCTION tracker.freeze_reviewed_result()
RETURNS trigger
LANGUAGE plpgsql
AS $$
DECLARE
    target_snapshot uuid;
BEGIN
    IF TG_TABLE_NAME = 'dividend_members' THEN
        SELECT result_snapshot_id INTO target_snapshot
        FROM tracker.result_dividends
        WHERE data_scope = NEW.data_scope AND dividend_id = NEW.dividend_id;
    ELSE
        target_snapshot := NEW.result_snapshot_id;
    END IF;

    IF target_snapshot IS NULL THEN
        RETURN NEW;
    END IF;

    PERFORM 1 FROM tracker.result_snapshots
    WHERE data_scope = NEW.data_scope AND result_snapshot_id = target_snapshot
    FOR UPDATE;

    IF TG_TABLE_NAME <> 'result_verifications' AND EXISTS (
        SELECT 1 FROM tracker.result_verifications
        WHERE data_scope = NEW.data_scope AND result_snapshot_id = target_snapshot
    ) THEN
        RAISE EXCEPTION 'A reviewed result snapshot is immutable; capture a new version';
    END IF;
    RETURN NEW;
END
$$ SECURITY DEFINER SET search_path = pg_catalog, tracker;

REVOKE ALL ON FUNCTION tracker.freeze_reviewed_result() FROM PUBLIC;
CREATE TRIGGER freeze_result_runner_results
    BEFORE INSERT ON tracker.runner_results
    FOR EACH ROW EXECUTE FUNCTION tracker.freeze_reviewed_result();
CREATE TRIGGER freeze_result_result_dividends
    BEFORE INSERT ON tracker.result_dividends
    FOR EACH ROW EXECUTE FUNCTION tracker.freeze_reviewed_result();
CREATE TRIGGER freeze_result_dividend_members
    BEFORE INSERT ON tracker.dividend_members
    FOR EACH ROW EXECUTE FUNCTION tracker.freeze_reviewed_result();
CREATE TRIGGER freeze_result_result_verifications
    BEFORE INSERT ON tracker.result_verifications
    FOR EACH ROW EXECUTE FUNCTION tracker.freeze_reviewed_result();

CREATE INDEX result_snapshot_history ON tracker.result_snapshots
    (data_scope, source_race_id, observed_at);
CREATE INDEX runner_result_history ON tracker.runner_results
    (data_scope, source_runner_id, result_snapshot_id);
CREATE INDEX verification_history ON tracker.result_verifications
    (data_scope, race_id, verified_at DESC, verification_id DESC);

-- Use the latest verification decision, not merely the latest confirmed
-- decision. A dispute or revocation removes the result from the verified view.
CREATE VIEW tracker.current_result_verifications AS
SELECT DISTINCT ON (data_scope, race_id) *
FROM tracker.result_verifications
ORDER BY data_scope, race_id, verified_at DESC, verification_id DESC;

CREATE VIEW tracker.current_verified_results AS
SELECT * FROM tracker.current_result_verifications
WHERE verification_status = 'CONFIRMED';

CREATE VIEW tracker.production_result_snapshots AS
    SELECT * FROM tracker.result_snapshots WHERE data_scope = 'PRODUCTION';

CREATE VIEW tracker.production_runner_results AS
    SELECT * FROM tracker.runner_results WHERE data_scope = 'PRODUCTION';

CREATE VIEW tracker.production_result_dividends AS
    SELECT * FROM tracker.result_dividends WHERE data_scope = 'PRODUCTION';

CREATE VIEW tracker.production_dividend_members AS
    SELECT * FROM tracker.dividend_members WHERE data_scope = 'PRODUCTION';

CREATE VIEW tracker.production_result_verifications AS
    SELECT * FROM tracker.result_verifications WHERE data_scope = 'PRODUCTION';

CREATE VIEW tracker.production_current_verified_results AS
    SELECT * FROM tracker.current_verified_results WHERE data_scope = 'PRODUCTION';

-- Collect reports, their positions and their dividends in one transaction.
-- Corrections are new snapshots. App cannot edit/delete historical facts
-- or promote source claims to verified official results.
GRANT SELECT ON ALL TABLES IN SCHEMA tracker TO ttbb_app;
GRANT INSERT ON tracker.result_snapshots, tracker.runner_results,
    tracker.result_dividends, tracker.dividend_members TO ttbb_app;

INSERT INTO tracker.schema_migrations (version, description)
VALUES (4, 'Reported results, dividends and independent official verification');

COMMIT;
