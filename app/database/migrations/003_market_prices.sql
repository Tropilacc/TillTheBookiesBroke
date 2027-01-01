-- Migration 003: source markets, selections and immutable price snapshots.
BEGIN;

DO $$
BEGIN
    IF current_database() <> 'till_the_bookies_broke' THEN
        RAISE EXCEPTION 'Wrong database';
    END IF;
    IF NOT EXISTS (SELECT 1 FROM tracker.schema_migrations WHERE version = 2) THEN
        RAISE EXCEPTION 'Apply migration 002 first';
    END IF;
END
$$;

-- Extend this registry as new market types are verified. OTHER preserves
-- unfamiliar markets without guessing their meaning.
CREATE TABLE tracker.market_types (
    market_type_code text PRIMARY KEY,
    market_type_name text NOT NULL,
    member_count integer CHECK (member_count > 0),
    member_order text NOT NULL
        CHECK (member_order IN ('SINGLE', 'ORDERED', 'UNORDERED', 'UNKNOWN'))
);

INSERT INTO tracker.market_types VALUES
    ('WIN', 'Win', 1, 'SINGLE'),
    ('PLACE', 'Place', 1, 'SINGLE'),
    ('EXACTA', 'Exacta', 2, 'ORDERED'),
    ('QUINELLA', 'Quinella', 2, 'UNORDERED'),
    ('TRIFECTA', 'Trifecta', 3, 'ORDERED'),
    ('FIRST_FOUR', 'First Four', 4, 'ORDERED'),
    ('OTHER', 'Other or unclassified', NULL, 'UNKNOWN');

-- One market belongs to one source race. Preserve the provider label
-- alongside the normalized type. Fixed and tote offers stay separate.
CREATE TABLE tracker.source_markets (
    source_market_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    data_scope text NOT NULL,
    source_race_id uuid NOT NULL,
    external_market_key text NOT NULL CHECK (btrim(external_market_key) <> ''),
    source_market_name text NOT NULL CHECK (btrim(source_market_name) <> ''),
    market_type_code text NOT NULL REFERENCES tracker.market_types (market_type_code),
    pricing_method text NOT NULL
        CHECK (pricing_method IN ('FIXED_ODDS', 'TOTE', 'OTHER', 'UNKNOWN')),
    first_seen_run_id uuid NOT NULL,
    first_seen_at timestamptz NOT NULL,
    UNIQUE (data_scope, source_market_id),
    UNIQUE (data_scope, source_market_id, source_race_id),
    UNIQUE (data_scope, source_race_id, external_market_key, pricing_method),
    FOREIGN KEY (data_scope, source_race_id)
        REFERENCES tracker.source_races (data_scope, source_race_id),
    FOREIGN KEY (data_scope, first_seen_run_id)
        REFERENCES tracker.runs (data_scope, run_id)
);

-- Selections are versioned by their stable keys. A changed composition
-- requires a new key. Unknown or non-runner selections can still be stored.
CREATE TABLE tracker.source_selections (
    source_selection_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    data_scope text NOT NULL,
    source_market_id uuid NOT NULL,
    source_race_id uuid NOT NULL,
    external_selection_key text NOT NULL CHECK (btrim(external_selection_key) <> ''),
    source_selection_label text NOT NULL CHECK (btrim(source_selection_label) <> ''),
    first_seen_run_id uuid NOT NULL,
    first_seen_at timestamptz NOT NULL,
    UNIQUE (data_scope, source_selection_id, source_race_id),
    UNIQUE (data_scope, source_selection_id, source_market_id),
    UNIQUE (data_scope, source_market_id, external_selection_key),
    FOREIGN KEY (data_scope, source_market_id, source_race_id)
        REFERENCES tracker.source_markets (data_scope, source_market_id, source_race_id),
    FOREIGN KEY (data_scope, first_seen_run_id)
        REFERENCES tracker.runs (data_scope, run_id)
);

ALTER TABLE tracker.source_runners
    ADD CONSTRAINT source_runner_race_identity
    UNIQUE (data_scope, source_race_id, source_runner_id);

