"""MySQL InnoDB database connectivity and schema bootstrap (Layer 5 - Persistence)."""

from __future__ import annotations

import re
from contextlib import contextmanager
from typing import Any, Generator

import pymysql
from pymysql.connections import Connection
from pymysql.cursors import DictCursor

from src.config import load_config

_VALID_DB_IDENTIFIER = re.compile(r"^[A-Za-z0-9_]+$")

DDL_STATEMENTS: list[str] = [
    """
    CREATE TABLE IF NOT EXISTS users (
        id INT AUTO_INCREMENT PRIMARY KEY,
        full_name VARCHAR(120) NOT NULL,
        email VARCHAR(190) NOT NULL UNIQUE,
        password_hash VARCHAR(255) NOT NULL,
        created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
    """,
    """
    CREATE TABLE IF NOT EXISTS categories (
        id INT AUTO_INCREMENT PRIMARY KEY,
        user_id INT NOT NULL,
        name VARCHAR(100) NOT NULL,
        type ENUM('income', 'expense') NOT NULL,
        UNIQUE KEY uq_user_category_type (user_id, name, type),
        CONSTRAINT fk_categories_user
            FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
    """,
    """
    CREATE TABLE IF NOT EXISTS transactions (
        id INT AUTO_INCREMENT PRIMARY KEY,
        user_id INT NOT NULL,
        category_id INT NOT NULL,
        tx_type ENUM('income', 'expense') NOT NULL,
        amount DECIMAL(12, 2) NOT NULL,
        tx_date DATE NOT NULL,
        description VARCHAR(255) NOT NULL DEFAULT '',
        created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
        INDEX idx_tx_user_date (user_id, tx_date),
        CONSTRAINT fk_transactions_user
            FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
        CONSTRAINT fk_transactions_category
            FOREIGN KEY (category_id) REFERENCES categories(id) ON DELETE RESTRICT
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
    """,
    """
    CREATE TABLE IF NOT EXISTS budgets (
        id INT AUTO_INCREMENT PRIMARY KEY,
        user_id INT NOT NULL,
        category_id INT NULL,
        period_type ENUM('monthly', 'weekly') NOT NULL,
        period_key VARCHAR(16) NOT NULL,
        allocated_amount DECIMAL(12, 2) NOT NULL,
        savings_target DECIMAL(12, 2) NOT NULL DEFAULT 0.00,
        UNIQUE KEY uq_user_budget_period (user_id, category_id, period_type, period_key),
        CONSTRAINT fk_budgets_user
            FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
        CONSTRAINT fk_budgets_category
            FOREIGN KEY (category_id) REFERENCES categories(id) ON DELETE CASCADE
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
    """,
    """
    CREATE TABLE IF NOT EXISTS recurring_transactions (
        id INT AUTO_INCREMENT PRIMARY KEY,
        user_id INT NOT NULL,
        category_id INT NOT NULL,
        title VARCHAR(120) NOT NULL,
        tx_type ENUM('income', 'expense') NOT NULL,
        amount DECIMAL(12, 2) NOT NULL,
        frequency ENUM('weekly', 'monthly') NOT NULL,
        next_due_date DATE NOT NULL,
        is_active TINYINT(1) NOT NULL DEFAULT 1,
        INDEX idx_recurring_user_due (user_id, is_active, next_due_date),
        CONSTRAINT fk_recurring_user
            FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
        CONSTRAINT fk_recurring_category
            FOREIGN KEY (category_id) REFERENCES categories(id) ON DELETE CASCADE
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
    """,
]


def _validate_db_name(db_name: str) -> str:
    if not db_name or not _VALID_DB_IDENTIFIER.match(db_name):
        raise ValueError(f"Unsafe or invalid database identifier: {db_name!r}")
    return db_name


def get_server_connection() -> Connection:
    """Connect to MySQL server without selecting a database yet."""
    cfg = load_config()
    return pymysql.connect(
        host=cfg.db_host,
        port=cfg.db_port,
        user=cfg.db_user,
        password=cfg.db_password,
        charset="utf8mb4",
        cursorclass=DictCursor,
        autocommit=False,
    )


def get_connection(db_name: str | None = None) -> Connection:
    """Connect to the active database using DictCursor."""
    cfg = load_config()
    target_db = _validate_db_name(db_name or cfg.active_db_name)
    return pymysql.connect(
        host=cfg.db_host,
        port=cfg.db_port,
        user=cfg.db_user,
        password=cfg.db_password,
        database=target_db,
        charset="utf8mb4",
        cursorclass=DictCursor,
        autocommit=False,
    )


@contextmanager
def db_cursor(db_name: str | None = None) -> Generator[Any, None, None]:
    """Transactional context manager yielding a pymysql DictCursor."""
    conn = get_connection(db_name=db_name)
    try:
        with conn.cursor() as cursor:
            yield cursor
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db(db_name: str | None = None) -> str:
    """Create the target database and all InnoDB tables if they do not exist."""
    cfg = load_config()
    target_db = _validate_db_name(db_name or cfg.active_db_name)

    server_conn = get_server_connection()
    try:
        with server_conn.cursor() as cursor:
            cursor.execute(
                f"CREATE DATABASE IF NOT EXISTS `{target_db}` "
                "CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;"
            )
        server_conn.commit()
    finally:
        server_conn.close()

    with db_cursor(db_name=target_db) as cursor:
        for ddl in DDL_STATEMENTS:
            cursor.execute(ddl)

    return target_db
