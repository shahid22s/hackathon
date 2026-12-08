"""Recurring transaction rule engine and occurrence projection service (FR-09)."""

from __future__ import annotations

import calendar
from datetime import date, timedelta
from typing import Any

from src.auth.authorization import AuthorizationError, require_authenticated_user
from src.auth.jwt_handler import AuthenticationError
from src.repositories import category_repo, recurring_repo, transaction_repo, user_repo
from src.services.validators import (
    ValidationError,
    parse_date,
    parse_positive_amount,
    validate_tx_type,
)


def _resolve_user_id(auth_context: str | int | None) -> int:
    """Resolve user_id from a verified JWT token or a validated user_id integer."""
    if isinstance(auth_context, int) and not isinstance(auth_context, bool):
        if auth_context <= 0:
            raise AuthenticationError("Invalid user_id.")
        user = user_repo.get_user_by_id(auth_context)
        if user is None:
            raise AuthenticationError("User does not exist.")
        return int(user["id"])
    auth_user = require_authenticated_user(auth_context if isinstance(auth_context, str) else None)
    return auth_user.user_id


def advance_due_date(current_due: date, frequency: str) -> date:
    """Advance a due date by +7 days ('weekly') or +1 calendar month ('monthly')."""
    freq = frequency.strip().lower()
    if freq == "weekly":
        return current_due + timedelta(days=7)
    if freq == "monthly":
        next_year = current_due.year + (1 if current_due.month == 12 else 0)
        next_month = 1 if current_due.month == 12 else current_due.month + 1
        max_day = calendar.monthrange(next_year, next_month)[1]
        return date(next_year, next_month, min(current_due.day, max_day))
    raise ValidationError("Frequency must be 'weekly' or 'monthly'.")


def _normalize_recurring(row: dict[str, Any]) -> dict[str, Any]:
    item = dict(row)
    item["id"] = int(row["id"])
    item["user_id"] = int(row["user_id"])
    item["category_id"] = int(row["category_id"])
    item["amount"] = float(row["amount"])
    item["is_active"] = bool(row["is_active"])
    return item


def create_recurring_rule(
    token: str | None,
    category_id: int,
    title: str,
    tx_type: str,
    amount: Any,
    frequency: str,
    next_due_date: date | str,
    is_active: bool = True,
) -> dict[str, Any]:
    """Create an active/inactive recurring transaction rule owned by the authenticated user."""
    auth_user = require_authenticated_user(token)
    if not isinstance(title, str) or not title.strip():
        raise ValidationError("Recurring title is required.")
    clean_title = title.strip()[:120]
    clean_type = validate_tx_type(tx_type)
    clean_amount = parse_positive_amount(amount, field_name="Recurring amount")
    clean_freq = (frequency or "").strip().lower()
    if clean_freq not in ("weekly", "monthly"):
        raise ValidationError("Frequency must be 'weekly' or 'monthly'.")
    clean_due = parse_date(next_due_date, field_name="Next due date")

    category = category_repo.get_category_by_id(auth_user.user_id, int(category_id))
    if category is None:
        raise AuthorizationError("Category does not exist or belongs to another user.")
    if str(category["type"]) != clean_type:
        raise ValidationError(
            f"Category '{category['name']}' is of type '{category['type']}', expected '{clean_type}'."
        )

    created = recurring_repo.create_recurring(
        user_id=auth_user.user_id,
        category_id=int(category_id),
        title=clean_title,
        tx_type=clean_type,
        amount=clean_amount,
        frequency=clean_freq,
        next_due_date=clean_due,
        is_active=bool(is_active),
    )
    return _normalize_recurring(created)


def list_recurring_rules(
    token: str | None,
    active_only: bool = False,
) -> list[dict[str, Any]]:
    """List recurring rules belonging to the authenticated user."""
    auth_user = require_authenticated_user(token)
    rows = recurring_repo.list_recurring(auth_user.user_id, active_only=active_only)
    return [_normalize_recurring(r) for r in rows]


