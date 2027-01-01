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
                if not any(version == 1 for version, _ in migrations):
                    print("Database foundation migration 001 is missing.")
                    return 1
                cursor.execute("SELECT COUNT(*) FROM tracker.sources")
                sources = cursor.fetchone()[0]
                cursor.execute("SELECT COUNT(*) FROM tracker.runs")
                runs = cursor.fetchone()[0]
                cursor.execute(
                    "SELECT COUNT(*) FROM tracker.unmapped_source_venues"
                )
                unmapped = cursor.fetchone()[0]

        print("Database foundation: OK")
        print(f"Schema version: {migrations[-1][0]}")
        print(f"Registered sources: {sources} (not necessarily connected)")
        print(f"Tracker sessions: {runs}")
        print(f"Unmapped venues: {unmapped}")
        return 0
    except DatabaseSettingsError as error:
        print(f"Database settings error: {error}")
    except psycopg.Error as error:
        print(f"Schema check failed ({type(error).__name__}).")
        print("Check the connection and whether migration 001 was applied.")
    except OSError:
        print("Schema check failed: could not read the settings.")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
