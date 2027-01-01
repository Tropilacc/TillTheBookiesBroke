"""Open a PostgreSQL connection using local private settings."""

from dataclasses import dataclass, field
from pathlib import Path

import psycopg
from dotenv import dotenv_values

PROJECT = Path(__file__).resolve().parents[2]
ENV_FILE = PROJECT / ".env"


class DatabaseSettingsError(ValueError):
    """A required database setting is missing or invalid."""


@dataclass(frozen=True)
class DatabaseSettings:
    host: str
    port: int
    name: str
    user: str
    password: str = field(repr=False)


def load_settings(env_file: Path = ENV_FILE) -> DatabaseSettings:
    """Read settings without expanding dollar signs in passwords."""
    values = dotenv_values(
        env_file, interpolate=False, encoding="utf-8-sig"
    )
    required = ("DB_HOST", "DB_PORT", "DB_NAME", "DB_USER", "DB_PASSWORD")
    missing = [key for key in required if not values.get(key)]
    if missing:
        raise DatabaseSettingsError(
            "Missing database settings: " + ", ".join(missing)
        )

    try:
        port = int(values["DB_PORT"])
    except ValueError:
        raise DatabaseSettingsError("DB_PORT must be a number.") from None
    if not 1 <= port <= 65535:
        raise DatabaseSettingsError("DB_PORT must be between 1 and 65535.")

    return DatabaseSettings(
        host=values["DB_HOST"],
        port=port,
        name=values["DB_NAME"],
        user=values["DB_USER"],
        password=values["DB_PASSWORD"],
    )


def connect(settings: DatabaseSettings | None = None):
    """Return a connection; callers must close it when finished."""
    if settings is None:
        settings = load_settings()

    return psycopg.connect(
        host=settings.host,
        port=settings.port,
        dbname=settings.name,
        user=settings.user,
        password=settings.password,
        connect_timeout=5,
        application_name="ttbb",
    )
