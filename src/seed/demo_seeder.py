"""Idempotent demo seeder for finance_demo with 2 fictional Pakistani users (PKR)."""

from __future__ import annotations

import calendar
from datetime import date, timedelta
from decimal import Decimal
from typing import Any

from src.auth.jwt_handler import hash_password
from src.config import load_config
from src.db.database import init_db
from src.repositories import (
    budget_repo,
    category_repo,
    recurring_repo,
    transaction_repo,
    user_repo,
)
from src.services.validators import current_period_key

DEMO_USERS: list[dict[str, str]] = [
    {
        "full_name": "Ayesha Khan",
        "email": "ayesha.demo@example.com",
        "password": "Demo@1234",
    },
    {
        "full_name": "Bilal Ahmed",
        "email": "bilal.demo@example.com",
        "password": "Demo@1234",
    },
]


def _shift_month(ref: date, months_back: int, day_of_month: int) -> date:
    """Return a valid date N calendar months before ref, clamping day safely."""
    total_months = (ref.year * 12 + (ref.month - 1)) - months_back
    year = total_months // 12
    month = (total_months % 12) + 1
    max_day = calendar.monthrange(year, month)[1]
    return date(year, month, min(day_of_month, max_day))


def _ensure_categories(
    user_id: int,
    specs: list[tuple[str, str]],
) -> dict[tuple[str, str], int]:
    mapping: dict[tuple[str, str], int] = {}
    for name, ctype in specs:
        existing = category_repo.get_category_by_name_and_type(user_id, name, ctype)
        if existing is None:
            existing = category_repo.create_category(user_id, name, ctype)
        mapping[(name, ctype)] = int(existing["id"])
    return mapping


def _seed_ayesha(user_id: int, today: date) -> dict[str, int]:
    cat_specs = [
        ("Salary", "income"),
        ("Freelance UX Consulting", "income"),
        ("Rent & Maintenance", "expense"),
        ("Groceries & Kitchen", "expense"),
        ("Utilities & Fiber", "expense"),
        ("Transport & Ride-Hail", "expense"),
        ("Dining & Cafes", "expense"),
        ("Health & Fitness", "expense"),
    ]
    cats = _ensure_categories(user_id, cat_specs)

    existing_txs = transaction_repo.list_transactions(user_id=user_id)
    tx_created = 0
    if not existing_txs:
        # 5 months of realistic PKR transactions (M-4 .. M0)
        for m_back in range(4, -1, -1):
            # Monthly Salary & Freelance income
            transaction_repo.create_transaction(
                user_id=user_id,
                category_id=cats[("Salary", "income")],
                tx_type="income",
                amount=Decimal("245000.00"),
                tx_date=_shift_month(today, m_back, 1),
                description="Monthly software engineering salary",
            )
            transaction_repo.create_transaction(
                user_id=user_id,
                category_id=cats[("Freelance UX Consulting", "income")],
                tx_type="income",
                amount=Decimal(str(35000 + (m_back % 3) * 10000)),
                tx_date=_shift_month(today, m_back, 12 if m_back > 0 else min(today.day, 6)),
                description="Design audit retainer payout",
            )

            # Monthly Expenses across 6 categories
            d_early = 2 if m_back == 0 else 3
            d_mid = min(today.day, 5) if m_back == 0 else 14
            d_late = min(today.day, 7) if m_back == 0 else 23

            transaction_repo.create_transaction(
                user_id=user_id,
                category_id=cats[("Rent & Maintenance", "expense")],
                tx_type="expense",
                amount=Decimal("75000.00"),
                tx_date=_shift_month(today, m_back, d_early),
                description="Apartment rent & society charges",
            )
            # Current month Groceries calibrated to 88% of 40,000 PKR -> WARNING status
            groc_amt = Decimal("35200.00") if m_back == 0 else Decimal(str(31000 + m_back * 1500))
            transaction_repo.create_transaction(
                user_id=user_id,
                category_id=cats[("Groceries & Kitchen", "expense")],
                tx_type="expense",
                amount=groc_amt,
                tx_date=_shift_month(today, m_back, d_mid),
                description="Supermarket & fresh produce",
            )
            transaction_repo.create_transaction(
                user_id=user_id,
                category_id=cats[("Utilities & Fiber", "expense")],
                tx_type="expense",
                amount=Decimal(str(18500 + (m_back % 2) * 2200)),
                tx_date=_shift_month(today, m_back, d_mid),
                description="LESCO electricity, gas & stormfiber bill",
            )
            transaction_repo.create_transaction(
                user_id=user_id,
                category_id=cats[("Transport & Ride-Hail", "expense")],
                tx_type="expense",
                amount=Decimal("14500.00"),
                tx_date=_shift_month(today, m_back, d_late),
                description="Fuel & daily commute rides",
            )
            # Current month Dining calibrated to 125% of 20,000 PKR -> EXCEEDED status
            dining_amt = Decimal("25000.00") if m_back == 0 else Decimal("15500.00")
            transaction_repo.create_transaction(
                user_id=user_id,
                category_id=cats[("Dining & Cafes", "expense")],
                tx_type="expense",
                amount=dining_amt,
                tx_date=_shift_month(today, m_back, min(today.day, d_late)),
                description="Team dinner & specialty coffee",
            )
            transaction_repo.create_transaction(
                user_id=user_id,
                category_id=cats[("Health & Fitness", "expense")],
                tx_type="expense",
                amount=Decimal("9500.00"),
                tx_date=_shift_month(today, m_back, d_early),
                description="Gym membership & pharmacy",
            )
            tx_created += 8

    # Monthly & Weekly Budgets (including WARNING and EXCEEDED)
    month_key = current_period_key("monthly", today)
    week_key = current_period_key("weekly", today)

    budget_repo.upsert_budget(
        user_id=user_id,
        category_id=None,
        period_type="monthly",
        period_key=month_key,
        allocated_amount=Decimal("220000.00"),
        savings_target=Decimal("75000.00"),
    )
    budget_repo.upsert_budget(
        user_id=user_id,
        category_id=cats[("Groceries & Kitchen", "expense")],
        period_type="monthly",
        period_key=month_key,
        allocated_amount=Decimal("40000.00"),  # 35,200 / 40,000 = 88.0% -> WARNING
        savings_target=Decimal("0.00"),
    )
    budget_repo.upsert_budget(
        user_id=user_id,
        category_id=cats[("Dining & Cafes", "expense")],
        period_type="monthly",
        period_key=month_key,
        allocated_amount=Decimal("20000.00"),  # 25,000 / 20,000 = 125.0% -> EXCEEDED
        savings_target=Decimal("0.00"),
    )
    budget_repo.upsert_budget(
        user_id=user_id,
        category_id=cats[("Utilities & Fiber", "expense")],
        period_type="monthly",
        period_key=month_key,
        allocated_amount=Decimal("28000.00"),  # 18,500 / 28,000 = 66.1% -> OK
        savings_target=Decimal("0.00"),
    )
    budget_repo.upsert_budget(
        user_id=user_id,
        category_id=None,
        period_type="weekly",
        period_key=week_key,
        allocated_amount=Decimal("55000.00"),
        savings_target=Decimal("15000.00"),
    )

    existing_rec = recurring_repo.list_recurring(user_id=user_id)
    if not existing_rec:
        recurring_repo.create_recurring(
            user_id=user_id,
            category_id=cats[("Salary", "income")],
            title="Monthly Tech Salary Credit",
            tx_type="income",
            amount=Decimal("245000.00"),
            frequency="monthly",
            next_due_date=_shift_month(today, -1, 1),
            is_active=True,
        )
        recurring_repo.create_recurring(
            user_id=user_id,
            category_id=cats[("Rent & Maintenance", "expense")],
            title="Gulberg Apartment Rent",
            tx_type="expense",
            amount=Decimal("75000.00"),
            frequency="monthly",
            next_due_date=_shift_month(today, -1, 3),
            is_active=True,
        )
        recurring_repo.create_recurring(
            user_id=user_id,
            category_id=cats[("Transport & Ride-Hail", "expense")],
            title="Weekly Commute Fuel Top-Up",
            tx_type="expense",
            amount=Decimal("4200.00"),
            frequency="weekly",
            next_due_date=today + timedelta(days=4),
            is_active=True,
        )

    return {"transactions_seeded": tx_created}


