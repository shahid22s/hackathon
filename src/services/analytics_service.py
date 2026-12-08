"""Financial period summaries, category breakdowns, and spending trends (FR-06, FR-08)."""

from __future__ import annotations

import calendar
from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal
from typing import Any

from src.auth.authorization import require_authenticated_user
from src.repositories import budget_repo, transaction_repo
from src.services.validators import (
    ValidationError,
    current_period_key,
    parse_date,
    validate_tx_type,
)


def calculate_financial_totals(transactions: list[dict[str, Any]]) -> dict[str, Any]:
    """Pure deterministic aggregator for income, expenses, net balance, and savings."""
    total_income = Decimal("0.00")
    total_expenses = Decimal("0.00")

    for tx in transactions:
        tx_type = str(tx.get("tx_type", "")).strip().lower()
        amt = Decimal(str(tx.get("amount", "0"))).quantize(Decimal("0.01"))
        if tx_type == "income":
            total_income += amt
        elif tx_type == "expense":
            total_expenses += amt
        else:
            raise ValidationError(f"Unknown tx_type in aggregation: {tx_type!r}")

    net_balance = total_income - total_expenses
    positive_savings = max(Decimal("0.00"), net_balance)
    savings_rate_pct = (
        round(float((net_balance / total_income) * Decimal("100")), 2)
        if total_income > Decimal("0.00")
        else 0.0
    )

    return {
        "total_income": float(total_income),
        "total_expenses": float(total_expenses),
        "net_balance": float(net_balance),
        "savings": float(positive_savings),
        "savings_rate_pct": savings_rate_pct,
        "transaction_count": len(transactions),
    }


def resolve_period_bounds(
    period_mode: str = "month",
    reference_date: date | str | None = None,
    start_date: date | str | None = None,
    end_date: date | str | None = None,
) -> tuple[date | None, date | None]:
    """Resolve day, week, month, custom, or all period bounds."""
    mode = (period_mode or "month").strip().lower()
    ref = parse_date(reference_date, "Reference date") if reference_date else date.today()

    if mode == "day":
        return ref, ref
    if mode == "week":
        monday = ref - timedelta(days=ref.weekday())
        sunday = monday + timedelta(days=6)
        return monday, sunday
    if mode == "month":
        last_day = calendar.monthrange(ref.year, ref.month)[1]
        return date(ref.year, ref.month, 1), date(ref.year, ref.month, last_day)
    if mode == "custom":
        if start_date is None or end_date is None:
            raise ValidationError("Custom period requires both start_date and end_date.")
        s_date = parse_date(start_date, "Start date")
        e_date = parse_date(end_date, "End date")
        if s_date > e_date:
            raise ValidationError("Start date cannot be after end date.")
        return s_date, e_date
    if mode == "all":
        return None, None

    raise ValidationError("period_mode must be one of: 'day', 'week', 'month', 'custom', 'all'.")


def get_period_summary(
    token: str | None,
    period_mode: str = "month",
    reference_date: date | str | None = None,
    start_date: date | str | None = None,
    end_date: date | str | None = None,
) -> dict[str, Any]:
    """Compute income, expenses, net balance, and savings-target progress for a period."""
    auth_user = require_authenticated_user(token)
    s_date, e_date = resolve_period_bounds(
        period_mode=period_mode,
        reference_date=reference_date,
        start_date=start_date,
        end_date=end_date,
    )
    rows = transaction_repo.list_transactions(
        user_id=auth_user.user_id,
        start_date=s_date,
        end_date=e_date,
    )
    totals = calculate_financial_totals(rows)

    # Resolve applicable savings target from matching overall budget if present
    mode = (period_mode or "month").strip().lower()
    ref_for_budget = s_date or date.today()
    savings_target = Decimal("0.00")

    if mode in ("month", "week"):
        b_type = "monthly" if mode == "month" else "weekly"
        p_key = current_period_key(b_type, ref_for_budget)
        overall_budget = budget_repo.get_budget_by_scope(
            user_id=auth_user.user_id,
            category_id=None,
            period_type=b_type,
            period_key=p_key,
        )
        if overall_budget is not None:
            savings_target = Decimal(str(overall_budget["savings_target"]))
        else:
            period_budgets = budget_repo.list_budgets(
                user_id=auth_user.user_id,
                period_type=b_type,
                period_key=p_key,
            )
            savings_target = sum(
                (Decimal(str(b["savings_target"])) for b in period_budgets),
                Decimal("0.00"),
            )

    savings_dec = Decimal(str(totals["savings"]))
    if savings_target > Decimal("0.00"):
        savings_target_progress_pct = round(
            float((savings_dec / savings_target) * Decimal("100")),
            2,
        )
    else:
        savings_target_progress_pct = 0.0

    return {
        **totals,
        "period_mode": mode,
        "start_date": s_date,
        "end_date": e_date,
        "savings_target": float(savings_target),
        "savings_target_progress_pct": savings_target_progress_pct,
    }


