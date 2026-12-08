"""Budget management and threshold alerting service (FR-05, FR-07)."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from src.auth.authorization import AuthorizationError, require_authenticated_user
from src.repositories import budget_repo, category_repo, transaction_repo
from src.services.validators import (
    ValidationError,
    parse_non_negative_amount,
    period_key_to_date_range,
)


def evaluate_budget_utilization(
    allocated_amount: Any,
    actual_spent: Any,
) -> dict[str, Any]:
    """Pure deterministic budget utilization & threshold status calculator (FR-07).

    Status rules:
    - allocated_amount == 0 -> utilization_pct = 0.0, status = "UNALLOCATED"
    - < 80%                 -> status = "OK"
    - 80% .. 99.99%         -> status = "WARNING"
    - >= 100%               -> status = "EXCEEDED" with overrun_amount
    """
    allocated = parse_non_negative_amount(allocated_amount, field_name="Allocated amount")
    spent = parse_non_negative_amount(actual_spent, field_name="Actual spent")

    remaining = allocated - spent
    if allocated == Decimal("0.00"):
        overrun = spent if spent > Decimal("0.00") else Decimal("0.00")
        return {
            "allocated_amount": float(allocated),
            "actual_spent": float(spent),
            "remaining_budget": float(remaining),
            "utilization_pct": 0.0,
            "status": "UNALLOCATED",
            "overrun_amount": float(overrun),
            "alert_message": "Budget has 0.00 allocated; set an allocation to track utilization.",
        }

    raw_pct = (spent / allocated) * Decimal("100")
    utilization_pct = round(float(raw_pct), 2)

    if spent >= allocated:
        status = "EXCEEDED"
        overrun = spent - allocated
        if overrun > Decimal("0.00"):
            alert = f"Budget exceeded by PKR {float(overrun):,.2f} ({utilization_pct:.1f}%)."
        else:
            alert = "Budget reached 100.0% capacity."
    elif raw_pct >= Decimal("80"):
        status = "WARNING"
        overrun = Decimal("0.00")
        alert = f"Warning: {utilization_pct:.1f}% of budget utilized (PKR {float(remaining):,.2f} left)."
    else:
        status = "OK"
        overrun = Decimal("0.00")
        alert = f"Within budget ({utilization_pct:.1f}% used, PKR {float(remaining):,.2f} remaining)."

    return {
        "allocated_amount": float(allocated),
        "actual_spent": float(spent),
        "remaining_budget": float(remaining),
        "utilization_pct": utilization_pct,
        "status": status,
        "overrun_amount": float(overrun),
        "alert_message": alert,
    }


def set_budget(
    token: str | None,
    period_type: str,
    period_key: str,
    allocated_amount: Any,
    savings_target: Any = 0,
    category_id: int | None = None,
) -> dict[str, Any]:
    """Create or update a monthly/weekly budget (category-specific or overall)."""
    auth_user = require_authenticated_user(token)
    p_type = (period_type or "").strip().lower()
    p_key = (period_key or "").strip()
    # Validate period format and resolvable dates
    period_key_to_date_range(p_type, p_key)

    alloc_dec = parse_non_negative_amount(allocated_amount, field_name="Allocated amount")
    savings_dec = parse_non_negative_amount(savings_target, field_name="Savings target")

    cat_id: int | None = None
    if category_id is not None:
        cat_id = int(category_id)
        category = category_repo.get_category_by_id(auth_user.user_id, cat_id)
        if category is None:
            raise AuthorizationError("Category does not exist or belongs to another user.")
        if str(category["type"]) != "expense":
            raise ValidationError("Budgets can only be assigned to expense categories or overall spend.")

    saved = budget_repo.upsert_budget(
        user_id=auth_user.user_id,
        category_id=cat_id,
        period_type=p_type,
        period_key=p_key,
        allocated_amount=alloc_dec,
        savings_target=savings_dec,
    )
    return _enrich_budget_row(auth_user.user_id, saved)


def _enrich_budget_row(user_id: int, budget_row: dict[str, Any]) -> dict[str, Any]:
    p_type = str(budget_row["period_type"])
    p_key = str(budget_row["period_key"])
    start_date, end_date = period_key_to_date_range(p_type, p_key)
    cat_id = int(budget_row["category_id"]) if budget_row["category_id"] is not None else None

    expense_rows = transaction_repo.list_transactions(
        user_id=user_id,
        start_date=start_date,
        end_date=end_date,
        tx_type="expense",
        category_id=cat_id,
    )
    actual_spent = sum((Decimal(str(r["amount"])) for r in expense_rows), Decimal("0.00"))
    metrics = evaluate_budget_utilization(budget_row["allocated_amount"], actual_spent)

    income_rows = transaction_repo.list_transactions(
        user_id=user_id,
        start_date=start_date,
        end_date=end_date,
        tx_type="income",
    )
    all_expense_rows = (
        expense_rows
        if cat_id is None
        else transaction_repo.list_transactions(
            user_id=user_id,
            start_date=start_date,
            end_date=end_date,
            tx_type="expense",
        )
    )
    period_income = sum((Decimal(str(r["amount"])) for r in income_rows), Decimal("0.00"))
    period_expenses = sum((Decimal(str(r["amount"])) for r in all_expense_rows), Decimal("0.00"))
    actual_savings = period_income - period_expenses
    savings_target_dec = Decimal(str(budget_row["savings_target"]))
    if savings_target_dec > Decimal("0.00"):
        savings_progress_pct = round(
            float((max(Decimal("0.00"), actual_savings) / savings_target_dec) * Decimal("100")),
            2,
        )
    else:
        savings_progress_pct = 0.0

    return {
        "id": int(budget_row["id"]),
        "user_id": int(budget_row["user_id"]),
        "category_id": cat_id,
        "category_name": budget_row.get("category_name") or "Overall Budget",
        "period_type": p_type,
        "period_key": p_key,
        "start_date": start_date,
        "end_date": end_date,
        "savings_target": float(savings_target_dec),
        "actual_savings": float(actual_savings),
        "savings_progress_pct": savings_progress_pct,
        **metrics,
    }


def list_budgets_with_status(
    token: str | None,
    period_type: str | None = None,
    period_key: str | None = None,
) -> list[dict[str, Any]]:
    """List user budgets enriched with live utilization percentage and alert status."""
    auth_user = require_authenticated_user(token)
    p_type = period_type.strip().lower() if period_type else None
    p_key = period_key.strip() if period_key else None
    if p_type and p_key:
        period_key_to_date_range(p_type, p_key)

    rows = budget_repo.list_budgets(
        user_id=auth_user.user_id,
        period_type=p_type,
        period_key=p_key,
    )
    return [_enrich_budget_row(auth_user.user_id, row) for row in rows]


def delete_budget(token: str | None, budget_id: int) -> bool:
    """Delete a budget owned strictly by the authenticated user."""
    auth_user = require_authenticated_user(token)
    deleted = budget_repo.delete_budget(auth_user.user_id, int(budget_id))
    if not deleted:
        raise LookupError("Budget not found or access denied.")
    return True