def _seed_bilal(user_id: int, today: date) -> dict[str, int]:
    cat_specs = [
        ("Business Revenue", "income"),
        ("Dividend Payouts", "income"),
        ("Office & Co-Working", "expense"),
        ("Household Groceries", "expense"),
        ("Electricity & Solar Net", "expense"),
        ("Vehicle Fuel & Care", "expense"),
        ("Education & Books", "expense"),
        ("Family Dining", "expense"),
    ]
    cats = _ensure_categories(user_id, cat_specs)

    existing_txs = transaction_repo.list_transactions(user_id=user_id)
    tx_created = 0
    if not existing_txs:
        for m_back in range(4, -1, -1):
            d_early = 2 if m_back == 0 else 4
            d_mid = min(today.day, 5) if m_back == 0 else 15
            d_late = min(today.day, 7) if m_back == 0 else 25

            transaction_repo.create_transaction(
                user_id=user_id,
                category_id=cats[("Business Revenue", "income")],
                tx_type="income",
                amount=Decimal(str(310000 + (m_back % 2) * 20000)),
                tx_date=_shift_month(today, m_back, 1),
                description="E-commerce agency monthly settlement",
            )
            transaction_repo.create_transaction(
                user_id=user_id,
                category_id=cats[("Dividend Payouts", "income")],
                tx_type="income",
                amount=Decimal("22000.00"),
                tx_date=_shift_month(today, m_back, d_mid),
                description="PSX dividend distribution",
            )
            transaction_repo.create_transaction(
                user_id=user_id,
                category_id=cats[("Office & Co-Working", "expense")],
                tx_type="expense",
                amount=Decimal("55000.00"),
                tx_date=_shift_month(today, m_back, d_early),
                description="Co-working desk & cloud tools",
            )
            transaction_repo.create_transaction(
                user_id=user_id,
                category_id=cats[("Household Groceries", "expense")],
                tx_type="expense",
                amount=Decimal("48000.00"),
                tx_date=_shift_month(today, m_back, d_mid),
                description="Monthly family grocery run",
            )
            transaction_repo.create_transaction(
                user_id=user_id,
                category_id=cats[("Electricity & Solar Net", "expense")],
                tx_type="expense",
                amount=Decimal("16000.00"),
                tx_date=_shift_month(today, m_back, d_mid),
                description="K-Electric & broadband",
            )
            # Current month Vehicle Fuel calibrated to 90% of 30,000 -> WARNING
            fuel_amt = Decimal("27000.00") if m_back == 0 else Decimal("23000.00")
            transaction_repo.create_transaction(
                user_id=user_id,
                category_id=cats[("Vehicle Fuel & Care", "expense")],
                tx_type="expense",
                amount=fuel_amt,
                tx_date=_shift_month(today, m_back, d_late),
                description="Petrol & periodic oil service",
            )
            transaction_repo.create_transaction(
                user_id=user_id,
                category_id=cats[("Education & Books", "expense")],
                tx_type="expense",
                amount=Decimal("19500.00"),
                tx_date=_shift_month(today, m_back, d_early),
                description="Certifications & technical books",
            )
            # Current month Family Dining calibrated to 116% of 25,000 -> EXCEEDED
            fam_dining = Decimal("29000.00") if m_back == 0 else Decimal("18000.00")
            transaction_repo.create_transaction(
                user_id=user_id,
                category_id=cats[("Family Dining", "expense")],
                tx_type="expense",
                amount=fam_dining,
                tx_date=_shift_month(today, m_back, d_late),
                description="Weekend family dinner outing",
            )
            tx_created += 8

    month_key = current_period_key("monthly", today)
    week_key = current_period_key("weekly", today)

    budget_repo.upsert_budget(
        user_id=user_id,
        category_id=None,
        period_type="monthly",
        period_key=month_key,
        allocated_amount=Decimal("240000.00"),
        savings_target=Decimal("100000.00"),
    )
    budget_repo.upsert_budget(
        user_id=user_id,
        category_id=cats[("Vehicle Fuel & Care", "expense")],
        period_type="monthly",
        period_key=month_key,
        allocated_amount=Decimal("30000.00"),  # 27,000 / 30,000 = 90.0% -> WARNING
        savings_target=Decimal("0.00"),
    )
    budget_repo.upsert_budget(
        user_id=user_id,
        category_id=cats[("Family Dining", "expense")],
        period_type="monthly",
        period_key=month_key,
        allocated_amount=Decimal("25000.00"),  # 29,000 / 25,000 = 116.0% -> EXCEEDED
        savings_target=Decimal("0.00"),
    )
    budget_repo.upsert_budget(
        user_id=user_id,
        category_id=None,
        period_type="weekly",
        period_key=week_key,
        allocated_amount=Decimal("60000.00"),
        savings_target=Decimal("20000.00"),
    )

    existing_rec = recurring_repo.list_recurring(user_id=user_id)
    if not existing_rec:
        recurring_repo.create_recurring(
            user_id=user_id,
            category_id=cats[("Office & Co-Working", "expense")],
            title="Monthly Co-Working Membership",
            tx_type="expense",
            amount=Decimal("55000.00"),
            frequency="monthly",
            next_due_date=_shift_month(today, -1, 4),
            is_active=True,
        )
        recurring_repo.create_recurring(
            user_id=user_id,
            category_id=cats[("Household Groceries", "expense")],
            title="Weekly Fresh Produce Delivery",
            tx_type="expense",
            amount=Decimal("8500.00"),
            frequency="weekly",
            next_due_date=today + timedelta(days=3),
            is_active=True,
        )

    return {"transactions_seeded": tx_created}


def seed_demo_data(reference_date: date | None = None) -> dict[str, Any]:
    """Idempotently initialize schema and seed demo users into finance_demo."""
    cfg = load_config()
    init_db(db_name=cfg.db_name)
    today = reference_date or date.today()

    results: dict[str, Any] = {"database": cfg.db_name, "users": []}
    for spec in DEMO_USERS:
        user = user_repo.get_user_by_email(spec["email"])
        if user is None:
            user = user_repo.create_user(
                full_name=spec["full_name"],
                email=spec["email"],
                password_hash=hash_password(spec["password"]),
            )
        uid = int(user["id"])
        if spec["email"].startswith("ayesha"):
            stats = _seed_ayesha(uid, today)
        else:
            stats = _seed_bilal(uid, today)
        results["users"].append(
            {
                "id": uid,
                "email": spec["email"],
                "full_name": spec["full_name"],
                **stats,
            }
        )
    return results


if __name__ == "__main__":
    summary = seed_demo_data()
    print(f"Demo database '{summary['database']}' seeded successfully:")
    for u in summary["users"]:
        print(f"  - {u['full_name']} ({u['email']}): +{u['transactions_seeded']} new txs")
