-- Verify price history, scope and selection integrity; all rows roll back.
BEGIN;
SET LOCAL ROLE ttbb_app;

INSERT INTO tracker.runs (run_id, mode, data_scope, alert_source_code)
VALUES ('00000000-0000-4000-8000-000000000201', 'TEST', 'TEST_SAMPLE', 'TAB');

INSERT INTO tracker.source_venues (
    source_venue_id, data_scope, source_code, racing_code, source_venue_key,
    source_venue_name, first_seen_run_id, last_seen_run_id, first_seen_at, last_seen_at
)
VALUES ('00000000-0000-4000-8000-000000000202', 'TEST_SAMPLE', 'TAB', 'GREYHOUND', 'TTBB_MARKET_TEST',
        'Sample venue', '00000000-0000-4000-8000-000000000201', '00000000-0000-4000-8000-000000000201', now(), now());

INSERT INTO tracker.source_meetings (
    source_meeting_id, data_scope, source_venue_id, external_meeting_key,
    first_seen_run_id, first_seen_at
)
VALUES ('00000000-0000-4000-8000-000000000203', 'TEST_SAMPLE', '00000000-0000-4000-8000-000000000202', 'TTBB_MARKET_TEST', '00000000-0000-4000-8000-000000000201', now());

INSERT INTO tracker.source_races (
    source_race_id, data_scope, source_meeting_id, external_race_key,
    first_seen_run_id, first_seen_at
)
VALUES ('00000000-0000-4000-8000-000000000204', 'TEST_SAMPLE', '00000000-0000-4000-8000-000000000203', 'R1', '00000000-0000-4000-8000-000000000201', now());

INSERT INTO tracker.source_runners (
    source_runner_id, data_scope, source_race_id, external_runner_key,
    first_seen_run_id, first_seen_at
)
VALUES
    ('00000000-0000-4000-8000-000000000205', 'TEST_SAMPLE', '00000000-0000-4000-8000-000000000204', '1', '00000000-0000-4000-8000-000000000201', now()),
    ('00000000-0000-4000-8000-000000000206', 'TEST_SAMPLE', '00000000-0000-4000-8000-000000000204', '2', '00000000-0000-4000-8000-000000000201', now()),
    ('00000000-0000-4000-8000-000000000207', 'TEST_SAMPLE', '00000000-0000-4000-8000-000000000204', '3', '00000000-0000-4000-8000-000000000201', now());

INSERT INTO tracker.source_markets (
    source_market_id, data_scope, source_race_id, external_market_key,
    source_market_name, market_type_code, pricing_method, first_seen_run_id, first_seen_at
)
VALUES
    ('00000000-0000-4000-8000-000000000208', 'TEST_SAMPLE', '00000000-0000-4000-8000-000000000204', 'exacta', 'Exacta', 'EXACTA', 'FIXED_ODDS', '00000000-0000-4000-8000-000000000201', now()),
    ('00000000-0000-4000-8000-000000000209', 'TEST_SAMPLE', '00000000-0000-4000-8000-000000000204', 'exacta', 'Exacta Tote', 'EXACTA', 'TOTE', '00000000-0000-4000-8000-000000000201', now());

INSERT INTO tracker.source_selections (
    source_selection_id, data_scope, source_market_id, source_race_id,
    external_selection_key, source_selection_label, first_seen_run_id, first_seen_at
)
VALUES
    ('00000000-0000-4000-8000-000000000210', 'TEST_SAMPLE', '00000000-0000-4000-8000-000000000208', '00000000-0000-4000-8000-000000000204', '1-2', '1 then 2', '00000000-0000-4000-8000-000000000201', now()),
    ('00000000-0000-4000-8000-000000000211', 'TEST_SAMPLE', '00000000-0000-4000-8000-000000000209', '00000000-0000-4000-8000-000000000204', '1-2', '1 then 2', '00000000-0000-4000-8000-000000000201', now());

INSERT INTO tracker.selection_members VALUES
    ('TEST_SAMPLE', '00000000-0000-4000-8000-000000000210', '00000000-0000-4000-8000-000000000204', 1, '00000000-0000-4000-8000-000000000205'),
    ('TEST_SAMPLE', '00000000-0000-4000-8000-000000000210', '00000000-0000-4000-8000-000000000204', 2, '00000000-0000-4000-8000-000000000206');

-- Four snapshots: price rises, falls, then stays unchanged.
INSERT INTO tracker.market_snapshots (
    snapshot_id, data_scope, run_id, source_market_id, observed_at,
    market_status, coverage_status
)
VALUES
    ('00000000-0000-4000-8000-000000000220', 'TEST_SAMPLE', '00000000-0000-4000-8000-000000000201', '00000000-0000-4000-8000-000000000208', '2026-01-01 09:00+00', 'OPEN', 'PARTIAL'),
    ('00000000-0000-4000-8000-000000000221', 'TEST_SAMPLE', '00000000-0000-4000-8000-000000000201', '00000000-0000-4000-8000-000000000208', '2026-01-01 09:01+00', 'OPEN', 'PARTIAL'),
    ('00000000-0000-4000-8000-000000000222', 'TEST_SAMPLE', '00000000-0000-4000-8000-000000000201', '00000000-0000-4000-8000-000000000208', '2026-01-01 09:02+00', 'OPEN', 'PARTIAL'),
    ('00000000-0000-4000-8000-000000000223', 'TEST_SAMPLE', '00000000-0000-4000-8000-000000000201', '00000000-0000-4000-8000-000000000208', '2026-01-01 09:03+00', 'OPEN', 'PARTIAL'),
    ('00000000-0000-4000-8000-000000000224', 'TEST_SAMPLE', '00000000-0000-4000-8000-000000000201', '00000000-0000-4000-8000-000000000209', '2026-01-01 09:04+00', 'OPEN', 'PARTIAL');

