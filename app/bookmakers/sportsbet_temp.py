"""Temporary Sportsbet page parser, adapted from GreyhoundMonitor.

Only parses supplied page content; no account access, requests, alerts or
database writes. The permanent Sportsbet source remains independent.
"""

import argparse
from decimal import Decimal, InvalidOperation
import json
from pathlib import Path
import re
from urllib.parse import urlparse

SOURCE_CODE = "SPORTSBET_TEMP"
SOURCE_NAME = "Sportsbet_TEMP"
MARKER = "window.__PRELOADED_STATE__ ="
RACING_CODES = ("GREYHOUND", "THOROUGHBRED", "HARNESS")


def extract_state(html):
    """Decode the existing page's JSON without executing JavaScript."""
    start = html.find(MARKER)
    if start < 0:
        raise ValueError("Sportsbet page data not found")
    try:
        data, _ = json.JSONDecoder().raw_decode(html[start + len(MARKER):].lstrip())
        state = data["entities"]["sportsbook"]
    except (ValueError, TypeError, KeyError) as error:
        raise ValueError("Invalid Sportsbet page data") from error
    if not isinstance(state, dict):
        raise ValueError("Invalid sportsbook data")
    return state


def event_id_from_url(url):
    parsed = urlparse(url)
    if parsed.scheme != "https" or parsed.hostname != "www.sportsbet.com.au":
        raise ValueError("Expected a Sportsbet public race URL")
    match = re.search(r"/race-\d+-(\d+)/?$", parsed.path, re.I)
    if not match:
        raise ValueError("Race URL does not contain an event ID")
    return match.group(1)


def decimal_price(value):
    """Convert source fractional odds, or preserve reported decimal odds."""
    try:
        if isinstance(value, dict):
            numerator = Decimal(str(value["num"]))
            denominator = Decimal(str(value["den"]))
            if numerator <= 0 or denominator <= 0:
                return None
            odds = numerator / denominator + 1
        else:
            odds = Decimal(str(value))
        if odds.is_finite() and odds > 1:
            return odds.quantize(Decimal("0.0001"))
    except (InvalidOperation, ZeroDivisionError, KeyError, TypeError):
        pass
    return None


def required_record(records, key, label):
    record = records.get(str(key))
    if not isinstance(record, dict):
        raise ValueError(f"Missing {label}")
    return record


def parse_race(html, race_url, racing_code):
    """Return one race with stable source keys, odds, and observed status."""
    if racing_code not in RACING_CODES:
        raise ValueError("Select a supported racing code")
    state = extract_state(html)
    event_id = event_id_from_url(race_url)
    event = required_record(state.get("events", {}), event_id, "race")
    meetings = [
        (key, value) for key, value in state.get("meetings", {}).items()
        if event_id in {str(x) for x in value.get("eventIds") or []}
    ]
    if len(meetings) != 1:
        raise ValueError("Race meeting missing or ambiguous")
    meeting_id, meeting = meetings[0]
    competition_id = meeting.get("competitionId")
    competition = required_record(state.get("competitions", {}), competition_id, "venue")
    verified_class_codes = {4: "GREYHOUND"}
    if verified_class_codes.get(competition.get("classId")) != racing_code:
        raise ValueError("Source racing class is unknown or conflicts with selected code")
    meeting_name = competition.get("name")
    start_ms = (event.get("startTime") or {}).get("milliseconds")
    race_number = event.get("raceNumber")
    if not meeting_name or not start_ms or race_number is None:
        raise ValueError("Race identity or scheduled start missing")
    market_id = event.get("primaryMarketId")
    market = required_record(state.get("markets", {}), market_id, "primary market")
    runner_rows = []
    missing_outcome_count = 0
    for outcome_id in market.get("outcomeIds") or []:
        outcome = state.get("outcomes", {}).get(str(outcome_id))
        if not outcome or outcome.get("runnerNumber") is None or not outcome.get("name"):
            missing_outcome_count += 1
            continue
        result_code = outcome.get("result")
        scratched = result_code == "V"
        # Missing active flag is unknown, not a positive report of an open runner.
        active = outcome.get("active")
        if type(active) is not bool:
            active = None
        runner_rows.append({
            "source_runner_key": str(outcome_id),
            "runner_number": int(outcome["runnerNumber"]),
            "runner_name": str(outcome["name"]).strip(),
            "active": active,
            "scratched": scratched,
            "result_code": result_code,
            "finishing_position": outcome.get("place"),
            "opening_price": decimal_price(outcome.get("openPrice")),
            "win_price": decimal_price(outcome.get("winPrice")),
            "place_price": decimal_price(outcome.get("placePrice")),
            "recent_fluctuations": outcome.get("recentOddsFluctuations") or [],
            "dividends": outcome.get("dividends") or [],
        })
    runner_rows.sort(key=lambda row: row["runner_number"])
    if len({row["runner_number"] for row in runner_rows}) != len(runner_rows):
        raise ValueError("Duplicate runner numbers")
    return {
        "source_code": SOURCE_CODE,
        "source_name": SOURCE_NAME,
        "racing_code": racing_code,
        "source_event_key": event_id,
        "source_meeting_key": str(meeting_id),
        "source_venue_key": str(competition_id),
        "meeting_name": meeting_name,
        "race_number": race_number,
        "race_name": event.get("name"),
        "scheduled_start_ms": start_ms,
        "source_event_status": event.get("status"),
        "source_market_key": str(market_id),
        "source_market_name": market.get("name"),
        "distance": event.get("distance"),
        "track_status": event.get("trackStatus"),
        "missing_outcome_count": missing_outcome_count,
        "runners": runner_rows,
        # A primary market is not evidence of a complete exotic quote set.
        "fixed_exotic_quotes": [],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--html", required=True, type=Path,
                        help="An authorised, locally saved public race page")
    parser.add_argument("--race-url", required=True)
    parser.add_argument("--racing-code", choices=RACING_CODES, required=True)
    args = parser.parse_args()
    try:
        race = parse_race(args.html.read_text(encoding="utf-8-sig"),
                          args.race_url, args.racing_code)
    except (OSError, ValueError) as error:
        print(f"Parser failed: {error}")
        return 1
    print(f"Source: {SOURCE_NAME}")
    print(f"Race: {race['meeting_name']} R{race['race_number']}")
    print(f"Runners: {len(race['runners'])}")
    print(f"Missing runner rows: {race['missing_outcome_count']}")
    print("Fixed exotic quotes: Not verified")
    print("Offline diagnostics only. No database writes or Discord alerts.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
