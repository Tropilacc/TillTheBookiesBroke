"""Inspect which observed schedule races have independently saved racecards.

This is an offline import diagnostic, not live market coverage.
"""
import argparse
from collections import Counter
from uuid import UUID


def read_coverage(db, import_id=None):
    if import_id is None:
        schedule = db.execute(
            """SELECT import_id FROM tracker.rendered_schedule_imports
               ORDER BY imported_at DESC, import_id DESC LIMIT 1"""
        ).fetchone()
        if schedule is None:
            raise ValueError("No saved schedule imports")
        import_id = schedule[0]
    rows = db.execute(
        """SELECT racing_code, meeting_name, race_number, source_race_key,
                  coverage_status, matching_captures, captures_with_prices,
                  conflicting_captures
           FROM tracker.rendered_schedule_coverage
           WHERE schedule_import_id=%s AND data_scope='TEST_REAL'
             AND source_code='SPORTSBET_TEMP'
           ORDER BY racing_code, meeting_name, race_number, source_race_key""",
        (import_id,),
    ).fetchall()
    if not rows:
        raise ValueError("Schedule import not found or has no entries")
    return import_id, rows


def report(import_id, rows, show_missing=False):
    print("Source: Sportsbet_TEMP | Scope: TEST_REAL")
    print(f"Schedule import: {import_id}")
    print(f"Discovered races: {len(rows)}")
    for status in ("MATCHED_WITH_PRICES", "MATCHED_NO_PRICES", "NO_CAPTURE", "IDENTITY_CONFLICT"):
        print(f"{status}: {sum(row[4] == status for row in rows)}")
    for code, count in sorted(Counter(row[0] for row in rows).items()):
        print(f"{code}: {count} race links")
    for code, venue, number, key, status, matched, priced, conflicts in rows:
        if show_missing or status != "NO_CAPTURE":
            print(f"{code} | {venue} R{number} ({key}) | {status} | "
                  f"matching captures: {matched} | with prices: {priced} | conflicts: {conflicts}")
    print("Source identity only. Capture times and market completeness are unverified.")
    print("Read-only diagnostic. No live data requests or Discord alerts.")


def main():
    from app.database.connection import connect

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--import-id", type=UUID, help="Default: latest imported schedule")
    parser.add_argument("--list", action="store_true", help="Include entries without racecards")
    args = parser.parse_args()
    try:
        with connect() as db:
            import_id, rows = read_coverage(db, args.import_id)
    except Exception as error:
        print(f"Coverage check failed: {type(error).__name__}")
        return 1
    report(import_id, rows, args.list)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
