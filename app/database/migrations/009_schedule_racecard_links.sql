-- Migration 009: read-only links between saved schedule and racecard history.
-- These links describe source identity, never the timing or completeness of a market.
BEGIN;

DO $$
BEGIN
    IF current_database() <> 'till_the_bookies_broke' THEN
        RAISE EXCEPTION 'Wrong database';
    END IF;
    IF NOT EXISTS (SELECT 1 FROM tracker.schema_migrations WHERE version = 8) THEN
        RAISE EXCEPTION 'Apply migration 008 first';
    END IF;
END
$$;

-- Keep every candidate (including conflicting identity) visible for review.
CREATE VIEW tracker.rendered_schedule_racecard_links AS
SELECT s.import_id AS schedule_import_id, c.import_id AS racecard_import_id,
       i.data_scope, i.source_code, s.source_race_key,
       s.racing_code, s.race_number, s.meeting_name, s.race_url AS schedule_race_url,
       c.racing_code AS racecard_racing_code, c.race_number AS racecard_race_number,
       c.race_url AS racecard_race_url, i.imported_at AS schedule_imported_at,
       c.imported_at AS racecard_imported_at,
       CASE WHEN s.race_url = c.race_url AND s.racing_code = c.racing_code
                    AND s.race_number = c.race_number
            THEN 'SOURCE_ID_MATCH' ELSE 'IDENTITY_CONFLICT' END AS identity_status,
       EXISTS (
           SELECT 1 FROM tracker.rendered_racecard_entries e
           WHERE e.import_id = c.import_id
               AND NOT e.scratched AND NOT e.vacant_box
               AND (e.win_price IS NOT NULL OR e.place_price IS NOT NULL)
       ) AS has_reported_prices
FROM tracker.rendered_schedule_entries s
JOIN tracker.rendered_schedule_imports i ON i.import_id = s.import_id
JOIN tracker.rendered_racecard_imports c
  ON c.source_code = i.source_code AND c.data_scope = i.data_scope
 AND c.source_race_key = s.source_race_key;

-- One row per observed race in each saved schedule (not a canonical race).
CREATE VIEW tracker.rendered_schedule_coverage AS
SELECT s.import_id AS schedule_import_id, i.data_scope, i.source_code,
       i.imported_at AS schedule_imported_at, s.racing_code, s.meeting_name,
       s.region, s.meeting_path, s.schedule_row, s.race_number, s.source_race_key,
       s.race_url, s.title, s.status_hint, s.displayed_text,
       s.fixed_odds_indicator,
       COALESCE(l.matching_captures, 0) AS matching_captures,
       COALESCE(l.captures_with_prices, 0) AS captures_with_prices,
       COALESCE(l.conflicting_captures, 0) AS conflicting_captures,
       CASE WHEN COALESCE(l.conflicting_captures, 0) > 0 THEN 'IDENTITY_CONFLICT'
            WHEN COALESCE(l.captures_with_prices, 0) > 0 THEN 'MATCHED_WITH_PRICES'
            WHEN COALESCE(l.matching_captures, 0) > 0 THEN 'MATCHED_NO_PRICES'
            ELSE 'NO_CAPTURE' END AS coverage_status
FROM tracker.rendered_schedule_entries s
JOIN tracker.rendered_schedule_imports i ON i.import_id = s.import_id
LEFT JOIN (
    SELECT schedule_import_id, source_race_key,
           count(*) FILTER (WHERE identity_status = 'SOURCE_ID_MATCH') AS matching_captures,
           count(*) FILTER (WHERE identity_status = 'SOURCE_ID_MATCH' AND has_reported_prices)
               AS captures_with_prices,
           count(*) FILTER (WHERE identity_status = 'IDENTITY_CONFLICT') AS conflicting_captures
    FROM tracker.rendered_schedule_racecard_links
    GROUP BY schedule_import_id, source_race_key
) l ON l.schedule_import_id = s.import_id AND l.source_race_key = s.source_race_key;

GRANT SELECT ON tracker.rendered_schedule_racecard_links,
    tracker.rendered_schedule_coverage TO ttbb_app;

INSERT INTO tracker.schema_migrations (version, description)
VALUES (9, 'Read-only TEST_REAL schedule and racecard identity links');

COMMIT;
