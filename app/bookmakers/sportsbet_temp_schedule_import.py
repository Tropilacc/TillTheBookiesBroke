"""Store one saved Sportsbet_TEMP schedule privately as TEST_REAL.

No network requests, live markets, verified meeting IDs or Discord alerts.
"""
import argparse
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
from uuid import uuid4

from app.bookmakers.sportsbet_temp import SOURCE_CODE, SOURCE_NAME
from app.bookmakers.sportsbet_temp_schedule import RaceReference, discover_races

SCOPE = "TEST_REAL"


@dataclass(frozen=True)
class ScheduleCapture:
    capture_sha256: str
    races: tuple[RaceReference, ...]


class DuplicateSchedule(Exception):
    """This exact saved file was already imported."""


def load_schedule(path):
    raw = Path(path).read_bytes()
    races = discover_races(raw.decode("utf-8-sig"))
    return ScheduleCapture(sha256(raw).hexdigest(), tuple(races))


def race_values(race):
    """Keep the displayed fields in the same order as the SQL columns."""
    return (
        race.racing_code, race.meeting_name, race.region, race.meeting_path,
        race.schedule_row, race.race_number, race.source_race_key,
        race.race_url, race.title, race.displayed_text, race.status_hint,
        race.fixed_odds_indicator,
    )


def store_schedule(db, capture):
    """Caller commits or rolls back the entire capture and test run."""
    run_id, import_id = uuid4(), uuid4()
    db.execute(
        """INSERT INTO tracker.runs (run_id, mode, data_scope, started_at)
           VALUES (%s, 'TEST', 'TEST_REAL', %s)""",
        (run_id, datetime.now(timezone.utc)),
    )
    created = db.execute(
        """INSERT INTO tracker.rendered_schedule_imports
           (import_id, run_id, source_code, capture_sha256)
           VALUES (%s, %s, %s, %s)
           ON CONFLICT (source_code, capture_sha256) DO NOTHING
           RETURNING import_id""",
        (import_id, run_id, SOURCE_CODE, capture.capture_sha256),
    ).fetchone()
    if created is None:
        # Propagate out of the connection context to roll back the unused run.
        raise DuplicateSchedule()
    with db.cursor() as cursor:
        cursor.executemany(
            """INSERT INTO tracker.rendered_schedule_entries
               (import_id, racing_code, meeting_name, region, meeting_path,
                schedule_row, race_number, source_race_key, race_url, title,
                displayed_text, status_hint, fixed_odds_indicator)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)""",
            [(import_id, *race_values(race)) for race in capture.races],
        )
    db.execute(
        """UPDATE tracker.runs SET status='COMPLETED', ended_at=%s
           WHERE run_id=%s AND data_scope='TEST_REAL' AND status='RUNNING'""",
        (datetime.now(timezone.utc), run_id),
    )
    return import_id, run_id


def verify_schedule(db, capture):
    found = db.execute(
        """SELECT i.import_id, i.run_id, i.captured_at, r.mode, r.data_scope, r.status
           FROM tracker.rendered_schedule_imports i
           JOIN tracker.runs r USING (data_scope, run_id)
           WHERE i.source_code=%s AND i.capture_sha256=%s""",
        (SOURCE_CODE, capture.capture_sha256),
    ).fetchone()
    if found is None or found[2:] != (None, "TEST", SCOPE, "COMPLETED"):
        raise RuntimeError("Expected completed TEST_REAL schedule import")
    import_id, run_id = found[:2]
    stored = db.execute(
        """SELECT racing_code, meeting_name, region, meeting_path, schedule_row,
                  race_number, source_race_key, race_url, title, displayed_text,
                  status_hint, fixed_odds_indicator
           FROM tracker.rendered_schedule_entries WHERE import_id=%s""",
        (import_id,),
    ).fetchall()
    expected = [race_values(race) for race in capture.races]
    if sorted(stored) != sorted(expected):
        raise RuntimeError("Stored schedule differs from capture")
    for view in ("production_runs", "production_race_observations",
                 "production_price_history", "production_result_snapshots"):
        if db.execute(f"SELECT count(*) FROM tracker.{view} WHERE run_id=%s",
                      (run_id,)).fetchone()[0]:
            raise RuntimeError("Schedule leaked into a production view")
    return import_id, run_id


def import_schedule(capture, connect):
    """Atomic import; identical file bytes reuse the verified original import."""
    duplicate = False
    try:
        with connect() as db:
            store_schedule(db, capture)
            verify_schedule(db, capture)
    except DuplicateSchedule:
        duplicate = True
    with connect() as db:
        import_id, run_id = verify_schedule(db, capture)
    return import_id, run_id, duplicate


def main():
    from app.database.connection import connect
    from app.telemetry.event_log import EventLog
    from app.telemetry.database_sink import sync_pending

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--html", required=True, type=Path)
    args = parser.parse_args()
    log = EventLog("sportsbet_temp_schedule_import")
    try:
        log.record("INFO", "schedule_import_started", data_scope=SCOPE,
                   details={"source_code": SOURCE_CODE, "mode": "TEST"})
        capture = load_schedule(args.html)
        import_id, run_id, duplicate = import_schedule(capture, connect)
        log.record("INFO", "schedule_import_duplicate" if duplicate else "schedule_import_completed",
                   data_scope=SCOPE, run_id=run_id,
                   details={"source_code": SOURCE_CODE, "records": len(capture.races)})
    except Exception as error:
        log.record("ERROR", "schedule_import_failed", data_scope=SCOPE,
                   details={"source_code": SOURCE_CODE, "exception_type": type(error).__name__})
        print(f"Schedule import failed: {type(error).__name__}. No live alerts sent.")
        return 1

    print(f"Source: {SOURCE_NAME} | Scope: {SCOPE}")
    print(f"Import: {import_id}")
    print("Duplicate capture: already imported" if duplicate else "Capture: imported")
    for code, count in sorted(Counter(race.racing_code for race in capture.races).items()):
        print(f"{code}: {count} race links")
    print(f"Total race links: {len(capture.races)}")
    print(f"Schedule rows: {len({race.schedule_row for race in capture.races})}")
    print("Capture time: not verified; import time recorded")
    print("Production isolation and stored schedule: OK")
    try:
        print(f"Audit log sync: OK ({sync_pending()} events submitted)")
    except Exception:
        print("Audit log sync pending; local log retained.")
    print("No bookmaker requests or Discord alerts.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
