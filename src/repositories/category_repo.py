"""Category repository enforcing user_id scoping on every SQL statement."""

from __future__ import annotations

from typing import Any

from src.db.database import db_cursor


def create_category(user_id: int, name: str, cat_type: str) -> dict[str, Any]:
    """Create a user-owned income or expense category."""
    with db_cursor() as cursor:
        cursor.execute(
            """
            INSERT INTO categories (user_id, name, type)
            VALUES (%s, %s, %s)
            """,
            (int(user_id), name.strip(), cat_type),
        )
        cat_id = int(cursor.lastrowid)

    created = get_category_by_id(user_id, cat_id)
    if created is None:
        raise RuntimeError("Failed to load newly created category.")
    return created


def get_category_by_id(user_id: int, category_id: int) -> dict[str, Any] | None:
    """Fetch a single category scoped strictly to user_id."""
    with db_cursor() as cursor:
        cursor.execute(
            """
            SELECT id, user_id, name, type
            FROM categories
            WHERE id = %s AND user_id = %s
            """,
            (int(category_id), int(user_id)),
        )
        return cursor.fetchone()


def get_category_by_name_and_type(
    user_id: int,
    name: str,
    cat_type: str,
) -> dict[str, Any] | None:
    """Find a category for a user by exact case-insensitive name and type."""
    with db_cursor() as cursor:
        cursor.execute(
            """
            SELECT id, user_id, name, type
            FROM categories
            WHERE user_id = %s AND LOWER(name) = LOWER(%s) AND type = %s
            """,
            (int(user_id), name.strip(), cat_type),
        )
        return cursor.fetchone()


def list_categories(user_id: int, cat_type: str | None = None) -> list[dict[str, Any]]:
    """List all categories owned by user_id, optionally filtered by type."""
    with db_cursor() as cursor:
        if cat_type:
            cursor.execute(
                """
                SELECT id, user_id, name, type
                FROM categories
                WHERE user_id = %s AND type = %s
                ORDER BY type ASC, name ASC
                """,
                (int(user_id), cat_type),
            )
        else:
            cursor.execute(
                """
                SELECT id, user_id, name, type
                FROM categories
                WHERE user_id = %s
                ORDER BY type ASC, name ASC
                """,
                (int(user_id),),
            )
        return list(cursor.fetchall())


def update_category(user_id: int, category_id: int, name: str) -> bool:
    """Rename a user-owned category."""
    with db_cursor() as cursor:
        cursor.execute(
            """
            UPDATE categories
            SET name = %s
            WHERE id = %s AND user_id = %s
            """,
            (name.strip(), int(category_id), int(user_id)),
        )
        return cursor.rowcount > 0


def count_category_usage(user_id: int, category_id: int) -> int:
    """Count transactions and recurring rules referencing this user-owned category."""
    with db_cursor() as cursor:
        cursor.execute(
            """
            SELECT COUNT(*) AS cnt
            FROM transactions
            WHERE user_id = %s AND category_id = %s
            """,
            (int(user_id), int(category_id)),
        )
        tx_cnt = int((cursor.fetchone() or {}).get("cnt", 0))

        cursor.execute(
            """
            SELECT COUNT(*) AS cnt
            FROM recurring_transactions
            WHERE user_id = %s AND category_id = %s
            """,
            (int(user_id), int(category_id)),
        )
        rec_cnt = int((cursor.fetchone() or {}).get("cnt", 0))

    return tx_cnt + rec_cnt


def delete_category(user_id: int, category_id: int) -> bool:
    """Delete a category owned by user_id."""
    with db_cursor() as cursor:
        cursor.execute(
            """
            DELETE FROM categories
            WHERE id = %s AND user_id = %s
            """,
            (int(category_id), int(user_id)),
        )
        return cursor.rowcount > 0
