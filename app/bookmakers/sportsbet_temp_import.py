"""Import one locally captured Sportsbet_TEMP race card into isolated TEST_REAL tables."""

import argparse
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
from uuid import uuid4

from app.bookmakers.sportsbet_temp_capture import parse_capture
from app.bookmakers.sportsbet_temp import SOURCE_CODE


SCOPE = "TEST_REAL"


class DuplicateCapture(Exception):
    """The same file has already been imported."""


def load_capture(path, race_url):
    raw = Path(path).read_bytes()
    capture = parse_capture(raw.decode("utf-8-sig"), race_url)
    capture["capture_sha256"] = sha256(raw).hexdigest()
    return capture


def store_capture(db, capture):
    """Write one atomic TEST_REAL run; caller commits or rolls back."""
    run_id, import_id = uuid4(), uuid4()
    now = datetime.now(timezone.utc)
    db.execute(
        """INSERT INTO tracker.runs (run_id, mode, data_scope, started_at)
           VALUES (%s, 'TEST', 'TEST_REAL', %s)""",
        (run_id, now),
    )
    created = db.execute(
        """INSERT INTO tracker.rendered_racecard_imports
           (import_id, run_id, source_code, racing_code, source_race_key,
            race_url, venue_name, race_number, race_name, distance_metres,
            track_condition, displayed_clock, capture_sha256)
           VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
           ON CONFLICT (source_code, capture_sha256) DO NOTHING
           RETURNING import_id""",
        (import_id, run_id, SOURCE_CODE, capture["racing_code"],
         capture["source_race_key"], capture["race_url"], capture["venue_name"],
         capture["race_number"], capture["race_name"], capture["distance_metres"],
         capture["track_condition"], capture["displayed_clock"], capture["capture_sha256"]),
    ).fetchone()
    if created is None:
        # Roll back the newly created run too, leaving no duplicate record.
        raise DuplicateCapture()

    for row in capture["rows"]:
        flucs = row["reported_fluctuations"] or [None, None]
        db.execute(
            """INSERT INTO tracker.rendered_racecard_entries
               (import_id, source_runner_key, runner_number, runner_name,
                scratched, vacant_box, reported_opening_price, reported_fluc_1,
                reported_fluc_2, win_price, place_price)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)""",
            (import_id, row["source_runner_key"], row["runner_number"],
             row["runner_name"], row["scratched"], row["vacant_box"],
             row["reported_opening_price"], flucs[0], flucs[1],
             row["win_price"], row["place_price"]),
        )
    db.execute(
        """UPDATE tracker.runs SET status='COMPLETED', ended_at=%s
           WHERE run_id=%s AND data_scope='TEST_REAL' AND status='RUNNING'""",
        (datetime.now(timezone.utc), run_id),
    )
    return import_id, run_id


def verify_capture(db, capture):
    found = db.execute(
        """SELECT i.import_id, i.run_id, i.venue_name, i.race_number,
                  i.source_race_key, i.captured_at, r.mode, r.data_scope, r.status
           FROM tracker.rendered_racecard_imports i
           JOIN tracker.runs r USING (data_scope, run_id)
           WHERE i.source_code=%s AND i.capture_sha256=%s""",
        (SOURCE_CODE, capture["capture_sha256"]),
    ).fetchone()
    if found is None or found[6:] != ("TEST", SCOPE, "COMPLETED"):
        raise RuntimeError("Expected completed TEST_REAL import")
    import_id, run_id, venue, number, event_id, captured_at = found[:6]
    if (venue, number, event_id, captured_at) != (
            capture["venue_name"], capture["race_number"], capture["source_race_key"], None):
        raise RuntimeError("Imported race identity or timestamp mismatch")
    entries = db.execute(
        """SELECT source_runner_key, runner_number, runner_name, scratched,
                  vacant_box, reported_opening_price, reported_fluc_1,
                  reported_fluc_2, win_price, place_price
           FROM tracker.rendered_racecard_entries WHERE import_id=%s
           ORDER BY runner_number""", (import_id,),
    ).fetchall()
    expected = []
    for row in capture["rows"]:
        flucs = row["reported_fluctuations"] or [None, None]
        expected.append((
            row["source_runner_key"], row["runner_number"], row["runner_name"],
            row["scratched"], row["vacant_box"], row["reported_opening_price"],
            flucs[0], flucs[1], row["win_price"], row["place_price"],
        ))
    if entries != expected:
        raise RuntimeError("Imported runner entries differ from capture")
    for view in ("production_runs", "production_race_observations",
                 "production_price_history", "production_result_snapshots"):
        if db.execute(f"SELECT count(*) FROM tracker.{view} WHERE run_id=%s",
                      (run_id,)).fetchone()[0]:
            raise RuntimeError("Import leaked into a production view")
    return import_id, run_id


def main():
    from app.database.connection import connect
    from app.telemetry.event_log import EventLog
    from app.telemetry.database_sink import sync_pending

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--html", required=True, type=Path)
    parser.add_argument("--race-url", required=True)
    args = parser.parse_args()
    log = EventLog("sportsbet_temp_import")
    try:
        log.record("INFO", "rendered_import_started", data_scope=SCOPE,
                   details={"source_code": SOURCE_CODE, "mode": "TEST"})
        capture = load_capture(args.html, args.race_url)
        duplicate = False
        try:
            with connect() as db:
                store_capture(db, capture)
                verify_capture(db, capture)
        except DuplicateCapture:
            duplicate = True
        with connect() as db:
            import_id, run_id = verify_capture(db, capture)
        log.record("INFO", "rendered_import_duplicate" if duplicate else "rendered_import_completed",
                   data_scope=SCOPE, run_id=run_id,
                   details={"source_code": SOURCE_CODE, "records": len(capture["rows"])})
    except Exception as error:
        log.record("ERROR", "rendered_import_failed", data_scope=SCOPE,
                   details={"source_code": SOURCE_CODE, "exception_type": type(error).__name__})
        print(f"Import failed: {type(error).__name__}. No live alerts sent.")
        return 1
    print(f"Source: Sportsbet_TEMP | Scope: {SCOPE}")
    print(f'Race: {capture["venue_name"]} R{capture["race_number"]} ({capture["source_race_key"]})')
    print(f"Import: {import_id}")
    print("Duplicate capture: already imported" if duplicate else "Capture: imported")
    print(f'Runner entries: {len(capture["rows"])}')
    print('Scratched/vacant entries:', sum(row["scratched"] for row in capture["rows"]))
    print("Capture time: not verified; import time recorded")
    print("Production isolation and stored prices: OK")
    try:
        print(f"Audit log sync: OK ({sync_pending()} events submitted)")
    except Exception:
        print("Audit log sync pending; local log retained.")
    print("No bookmaker requests or Discord alerts.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
