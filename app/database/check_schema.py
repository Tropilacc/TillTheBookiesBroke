"""Verify the database foundation through the restricted tracker account."""

import psycopg

from app.database.connection import DatabaseSettingsError, connect


def main() -> int:
    try:
        with connect() as db:
            with db.cursor() as cursor:
                cursor.execute(
                    "SELECT version, description "
                    "FROM tracker.schema_migrations ORDER BY version"
                )
                migrations = cursor.fetchall()
                if not {1, 2, 3, 4, 5, 6, 7, 8, 9}.issubset({version for version, _ in migrations}):
                    print("Database migrations 001 through 009 are required.")
                    return 1
                cursor.execute(
                    "SELECT source_code, source_name FROM tracker.sources "
                    "WHERE source_code IN ('SPORTSBET', 'SPORTSBET_TEMP')"
                )
                if dict(cursor.fetchall()) != {"SPORTSBET": "Sportsbet", "SPORTSBET_TEMP": "Sportsbet_TEMP"}:
                    print("Sportsbet source registrations are missing or incorrect.")
                    return 1
                cursor.execute("SELECT COUNT(*) FROM tracker.sources")
                sources = cursor.fetchone()[0]
                cursor.execute("SELECT COUNT(*) FROM tracker.runs")
                runs = cursor.fetchone()[0]
                cursor.execute(
                    "SELECT COUNT(*) FROM tracker.unmapped_source_venues"
                )
                unmapped = cursor.fetchone()[0]
                cursor.execute("SELECT COUNT(*) FROM tracker.source_races")
                races = cursor.fetchone()[0]
                cursor.execute("SELECT COUNT(*) FROM tracker.race_observations")
                race_observations = cursor.fetchone()[0]
                cursor.execute("SELECT COUNT(*) FROM tracker.market_snapshots")
                snapshots = cursor.fetchone()[0]
                cursor.execute("SELECT COUNT(*) FROM tracker.price_observations")
                prices = cursor.fetchone()[0]
                cursor.execute("SELECT COUNT(*) FROM tracker.result_snapshots")
                results = cursor.fetchone()[0]
                cursor.execute("SELECT COUNT(*) FROM tracker.current_verified_results")
                verified = cursor.fetchone()[0]
                cursor.execute("SELECT COUNT(*) FROM tracker.audit_events")
                audit = cursor.fetchone()[0]
                cursor.execute("SELECT COUNT(*) FROM tracker.source_fetches")
                fetches = cursor.fetchone()[0]
                cursor.execute("SELECT COUNT(*) FROM tracker.rendered_racecard_imports")
                imports = cursor.fetchone()[0]
                cursor.execute("SELECT COUNT(*) FROM tracker.rendered_racecard_entries")
                imported_entries = cursor.fetchone()[0]
                cursor.execute("SELECT COUNT(*) FROM tracker.rendered_schedule_imports")
                schedules = cursor.fetchone()[0]
                cursor.execute("SELECT COUNT(*) FROM tracker.rendered_schedule_entries")
                schedule_entries = cursor.fetchone()[0]
                cursor.execute("SELECT COUNT(*) FROM tracker.rendered_schedule_coverage")
                coverage_entries = cursor.fetchone()[0]
                if coverage_entries != schedule_entries:
                    print("Schedule coverage row count mismatch.")
                    return 1

        print("Database foundation: OK")
        print(f"Schema version: {migrations[-1][0]}")
        print(f"Registered sources: {sources} (not necessarily connected)")
        print("Independent bookmaker sources: Sportsbet, Sportsbet_TEMP")
        print(f"Tracker sessions: {runs}")
        print(f"Unmapped venues: {unmapped}")
        print(f"Source races: {races}")
        print(f"Race observations: {race_observations}")
        print(f"Market snapshots: {snapshots}")
        print(f"Price observations: {prices}")
        print(f"Result snapshots: {results}")
        print(f"Currently verified results: {verified}")
        print(f"Audit events: {audit}")
        print(f"Source fetches: {fetches}")
        print(f"Rendered TEST_REAL imports: {imports}")
        print(f"Rendered imported entries: {imported_entries}")
        print(f"Rendered TEST_REAL schedules: {schedules}")
        print(f"Rendered schedule entries: {schedule_entries}")
        print(f"Schedule coverage entries: {coverage_entries}")
        return 0
    except DatabaseSettingsError as error:
        print(f"Database settings error: {error}")
    except psycopg.Error as error:
        print(f"Schema check failed ({type(error).__name__}).")
        print("Check the connection and whether migrations 001 through 009 were applied.")
    except OSError:
        print("Schema check failed: could not read the settings.")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

