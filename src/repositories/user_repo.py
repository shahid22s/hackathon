"""User repository with parameterized SQL queries (Layer 4 - Data Access)."""

from __future__ import annotations

from typing import Any

from src.db.database import db_cursor


def create_user(full_name: str, email: str, password_hash: str) -> dict[str, Any]:
    """Insert a new user record and return the persisted user row."""
    with db_cursor() as cursor:
        cursor.execute(
            """
            INSERT INTO users (full_name, email, password_hash)
            VALUES (%s, %s, %s)
            """,
            (full_name.strip(), email.strip().lower(), password_hash),
        )
        new_id = int(cursor.lastrowid)

    user = get_user_by_id(new_id)
    if user is None:
        raise RuntimeError("Failed to retrieve newly created user.")
    return user


def get_user_by_email(email: str) -> dict[str, Any] | None:
    """Fetch a user by normalized email address."""
    with db_cursor() as cursor:
        cursor.execute(
            """
            SELECT id, full_name, email, password_hash, created_at
            FROM users
            WHERE email = %s
            """,
            (email.strip().lower(),),
        )
        return cursor.fetchone()


def get_user_by_id(user_id: int) -> dict[str, Any] | None:
    """Fetch a user by primary key."""
    with db_cursor() as cursor:
        cursor.execute(
            """
            SELECT id, full_name, email, password_hash, created_at
            FROM users
            WHERE id = %s
            """,
            (int(user_id),),
        )
        return cursor.fetchone()
