"""Test view queries with fictional captures; no live requests or database access."""
import sqlite3
import unittest
from pathlib import Path
from unittest.mock import MagicMock
from uuid import uuid4

from app.bookmakers.sportsbet_temp_coverage import read_coverage

MIGRATION = Path(__file__).resolve().parents[1] / "app/database/migrations/009_schedule_racecard_links.sql"


class CoverageViewTests(unittest.TestCase):
    def setUp(self):
        # The two view queries use relational SQL also supported by SQLite.
        # PostgreSQL migration, grants and types are checked on the real DB.
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.executescript("""
            ATTACH DATABASE ':memory:' AS tracker;
            CREATE TABLE tracker.rendered_schedule_imports (
                import_id, data_scope, source_code, imported_at
            );
            CREATE TABLE tracker.rendered_schedule_entries (
                import_id, source_race_key, racing_code, race_number, meeting_name,
                race_url, region, meeting_path, schedule_row, title,
                status_hint, displayed_text, fixed_odds_indicator
            );
            CREATE TABLE tracker.rendered_racecard_imports (
                import_id, data_scope, source_code, source_race_key,
                racing_code, race_number, race_url, imported_at
            );
            CREATE TABLE tracker.rendered_racecard_entries (
                import_id, scratched, vacant_box, win_price, place_price
            );
        """)
        sql = MIGRATION.read_text(encoding="utf-8")
        views = sql[sql.index("CREATE VIEW"):sql.index("GRANT SELECT")]
        self.db.executescript(views)

    def schedule(self, capture, key, code="GREYHOUND", race_number=1):
        self.db.execute(
            "INSERT INTO tracker.rendered_schedule_imports VALUES (?, 'TEST_REAL', 'SPORTSBET_TEMP', '2027-01-01')",
            (capture,),
        )
        self.db.execute(
            """INSERT INTO tracker.rendered_schedule_entries VALUES
               (?, ?, ?, ?, 'Fictional', ?, 'Australia', '/fiction', 'row-1',
                'R1 Fictional', 'DISPLAYED_TIME', '17:00', 1)""",
            (capture, key, code, race_number, "https://example.invalid/race-" + key),
        )

    def racecard(self, capture, key, *, prices=False, url=None, code="GREYHOUND",
                 source="SPORTSBET_TEMP", scope="TEST_REAL", scratched=False):
        self.db.execute(
            """INSERT INTO tracker.rendered_racecard_imports VALUES
               (?, ?, ?, ?, ?, 1, ?, '2027-01-02')""",
            (capture, scope, source, key, code, url or "https://example.invalid/race-" + key),
        )
        self.db.execute(
            "INSERT INTO tracker.rendered_racecard_entries VALUES (?, ?, 0, ?, NULL)",
            (capture, scratched, 5 if prices else None),
        )

    def coverage(self):
        return self.db.execute(
            """SELECT schedule_import_id, matching_captures, captures_with_prices,
                      conflicting_captures, coverage_status
               FROM tracker.rendered_schedule_coverage ORDER BY schedule_import_id"""
        ).fetchall()

    def test_no_capture_is_retained(self):
        self.schedule("s1", "100")
        self.assertEqual(self.coverage(), [("s1", 0, 0, 0, "NO_CAPTURE")])

    def test_matching_capture_and_prices(self):
        self.schedule("s1", "100")
        self.racecard("c1", "100", prices=True)
        self.assertEqual(self.coverage(), [("s1", 1, 1, 0, "MATCHED_WITH_PRICES")])

    def test_multiple_captures_do_not_duplicate_schedule_rows(self):
        self.schedule("s1", "100")
        self.schedule("s2", "100")
        self.racecard("c1", "100", prices=True)
        self.racecard("c2", "100")
        self.assertEqual(self.coverage(), [
            ("s1", 2, 1, 0, "MATCHED_WITH_PRICES"),
            ("s2", 2, 1, 0, "MATCHED_WITH_PRICES"),
        ])
        self.assertEqual(self.db.execute(
            "SELECT count(*) FROM tracker.rendered_schedule_racecard_links"
        ).fetchone(), (4,))

    def test_no_reported_prices(self):
        self.schedule("s1", "100")
        self.racecard("c1", "100")
        self.racecard("c2", "100", prices=True, scratched=True)
        self.assertEqual(self.coverage(), [("s1", 2, 0, 0, "MATCHED_NO_PRICES")])

    def test_conflicting_identity_is_visible_even_when_other_capture_matches(self):
        self.schedule("s1", "100")
        self.racecard("c1", "100", prices=True)
        self.racecard("c2", "100", url="https://example.invalid/other", prices=True)
        self.assertEqual(self.coverage(), [("s1", 1, 1, 1, "IDENTITY_CONFLICT")])

    def test_code_mismatch_cannot_link_as_match(self):
        self.schedule("s1", "100", code="THOROUGHBRED")
        self.racecard("c1", "100", prices=True)
        self.assertEqual(self.coverage(), [("s1", 0, 0, 1, "IDENTITY_CONFLICT")])

    def test_different_provider_or_scope_cannot_match(self):
        self.schedule("s1", "100")
        self.racecard("c1", "100", source="SPORTSBET")
        self.racecard("c2", "100", scope="PRODUCTION")
        self.racecard("c3", "200")
        self.assertEqual(self.coverage(), [("s1", 0, 0, 0, "NO_CAPTURE")])


class CoverageCommandTests(unittest.TestCase):
    def test_default_uses_latest_import(self):
        db = MagicMock()
        import_id = uuid4()
        db.execute.return_value.fetchone.return_value = (import_id,)
        rows = [("GREYHOUND", "Fictional", 1, "100", "NO_CAPTURE", 0, 0, 0)]
        db.execute.return_value.fetchall.return_value = rows
        self.assertEqual(read_coverage(db), (import_id, rows))
        self.assertEqual(db.execute.call_args.args[1], (import_id,))

    def test_explicit_import_id(self):
        db = MagicMock()
        import_id = uuid4()
        db.execute.return_value.fetchall.return_value = [
            ("GREYHOUND", "Fictional", 1, "100", "NO_CAPTURE", 0, 0, 0)
        ]
        read_coverage(db, import_id)
        self.assertEqual(db.execute.call_count, 1)
        self.assertEqual(db.execute.call_args.args[1], (import_id,))

    def test_missing_schedule(self):
        db = MagicMock()
        db.execute.return_value.fetchone.return_value = None
        with self.assertRaisesRegex(ValueError, "No saved schedule"):
            read_coverage(db)


if __name__ == "__main__":
    unittest.main()
