import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import psycopg

from app.telemetry.database_sink import sync_pending
from app.telemetry.event_log import EventLog, LEVELS


class EventLogTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.root = Path(self.folder.name)
        self.log = EventLog("test_worker", self.root)

    def test_all_levels_and_test_scope_saved(self):
        identifiers = {
            self.log.record(level, "sample_event", data_scope="TEST_SAMPLE")
            for level in LEVELS
        }
        paths = list(self.root.glob("*/*.jsonl"))
        self.assertEqual(len(paths), 1)
        events = [json.loads(line) for line in paths[0].read_text().splitlines()]
        self.assertEqual({e["event_id"] for e in events}, identifiers)
        self.assertEqual({e["level"] for e in events}, LEVELS)
        self.assertTrue(all(e["data_scope"] == "TEST_SAMPLE" for e in events))

    def test_unapproved_metadata_not_written(self):
        with self.assertRaises(ValueError):
            self.log.record("INFO", "sample_event", details={"password": "private"})
        self.assertEqual(list(self.root.glob("*/*.jsonl")), [])

    @patch("app.telemetry.database_sink.connect")
    def test_failed_database_write_does_not_checkpoint(self, connect):
        event_id = self.log.record("ERROR", "database_unavailable")
        connect.side_effect = psycopg.OperationalError("connection failed")
        with self.assertRaises(psycopg.Error):
            sync_pending(self.root)
        self.assertEqual(list(self.root.glob("*/*.offset")), [])
        connect.side_effect = None
        self.assertEqual(sync_pending(self.root), 1)
        self.assertEqual(sync_pending(self.root), 0)
        call = connect.return_value.__enter__.return_value.cursor
        batch = call.return_value.__enter__.return_value.executemany.call_args.args[1]
        self.assertEqual(batch[0]["event_id"], event_id)
        self.assertEqual(len(list(self.root.glob("*/*.jsonl"))), 1)

    @patch("app.telemetry.database_sink.connect")
    def test_failed_commit_does_not_checkpoint(self, connect):
        self.log.record("INFO", "commit_example")
        connect.return_value.__exit__.side_effect = psycopg.OperationalError("commit failed")
        with self.assertRaises(psycopg.Error):
            sync_pending(self.root)
        self.assertEqual(list(self.root.glob("*/*.offset")), [])


if __name__ == "__main__":
    unittest.main()
