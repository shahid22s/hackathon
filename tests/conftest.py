"""Pytest fixtures enforcing exclusive isolation against TEST_DB_NAME=finance_test."""

from __future__ import annotations

import os

# Force test environment BEFORE importing application modules so finance_demo is never touched
os.environ["APP_ENV"] = "test"
os.environ.setdefault("TEST_DB_NAME", "finance_test")
os.environ.setdefault("JWT_SECRET", "pytest-isolated-secret-key-2026-32bytes!")

import pytest  # noqa: E402

from src.config import load_config  # noqa: E402
from src.db.database import db_cursor, init_db  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def initialize_test_database() -> str:
    """Bootstrap TEST_DB_NAME once per test session and verify isolation from finance_demo."""
    cfg = load_config()
    assert cfg.app_env == "test"
    assert cfg.active_db_name == cfg.test_db_name
    assert cfg.active_db_name != cfg.db_name, (
        "CRITICAL: TEST_DB_NAME must never match production/demo DB_NAME!"
    )
    return init_db(db_name=cfg.test_db_name)


@pytest.fixture(autouse=True)
def clean_test_tables(initialize_test_database: str) -> None:
    """Reset all tables inside finance_test before every test for deterministic execution."""
    with db_cursor(db_name=initialize_test_database) as cursor:
        cursor.execute("SET FOREIGN_KEY_CHECKS = 0;")
        for table in (
            "recurring_transactions",
            "budgets",
            "transactions",
            "categories",
            "users",
        ):
            cursor.execute(f"TRUNCATE TABLE `{table}`;")
        cursor.execute("SET FOREIGN_KEY_CHECKS = 1;")
