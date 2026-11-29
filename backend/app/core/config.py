"""Environment-driven application configuration with safe local defaults."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]


def _env(name: str, default: str) -> str:
    return os.environ.get(f"UAA_{name}", default)


def _bool(name: str, default: bool) -> bool:
    return _env(name, "true" if default else "false").strip().lower() in ("1", "true", "yes", "on")


def sqlite_url(path: Path) -> str:
    """Return a SQLAlchemy URL for a local SQLite file (Windows and POSIX)."""
    return "sqlite:///" + Path(path).resolve().as_posix()


@dataclass(frozen=True)
class Settings:
    app_name: str = "Universal Autopilot AI"
    version: str = "0.2.0"
    environment: str = "development"
    host: str = "127.0.0.1"
    port: int = 8000
    db_path: Path = REPO_ROOT / "backend" / "data" / "autopilot.db"
    database_url: str | None = None
    reports_dir: Path = REPO_ROOT / "reports"
    cors_origins: tuple[str, ...] = (
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    )
    log_level: str = "INFO"
    default_simulator: str = "local"
    default_language: str = "en"
    websocket_max_queue: int = 120
    enable_carla_probe: bool = True

    @classmethod
    def from_env(cls) -> "Settings":
        origins = tuple(
            origin.strip() for origin in _env("CORS_ORIGINS", "").split(",") if origin.strip()
        )
        database_url = _env("DATABASE_URL", "").strip() or None
        db_path = Path(_env("DB_PATH", str(REPO_ROOT / "backend" / "data" / "autopilot.db")))
        if database_url and database_url.startswith("sqlite:///"):
            db_path = Path(database_url[len("sqlite:///") :])
        return cls(
            environment=_env("ENV", "development"),
            host=_env("HOST", "127.0.0.1"),
            port=int(_env("PORT", "8000")),
            db_path=db_path,
            database_url=database_url,
            reports_dir=Path(_env("REPORTS_DIR", str(REPO_ROOT / "reports"))),
            cors_origins=origins or cls.cors_origins,
            log_level=_env("LOG_LEVEL", "INFO").upper(),
            default_simulator=_env("DEFAULT_SIMULATOR", "local"),
            default_language=_env("DEFAULT_LANGUAGE", "en"),
            websocket_max_queue=int(_env("WS_MAX_QUEUE", "120")),
            enable_carla_probe=_bool("ENABLE_CARLA_PROBE", True),
        )

    def ensure_directories(self) -> None:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.reports_dir.mkdir(parents=True, exist_ok=True)

    @property
    def resolved_database_url(self) -> str:
        return self.database_url or sqlite_url(self.db_path)

    @property
    def is_postgres(self) -> bool:
        return self.resolved_database_url.startswith(("postgresql://", "postgresql+psycopg://"))


settings = Settings.from_env()
