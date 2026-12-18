
"""Environment-backed settings for the BismarAI API."""

from dataclasses import dataclass
import os
from pathlib import Path

from dotenv import load_dotenv


BACKEND_ENV_FILE = Path(__file__).resolve().parents[2] / ".env"


@dataclass(frozen=True)
class Settings:
    app_name: str
    database_url: str | None
    cors_origins: tuple[str, ...]

    @property
    def database_configured(self) -> bool:
        return bool(self.database_url)


def _parse_origins(value: str) -> tuple[str, ...]:
    return tuple(
        origin.strip().rstrip("/")
        for origin in value.split(",")
        if origin.strip()
    )


def get_settings(environ: dict[str, str] | None = None) -> Settings:
    """Read application settings without exposing secrets in API responses."""

    # Use the supplied mapping in tests.
    # Otherwise, load backend/.env without overwriting existing OS variables.
    if environ is None:
        load_dotenv(dotenv_path=BACKEND_ENV_FILE, override=False)
        source = os.environ
    else:
        source = environ

    database_url = source.get("DATABASE_URL", "").strip() or None

    return Settings(
        app_name=source.get("APP_NAME", "BismarAI API").strip()
        or "BismarAI API",
        database_url=database_url,
        cors_origins=_parse_origins(
            source.get("CORS_ORIGINS", "http://localhost:5173")
        ),
    )
