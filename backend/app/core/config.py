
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


DEFAULT_CORS_ORIGINS = (
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "https://bismar-ai-forecasting-livid.vercel.app",
)


def _parse_origins(value: str) -> tuple[str, ...]:
    configured = tuple(
        origin.strip().rstrip("/")
        for origin in value.split(",")
        if origin.strip()
    )
    # Always keep known defaults (includes production Vercel origin) so deploys
    # don't break if CORS_ORIGINS is partial/misconfigured.
    merged: list[str] = []
    for origin in (*DEFAULT_CORS_ORIGINS, *configured):
        if origin not in merged:
            merged.append(origin)
    return tuple(merged)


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
    raw_cors_origins = source.get("CORS_ORIGINS")
    cors_origins = (
        _parse_origins(raw_cors_origins)
        if raw_cors_origins is not None
        else DEFAULT_CORS_ORIGINS
    )

    return Settings(
        app_name=source.get("APP_NAME", "BismarAI API").strip()
        or "BismarAI API",
        database_url=database_url,
        cors_origins=cors_origins,
    )
