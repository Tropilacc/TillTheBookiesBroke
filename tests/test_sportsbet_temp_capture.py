from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock
from uuid import uuid4

from app.bookmakers.sportsbet_temp_capture import parse_capture
from app.bookmakers.sportsbet_temp_import import (
    DuplicateCapture, load_capture, store_capture, verify_capture,
)
from test_sportsbet_temp_rendered import body, card, fluc_cells, scratched_card


URL = "https://www.sportsbet.com.au/greyhound-racing/example-region/example-venue/race-1-123"
PATH = "/greyhound-racing/example-region/example-venue/race-1-123"


def full_card(href=PATH, title="400m R1 Fictional race"):
    return (
        '<h1 data-automation-id="contextual-nav-title-select-heading">Fictional Venue</h1>'
        '<span data-automation-id="racecard-track-conditions-status">Good</span>'
        '<div data-automation-id="racecard-event-selector-container">'
        f'<a aria-current="page" href="{href}">1</a></div>'
        f'<h2 data-automation-id="racecard-header-title">{title}</h2>'
        '<div data-automation-id="racecard-clock">05:00</div>'
        + body(card(extra=fluc_cells("5.00", "6.00", "4.00")) + scratched_card())
    )


class CaptureTests(unittest.TestCase):
    def test_verified_race(self):
        race = parse_capture(full_card(), URL)
        self.assertEqual(race["source_race_key"], "123")
        self.assertEqual(race["venue_name"], "Fictional Venue")
        self.assertEqual(race["race_number"], 1)
        self.assertEqual(race["distance_metres"], 400)
        self.assertEqual(race["displayed_clock"], "05:00")
        self.assertNotIn("scheduled_start_at", race)
        self.assertNotIn("source_meeting_key", race)

    def test_wrong_tab(self):
        with self.assertRaisesRegex(ValueError, "selected race"):
            parse_capture(full_card(href=PATH.replace("123", "456")), URL)

    def test_wrong_race_title(self):
        with self.assertRaisesRegex(ValueError, "Race title"):
            parse_capture(full_card(title="400m R2 Fictional race"), URL)

    def test_wrong_host(self):
        with self.assertRaises(ValueError):
            parse_capture(full_card(href="https://example.com" + PATH), URL)

    def test_incomplete_fragment(self):
        with self.assertRaisesRegex(ValueError, "Full rendered"):
            parse_capture(card(), URL)

    def test_local_digest(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "sample.html"
            path.write_text(full_card(), encoding="utf-8")
            one = load_capture(path, URL)
            two = load_capture(path, URL)
            self.assertEqual(one["capture_sha256"], two["capture_sha256"])
            self.assertEqual(len(one["capture_sha256"]), 64)


class ImportTests(unittest.TestCase):
    def setUp(self):
        self.capture = parse_capture(full_card(), URL)
        self.capture["capture_sha256"] = "a" * 64

    def test_store_uses_only_isolated_tables(self):
        db = Mock()
        db.execute.return_value.fetchone.return_value = (uuid4(),)
        store_capture(db, self.capture)
        calls = db.execute.call_args_list
        self.assertIn("'TEST_REAL'", calls[0].args[0])
        self.assertIn("rendered_racecard_imports", calls[1].args[0])
        self.assertIn("rendered_racecard_entries", calls[2].args[0])
        self.assertIn("rendered_racecard_entries", calls[3].args[0])
        self.assertTrue(calls[3].args[1][4])
        self.assertIsNone(calls[3].args[1][-1])
        self.assertIn("status='COMPLETED'", calls[4].args[0])

    def test_duplicate_no_runner_write(self):
        db = Mock()
        db.execute.return_value.fetchone.return_value = None
        with self.assertRaises(DuplicateCapture):
            store_capture(db, self.capture)
        self.assertEqual(db.execute.call_count, 2)

    def test_verification_reads_prices_and_production_isolation(self):
        import_id, run_id = uuid4(), uuid4()
        db = Mock()
        header = Mock()
        header.fetchone.return_value = (
            import_id, run_id, "Fictional Venue", 1, "123", None,
            "TEST", "TEST_REAL", "COMPLETED",
        )
        entries = Mock()
        entries.fetchall.return_value = [
            ("123", 1, "Fictional Runner", False, False,
             Decimal("5"), Decimal("6"), Decimal("4"), Decimal("5"), Decimal("2")),
            ("456", 2, "Vacant Box 2", True, True, None, None, None, None, None),
        ]
        prod = Mock()
        prod.fetchone.return_value = (0,)
        db.execute.side_effect = [header, entries, prod, prod, prod, prod]
        self.assertEqual(verify_capture(db, self.capture), (import_id, run_id))
