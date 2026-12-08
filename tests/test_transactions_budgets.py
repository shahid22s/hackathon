"""Tests for transaction CRUD, strict positive amount validation, and budget thresholds."""

from __future__ import annotations

from datetime import date

import pytest

from src.services import (
    auth_service,
    budget_service,
    category_service,
    transaction_service,
)
from src.services.budget_service import evaluate_budget_utilization
from src.services.validators import ValidationError


def _setup_user(email: str = "txuser@example.com") -> tuple[str, dict[str, int]]:
    reg = auth_service.register_user("Tx Tester", email, "Pass@1234", seed_defaults=False)
    token = reg["token"]
    inc_cat = category_service.create_category(token, "Salary", "income")
    exp_groc = category_service.create_category(token, "Groceries", "expense")
    exp_rent = category_service.create_category(token, "Rent", "expense")
    return token, {
        "salary": inc_cat["id"],
        "groceries": exp_groc["id"],
        "rent": exp_rent["id"],
    }


@pytest.mark.parametrize(
    "invalid_amount",
    [0, 0.0, "0", "0.00", -0.01, -500, "-10", float("nan"), float("inf"), float("-inf"), "", "abc", None, True],
)
def test_transaction_rejects_zero_negative_nan_and_non_numeric_amounts(
    invalid_amount: object,
) -> None:
    token, cats = _setup_user("amountcheck@example.com")
    with pytest.raises(ValidationError):
        transaction_service.create_transaction(
            token=token,
            category_id=cats["groceries"],
            tx_type="expense",
            amount=invalid_amount,
            tx_date=date(2026, 12, 5),
            description="Invalid amount attempt",
        )


def test_transaction_full_crud_and_date_filtering() -> None:
    token, cats = _setup_user("crud@example.com")

    t1 = transaction_service.create_transaction(
        token, cats["salary"], "income", "150000.50", "2026-11-01", "Nov Salary"
    )
    t2 = transaction_service.create_transaction(
        token, cats["groceries"], "expense", 12500, "2026-11-15", "Mid-month groceries"
    )
    t3 = transaction_service.create_transaction(
        token, cats["rent"], "expense", 60000, "2026-12-01", "Dec Apartment Rent"
    )

    assert t1["amount"] == 150000.50
    assert t2["category_name"] == "Groceries"

    # Boundary date filtering: [2026-11-01 .. 2026-11-30] includes t1 & t2, excludes t3
    nov_txs = transaction_service.list_transactions(
        token, start_date="2026-11-01", end_date="2026-11-30"
    )
    assert {tx["id"] for tx in nov_txs} == {t1["id"], t2["id"]}

    # Keyword & type filter
    rent_only = transaction_service.list_transactions(
        token, tx_type="expense", search_query="Apartment"
    )
    assert len(rent_only) == 1 and rent_only[0]["id"] == t3["id"]

    # Reject inverted date filter
    with pytest.raises(ValidationError):
        transaction_service.list_transactions(
            token, start_date="2026-12-10", end_date="2026-12-01"
        )

    # Reject category type mismatch (income category used for expense)
    with pytest.raises(ValidationError):
        transaction_service.create_transaction(
            token, cats["salary"], "expense", 1000, "2026-12-02", "Mismatched type"
        )

    # Update transaction
    updated = transaction_service.update_transaction(
        token=token,
        transaction_id=t2["id"],
        category_id=cats["groceries"],
        tx_type="expense",
        amount=14999.99,
        tx_date="2026-11-16",
        description="Updated grocery total",
    )
    assert updated["amount"] == 14999.99
    assert updated["description"] == "Updated grocery total"
    assert updated["tx_date"] == date(2026, 11, 16)

    # Delete transaction
    assert transaction_service.delete_transaction(token, t2["id"]) is True
    with pytest.raises(LookupError):
        transaction_service.get_transaction(token, t2["id"])


@pytest.mark.parametrize(
    ("allocated", "spent", "expected_status", "expected_pct", "expected_overrun"),
    [
        (10000, 0, "OK", 0.0, 0.0),
        (10000, 7999, "OK", 79.99, 0.0),
        (10000, 8000, "WARNING", 80.0, 0.0),
        (10000, 9999, "WARNING", 99.99, 0.0),
        (10000, 10000, "EXCEEDED", 100.0, 0.0),
        (10000, 12500, "EXCEEDED", 125.0, 2500.0),
        (0, 0, "UNALLOCATED", 0.0, 0.0),
        (0, 3500, "UNALLOCATED", 0.0, 3500.0),
    ],
)
def test_budget_utilization_thresholds_and_zero_allocation(
    allocated: float,
    spent: float,
    expected_status: str,
    expected_pct: float,
    expected_overrun: float,
) -> None:
    res = evaluate_budget_utilization(allocated, spent)
    assert res["status"] == expected_status
    assert res["utilization_pct"] == expected_pct
    assert res["overrun_amount"] == expected_overrun
    assert res["remaining_budget"] == float(allocated - spent)


def test_persisted_monthly_and_weekly_budgets_with_live_transactions() -> None:
    token, cats = _setup_user("budgeter@example.com")

    transaction_service.create_transaction(
        token, cats["salary"], "income", 200000, "2026-12-01", "Salary"
    )
    transaction_service.create_transaction(
        token, cats["groceries"], "expense", 34000, "2026-12-08", "Groceries"
    )
    transaction_service.create_transaction(
        token, cats["rent"], "expense", 66000, "2026-12-08", "Rent"
    )

    # Category WARNING budget (34,000 / 40,000 = 85%)
    groc_b = budget_service.set_budget(
        token=token,
        period_type="monthly",
        period_key="2026-12",
        allocated_amount=40000,
        category_id=cats["groceries"],
    )
    assert groc_b["status"] == "WARNING"
    assert groc_b["utilization_pct"] == 85.0

    # Category EXCEEDED budget (66,000 / 60,000 = 110%)
    rent_b = budget_service.set_budget(
        token=token,
        period_type="monthly",
        period_key="2026-12",
        allocated_amount=60000,
        category_id=cats["rent"],
    )
    assert rent_b["status"] == "EXCEEDED"
    assert rent_b["overrun_amount"] == 6000.0

    # Overall monthly budget (100,000 / 150,000 = 66.67% -> OK) + savings target 80,000
    overall_b = budget_service.set_budget(
        token=token,
        period_type="monthly",
        period_key="2026-12",
        allocated_amount=150000,
        savings_target=80000,
        category_id=None,
    )
    assert overall_b["status"] == "OK"
    assert overall_b["actual_savings"] == 100000.0
    assert overall_b["savings_progress_pct"] == 125.0

    # Upserting overall budget updates existing row rather than creating duplicate NULL rows
    overall_b2 = budget_service.set_budget(
        token=token,
        period_type="monthly",
        period_key="2026-12",
        allocated_amount=160000,
        savings_target=80000,
        category_id=None,
    )
    assert overall_b2["id"] == overall_b["id"]

    # Weekly budget check (2026-12-08 is in ISO week 2026-W50)
    weekly_b = budget_service.set_budget(
        token=token,
        period_type="weekly",
        period_key="2026-W50",
        allocated_amount=0,
        category_id=None,
    )
    assert weekly_b["status"] == "UNALLOCATED"
    assert weekly_b["utilization_pct"] == 0.0


def test_deliberate_ci_failure() -> None:
    assert False, "Deliberate CI failure evidence"
