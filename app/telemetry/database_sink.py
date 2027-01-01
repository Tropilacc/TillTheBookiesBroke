"""Replay local log files into PostgreSQL without losing events on outage."""

import json
import os
from pathlib import Path
from uuid import uuid4

from psycopg.types.json import Jsonb

from app.database.connection import connect
from app.telemetry.event_log import LOG_ROOT, safe_details

INSERT_EVENT = """
    INSERT INTO tracker.audit_events (
        event_id, occurred_at, data_scope, run_id, level, component,
        event_code, process_id, details
    ) VALUES (
        %(event_id)s, %(occurred_at)s, %(data_scope)s, %(run_id)s,
        %(level)s, %(component)s, %(event_code)s, %(process_id)s, %(details)s
    )
    ON CONFLICT (event_id) DO NOTHING
"""


def _read_batch(path, offset, limit):
    events = []
    with path.open("rb") as log:
        if offset > path.stat().st_size:
            raise ValueError("Audit file was truncated; review before replay.")
        log.seek(offset)
        end = offset
        for _ in range(limit):
            line = log.readline()
            if not line.endswith(b"\n"):
                break  # The writer may still be appending the final line.
            event = json.loads(line)
            event["details"] = Jsonb(safe_details(event["details"]))
            events.append(event)
            end = log.tell()
    return events, end


def _write_offset(checkpoint, offset):
    temporary = checkpoint.with_name(f"{checkpoint.name}.{uuid4().hex}.tmp")
    try:
        with temporary.open("w", encoding="ascii") as marker:
            marker.write(str(offset))
            marker.flush()
            os.fsync(marker.fileno())
        temporary.replace(checkpoint)
    finally:
        temporary.unlink(missing_ok=True)


def sync_pending(root=LOG_ROOT, *, batch_size=200):
    """Replay one batch per file; advance offsets only after DB commit.

    Call from one designated sync worker periodically. On database errors,
    the caller can try later. Local files are never deleted by this function.
    """
    if type(batch_size) is not int or batch_size <= 0:
        raise ValueError("Batch size must be positive.")
    submitted = 0
    for path in sorted(Path(root).glob("*/*.jsonl")):
        checkpoint = path.with_suffix(".offset")
        offset = int(checkpoint.read_text(encoding="ascii")) if checkpoint.exists() else 0
        if offset < 0:
            raise ValueError("Invalid audit checkpoint.")
        events, end = _read_batch(path, offset, batch_size)
        if not events:
            continue
        with connect() as db:
            with db.cursor() as cursor:
                cursor.executemany(INSERT_EVENT, events)
        # The connection context commits before this checkpoint is changed.
        _write_offset(checkpoint, end)
        submitted += len(events)
    return submitted
