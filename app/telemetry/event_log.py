"""Write safe structured events to local daily JSONL files."""

import json
import os
import re
import threading
from datetime import datetime, timezone
from pathlib import Path
from uuid import UUID, uuid4

PROJECT = Path(__file__).resolve().parents[2]
LOG_ROOT = PROJECT / "logs" / "audit"
LEVELS = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}
SCOPES = {"PRODUCTION", "TEST_REAL", "TEST_SAMPLE"}

# Only explicitly named, typed metadata is accepted. Do not pass raw
# exception messages, HTTP bodies, URLs, headers, tokens or user input.
COUNTS = {"attempt", "records", "elapsed_ms", "http_status", "queue_size"}
CODES = {"source_code", "reason_code", "exception_type", "status", "mode"}
IDENTIFIERS = {"race_id", "fetch_id", "snapshot_id", "alert_id"}


def _code(value):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,63}", value):
        raise ValueError("Audit metadata requires a static identifier.")
    return value


def safe_details(details):
    """Accept only approved metadata keys and scalar types."""
    clean = {}
    for key, value in (details or {}).items():
        if key in COUNTS:
            if type(value) is not int or value < 0:
                raise ValueError("Audit count must be a nonnegative integer.")
            clean[key] = value
        elif key in CODES:
            clean[key] = _code(value)
        elif key in IDENTIFIERS:
            try:
                clean[key] = str(UUID(str(value)))
            except (ValueError, TypeError, AttributeError):
                raise ValueError("Audit ID must be a UUID.") from None
        else:
            raise ValueError("Unapproved audit metadata key.")
    return clean


class EventLog:
    """Each process/instance writes its own durable file per UTC day."""

    def __init__(self, component, root=LOG_ROOT):
        self.component = _code(component)
        self.root = Path(root)
        self.writer_id = uuid4().hex
        self.lock = threading.Lock()

    def record(self, level, event_code, *, data_scope=None, run_id=None, details=None):
        """Save the event locally before any database write; return its UUID."""
        if level not in LEVELS:
            raise ValueError("Unknown audit level.")
        if data_scope is not None and data_scope not in SCOPES:
            raise ValueError("Unknown data scope.")
        if run_id is not None and data_scope is None:
            raise ValueError("A run ID requires a data scope.")
        timestamp = datetime.now(timezone.utc)
        event = {
            "event_id": str(uuid4()),
            "occurred_at": timestamp.isoformat(),
            "data_scope": data_scope,
            "run_id": str(UUID(str(run_id))) if run_id is not None else None,
            "level": level,
            "component": self.component,
            "event_code": _code(event_code),
            "process_id": os.getpid(),
            "details": safe_details(details),
        }
        folder = self.root / timestamp.date().isoformat()
        path = folder / f"{self.component}_{self.writer_id}.jsonl"
        line = (json.dumps(event, separators=(",", ":")) + "\n").encode("utf-8")
        with self.lock:
            folder.mkdir(parents=True, exist_ok=True)
            with path.open("ab") as log:
                log.write(line)
                log.flush()
                os.fsync(log.fileno())
        return event["event_id"]
