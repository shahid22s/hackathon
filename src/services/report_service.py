"""CSV and JSON financial export generators scoped strictly to authenticated user (FR-11)."""

from __future__ import annotations

import csv
import io
import json
from datetime import date
from typing import Any

from src.auth.authorization import require_authenticated_user
from src.services import analytics_service, transaction_service


def export_transactions_csv(
    token: str | None,
    start_date: date | str | None = None,
    end_date: date | str | None = None,
    tx_type: str | None = None,
    category_id: int | None = None,
) -> str:
    """Export authenticated user's persisted transactions to a CSV string."""
    require_authenticated_user(token)
    transactions = transaction_service.list_transactions(
        token=token,
        start_date=start_date,
        end_date=end_date,
        tx_type=tx_type,
        category_id=category_id,
    )

    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(["id", "tx_date", "tx_type", "category", "amount", "description"])

    for tx in transactions:
        tx_dt = tx["tx_date"].isoformat() if isinstance(tx["tx_date"], date) else str(tx["tx_date"])
        writer.writerow(
            [
                tx["id"],
                tx_dt,
                tx["tx_type"],
                tx["category_name"],
                f"{float(tx['amount']):.2f}",
                tx["description"],
            ]
        )

    return buffer.getvalue()


def export_financial_report_json(
    token: str | None,
    period_mode: str = "month",
    reference_date: date | str | None = None,
    start_date: date | str | None = None,
    end_date: date | str | None = None,
) -> str:
    """Export authenticated user's period summary, breakdown, and transactions to JSON."""
    auth_user = require_authenticated_user(token)
    summary = analytics_service.get_period_summary(
        token=token,
        period_mode=period_mode,
        reference_date=reference_date,
        start_date=start_date,
        end_date=end_date,
    )
    s_date = summary["start_date"]
    e_date = summary["end_date"]

    expense_breakdown = analytics_service.get_category_breakdown(
        token=token,
        tx_type="expense",
        start_date=s_date,
        end_date=e_date,
    )
    income_breakdown = analytics_service.get_category_breakdown(
        token=token,
        tx_type="income",
        start_date=s_date,
        end_date=e_date,
    )
    transactions = transaction_service.list_transactions(
        token=token,
        start_date=s_date,
        end_date=e_date,
    )

    serializable_txs: list[dict[str, Any]] = []
    for tx in transactions:
        serializable_txs.append(
            {
                "id": tx["id"],
                "tx_date": (
                    tx["tx_date"].isoformat()
                    if isinstance(tx["tx_date"], date)
                    else str(tx["tx_date"])
                ),
                "tx_type": tx["tx_type"],
                "category_id": tx["category_id"],
                "category_name": tx["category_name"],
                "amount": round(float(tx["amount"]), 2),
                "description": tx["description"],
            }
        )

    payload = {
        "owner": {
            "user_id": auth_user.user_id,
            "full_name": auth_user.full_name,
            "email": auth_user.email,
        },
        "summary": {
            **summary,
            "start_date": s_date.isoformat() if isinstance(s_date, date) else None,
            "end_date": e_date.isoformat() if isinstance(e_date, date) else None,
        },
        "expense_breakdown": expense_breakdown,
        "income_breakdown": income_breakdown,
        "transactions": serializable_txs,
    }
    return json.dumps(payload, indent=2)
