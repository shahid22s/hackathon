"""Budget repository enforcing user_id scoping and NULL-safe scope uniqueness."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from src.db.database import db_cursor


def get_budget_by_id(user_id: int, budget_id: int) -> dict[str, Any] | None:
    """Fetch a single budget owned by user_id."""
    with db_cursor() as cursor:
        cursor.execute(
            """
            SELECT
                b.id,
                b.user_id,
                b.category_id,
                c.name AS category_name,
                b.period_type,
                b.period_key,
                b.allocated_amount,
                b.savings_target
            FROM budgets b
            LEFT JOIN categories c
                ON c.id = b.category_id AND c.user_id = b.user_id
            WHERE b.id = %s AND b.user_id = %s
            """,
            (int(budget_id), int(user_id)),
        )
        return cursor.fetchone()


def get_budget_by_scope(
    user_id: int,
    category_id: int | None,
    period_type: str,
    period_key: str,
) -> dict[str, Any] | None:
    """Locate a budget by (user_id, category_id_or_NULL, period_type, period_key)."""
    with db_cursor() as cursor:
        if category_id is None:
            cursor.execute(
                """
                SELECT
                    b.id,
                    b.user_id,
                    b.category_id,
                    NULL AS category_name,
                    b.period_type,
                    b.period_key,
                    b.allocated_amount,
                    b.savings_target
                FROM budgets b
                WHERE b.user_id = %s
                  AND b.category_id IS NULL
                  AND b.period_type = %s
                  AND b.period_key = %s
                ORDER BY b.id DESC
                LIMIT 1
                """,
                (int(user_id), period_type, period_key),
            )
        else:
            cursor.execute(
                """
                SELECT
                    b.id,
                    b.user_id,
                    b.category_id,
                    c.name AS category_name,
                    b.period_type,
                    b.period_key,
                    b.allocated_amount,
                    b.savings_target
                FROM budgets b
                LEFT JOIN categories c
                    ON c.id = b.category_id AND c.user_id = b.user_id
                WHERE b.user_id = %s
                  AND b.category_id = %s
                  AND b.period_type = %s
                  AND b.period_key = %s
                LIMIT 1
                """,
                (int(user_id), int(category_id), period_type, period_key),
            )
        return cursor.fetchone()


def upsert_budget(
    user_id: int,
    category_id: int | None,
    period_type: str,
    period_key: str,
    allocated_amount: Decimal,
    savings_target: Decimal,
) -> dict[str, Any]:
    """Create or update a budget for a specific (user, category|overall, period_type, period_key)."""
    existing = get_budget_by_scope(user_id, category_id, period_type, period_key)
    if existing:
        budget_id = int(existing["id"])
        update_budget(user_id, budget_id, allocated_amount, savings_target)
        updated = get_budget_by_id(user_id, budget_id)
        if updated is None:
            raise RuntimeError("Failed to reload updated budget.")
        return updated

    with db_cursor() as cursor:
        cursor.execute(
            """
            INSERT INTO budgets (
                user_id,
                category_id,
                period_type,
                period_key,
                allocated_amount,
                savings_target
            )
            VALUES (%s, %s, %s, %s, %s, %s)
            """,
            (
                int(user_id),
                int(category_id) if category_id is not None else None,
                period_type,
                period_key,
                allocated_amount,
                savings_target,
            ),
        )
        new_id = int(cursor.lastrowid)

    created = get_budget_by_id(user_id, new_id)
    if created is None:
        raise RuntimeError("Failed to reload created budget.")
    return created


def list_budgets(
    user_id: int,
    period_type: str | None = None,
    period_key: str | None = None,
) -> list[dict[str, Any]]:
    """List budgets owned by user_id with optional period filters."""
    clauses = ["b.user_id = %s"]
    params: list[Any] = [int(user_id)]

    if period_type:
        clauses.append("b.period_type = %s")
        params.append(period_type)
    if period_key:
        clauses.append("b.period_key = %s")
        params.append(period_key)

    where_sql = " AND ".join(clauses)
    query = f"""
        SELECT
            b.id,
            b.user_id,
            b.category_id,
            c.name AS category_name,
            b.period_type,
            b.period_key,
            b.allocated_amount,
            b.savings_target
        FROM budgets b
        LEFT JOIN categories c
            ON c.id = b.category_id AND c.user_id = b.user_id
        WHERE {where_sql}
        ORDER BY b.period_key DESC, (b.category_id IS NULL) DESC, c.name ASC
    """
    with db_cursor() as cursor:
        cursor.execute(query, tuple(params))
        return list(cursor.fetchall())


def update_budget(
    user_id: int,
    budget_id: int,
    allocated_amount: Decimal,
    savings_target: Decimal,
) -> bool:
    """Update allocated_amount and savings_target on a user-owned budget."""
    with db_cursor() as cursor:
        cursor.execute(
            """
            UPDATE budgets
            SET allocated_amount = %s,
                savings_target = %s
            WHERE id = %s AND user_id = %s
            """,
            (allocated_amount, savings_target, int(budget_id), int(user_id)),
        )
        return cursor.rowcount > 0


def delete_budget(user_id: int, budget_id: int) -> bool:
    """Delete a budget owned by user_id."""
    with db_cursor() as cursor:
        cursor.execute(
            """
            DELETE FROM budgets
            WHERE id = %s AND user_id = %s
            """,
            (int(budget_id), int(user_id)),
        )
        return cursor.rowcount > 0
