"""End-to-end sample collection. No real bookmaker or Discord calls."""

import argparse
from uuid import uuid4

from app.database.connection import connect
from app.racing.sample_data import BOOKMAKERS, RACING_CODES, SCOPE, SampleRace, insert, now
from app.telemetry.database_sink import sync_pending
from app.telemetry.event_log import EventLog


def finish_run(db, run_id, status):
    db.execute(
        """UPDATE tracker.runs SET status=%s, ended_at=%s
        WHERE run_id=%s AND data_scope='TEST_SAMPLE' AND status='RUNNING'""",
        (status, now(), run_id),
    )


def collect_sample(bookmaker):
    """Commit a test session and fictional data, then finish the session."""
    if bookmaker not in BOOKMAKERS:
        raise ValueError("Select a supported sample bookmaker.")
    run_id = uuid4()
    log = EventLog("sample_collector")
    with connect() as db:
        insert(db, "runs", run_id=run_id, mode="TEST", data_scope=SCOPE,
               alert_source_code=bookmaker, started_at=now())

    try:
        log.record("INFO", "sample_run_started", data_scope=SCOPE, run_id=run_id,
                   details={"source_code": bookmaker, "mode": "TEST"})
        with connect() as db:
            for code in RACING_CODES:
                SampleRace(db, run_id, bookmaker, code).collect()
            finish_run(db, run_id, "COMPLETED")
    except (Exception, KeyboardInterrupt) as error:
        status = "STOPPED" if isinstance(error, KeyboardInterrupt) else "FAILED"
        try:
            with connect() as db:
                finish_run(db, run_id, status)
        except Exception:
            log.record("ERROR", "sample_run_status_write_failed", data_scope=SCOPE,
                       run_id=run_id)
        log.record("ERROR", "sample_run_interrupted", data_scope=SCOPE, run_id=run_id,
                   details={"status": status})
        raise

    log.record("INFO", "sample_run_completed", data_scope=SCOPE, run_id=run_id,
               details={"records": len(RACING_CODES), "status": "COMPLETED"})
    return run_id


def verify_sample(run_id):
    """Count only this test run; verify its rows are excluded from production."""
    with connect() as db:
        run = db.execute(
            "SELECT mode, data_scope, status FROM tracker.runs WHERE run_id=%s",
            (run_id,),
        ).fetchone()
        if run != ("TEST", SCOPE, "COMPLETED"):
            raise RuntimeError("Sample run did not complete.")

        counts = {}
        for table, label, expected in (
            ("race_observations", "Race observations", 9),
            ("runner_observations", "Runner observations", 12),
            ("market_snapshots", "Market snapshots", 15),
            ("result_snapshots", "Result snapshots", 6),
        ):
            count = db.execute(
                f"SELECT count(*) FROM tracker.{table} WHERE run_id=%s AND data_scope=%s",
                (run_id, SCOPE),
            ).fetchone()[0]
            if count != expected:
                raise RuntimeError(f"Unexpected sample count: {label}")
            counts[label] = count

        price_count = db.execute(
            """SELECT count(*) FROM tracker.price_observations p
            JOIN tracker.market_snapshots s USING (data_scope, snapshot_id, source_market_id)
            WHERE s.run_id=%s AND s.data_scope=%s""", (run_id, SCOPE),
        ).fetchone()[0]
        if price_count != 48:
            raise RuntimeError("Unexpected sample price count.")
        counts["Price observations"] = price_count
        histories = db.execute(
            """SELECT array_agg(p.decimal_odds ORDER BY s.source_updated_at)
            FROM tracker.price_observations p
            JOIN tracker.market_snapshots s USING (data_scope, snapshot_id, source_market_id)
            JOIN tracker.source_selections sel USING (data_scope, source_selection_id, source_market_id)
            WHERE s.run_id=%s AND s.data_scope=%s
              AND sel.external_selection_key='SAMPLE_WIN_1'
            GROUP BY p.source_selection_id""", (run_id, SCOPE),
        ).fetchall()
        if len(histories) != 3 or any(row[0] != [5, 6, 4, 4] for row in histories):
            raise RuntimeError("Sample price history did not preserve every observation.")
        for view in ("production_runs", "production_race_observations",
                     "production_price_history", "production_result_snapshots"):
            if db.execute(f"SELECT count(*) FROM tracker.{view} WHERE run_id=%s",
                          (run_id,)).fetchone()[0]:
                raise RuntimeError("Sample data leaked into a production view.")
    return counts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bookmaker", choices=BOOKMAKERS, default="TAB")
    args = parser.parse_args()
    try:
        run_id = collect_sample(args.bookmaker)
        counts = verify_sample(run_id)
    except KeyboardInterrupt:
        print("Sample stopped.")
        return 130
    except Exception as error:
        print(f"Sample collection failed: {type(error).__name__}. No live alerts sent.")
        return 1
    print(f"Sample session: {run_id}")
    print("Scope: TEST_SAMPLE (fictional data only)")
    print(f"Simulated bookmaker: {args.bookmaker}")
    print("Racing types: GREYHOUND, THOROUGHBRED, HARNESS")
    for label, count in counts.items():
        print(f"{label}: {count}")
    print("Price history: 5.00 -> 6.00 -> 4.00 -> 4.00 (all three races)")
    print("Production isolation: OK")
    try:
        submitted = sync_pending()
        print(f"Audit log sync: OK ({submitted} events submitted)")
    except Exception:
        print("Audit log sync pending; local logs retained.")
    print("No live bookmaker requests or Discord alerts.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
