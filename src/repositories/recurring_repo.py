"""Recurring transaction template repository enforcing user_id scoping."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any

from src.db.database import db_cursor


def create_recurring(
    user_id: int,
    category_id: int,
    title: str,
    tx_type: str,
    amount: Decimal,
    frequency: str,
    next_due_date: date,
    is_active: bool = True,
) -> dict[str, Any]:
    """Create a recurring transaction template for user_id."""
    with db_cursor() as cursor:
        cursor.execute(
            """
            INSERT INTO recurring_transactions (
                user_id,
                category_id,
                title,
                tx_type,
                amount,
                frequency,
                next_due_date,
                is_active
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (
                int(user_id),
                int(category_id),
                title.strip(),
                tx_type,
                amount,
                frequency,
                next_due_date,
                1 if is_active else 0,
            ),
        )
        rec_id = int(cursor.lastrowid)

    created = get_recurring_by_id(user_id, rec_id)
    if created is None:
        raise RuntimeError("Failed to retrieve created recurring template.")
    return created


def get_recurring_by_id(user_id: int, recurring_id: int) -> dict[str, Any] | None:
    """Fetch a single recurring rule owned by user_id."""
    with db_cursor() as cursor:
        cursor.execute(
            """
            SELECT
                r.id,
                r.user_id,
                r.category_id,
                c.name AS category_name,
                r.title,
                r.tx_type,
                r.amount,
                r.frequency,
                r.next_due_date,
                r.is_active
            FROM recurring_transactions r
            INNER JOIN categories c
                ON c.id = r.category_id AND c.user_id = r.user_id
            WHERE r.id = %s AND r.user_id = %s
            """,
            (int(recurring_id), int(user_id)),
        )
        return cursor.fetchone()


def list_recurring(user_id: int, active_only: bool = False) -> list[dict[str, Any]]:
    """List recurring transaction rules owned by user_id."""
    with db_cursor() as cursor:
        if active_only:
            cursor.execute(
                """
                SELECT
                    r.id,
                    r.user_id,
                    r.category_id,
                    c.name AS category_name,
                    r.title,
                    r.tx_type,
                    r.amount,
                    r.frequency,
                    r.next_due_date,
                    r.is_active
                FROM recurring_transactions r
                INNER JOIN categories c
                    ON c.id = r.category_id AND c.user_id = r.user_id
                WHERE r.user_id = %s AND r.is_active = 1
                ORDER BY r.next_due_date ASC, r.id ASC
                """,
                (int(user_id),),
            )
        else:
            cursor.execute(
                """
                SELECT
                    r.id,
                    r.user_id,
                    r.category_id,
                    c.name AS category_name,
                    r.title,
                    r.tx_type,
                    r.amount,
                    r.frequency,
                    r.next_due_date,
                    r.is_active
                FROM recurring_transactions r
                INNER JOIN categories c
                    ON c.id = r.category_id AND c.user_id = r.user_id
                WHERE r.user_id = %s
                ORDER BY r.is_active DESC, r.next_due_date ASC, r.id ASC
                """,
                (int(user_id),),
            )
        return list(cursor.fetchall())


def update_recurring(
    user_id: int,
    recurring_id: int,
    category_id: int,
    title: str,
    tx_type: str,
    amount: Decimal,
    frequency: str,
    next_due_date: date,
    is_active: bool,
) -> bool:
    """Update a recurring rule scoped strictly to user_id."""
    with db_cursor() as cursor:
        cursor.execute(
            """
            UPDATE recurring_transactions
            SET category_id = %s,
                title = %s,
                tx_type = %s,
                amount = %s,
                frequency = %s,
                next_due_date = %s,
                is_active = %s
            WHERE id = %s AND user_id = %s
            """,
            (
                int(category_id),
                title.strip(),
                tx_type,
                amount,
                frequency,
                next_due_date,
                1 if is_active else 0,
                int(recurring_id),
                int(user_id),
            ),
        )
        return cursor.rowcount > 0


def update_next_due_date(user_id: int, recurring_id: int, next_due_date: date) -> bool:
    """Advance next_due_date for a user-owned recurring template."""
    with db_cursor() as cursor:
        cursor.execute(
            """
            UPDATE recurring_transactions
            SET next_due_date = %s
            WHERE id = %s AND user_id = %s
            """,
            (next_due_date, int(recurring_id), int(user_id)),
        )
        return cursor.rowcount > 0


def set_recurring_active(user_id: int, recurring_id: int, is_active: bool) -> bool:
    """Toggle active status on a user-owned recurring template."""
    with db_cursor() as cursor:
        cursor.execute(
            """
            UPDATE recurring_transactions
            SET is_active = %s
            WHERE id = %s AND user_id = %s
            """,
            (1 if is_active else 0, int(recurring_id), int(user_id)),
        )
        return cursor.rowcount > 0


def delete_recurring(user_id: int, recurring_id: int) -> bool:
    """Delete a recurring rule strictly scoped to user_id."""
    with db_cursor() as cursor:
        cursor.execute(
            """
            DELETE FROM recurring_transactions
            WHERE id = %s AND user_id = %s
            """,
            (int(recurring_id), int(user_id)),
        )
        return cursor.rowcount > 0
