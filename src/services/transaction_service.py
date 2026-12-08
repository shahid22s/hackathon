"""Transaction CRUD service with strict positive-amount and ownership checks (FR-03, FR-04)."""

from __future__ import annotations

from datetime import date
from typing import Any

from src.auth.authorization import AuthorizationError, require_authenticated_user
from src.repositories import category_repo, transaction_repo
from src.services.validators import (
    ValidationError,
    parse_date,
    parse_positive_amount,
    validate_tx_type,
)


def _normalize_tx(row: dict[str, Any]) -> dict[str, Any]:
    normalized = dict(row)
    normalized["id"] = int(row["id"])
    normalized["user_id"] = int(row["user_id"])
    normalized["category_id"] = int(row["category_id"])
    normalized["amount"] = float(row["amount"])
    return normalized


def _validate_owned_category(user_id: int, category_id: int, tx_type: str) -> dict[str, Any]:
    category = category_repo.get_category_by_id(user_id, int(category_id))
    if category is None:
        raise AuthorizationError(
            "Category does not exist or belongs to another user."
        )
    if str(category["type"]) != tx_type:
        raise ValidationError(
            f"Category '{category['name']}' is of type '{category['type']}', "
            f"cannot record '{tx_type}' transaction."
        )
    return category


def create_transaction(
    token: str | None,
    category_id: int,
    tx_type: str,
    amount: Any,
    tx_date: date | str,
    description: str = "",
) -> dict[str, Any]:
    """Create a validated income or expense transaction for the authenticated user."""
    auth_user = require_authenticated_user(token)
    clean_type = validate_tx_type(tx_type)
    clean_amount = parse_positive_amount(amount, field_name="Transaction amount")
    clean_date = parse_date(tx_date, field_name="Transaction date")
    clean_desc = (description or "").strip()[:255]

    _validate_owned_category(auth_user.user_id, int(category_id), clean_type)

    created = transaction_repo.create_transaction(
        user_id=auth_user.user_id,
        category_id=int(category_id),
        tx_type=clean_type,
        amount=clean_amount,
        tx_date=clean_date,
        description=clean_desc,
    )
    return _normalize_tx(created)


def get_transaction(token: str | None, transaction_id: int) -> dict[str, Any]:
    """Retrieve a single transaction owned by the authenticated user."""
    auth_user = require_authenticated_user(token)
    row = transaction_repo.get_transaction_by_id(auth_user.user_id, int(transaction_id))
    if row is None:
        raise LookupError("Transaction not found or access denied.")
    return _normalize_tx(row)


def list_transactions(
    token: str | None,
    start_date: date | str | None = None,
    end_date: date | str | None = None,
    tx_type: str | None = None,
    category_id: int | None = None,
    search_query: str | None = None,
) -> list[dict[str, Any]]:
    """List transactions belonging exclusively to the authenticated user."""
    auth_user = require_authenticated_user(token)
    s_date = parse_date(start_date, "Start date") if start_date is not None else None
    e_date = parse_date(end_date, "End date") if end_date is not None else None
    if s_date and e_date and s_date > e_date:
        raise ValidationError("Start date cannot be after end date.")

    clean_type = validate_tx_type(tx_type) if tx_type else None
    rows = transaction_repo.list_transactions(
        user_id=auth_user.user_id,
        start_date=s_date,
        end_date=e_date,
        tx_type=clean_type,
        category_id=int(category_id) if category_id is not None else None,
        search_query=search_query,
    )
    return [_normalize_tx(r) for r in rows]


def update_transaction(
    token: str | None,
    transaction_id: int,
    category_id: int,
    tx_type: str,
    amount: Any,
    tx_date: date | str,
    description: str = "",
) -> dict[str, Any]:
    """Update an existing transaction owned by the authenticated user."""
    auth_user = require_authenticated_user(token)
    existing = transaction_repo.get_transaction_by_id(auth_user.user_id, int(transaction_id))
    if existing is None:
        raise LookupError("Transaction not found or access denied.")

    clean_type = validate_tx_type(tx_type)
    clean_amount = parse_positive_amount(amount, field_name="Transaction amount")
    clean_date = parse_date(tx_date, field_name="Transaction date")
    clean_desc = (description or "").strip()[:255]

    _validate_owned_category(auth_user.user_id, int(category_id), clean_type)

    transaction_repo.update_transaction(
        user_id=auth_user.user_id,
        transaction_id=int(transaction_id),
        category_id=int(category_id),
        tx_type=clean_type,
        amount=clean_amount,
        tx_date=clean_date,
        description=clean_desc,
    )
    updated = transaction_repo.get_transaction_by_id(auth_user.user_id, int(transaction_id))
    if updated is None:
        raise RuntimeError("Failed to reload updated transaction.")
    return _normalize_tx(updated)


def delete_transaction(token: str | None, transaction_id: int) -> bool:
    """Delete a transaction owned strictly by the authenticated user."""
    auth_user = require_authenticated_user(token)
    deleted = transaction_repo.delete_transaction(auth_user.user_id, int(transaction_id))
    if not deleted:
        raise LookupError("Transaction not found or access denied.")
    return True
