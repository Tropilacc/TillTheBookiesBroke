from collections import Counter
from unittest import TestCase
from unittest.mock import Mock
from uuid import uuid4

from app.racing.sample_data import SampleRace, SCOPE, PRICE_HISTORY, RACING_CODES


class SampleDataTests(TestCase):
    def test_each_racing_type_and_every_price_is_retained(self):
        for code in RACING_CODES:
            db = Mock()
            race = SampleRace(db, uuid4(), "TAB", code)
            race.collect()
            records = []
            for call in db.execute.call_args_list:
                sql, values = call.args
                table = sql.split("tracker.")[1].split(" ")[0]
                columns = sql.split("(", 1)[1].split(")", 1)[0].split(", ")
                fields = dict(zip(columns, values))
                self.assertEqual(fields["data_scope"], SCOPE)
                records.append((table, fields))
            counts = Counter(table for table, _ in records)
            self.assertEqual(counts["race_observations"], 3)
            self.assertEqual(counts["market_snapshots"], 5)
            self.assertEqual(counts["price_observations"], 16)
            self.assertEqual(counts["result_snapshots"], 2)
            self.assertEqual(counts["runner_results"], 8)
            self.assertEqual(
                [f["decimal_odds"] for table, f in records
                 if table == "price_observations"
                 and f["source_selection_id"] == race.runners[0][1]],
                list(PRICE_HISTORY),
            )
            for table, fields in records:
                if table == "result_snapshots":
                    self.assertFalse(fields["source_reported_official"])
