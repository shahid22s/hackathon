"""Application configuration loader supporting .env and runtime environment overrides."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent
ENV_PATH = PROJECT_ROOT / ".env"

# Load .env without overriding explicit OS/CI environment variables
load_dotenv(dotenv_path=ENV_PATH, override=False)


@dataclass(frozen=True)
class AppConfig:
    """Strongly typed configuration snapshot."""

    db_host: str
    db_port: int
    db_user: str
    db_password: str
    db_name: str
    test_db_name: str
    jwt_secret: str
    jwt_algorithm: str
    jwt_expiry_minutes: int
    app_env: str

    @property
    def active_db_name(self) -> str:
        """Return TEST_DB_NAME when running under test mode, otherwise DB_NAME."""
        if self.app_env.lower() == "test":
            return self.test_db_name
        return self.db_name


def load_config() -> AppConfig:
    """Read current configuration from environment variables."""
    return AppConfig(
        db_host=os.getenv("DB_HOST", "127.0.0.1"),
        db_port=int(os.getenv("DB_PORT", "3306")),
        db_user=os.getenv("DB_USER", "root"),
        db_password=os.getenv("DB_PASSWORD", ""),
        db_name=os.getenv("DB_NAME", "finance_demo"),
        test_db_name=os.getenv("TEST_DB_NAME", "finance_test"),
        jwt_secret=os.getenv("JWT_SECRET", "local-dev-secret-key-2026"),
        jwt_algorithm=os.getenv("JWT_ALGORITHM", "HS256"),
        jwt_expiry_minutes=int(os.getenv("JWT_EXPIRY_MINUTES", "120")),
        app_env=os.getenv("APP_ENV", "development"),
    )
