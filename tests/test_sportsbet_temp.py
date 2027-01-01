"""Synthetic page fixture, not a real Sportsbet response."""

from decimal import Decimal
import json
import unittest

from app.bookmakers.sportsbet_temp import (
    SOURCE_CODE, SOURCE_NAME, decimal_price, parse_race, extract_state,
)


URL = "https://www.sportsbet.com.au/example/race-1-12345"


def fixture():
    return {
        "entities": {"sportsbook": {
            "events": {"12345": {"raceNumber": 1, "name": "Synthetic race",
                        "startTime": {"milliseconds": 1800000000000},
                        "primaryMarketId": 100}},
            "meetings": {"20": {"eventIds": [12345], "competitionId": 30}},
            "competitions": {"30": {"name": "Synthetic venue", "classId": 4}},
            "markets": {"100": {"name": "Win/Place", "outcomeIds": [1, 2, 3]}},
            "outcomes": {
                "1": {"runnerNumber": 1, "name": "Synthetic A",
                      "active": True, "winPrice": {"num": 3, "den": 1},
                      "placePrice": {"num": 1, "den": 2}, "openPrice": 5,
                      "recentOddsFluctuations": [5, 6, 4]},
                "2": {"runnerNumber": 2, "name": "Synthetic B", "active": False,
                      "result": "V"},
                "3": {"runnerNumber": 3, "name": "Synthetic C"},
            },
        }},
    }


def html(data):
    return "<script>window.__PRELOADED_STATE__ = " + json.dumps(data) + ";</script>"


class SportsbetTempTests(unittest.TestCase):
    def test_prices_and_identity(self):
        race = parse_race(html(fixture()), URL, "GREYHOUND")
        self.assertEqual(race["source_code"], "SPORTSBET_TEMP")
        self.assertEqual(SOURCE_CODE, "SPORTSBET_TEMP")
        self.assertEqual(SOURCE_NAME, "Sportsbet_TEMP")
        self.assertEqual(race["source_event_key"], "12345")
        self.assertEqual(race["runners"][0]["win_price"], Decimal("4"))
        self.assertEqual(race["runners"][0]["place_price"], Decimal("1.5"))
        self.assertEqual(race["runners"][0]["opening_price"], Decimal("5"))
        self.assertEqual(race["runners"][0]["recent_fluctuations"], [5, 6, 4])
        self.assertTrue(race["runners"][1]["scratched"])
        self.assertIsNone(race["runners"][2]["active"])
        self.assertEqual(race["fixed_exotic_quotes"], [])

    def test_missing_row_reported(self):
        data = fixture()
        del data["entities"]["sportsbook"]["outcomes"]["3"]
        race = parse_race(html(data), URL, "GREYHOUND")
        self.assertEqual(race["missing_outcome_count"], 1)
        self.assertEqual(len(race["runners"]), 2)

    def test_bad_price(self):
        for value in (None, 0, 1, -1, "NaN", {"num": 2, "den": 0},
                      {"num": -2, "den": -1}, {}):
            self.assertIsNone(decimal_price(value))

    def test_code_conflict(self):
        with self.assertRaises(ValueError):
            parse_race(html(fixture()), URL, "HARNESS")

    def test_no_page_data(self):
        with self.assertRaises(ValueError):
            extract_state("<html>Page unavailable</html>")

    def test_wrong_host(self):
        with self.assertRaises(ValueError):
            parse_race(html(fixture()), "https://example.com/race-1-12345", "GREYHOUND")

    def test_ambiguous_meeting(self):
        data = fixture()
        data["entities"]["sportsbook"]["meetings"]["21"] = {
            "eventIds": [12345], "competitionId": 30}
        with self.assertRaises(ValueError):
            parse_race(html(data), URL, "GREYHOUND")