-- For ordered exotics, member_position is the expected finish order.
-- For unordered combinations, it is just a stable storage order.
CREATE TABLE tracker.selection_members (
    data_scope text NOT NULL,
    source_selection_id uuid NOT NULL,
    source_race_id uuid NOT NULL,
    member_position integer NOT NULL CHECK (member_position > 0),
    source_runner_id uuid NOT NULL,
    PRIMARY KEY (data_scope, source_selection_id, member_position),
    UNIQUE (data_scope, source_selection_id, source_runner_id),
    FOREIGN KEY (data_scope, source_selection_id, source_race_id)
        REFERENCES tracker.source_selections (data_scope, source_selection_id, source_race_id),
    FOREIGN KEY (data_scope, source_race_id, source_runner_id)
        REFERENCES tracker.source_runners (data_scope, source_race_id, source_runner_id)
);

-- One captured market snapshot per observation/poll, including unavailable
-- and empty markets. FULL means the adapter reports complete coverage;
-- it is NOT proof that every theoretical combination has executable odds.
CREATE TABLE tracker.market_snapshots (
    snapshot_id uuid PRIMARY KEY,
    data_scope text NOT NULL,
    run_id uuid NOT NULL,
    source_market_id uuid NOT NULL,
    observed_at timestamptz NOT NULL,
    source_updated_at timestamptz,
    market_status text NOT NULL
        CHECK (market_status IN ('OPEN', 'SUSPENDED', 'CLOSED', 'UNKNOWN')),
    source_market_status text,
    coverage_status text NOT NULL CHECK (coverage_status IN ('FULL', 'PARTIAL', 'UNKNOWN')),
    source_snapshot_key text,
    details jsonb NOT NULL DEFAULT '{}' CHECK (jsonb_typeof(details) = 'object'),
    UNIQUE (data_scope, snapshot_id, source_market_id),
    FOREIGN KEY (data_scope, run_id) REFERENCES tracker.runs (data_scope, run_id),
    FOREIGN KEY (data_scope, source_market_id)
        REFERENCES tracker.source_markets (data_scope, source_market_id)
);

-- Keep every quoted price from every snapshot, even when unchanged.
-- Decimal odds are dimensionless; tote dividends are monetary amounts
-- with a separately recorded unit stake and currency when known.
CREATE TABLE tracker.price_observations (
    data_scope text NOT NULL,
    snapshot_id uuid NOT NULL,
    source_market_id uuid NOT NULL,
    source_selection_id uuid NOT NULL,
    quote_variant text NOT NULL DEFAULT 'STANDARD' CHECK (btrim(quote_variant) <> ''),
    quote_kind text NOT NULL
        CHECK (quote_kind IN ('FIXED_ODDS', 'TOTE_INDICATIVE', 'TOTE_FINAL', 'OTHER', 'UNKNOWN')),
    quote_status text NOT NULL
        CHECK (quote_status IN ('AVAILABLE', 'UNAVAILABLE', 'SUSPENDED', 'CLOSED', 'UNKNOWN')),
    decimal_odds numeric CHECK (decimal_odds >= 1 AND decimal_odds < 'Infinity'::numeric),
    dividend_amount numeric CHECK (dividend_amount > 0 AND dividend_amount < 'Infinity'::numeric),
    dividend_currency text CHECK (dividend_currency ~ '^[A-Z]{3}$'),
    dividend_unit_stake numeric CHECK (dividend_unit_stake > 0 AND dividend_unit_stake < 'Infinity'::numeric),
    source_quote_updated_at timestamptz,
    original_quote text,
    details jsonb NOT NULL DEFAULT '{}' CHECK (jsonb_typeof(details) = 'object'),
    PRIMARY KEY (data_scope, snapshot_id, source_selection_id, quote_variant),
    FOREIGN KEY (data_scope, snapshot_id, source_market_id)
        REFERENCES tracker.market_snapshots (data_scope, snapshot_id, source_market_id),
    FOREIGN KEY (data_scope, source_selection_id, source_market_id)
        REFERENCES tracker.source_selections (data_scope, source_selection_id, source_market_id),
    CHECK (quote_kind = 'FIXED_ODDS' OR decimal_odds IS NULL),
    CHECK (
        quote_kind IN ('TOTE_INDICATIVE', 'TOTE_FINAL')
        OR (dividend_amount IS NULL AND dividend_currency IS NULL AND dividend_unit_stake IS NULL)
    )
);

