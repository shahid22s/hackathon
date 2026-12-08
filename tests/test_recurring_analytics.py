"""Tests for period summaries, category breakdown, trends, and recurring rules engine."""

from __future__ import annotations

from datetime import date

from src.services import (
    analytics_service,
    auth_service,
    budget_service,
    category_service,
    recurring_service,
    transaction_service,
)
from src.services.analytics_service import calculate_financial_totals
from src.services.recurring_service import advance_due_date


def test_calculate_financial_totals_normal_empty_and_boundary() -> None:
    # Empty list -> zero totals, no ZeroDivisionError
    empty_res = calculate_financial_totals([])
    assert empty_res == {
        "total_income": 0.0,
        "total_expenses": 0.0,
        "net_balance": 0.0,
        "savings": 0.0,
        "savings_rate_pct": 0.0,
        "transaction_count": 0,
    }

    # Normal positive savings
    normal_res = calculate_financial_totals(
        [
            {"tx_type": "income", "amount": "100000.00"},
            {"tx_type": "expense", "amount": "35000.25"},
            {"tx_type": "expense", "amount": "14999.75"},
        ]
    )
    assert normal_res["total_income"] == 100000.0
    assert normal_res["total_expenses"] == 50000.0
    assert normal_res["net_balance"] == 50000.0
    assert normal_res["savings"] == 50000.0
    assert normal_res["savings_rate_pct"] == 50.0

    # Boundary single-cent & deficit case (expenses > income -> savings clamped to 0.0, negative net)
    deficit_res = calculate_financial_totals(
        [
            {"tx_type": "income", "amount": "0.01"},
            {"tx_type": "expense", "amount": "100.01"},
        ]
    )
    assert deficit_res["net_balance"] == -100.0
    assert deficit_res["savings"] == 0.0


def test_period_summaries_breakdown_and_spending_trends() -> None:
    reg = auth_service.register_user("Analytics User", "analytics@example.com", "Pass@1234", seed_defaults=False)
    token = reg["token"]
    sal = category_service.create_category(token, "Salary", "income")["id"]
    food = category_service.create_category(token, "Food", "expense")["id"]
    util = category_service.create_category(token, "Utilities", "expense")["id"]

    # November transactions
    transaction_service.create_transaction(token, sal, "income", 100000, "2026-11-01", "Nov Pay")
    transaction_service.create_transaction(token, food, "expense", 30000, "2026-11-10", "Nov Food")

    # December transactions
    transaction_service.create_transaction(token, sal, "income", 120000, "2026-12-08", "Dec Pay")
    transaction_service.create_transaction(token, food, "expense", 30000, "2026-12-08", "Dec Food")
    transaction_service.create_transaction(token, util, "expense", 10000, "2026-12-09", "Dec Power")

    budget_service.set_budget(
        token, "monthly", "2026-12", allocated_amount=90000, savings_target=100000, category_id=None
    )

    # Monthly summary for Dec 2026
    dec_sum = analytics_service.get_period_summary(token, period_mode="month", reference_date="2026-12-15")
    assert dec_sum["total_income"] == 120000.0
    assert dec_sum["total_expenses"] == 40000.0
    assert dec_sum["net_balance"] == 80000.0
    assert dec_sum["savings_target"] == 100000.0
    assert dec_sum["savings_target_progress_pct"] == 80.0

    # Daily summary for 2026-12-08 excludes 2026-12-09
    day_sum = analytics_service.get_period_summary(token, period_mode="day", reference_date="2026-12-08")
    assert day_sum["total_expenses"] == 30000.0

    # Category breakdown shares
    breakdown = analytics_service.get_category_breakdown(
        token, tx_type="expense", start_date="2026-12-01", end_date="2026-12-31"
    )
    assert len(breakdown) == 2
    assert breakdown[0]["category_name"] == "Food"
    assert breakdown[0]["share_pct"] == 75.0
    assert breakdown[1]["category_name"] == "Utilities"
    assert breakdown[1]["share_pct"] == 25.0

    # Monthly trends chronological order
    trends = analytics_service.get_spending_trends(token, granularity="monthly")
    assert [t["period"] for t in trends] == ["2026-11", "2026-12"]
    assert trends[0]["net"] == 70000.0
    assert trends[1]["net"] == 80000.0


def test_recurring_schedule_projection_and_due_posting() -> None:
    # End-of-month clamping check: Jan 31 -> Feb 28 (non-leap 2026)
    assert advance_due_date(date(2026, 1, 31), "monthly") == date(2026, 2, 28)
    assert advance_due_date(date(2026, 12, 1), "weekly") == date(2026, 12, 8)

    reg = auth_service.register_user("Rec User", "recurring@example.com", "Pass@1234", seed_defaults=False)
    token = reg["token"]
    user_id = reg["user"]["id"]
    rent_cat = category_service.create_category(token, "Rent", "expense")["id"]
    fuel_cat = category_service.create_category(token, "Fuel", "expense")["id"]

    r_monthly = recurring_service.create_recurring_rule(
        token=token,
        category_id=rent_cat,
        title="Monthly Flat Rent",
        tx_type="expense",
        amount=50000,
        frequency="monthly",
        next_due_date="2026-12-01",
    )
    r_weekly = recurring_service.create_recurring_rule(
        token=token,
        category_id=fuel_cat,
        title="Weekly Fuel",
        tx_type="expense",
        amount=3000,
        frequency="weekly",
        next_due_date="2026-12-01",
    )
    # Paused rule must not project or auto-post
    r_paused = recurring_service.create_recurring_rule(
        token=token,
        category_id=fuel_cat,
        title="Paused Subscription",
        tx_type="expense",
        amount=1500,
        frequency="monthly",
        next_due_date="2026-12-01",
        is_active=False,
    )
    assert r_paused["is_active"] is False

    # Upcoming occurrences within 15 days from 2026-12-01:
    # Monthly: Dec 1 (1x) ; Weekly: Dec 1, Dec 8, Dec 15 (3x) -> total 4
    upcoming = recurring_service.get_upcoming_occurrences(
        user_id, horizon_days=14, reference_date="2026-12-01"
    )
    assert len(upcoming) == 4

    # Post due transactions as of 2026-12-08:
    # Monthly posts Dec 1 -> next_due_date advances to 2027-01-01
    # Weekly posts Dec 1 AND Dec 8 -> next_due_date advances to 2026-12-15
    posted = recurring_service.post_due_recurring_transactions(
        user_id, as_of_date="2026-12-08"
    )
    assert len(posted) == 3

    # Re-running on same as_of_date is idempotent (0 new posts)
    posted_again = recurring_service.post_due_recurring_transactions(
        token, as_of_date="2026-12-08"
    )
    assert posted_again == []

    rules_after = {r["id"]: r for r in recurring_service.list_recurring_rules(token)}
    assert rules_after[r_monthly["id"]]["next_due_date"] == date(2027, 1, 1)
    assert rules_after[r_weekly["id"]]["next_due_date"] == date(2026, 12, 15)

    all_txs = transaction_service.list_transactions(token)
    assert len(all_txs) == 3
