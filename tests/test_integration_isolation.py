"""Integration tests for multi-user isolation (NFR-08), SQLi safety (NFR-04), and exports (FR-11)."""

from __future__ import annotations

import csv
import io
import json

import pytest

from src.auth.authorization import AuthorizationError
from src.services import (
    analytics_service,
    auth_service,
    budget_service,
    category_service,
    recurring_service,
    report_service,
    transaction_service,
)


def test_strict_cross_user_isolation_across_all_resources() -> None:
    alice = auth_service.register_user("Alice", "alice@example.com", "AlicePass1", seed_defaults=False)
    bob = auth_service.register_user("Bob", "bob@example.com", "BobPass1", seed_defaults=False)
    alice_token = alice["token"]
    bob_token = bob["token"]

    alice_inc = category_service.create_category(alice_token, "Alice Salary", "income")
    alice_exp = category_service.create_category(alice_token, "Alice Groceries", "expense")
    bob_exp = category_service.create_category(bob_token, "Bob Dining", "expense")

    alice_tx = transaction_service.create_transaction(
        alice_token, alice_exp["id"], "expense", 9500, "2026-12-05", "Alice private purchase"
    )
    transaction_service.create_transaction(
        alice_token, alice_inc["id"], "income", 180000, "2026-12-01", "Alice payroll"
    )
    alice_budget = budget_service.set_budget(
        alice_token, "monthly", "2026-12", allocated_amount=30000, category_id=alice_exp["id"]
    )
    alice_rec = recurring_service.create_recurring_rule(
        alice_token, alice_exp["id"], "Alice Subscription", "expense", 2200, "monthly", "2026-12-20"
    )

    # Bob sees zero transactions, zero budgets, zero recurring rules of Alice
    assert transaction_service.list_transactions(bob_token) == []
    assert budget_service.list_budgets_with_status(bob_token) == []
    assert recurring_service.list_recurring_rules(bob_token) == []

    bob_summary = analytics_service.get_period_summary(
        bob_token, period_mode="month", reference_date="2026-12-08"
    )
    assert bob_summary["total_income"] == 0.0
    assert bob_summary["total_expenses"] == 0.0

    # Bob cannot read, update, or delete Alice's transaction
    with pytest.raises(LookupError):
        transaction_service.get_transaction(bob_token, alice_tx["id"])

    with pytest.raises(LookupError):
        transaction_service.update_transaction(
            bob_token, alice_tx["id"], bob_exp["id"], "expense", 100, "2026-12-05", "Hijack"
        )

    with pytest.raises(LookupError):
        transaction_service.delete_transaction(bob_token, alice_tx["id"])

    # Bob cannot create a transaction or budget referencing Alice's category_id
    with pytest.raises(AuthorizationError):
        transaction_service.create_transaction(
            bob_token, alice_exp["id"], "expense", 500, "2026-12-05", "Cross-tenant category"
        )

    with pytest.raises(AuthorizationError):
        budget_service.set_budget(
            bob_token, "monthly", "2026-12", allocated_amount=10000, category_id=alice_exp["id"]
        )

    # Bob cannot delete Alice's budget, category, or recurring rule
    with pytest.raises(LookupError):
        budget_service.delete_budget(bob_token, alice_budget["id"])
    with pytest.raises(LookupError):
        category_service.delete_category(bob_token, alice_exp["id"])
    with pytest.raises(LookupError):
        recurring_service.delete_recurring_rule(bob_token, alice_rec["id"])

    # Confirm Alice's records remain completely intact
    assert len(transaction_service.list_transactions(alice_token)) == 2


def test_end_to_end_persistence_sql_parameterization_and_csv_json_exports() -> None:
    user_a = auth_service.register_user("Exporter A", "exp_a@example.com", "Secret123", seed_defaults=False)
    user_b = auth_service.register_user("Exporter B", "exp_b@example.com", "Secret123", seed_defaults=False)
    tok_a = user_a["token"]
    tok_b = user_b["token"]

    cat_inc = category_service.create_category(tok_a, "Consulting", "income")["id"]
    # Parameterized SQLi string in category & description must be stored safely as literal text
    sqli_payload = "Coffee'; DROP TABLE transactions; --"
    cat_exp = category_service.create_category(tok_a, "Travel & Meals", "expense")["id"]
    cat_b = category_service.create_category(tok_b, "Other User Cat", "expense")["id"]

    transaction_service.create_transaction(
        tok_a, cat_inc, "income", "95000.00", "2026-12-02", "Client milestone 1"
    )
    transaction_service.create_transaction(
        tok_a, cat_exp, "expense", "4250.75", "2026-12-04", sqli_payload
    )
    transaction_service.create_transaction(
        tok_b, cat_b, "expense", "88888.00", "2026-12-04", "User B secret spend"
    )

    # Search with SQL injection string safely matches only User A's literal description
    matched = transaction_service.list_transactions(tok_a, search_query="DROP TABLE")
    assert len(matched) == 1
    assert matched[0]["description"] == sqli_payload

    # CSV export contains ONLY User A's 2 persisted rows
    csv_text = report_service.export_transactions_csv(
        tok_a, start_date="2026-12-01", end_date="2026-12-31"
    )
    reader = list(csv.DictReader(io.StringIO(csv_text)))
    assert len(reader) == 2
    descriptions = {row["description"] for row in reader}
    assert sqli_payload in descriptions
    assert "User B secret spend" not in descriptions
    amounts = {row["amount"] for row in reader}
    assert amounts == {"95000.00", "4250.75"}

    # JSON report export contains accurate summary + breakdown + exclusively User A rows
    json_text = report_service.export_financial_report_json(
        tok_a, period_mode="month", reference_date="2026-12-10"
    )
    parsed = json.loads(json_text)
    assert parsed["owner"]["email"] == "exp_a@example.com"
    assert parsed["summary"]["total_income"] == 95000.0
    assert parsed["summary"]["total_expenses"] == 4250.75
    assert parsed["summary"]["net_balance"] == 90749.25
    assert len(parsed["transactions"]) == 2