INSERT INTO tracker.price_observations (
    data_scope, snapshot_id, source_market_id, source_selection_id,
    quote_kind, quote_status, decimal_odds
)
VALUES
    ('TEST_SAMPLE', '00000000-0000-4000-8000-000000000220', '00000000-0000-4000-8000-000000000208', '00000000-0000-4000-8000-000000000210', 'FIXED_ODDS', 'AVAILABLE', 5),
    ('TEST_SAMPLE', '00000000-0000-4000-8000-000000000221', '00000000-0000-4000-8000-000000000208', '00000000-0000-4000-8000-000000000210', 'FIXED_ODDS', 'AVAILABLE', 6),
    ('TEST_SAMPLE', '00000000-0000-4000-8000-000000000222', '00000000-0000-4000-8000-000000000208', '00000000-0000-4000-8000-000000000210', 'FIXED_ODDS', 'AVAILABLE', 4),
    ('TEST_SAMPLE', '00000000-0000-4000-8000-000000000223', '00000000-0000-4000-8000-000000000208', '00000000-0000-4000-8000-000000000210', 'FIXED_ODDS', 'AVAILABLE', 4);

INSERT INTO tracker.price_observations (
    data_scope, snapshot_id, source_market_id, source_selection_id,
    quote_kind, quote_status, dividend_amount, dividend_currency, dividend_unit_stake
)
VALUES ('TEST_SAMPLE', '00000000-0000-4000-8000-000000000224', '00000000-0000-4000-8000-000000000209', '00000000-0000-4000-8000-000000000211',
        'TOTE_INDICATIVE', 'AVAILABLE', 15, 'AUD', 1);

-- A repeated member insert is safe if it matches exactly.
INSERT INTO tracker.selection_members VALUES
    ('TEST_SAMPLE', '00000000-0000-4000-8000-000000000210', '00000000-0000-4000-8000-000000000204', 1, '00000000-0000-4000-8000-000000000205')
ON CONFLICT DO NOTHING;

DO $$
BEGIN
    IF (SELECT array_agg(p.decimal_odds ORDER BY s.observed_at)
        FROM tracker.price_observations p
        JOIN tracker.market_snapshots s USING (data_scope, snapshot_id, source_market_id)
        WHERE p.source_selection_id = '00000000-0000-4000-8000-000000000210') IS DISTINCT FROM ARRAY[5,6,4,4]::numeric[] THEN
        RAISE EXCEPTION 'Price history was lost or incorrectly deduplicated';
    END IF;

    IF EXISTS (SELECT 1 FROM tracker.production_price_history
        WHERE source_selection_id = '00000000-0000-4000-8000-000000000210') THEN
        RAISE EXCEPTION 'Test quotes leaked into production';
    END IF;

    BEGIN
        INSERT INTO tracker.price_observations (
            data_scope, snapshot_id, source_market_id, source_selection_id,
            quote_kind, quote_status, decimal_odds
        )
        VALUES ('TEST_SAMPLE', '00000000-0000-4000-8000-000000000220', '00000000-0000-4000-8000-000000000208', '00000000-0000-4000-8000-000000000211',
            'FIXED_ODDS', 'AVAILABLE', 5);
        RAISE EXCEPTION 'Cross-market selection accepted';
    EXCEPTION WHEN foreign_key_violation THEN NULL;
    END;

    BEGIN
        INSERT INTO tracker.price_observations (
            data_scope, snapshot_id, source_market_id, source_selection_id,
            quote_variant, quote_kind, quote_status, decimal_odds
        )
        VALUES ('TEST_SAMPLE', '00000000-0000-4000-8000-000000000224', '00000000-0000-4000-8000-000000000209', '00000000-0000-4000-8000-000000000211',
            'BAD', 'TOTE_INDICATIVE', 'AVAILABLE', 5);
        RAISE EXCEPTION 'Tote quote accepted as decimal odds';
    EXCEPTION WHEN check_violation THEN NULL;
    END;

    BEGIN
        INSERT INTO tracker.selection_members VALUES
            ('TEST_SAMPLE', '00000000-0000-4000-8000-000000000210', '00000000-0000-4000-8000-000000000204', 3, '00000000-0000-4000-8000-000000000207');
        RAISE EXCEPTION 'Selection composition changed';
    EXCEPTION WHEN raise_exception THEN
        IF SQLERRM <> 'A priced selection cannot gain new members' THEN
            RAISE;
        END IF;
    END;

    BEGIN
        UPDATE tracker.price_observations SET decimal_odds = 99
        WHERE source_selection_id = '00000000-0000-4000-8000-000000000210';
        RAISE EXCEPTION 'Price history can be rewritten';
    EXCEPTION WHEN insufficient_privilege THEN NULL;
    END;

    BEGIN
        DELETE FROM tracker.price_observations
        WHERE source_selection_id = '00000000-0000-4000-8000-000000000210';
        RAISE EXCEPTION 'Price history can be deleted';
    EXCEPTION WHEN insufficient_privilege THEN NULL;
    END;
END
$$;

ROLLBACK;
SELECT 'Price history and selection constraints: OK' AS result;