-- Prevent retroactively changing the composition of a priced selection.
-- The parent row lock serializes membership and price inserts for that
-- selection. Write all known members before the first price in a transaction.
CREATE FUNCTION tracker.freeze_priced_selection_members()
RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
    -- SELECT FOR UPDATE requires UPDATE rights; use a dedicated trigger
    -- function owned by the administrator with a fixed safe search path.
    PERFORM 1 FROM tracker.source_selections
    WHERE data_scope = NEW.data_scope
      AND source_selection_id = NEW.source_selection_id
    FOR UPDATE;
    IF TG_TABLE_NAME = 'selection_members' THEN
        -- Permit an identical retry with INSERT ON CONFLICT DO NOTHING.
        IF EXISTS (
            SELECT 1 FROM tracker.selection_members
            WHERE data_scope = NEW.data_scope
              AND source_selection_id = NEW.source_selection_id
              AND source_race_id = NEW.source_race_id
              AND member_position = NEW.member_position
              AND source_runner_id = NEW.source_runner_id
        ) THEN
            RETURN NEW;
        END IF;
        IF EXISTS (
            SELECT 1 FROM tracker.price_observations
            WHERE data_scope = NEW.data_scope
              AND source_selection_id = NEW.source_selection_id
        ) THEN
            RAISE EXCEPTION 'A priced selection cannot gain new members';
        END IF;
    END IF;
    RETURN NEW;
END
$$ SECURITY DEFINER SET search_path = pg_catalog, tracker;

REVOKE ALL ON FUNCTION tracker.freeze_priced_selection_members() FROM PUBLIC;
CREATE TRIGGER freeze_selection_members
    BEFORE INSERT ON tracker.selection_members
    FOR EACH ROW EXECUTE FUNCTION tracker.freeze_priced_selection_members();
CREATE TRIGGER lock_priced_selection
    BEFORE INSERT ON tracker.price_observations
    FOR EACH ROW EXECUTE FUNCTION tracker.freeze_priced_selection_members();

CREATE INDEX market_snapshot_history ON tracker.market_snapshots
    (data_scope, source_market_id, observed_at);
CREATE INDEX selection_price_history ON tracker.price_observations
    (data_scope, source_selection_id, snapshot_id);

CREATE VIEW tracker.production_source_markets AS
    SELECT * FROM tracker.source_markets WHERE data_scope = 'PRODUCTION';

CREATE VIEW tracker.production_source_selections AS
    SELECT * FROM tracker.source_selections WHERE data_scope = 'PRODUCTION';

CREATE VIEW tracker.production_selection_members AS
    SELECT * FROM tracker.selection_members WHERE data_scope = 'PRODUCTION';

CREATE VIEW tracker.production_market_snapshots AS
    SELECT * FROM tracker.market_snapshots WHERE data_scope = 'PRODUCTION';

CREATE VIEW tracker.production_price_observations AS
    SELECT * FROM tracker.price_observations WHERE data_scope = 'PRODUCTION';

-- Accessible production history with source, market and selection labels.
CREATE VIEW tracker.production_price_history AS
SELECT p.*, s.run_id, s.observed_at, s.source_updated_at,
       s.market_status, s.coverage_status, m.source_race_id,
       m.market_type_code, m.pricing_method, m.source_market_name,
       sel.source_selection_label, v.source_code
FROM tracker.price_observations p
JOIN tracker.market_snapshots s
  ON (p.data_scope, p.snapshot_id, p.source_market_id) =
     (s.data_scope, s.snapshot_id, s.source_market_id)
JOIN tracker.source_markets m
  ON (p.data_scope, p.source_market_id) =
     (m.data_scope, m.source_market_id)
JOIN tracker.source_selections sel
  ON (p.data_scope, p.source_selection_id) =
     (sel.data_scope, sel.source_selection_id)
JOIN tracker.source_races r
  ON (m.data_scope, m.source_race_id) = (r.data_scope, r.source_race_id)
JOIN tracker.source_meetings sm
  ON (r.data_scope, r.source_meeting_id) =
     (sm.data_scope, sm.source_meeting_id)
JOIN tracker.source_venues v
  ON (sm.data_scope, sm.source_venue_id) = (v.data_scope, v.source_venue_id)
WHERE p.data_scope = 'PRODUCTION';

GRANT SELECT ON ALL TABLES IN SCHEMA tracker TO ttbb_app;
GRANT INSERT ON tracker.source_markets, tracker.source_selections,
    tracker.selection_members, tracker.market_snapshots,
    tracker.price_observations TO ttbb_app;

INSERT INTO tracker.schema_migrations (version, description)
VALUES (3, 'Source markets, selections and append-only price snapshots');

COMMIT;
