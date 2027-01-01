"""Fictional racing data, deliberately unrelated to real bookmaker feeds."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal
from uuid import uuid4

SCOPE = "TEST_SAMPLE"
BOOKMAKERS = ("TAB", "SPORTSBET", "LADBROKES", "BET365")
RACING_CODES = ("GREYHOUND", "THOROUGHBRED", "HARNESS")
PRICE_HISTORY = tuple(map(Decimal, ("5.00", "6.00", "4.00", "4.00")))


def now():
    return datetime.now(timezone.utc)


def insert(db, table, **fields):
    """Only internal table and field names are used; values are bound."""
    columns = ", ".join(fields)
    placeholders = ", ".join("%s" for _ in fields)
    db.execute(
        f"INSERT INTO tracker.{table} ({columns}) VALUES ({placeholders})",
        tuple(fields.values()),
    )


class SampleRace:
    """Write a complete, four-runner fictional race to the test scope."""

    def __init__(self, db, run_id, bookmaker, racing_code):
        self.db = db
        self.run_id = run_id
        self.bookmaker = bookmaker
        self.racing_code = racing_code
        self.venue_id, self.meeting_id, self.race_id, self.market_id = (
            uuid4() for _ in range(4)
        )
        self.runners = [(uuid4(), uuid4()) for _ in range(4)]
        self.base_time = now() - timedelta(minutes=10)
        self.start_time = self.base_time + timedelta(minutes=4)

    def write(self, table, **fields):
        insert(self.db, table, data_scope=SCOPE, **fields)

    def identity(self, table, **fields):
        self.write(table, first_seen_run_id=self.run_id,
                   first_seen_at=now(), **fields)

    def observation(self, table, **fields):
        self.write(table, observation_id=uuid4(), run_id=self.run_id,
                   observed_at=now(), **fields)

    def seed_identities(self):
        seen = now()
        self.write(
            "source_venues", source_venue_id=self.venue_id,
            source_code=self.bookmaker, racing_code=self.racing_code,
            source_venue_key=f"SAMPLE_{self.venue_id}",
            source_venue_name=f"FICTIONAL TEST {self.racing_code} venue",
            source_country_code="AU", first_seen_run_id=self.run_id,
            last_seen_run_id=self.run_id, first_seen_at=seen, last_seen_at=seen,
        )
        self.identity(
            "source_meetings", source_meeting_id=self.meeting_id,
            source_venue_id=self.venue_id, external_meeting_key="SAMPLE_MEETING",
        )
        self.identity(
            "source_races", source_race_id=self.race_id,
            source_meeting_id=self.meeting_id, external_race_key="SAMPLE_RACE_1",
        )
        self.identity(
            "source_markets", source_market_id=self.market_id,
            source_race_id=self.race_id, external_market_key="SAMPLE_WIN",
            source_market_name="FICTIONAL TEST Win",
            market_type_code="WIN", pricing_method="FIXED_ODDS",
        )
        for number, (runner_id, selection_id) in enumerate(self.runners, 1):
            self.identity(
                "source_runners", source_runner_id=runner_id,
                source_race_id=self.race_id, external_runner_key=f"SAMPLE_{number}",
            )
            self.identity(
                "source_selections", source_selection_id=selection_id,
                source_market_id=self.market_id, source_race_id=self.race_id,
                external_selection_key=f"SAMPLE_WIN_{number}",
                source_selection_label=f"FICTIONAL TEST runner {number}",
            )
            self.write(
                "selection_members", source_selection_id=selection_id,
                source_race_id=self.race_id, member_position=1,
                source_runner_id=runner_id,
            )
            self.observation(
                "runner_observations", source_runner_id=runner_id,
                source_updated_at=self.base_time, runner_number=str(number),
                runner_name=f"FICTIONAL TEST {self.racing_code} runner {number}",
                barrier_or_box=str(number), runner_status="ACTIVE",
            )

    def race_status(self, status, source_time, actual_start=None):
        self.observation(
            "race_observations", source_race_id=self.race_id,
            source_updated_at=source_time, race_number="1",
            race_name=f"FICTIONAL TEST {self.racing_code} race",
            scheduled_start_at=self.start_time, actual_start_at=actual_start,
            race_status=status,
        )

    def capture_prices(self, step, first_runner_price):
        snapshot_id = uuid4()
        self.write(
            "market_snapshots", snapshot_id=snapshot_id, run_id=self.run_id,
            source_market_id=self.market_id, observed_at=now(),
            source_updated_at=self.base_time + timedelta(minutes=step),
            market_status="OPEN", coverage_status="FULL",
        )
        prices = (first_runner_price, Decimal("3.50"), Decimal("7.00"), Decimal("2.80"))
        for (_, selection_id), price in zip(self.runners, prices):
            self.write(
                "price_observations", snapshot_id=snapshot_id,
                source_market_id=self.market_id, source_selection_id=selection_id,
                quote_kind="FIXED_ODDS", quote_status="AVAILABLE",
                decimal_odds=price, original_quote=str(price),
            )

    def capture_result(self):
        self.race_status("STARTED", self.start_time, self.start_time)
        self.write(
            "market_snapshots", snapshot_id=uuid4(), run_id=self.run_id,
            source_market_id=self.market_id, observed_at=now(),
            source_updated_at=self.start_time, market_status="CLOSED",
            coverage_status="FULL",
        )
        finish_time = self.start_time + timedelta(minutes=2)
        self.race_status("FINISHED", finish_time, self.start_time)
        # Retain both fictional result versions. Neither is verified official.
        for status in ("PROVISIONAL", "DECLARED"):
            result_id = uuid4()
            self.write(
                "result_snapshots", result_snapshot_id=result_id,
                run_id=self.run_id, source_race_id=self.race_id,
                observed_at=now(), published_at=finish_time,
                result_status=status, source_reported_official=False,
                coverage_status="FULL",
            )
            for number, (runner_id, _) in enumerate(self.runners, 1):
                self.write(
                    "runner_results", result_snapshot_id=result_id,
                    source_race_id=self.race_id, source_runner_id=runner_id,
                    finishing_position=number, finish_status="FINISHED",
                    dead_heat=False,
                )

    def collect(self):
        self.seed_identities()
        self.observation(
            "meeting_observations", source_meeting_id=self.meeting_id,
            source_updated_at=self.base_time, meeting_date=self.start_time.date(),
            meeting_timezone="UTC", meeting_name=f"FICTIONAL TEST {self.racing_code}",
            meeting_status="OPEN",
        )
        self.race_status("OPEN", self.base_time)
        for step, price in enumerate(PRICE_HISTORY):
            self.capture_prices(step, price)
        self.capture_result()
