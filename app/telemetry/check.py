"""Write one TEST_SAMPLE audit event locally and verify database replay."""

from uuid import UUID

import psycopg

from app.database.connection import DatabaseSettingsError, connect
from app.telemetry.database_sink import sync_pending
from app.telemetry.event_log import EventLog


def main() -> int:
    try:
        logger = EventLog("setup_check")
        event_id = logger.record("INFO", "audit_smoke_test", data_scope="TEST_SAMPLE")
        print("Local audit log: OK")
        submitted = sync_pending()
        with connect() as db:
            with db.cursor() as cursor:
                cursor.execute(
                    "SELECT data_scope, event_code FROM tracker.audit_events WHERE event_id = %s",
                    (UUID(event_id),),
                )
                result = cursor.fetchone()
        if result != ("TEST_SAMPLE", "audit_smoke_test"):
            print("Audit database check pending; local event is retained.")
            return 1
        print(f"Database audit log: OK ({submitted} events submitted)")
        print("Test event scope: TEST_SAMPLE")
        return 0
    except (DatabaseSettingsError, psycopg.Error, OSError, ValueError) as error:
        print(f"Audit check failed ({type(error).__name__}).")
        print("Check the database and log folder; committed local events are retained.")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
