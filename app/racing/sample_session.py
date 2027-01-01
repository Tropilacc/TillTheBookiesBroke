"""Run a single short sample collection without blocking Discord interactions."""

import asyncio
from dataclasses import dataclass
from uuid import UUID

from app.racing.sample_collector import collect_sample, verify_sample
from app.racing.sample_data import BOOKMAKERS
from app.telemetry.database_sink import sync_pending


@dataclass(frozen=True)
class SampleResult:
    run_id: UUID
    counts: dict
    audit_synced: bool


def run_sample(bookmaker):
    """The same collector and verifier used by the PowerShell smoke test."""
    run_id = collect_sample(bookmaker)
    counts = verify_sample(run_id)
    try:
        sync_pending()
        audit_synced = True
    except Exception:
        audit_synced = False  # Durable local audit records are retained.
    return SampleResult(run_id, counts, audit_synced)


class SampleSession:
    """Track one finite test at a time; never activate a real-data mode."""

    def __init__(self, runner=run_sample):
        self.runner = runner
        self.status = "IDLE"
        self.bookmaker = None
        self.result = None
        self.task = None

    @property
    def running(self):
        return self.status == "RUNNING"

    def can_start(self, settings):
        return (
            not self.running
            and settings.mode == "TEST"
            and settings.test_source == "SAMPLE"
            and settings.bookmaker is not None
            and settings.bookmaker.upper() in BOOKMAKERS
        )

    def start(self, settings, on_finished):
        if not self.can_start(settings):
            return False
        self.bookmaker = settings.bookmaker.upper()
        self.status = "RUNNING"
        self.result = None
        self.task = asyncio.create_task(self._run(on_finished))
        return True

    async def _run(self, on_finished):
        try:
            self.result = await asyncio.to_thread(self.runner, self.bookmaker)
            self.status = "COMPLETED"
            print(f"Sample verified: {self.result.run_id}", flush=True)
        except Exception as error:
            self.status = "FAILED"
            print(f"Sample failed: {type(error).__name__}", flush=True)
        try:
            await on_finished()
        except Exception as error:
            # The sample's actual outcome does not depend on Discord delivery.
            print(f"Sample dashboard refresh failed: {type(error).__name__}", flush=True)

    async def wait(self):
        if self.task is not None:
            await asyncio.shield(self.task)
