import json
from dataclasses import asdict, dataclass
from pathlib import Path

# These sources are planned, not yet connected.
BOOKMAKERS = ("TAB", "Sportsbet", "Ladbrokes", "Bet365")
MODES = ("TEST", "COLLECTION", "LIVE")
TEST_SOURCES = ("SAMPLE", "REAL")

SETTINGS_FILE = (
    Path(__file__).resolve().parents[2]
    / "config.local.dashboard.json"
)


@dataclass
class DashboardSettings:
    bookmaker: str | None = None
    mode: str = "TEST"
    message_id: int | None = None
    test_source: str = "SAMPLE"

    @classmethod
    def load(cls):
        if not SETTINGS_FILE.exists():
            return cls()

        data = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
        settings = cls(**data)
        settings.validate()
        return settings

    def validate(self):
        if self.bookmaker is not None and self.bookmaker not in BOOKMAKERS:
            raise ValueError("Unknown bookmaker")
        if self.mode not in MODES:
            raise ValueError("Unknown mode")
        if self.test_source not in TEST_SOURCES:
            raise ValueError("Unknown test data source")
        if self.message_id is not None:
            if type(self.message_id) is not int or self.message_id <= 0:
                raise ValueError("Invalid dashboard message ID")

    def save(self):
        self.validate()
        temporary = SETTINGS_FILE.with_suffix(".tmp")
        temporary.write_text(
            json.dumps(asdict(self), indent=4), encoding="utf-8"
        )
        temporary.replace(SETTINGS_FILE)