def get_category_breakdown(
    token: str | None,
    tx_type: str = "expense",
    start_date: date | str | None = None,
    end_date: date | str | None = None,
) -> list[dict[str, Any]]:
    """Aggregate transactions by category with share percentages for the authenticated user."""
    auth_user = require_authenticated_user(token)
    clean_type = validate_tx_type(tx_type)
    s_date = parse_date(start_date, "Start date") if start_date is not None else None
    e_date = parse_date(end_date, "End date") if end_date is not None else None
    if s_date and e_date and s_date > e_date:
        raise ValidationError("Start date cannot be after end date.")

    rows = transaction_repo.list_transactions(
        user_id=auth_user.user_id,
        start_date=s_date,
        end_date=e_date,
        tx_type=clean_type,
    )

    grouped_amount: dict[tuple[int, str], Decimal] = defaultdict(lambda: Decimal("0.00"))
    grouped_count: dict[tuple[int, str], int] = defaultdict(int)
    grand_total = Decimal("0.00")

    for row in rows:
        key = (int(row["category_id"]), str(row["category_name"]))
        amt = Decimal(str(row["amount"]))
        grouped_amount[key] += amt
        grouped_count[key] += 1
        grand_total += amt

    breakdown: list[dict[str, Any]] = []
    for (cat_id, cat_name), total_amt in grouped_amount.items():
        share = (
            round(float((total_amt / grand_total) * Decimal("100")), 2)
            if grand_total > Decimal("0.00")
            else 0.0
        )
        breakdown.append(
            {
                "category_id": cat_id,
                "category_name": cat_name,
                "tx_type": clean_type,
                "total_amount": float(total_amt),
                "transaction_count": grouped_count[(cat_id, cat_name)],
                "share_pct": share,
            }
        )

    breakdown.sort(key=lambda item: item["total_amount"], reverse=True)
    return breakdown


def get_spending_trends(
    token: str | None,
    granularity: str = "monthly",
    start_date: date | str | None = None,
    end_date: date | str | None = None,
) -> list[dict[str, Any]]:
    """Build chronological income, expense, and net trend buckets ('monthly' or 'weekly')."""
    auth_user = require_authenticated_user(token)
    gran = (granularity or "monthly").strip().lower()
    if gran not in ("monthly", "weekly", "daily"):
        raise ValidationError("granularity must be 'monthly', 'weekly', or 'daily'.")

    s_date = parse_date(start_date, "Start date") if start_date is not None else None
    e_date = parse_date(end_date, "End date") if end_date is not None else None
    if s_date and e_date and s_date > e_date:
        raise ValidationError("Start date cannot be after end date.")

    rows = transaction_repo.list_transactions(
        user_id=auth_user.user_id,
        start_date=s_date,
        end_date=e_date,
    )

    buckets: dict[str, dict[str, Decimal]] = defaultdict(
        lambda: {"income": Decimal("0.00"), "expense": Decimal("0.00")}
    )

    for row in rows:
        tx_dt: date = row["tx_date"]
        if gran == "monthly":
            bucket_key = f"{tx_dt.year:04d}-{tx_dt.month:02d}"
        elif gran == "weekly":
            iso_y, iso_w, _ = tx_dt.isocalendar()
            bucket_key = f"{iso_y:04d}-W{iso_w:02d}"
        else:
            bucket_key = tx_dt.isoformat()

        amt = Decimal(str(row["amount"]))
        if str(row["tx_type"]) == "income":
            buckets[bucket_key]["income"] += amt
        else:
            buckets[bucket_key]["expense"] += amt

    trend_series: list[dict[str, Any]] = []
    for period_label in sorted(buckets.keys()):
        inc = buckets[period_label]["income"]
        exp = buckets[period_label]["expense"]
        trend_series.append(
            {
                "period": period_label,
                "income": float(inc),
                "expense": float(exp),
                "net": float(inc - exp),
            }
        )
    return trend_series
