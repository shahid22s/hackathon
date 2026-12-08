"""Transaction repository enforcing user_id scoping and parameterized SQL."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any

from src.db.database import db_cursor


def create_transaction(
    user_id: int,
    category_id: int,
    tx_type: str,
    amount: Decimal,
    tx_date: date,
    description: str,
) -> dict[str, Any]:
    """Insert a user-owned financial transaction."""
    with db_cursor() as cursor:
        cursor.execute(
            """
            INSERT INTO transactions (user_id, category_id, tx_type, amount, tx_date, description)
            VALUES (%s, %s, %s, %s, %s, %s)
            """,
            (
                int(user_id),
                int(category_id),
                tx_type,
                amount,
                tx_date,
                description.strip(),
            ),
        )
        tx_id = int(cursor.lastrowid)

    created = get_transaction_by_id(user_id, tx_id)
    if created is None:
        raise RuntimeError("Failed to retrieve newly created transaction.")
    return created


def get_transaction_by_id(user_id: int, transaction_id: int) -> dict[str, Any] | None:
    """Fetch a single transaction owned by user_id including category metadata."""
    with db_cursor() as cursor:
        cursor.execute(
            """
            SELECT
                t.id,
                t.user_id,
                t.category_id,
                c.name AS category_name,
                t.tx_type,
                t.amount,
                t.tx_date,
                t.description,
                t.created_at
            FROM transactions t
            INNER JOIN categories c
                ON c.id = t.category_id AND c.user_id = t.user_id
            WHERE t.id = %s AND t.user_id = %s
            """,
            (int(transaction_id), int(user_id)),
        )
        return cursor.fetchone()


def list_transactions(
    user_id: int,
    start_date: date | None = None,
    end_date: date | None = None,
    tx_type: str | None = None,
    category_id: int | None = None,
    search_query: str | None = None,
) -> list[dict[str, Any]]:
    """List transactions for user_id with optional date, type, category, and text filters."""
    clauses = ["t.user_id = %s"]
    params: list[Any] = [int(user_id)]

    if start_date is not None:
        clauses.append("t.tx_date >= %s")
        params.append(start_date)
    if end_date is not None:
        clauses.append("t.tx_date <= %s")
        params.append(end_date)
    if tx_type:
        clauses.append("t.tx_type = %s")
        params.append(tx_type)
    if category_id is not None:
        clauses.append("t.category_id = %s")
        params.append(int(category_id))
    if search_query and search_query.strip():
        clauses.append("(t.description LIKE %s OR c.name LIKE %s)")
        like_term = f"%{search_query.strip()}%"
        params.extend([like_term, like_term])

    where_sql = " AND ".join(clauses)
    query = f"""
        SELECT
            t.id,
            t.user_id,
            t.category_id,
            c.name AS category_name,
            t.tx_type,
            t.amount,
            t.tx_date,
            t.description,
            t.created_at
        FROM transactions t
        INNER JOIN categories c
            ON c.id = t.category_id AND c.user_id = t.user_id
        WHERE {where_sql}
        ORDER BY t.tx_date DESC, t.id DESC
    """
    with db_cursor() as cursor:
        cursor.execute(query, tuple(params))
        return list(cursor.fetchall())


def update_transaction(
    user_id: int,
    transaction_id: int,
    category_id: int,
    tx_type: str,
    amount: Decimal,
    tx_date: date,
    description: str,
) -> bool:
    """Update an existing transaction strictly scoped to user_id."""
    with db_cursor() as cursor:
        cursor.execute(
            """
            UPDATE transactions
            SET category_id = %s,
                tx_type = %s,
                amount = %s,
                tx_date = %s,
                description = %s
            WHERE id = %s AND user_id = %s
            """,
            (
                int(category_id),
                tx_type,
                amount,
                tx_date,
                description.strip(),
                int(transaction_id),
                int(user_id),
            ),
        )
        return cursor.rowcount > 0


def delete_transaction(user_id: int, transaction_id: int) -> bool:
    """Delete a transaction strictly scoped to user_id."""
    with db_cursor() as cursor:
        cursor.execute(
            """
            DELETE FROM transactions
            WHERE id = %s AND user_id = %s
            """,
            (int(transaction_id), int(user_id)),
        )
        return cursor.rowcount > 0