def toggle_recurring_rule(
    token: str | None,
    recurring_id: int,
    is_active: bool,
) -> dict[str, Any]:
    """Activate or pause a recurring rule owned by the authenticated user."""
    auth_user = require_authenticated_user(token)
    existing = recurring_repo.get_recurring_by_id(auth_user.user_id, int(recurring_id))
    if existing is None:
        raise LookupError("Recurring rule not found or access denied.")

    recurring_repo.set_recurring_active(auth_user.user_id, int(recurring_id), bool(is_active))
    updated = recurring_repo.get_recurring_by_id(auth_user.user_id, int(recurring_id))
    if updated is None:
        raise RuntimeError("Failed to reload recurring rule.")
    return _normalize_recurring(updated)


def delete_recurring_rule(token: str | None, recurring_id: int) -> bool:
    """Delete a recurring rule owned strictly by the authenticated user."""
    auth_user = require_authenticated_user(token)
    deleted = recurring_repo.delete_recurring(auth_user.user_id, int(recurring_id))
    if not deleted:
        raise LookupError("Recurring rule not found or access denied.")
    return True


def get_upcoming_occurrences(
    auth_context: str | int,
    horizon_days: int = 30,
    reference_date: date | str | None = None,
) -> list[dict[str, Any]]:
    """Project upcoming occurrences within horizon_days for active recurring templates."""
    user_id = _resolve_user_id(auth_context)
    if isinstance(horizon_days, bool) or not isinstance(horizon_days, int) or horizon_days < 0:
        raise ValidationError("horizon_days must be a non-negative integer.")

    base_date = parse_date(reference_date, "Reference date") if reference_date else date.today()
    horizon_end = base_date + timedelta(days=horizon_days)

    active_rules = recurring_repo.list_recurring(user_id, active_only=True)
    occurrences: list[dict[str, Any]] = []

    for rule in active_rules:
        due = rule["next_due_date"]
        freq = str(rule["frequency"])
        while due <= horizon_end:
            if due >= base_date or due <= horizon_end:
                occurrences.append(
                    {
                        "recurring_id": int(rule["id"]),
                        "title": str(rule["title"]),
                        "category_id": int(rule["category_id"]),
                        "category_name": str(rule["category_name"]),
                        "tx_type": str(rule["tx_type"]),
                        "amount": float(rule["amount"]),
                        "frequency": freq,
                        "due_date": due,
                        "is_overdue": due < base_date,
                    }
                )
            due = advance_due_date(due, freq)

    occurrences.sort(key=lambda item: (item["due_date"], item["recurring_id"]))
    return occurrences


def post_due_recurring_transactions(
    auth_context: str | int,
    as_of_date: date | str | None = None,
) -> list[dict[str, Any]]:
    """Materialize all due active recurring rules up to as_of_date and advance next_due_date."""
    user_id = _resolve_user_id(auth_context)
    cutoff_date = parse_date(as_of_date, "As-of date") if as_of_date else date.today()

    active_rules = recurring_repo.list_recurring(user_id, active_only=True)
    posted: list[dict[str, Any]] = []

    for rule in active_rules:
        due = rule["next_due_date"]
        freq = str(rule["frequency"])
        rec_id = int(rule["id"])
        advanced = False

        while due <= cutoff_date:
            tx = transaction_repo.create_transaction(
                user_id=user_id,
                category_id=int(rule["category_id"]),
                tx_type=str(rule["tx_type"]),
                amount=rule["amount"],
                tx_date=due,
                description=f"[Recurring] {rule['title']}",
            )
            posted.append(
                {
                    "id": int(tx["id"]),
                    "recurring_id": rec_id,
                    "title": str(rule["title"]),
                    "category_id": int(tx["category_id"]),
                    "category_name": str(tx["category_name"]),
                    "tx_type": str(tx["tx_type"]),
                    "amount": float(tx["amount"]),
                    "tx_date": tx["tx_date"],
                    "description": str(tx["description"]),
                }
            )
            due = advance_due_date(due, freq)
            advanced = True

        if advanced:
            recurring_repo.update_next_due_date(user_id, rec_id, due)

    return posted
