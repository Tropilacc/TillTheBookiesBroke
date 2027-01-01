"""Offline tests for schedule storage and verification using fictional data."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import MagicMock, patch
from uuid import uuid4

from app.bookmakers import sportsbet_temp_schedule_import as importer
from test_sportsbet_temp_schedule import meeting


def sample_capture():
    html = meeting("horse", "fiction-a", 101, fixed=True)
    html += meeting("greyhound", "fiction-b", 102, "1,2,3", "")
    html += meeting("harness", "fiction-c", 103, "CLSD", "")
    with TemporaryDirectory() as directory:
        path = Path(directory) / "schedule.html"
        path.write_text(html, encoding="utf-8")
        return importer.load_schedule(path)


class ScheduleImportTests(unittest.TestCase):
    def test_same_file_digest_and_changed_capture(self):
        html = meeting("horse", "fiction-a", 101)
        with TemporaryDirectory() as directory:
            path = Path(directory) / "schedule.html"
            path.write_text(html, encoding="utf-8")
            original = importer.load_schedule(path)
            self.assertEqual(original, importer.load_schedule(path))
            path.write_text(html.replace("17:00", "16:00"), encoding="utf-8")
            changed = importer.load_schedule(path)
        self.assertNotEqual(original.capture_sha256, changed.capture_sha256)
        self.assertEqual(original.races[0].source_race_key, changed.races[0].source_race_key)

    def test_invalid_capture_is_rejected(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "schedule.html"
            path.write_text("<html></html>", encoding="utf-8")
            with self.assertRaises(ValueError):
                importer.load_schedule(path)

    def test_store_retains_every_entry_and_test_scope(self):
        capture = sample_capture()
        db = MagicMock()
        db.execute.return_value.fetchone.return_value = (uuid4(),)
        import_id, run_id = importer.store_schedule(db, capture)
        self.assertIn("'TEST', 'TEST_REAL'", db.execute.call_args_list[0].args[0])
        self.assertEqual(db.execute.call_args_list[0].args[1][0], run_id)
        self.assertEqual(db.execute.call_args_list[1].args[1],
                         (import_id, run_id, "SPORTSBET_TEMP", capture.capture_sha256))
        cursor = db.cursor.return_value.__enter__.return_value
        sql, rows = cursor.executemany.call_args.args
        self.assertIn("tracker.rendered_schedule_entries", sql)
        self.assertEqual(rows, [(import_id, *importer.race_values(race)) for race in capture.races])
        self.assertIn("COMPLETED", db.execute.call_args_list[-1].args[0])

    def test_duplicate_never_inserts_entries(self):
        db = MagicMock()
        db.execute.return_value.fetchone.return_value = None
        with self.assertRaises(importer.DuplicateSchedule):
            importer.store_schedule(db, sample_capture())
        db.cursor.assert_not_called()
        self.assertEqual(db.execute.call_count, 2)

    def verification_db(self, capture):
        db = MagicMock()
        ids = uuid4(), uuid4()
        db.execute.return_value.fetchone.side_effect = [
            (*ids, None, "TEST", "TEST_REAL", "COMPLETED"),
            (0,), (0,), (0,), (0,),
        ]
        db.execute.return_value.fetchall.return_value = [
            importer.race_values(race) for race in reversed(capture.races)
        ]
        return db, ids

    def test_verify_all_fields_and_production_isolation(self):
        capture = sample_capture()
        db, ids = self.verification_db(capture)
        self.assertEqual(importer.verify_schedule(db, capture), ids)
        self.assertEqual(db.execute.call_count, 6)

    def test_verify_rejects_missing_race(self):
        capture = sample_capture()
        db, _ = self.verification_db(capture)
        db.execute.return_value.fetchall.return_value.pop()
        with self.assertRaisesRegex(RuntimeError, "differs"):
            importer.verify_schedule(db, capture)

    def test_verify_rejects_production_leak(self):
        capture = sample_capture()
        db, ids = self.verification_db(capture)
        db.execute.return_value.fetchone.side_effect = [
            (*ids, None, "TEST", "TEST_REAL", "COMPLETED"), (1,),
        ]
        with self.assertRaisesRegex(RuntimeError, "production"):
            importer.verify_schedule(db, capture)

    def test_duplicate_rolls_back_and_verifies_original(self):
        capture = sample_capture()
        connect = MagicMock()
        first, second = MagicMock(), MagicMock()
        connect.side_effect = [first, second]
        ids = uuid4(), uuid4()
        with patch.object(importer, "store_schedule", side_effect=importer.DuplicateSchedule), \
             patch.object(importer, "verify_schedule", return_value=ids):
            self.assertEqual(importer.import_schedule(capture, connect), (*ids, True))
        self.assertIs(first.__exit__.call_args.args[0], importer.DuplicateSchedule)
        self.assertIsNone(second.__exit__.call_args.args[0])

    def test_invalid_write_rolls_back_without_reported_success(self):
        capture = sample_capture()
        connect = MagicMock()
        with patch.object(importer, "store_schedule"), \
             patch.object(importer, "verify_schedule", side_effect=RuntimeError("bad rows")):
            with self.assertRaises(RuntimeError):
                importer.import_schedule(capture, connect)
        self.assertIs(connect.return_value.__exit__.call_args.args[0], RuntimeError)
        self.assertEqual(connect.call_count, 1)


if __name__ == "__main__":
    unittest.main()
