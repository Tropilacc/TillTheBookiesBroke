"""Run a safe, read-only database health check."""

import psycopg

from app.database.connection import (
    DatabaseSettingsError,
    connect,
    load_settings,
)


def main() -> int:
    try:
        settings = load_settings()
        with connect(settings) as db:
            with db.cursor() as cursor:
                cursor.execute(
                    "SELECT current_database(), current_user, 1"
                )
                database, user, result = cursor.fetchone()

        if (database, user, result) != (settings.name, settings.user, 1):
            print("Database check failed: unexpected database or account.")
            return 1

        print("PostgreSQL: Connected")
        print(f"Database: {database}")
        print(f"Account: {user}")
        print("Read-only query: OK")
        return 0
    except DatabaseSettingsError as error:
        print(f"Database settings error: {error}")
    except psycopg.Error as error:
        # Avoid displaying connection strings or credentials in logs.
        print(f"Database check failed ({type(error).__name__}).")
        print("Check PostgreSQL is running and your private DB settings.")
    except OSError:
        print("Database check failed: could not read the local settings.")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
