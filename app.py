"""Personal Finance & Budget Manager — Streamlit Presentation Layer (FR-10)."""

from __future__ import annotations

import html
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Any

import pandas as pd
import streamlit as st

from src.auth.authorization import AuthorizationError, require_authenticated_user
from src.auth.jwt_handler import AuthenticationError
from src.db.database import init_db
from src.services import (
    analytics_service,
    auth_service,
    budget_service,
    category_service,
    recurring_service,
    report_service,
    transaction_service,
)
from src.services.validators import ValidationError, current_period_key

st.set_page_config(
    page_title="Personal Finance Manager",
    layout="wide",
    initial_sidebar_state="auto",
)

WORKSPACE_PAGES = [
    "Dashboard",
    "Transactions",
    "Budgets & Categories",
    "Recurring",
    "Reports & Export",
]

CUSTOM_CSS = """
<style>
html, body, [data-testid="stAppViewContainer"] {
    overflow-x: hidden;
}
.main .block-container,
[data-testid="stMainBlockContainer"] {
    max-width: 1360px;
    width: 100%;
    box-sizing: border-box;
}
.st-key-auth_card_box {
    width: min(100%, 440px);
    margin: 1.5rem auto;
}
[data-testid="stMetric"] {
    background-color: #ffffff;
    border: 1px solid #e2e8f0;
    border-radius: 10px;
    padding: 0.9rem 1rem;
    box-shadow: 0 1px 2px rgba(15, 23, 42, 0.04);
}
[data-testid="stMetricLabel"] {
    font-size: 0.85rem;
    font-weight: 600;
    color: #475569;
}
[data-testid="stMetricValue"] {
    font-size: clamp(1.15rem, 2.1vw, 1.5rem);
    font-weight: 700;
    color: #0f172a;
    white-space: nowrap;
}
[data-testid="stMetricDelta"] {
    font-size: clamp(0.75rem, 1.1vw, 0.85rem);
}
.budget-card {
    background-color: #ffffff;
    border: 1px solid #e2e8f0;
    border-radius: 8px;
    padding: 0.75rem 1rem;
    margin-bottom: 0.6rem;
    max-width: 100%;
    box-sizing: border-box;
}
.budget-row-head {
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 0.75rem;
    flex-wrap: wrap;
    margin-bottom: 0.45rem;
}
.budget-summary-text {
    font-size: 0.92rem;
    color: #0f172a;
    font-weight: 500;
    overflow-wrap: anywhere;
}
.budget-badge {
    display: inline-block;
    padding: 0.12rem 0.55rem;
    border-radius: 999px;
    font-size: 0.74rem;
    font-weight: 700;
    letter-spacing: 0.03em;
    text-transform: uppercase;
    white-space: nowrap;
}
.badge-ok {
    background-color: #ecfdf5;
    color: #047857;
    border: 1px solid #a7f3d0;
}
.badge-warning {
    background-color: #fffbeb;
    color: #b45309;
    border: 1px solid #fde68a;
}
.badge-exceeded {
    background-color: #fef2f2;
    color: #b91c1c;
    border: 1px solid #fecaca;
}
.badge-unallocated {
    background-color: #f1f5f9;
    color: #475569;
    border: 1px solid #cbd5e1;
}
.budget-track {
    width: 100%;
    height: 7px;
    background-color: #e2e8f0;
    border-radius: 999px;
    overflow: hidden;
}
.budget-fill {
    height: 100%;
    border-radius: 999px;
}
.auth-card-header {
    margin-bottom: 0.75rem;
    text-align: center;
}
.auth-card-header h2 {
    margin: 0;
    font-size: 1.55rem;
    color: #0f172a;
}
.auth-card-header p {
    margin: 0.25rem 0 0 0;
    color: #64748b;
    font-size: 0.92rem;
}
[data-testid="stVegaLiteChart"],
[data-testid="stArrowVegaLiteChart"],
[data-testid="stDataFrame"] {
    max-width: 100% !important;
    overflow-x: auto !important;
}
@media (max-width: 1024px) {
    .main .block-container,
    [data-testid="stMainBlockContainer"] {
        padding: 1.25rem 1rem 2.5rem 1rem;
    }
    [data-testid="stHorizontalBlock"] {
        flex-wrap: wrap !important;
        gap: 0.75rem !important;
    }
    [data-testid="column"],
    [data-testid="stColumn"] {
        flex: 1 1 calc(50% - 0.75rem) !important;
        min-width: calc(50% - 0.75rem) !important;
    }
}
@media (max-width: 640px) {
    .main .block-container,
    [data-testid="stMainBlockContainer"] {
        padding: 0.9rem 0.75rem 2rem 0.75rem;
    }
    [data-testid="column"],
    [data-testid="stColumn"] {
        flex: 1 1 100% !important;
        min-width: 100% !important;
        width: 100% !important;
    }
    .stButton > button,
    .stDownloadButton > button,
    [data-testid="stFormSubmitButton"] > button,
    [data-baseweb="input"] input,
    [data-baseweb="select"] > div,
    [data-testid="stDateInput"] input,
    [data-testid="stNumberInput"] input,
    [data-baseweb="tab"] {
        min-height: 44px;
    }
    .budget-row-head {
        flex-direction: column;
        align-items: flex-start;
        gap: 0.35rem;
    }
}
</style>
"""


@st.cache_resource(show_spinner=False)
def _bootstrap_database() -> bool:
    """Ensure relational schema exists on startup."""
    init_db()
    return True


def _format_pkr(value: float | int | Decimal) -> str:
    num = float(value)
    if abs(num - round(num)) < 0.005:
        return f"PKR {num:,.0f}"
    return f"PKR {num:,.2f}"


def _as_date(value: Any) -> date:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    return date.fromisoformat(str(value))


def _get_token() -> str | None:
    return st.session_state.get("jwt_token")


def _require_ui_auth() -> tuple[str, Any] | None:
    """Validate active session JWT before rendering protected workspace views."""
    token = _get_token()
    if not token:
        return None
    try:
        user = require_authenticated_user(token)
        return token, user
    except (AuthenticationError, AuthorizationError) as exc:
        auth_service.logout_user(st.session_state)
        st.session_state["auth_notice"] = f"Session invalid or expired: {exc}"
        st.rerun()
        return None


def _render_budget_status_row(budget: dict[str, Any]) -> None:
    status = str(budget["status"])
    pct = float(budget["utilization_pct"])
    spent = float(budget["actual_spent"])
    allocated = float(budget["allocated_amount"])
    remaining = float(budget["remaining_budget"])
    overrun = float(budget["overrun_amount"])
    title = f"{budget['category_name']} ({budget['period_key']})"

    if status == "EXCEEDED":
        badge_cls = "badge-exceeded"
        fill_color = "#dc2626"
        if overrun > 0:
            tail = f"{_format_pkr(overrun)} over budget"
        else:
            tail = "100% allocated used"
        line = (
            f"{title} — {pct:.1f}% used "
            f"({_format_pkr(spent)} / {_format_pkr(allocated)} • {tail})"
        )
    elif status == "WARNING":
        badge_cls = "badge-warning"
        fill_color = "#d97706"
        line = (
            f"{title} — {pct:.1f}% used "
            f"({_format_pkr(spent)} / {_format_pkr(allocated)} • {_format_pkr(remaining)} remaining)"
        )
    elif status == "UNALLOCATED":
        badge_cls = "badge-unallocated"
        fill_color = "#64748b"
        line = f"{title} — Unallocated ({_format_pkr(spent)} spent / {_format_pkr(allocated)} allocated)"
    else:
        badge_cls = "badge-ok"
        fill_color = "#0f766e"
        line = (
            f"{title} — {pct:.1f}% used "
            f"({_format_pkr(spent)} / {_format_pkr(allocated)} • {_format_pkr(remaining)} remaining)"
        )

    bar_width = min(100.0, max(0.0, pct))
    safe_line = html.escape(line)
    safe_status = html.escape(status)

    st.markdown(
        f"""
        <div class="budget-card">
          <div class="budget-row-head">
            <span class="budget-summary-text">{safe_line}</span>
            <span class="budget-badge {badge_cls}">{safe_status}</span>
          </div>
          <div class="budget-track">
            <div class="budget-fill" style="width: {bar_width:.1f}%; background-color: {fill_color};"></div>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_auth_page() -> None:
    with st.container(key="auth_card_box"):
        st.markdown(
            """
            <div class="auth-card-header">
              <h2>Personal Finance Manager</h2>
              <p>Sign in or create an account to manage your ledger, budgets, and reports.</p>
            </div>
            """,
            unsafe_allow_html=True,
        )

        notice = st.session_state.pop("auth_notice", None)
        if notice:
            st.error(notice)

        with st.container(border=True):
            tab_login, tab_register = st.tabs(["Sign In", "Create Account"])

            with tab_login:
                with st.form("login_form", clear_on_submit=False):
                    email = st.text_input("Email", placeholder="name@example.com")
                    password = st.text_input("Password", type="password", placeholder="Enter your password")
                    if st.form_submit_button("Sign In", type="primary", width="stretch"):
                        try:
                            res = auth_service.login_user(email=email, password=password)
                            st.session_state["jwt_token"] = res["token"]
                            st.session_state["current_user"] = res["user"]
                            st.session_state["nav_page"] = "Dashboard"
                            st.rerun()
                        except (AuthenticationError, ValidationError) as exc:
                            st.error(str(exc))

            with tab_register:
                with st.form("register_form", clear_on_submit=True):
                    full_name = st.text_input("Full Name", placeholder="Full name")
                    reg_email = st.text_input("Email", placeholder="name@example.com")
                    reg_pw = st.text_input("Password", type="password", placeholder="Minimum 6 characters")
                    if st.form_submit_button("Create Account", type="primary", width="stretch"):
                        try:
                            res = auth_service.register_user(
                                full_name=full_name,
                                email=reg_email,
                                password=reg_pw,
                                seed_defaults=True,
                            )
                            st.session_state["jwt_token"] = res["token"]
                            st.session_state["current_user"] = res["user"]
                            st.session_state["nav_page"] = "Dashboard"
                            st.rerun()
                        except ValidationError as exc:
                            st.error(str(exc))


def render_dashboard_page() -> None:
    ctx = _require_ui_auth()
    if not ctx:
        return
    token, user = ctx

    st.title("Dashboard")
    st.caption(f"Account: {user.full_name}")

    fcol1, fcol2, fcol3, fcol4 = st.columns([1.3, 1.2, 1.2, 1.2])
    mode_label = fcol1.selectbox(
        "Period",
        options=["month", "week", "day", "custom", "all"],
        format_func=lambda m: {
            "month": "Monthly",
            "week": "Weekly",
            "day": "Daily",
            "custom": "Custom Range",
            "all": "All Time",
        }[m],
    )
    ref_date = fcol2.date_input("Reference Date", value=date.today())
    custom_start: date | None = None
    custom_end: date | None = None
    if mode_label == "custom":
        custom_start = fcol3.date_input("Start Date", value=date.today() - timedelta(days=90))
        custom_end = fcol4.date_input("End Date", value=date.today())
        trend_gran = "monthly"
    else:
        trend_gran = fcol3.selectbox(
            "Trend Interval",
            options=["monthly", "weekly"],
            format_func=str.title,
        )

    try:
        summary = analytics_service.get_period_summary(
            token=token,
            period_mode=mode_label,
            reference_date=ref_date,
            start_date=custom_start,
            end_date=custom_end,
        )
    except ValidationError as exc:
        st.error(str(exc))
        return

    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Income", _format_pkr(summary["total_income"]))
    k2.metric("Expenses", _format_pkr(summary["total_expenses"]))
    k3.metric(
        "Net Balance",
        _format_pkr(summary["net_balance"]),
        delta=f"{summary['savings_rate_pct']:.1f}% savings rate",
    )
    target_val = float(summary["savings_target"])
    k4.metric(
        "Savings",
        _format_pkr(summary["savings"]),
        delta=(
            f"{summary['savings_target_progress_pct']:.1f}% of {_format_pkr(target_val)}"
            if target_val > 0
            else "No target set"
        ),
    )

    st.subheader("Budget Status")
    b_period_type = "weekly" if mode_label == "week" else "monthly"
    b_period_key = current_period_key(b_period_type, ref_date)
    budgets = budget_service.list_budgets_with_status(
        token=token,
        period_type=b_period_type,
        period_key=b_period_key,
    )
    if not budgets:
        st.info(f"No {b_period_type} budgets configured for {b_period_key}.")
    else:
        for b in budgets:
            _render_budget_status_row(b)

    st.divider()
    c_left, c_right = st.columns(2)

    with c_left:
        st.subheader("Expense Breakdown")
        breakdown = analytics_service.get_category_breakdown(
            token=token,
            tx_type="expense",
            start_date=summary["start_date"],
            end_date=summary["end_date"],
        )
        if not breakdown:
            st.info("No expenses recorded in this period.")
        else:
            df_cat = pd.DataFrame(breakdown)
            df_cat["total_amount"] = pd.to_numeric(df_cat["total_amount"], errors="coerce").fillna(0.0)
            df_cat["share_pct"] = pd.to_numeric(df_cat["share_pct"], errors="coerce").fillna(0.0)
            st.bar_chart(df_cat.set_index("category_name")[["total_amount"]], width="stretch")
            st.dataframe(
                df_cat[["category_name", "total_amount", "share_pct", "transaction_count"]].rename(
                    columns={
                        "category_name": "Category",
                        "total_amount": "Amount (PKR)",
                        "share_pct": "Share (%)",
                        "transaction_count": "Count",
                    }
                ),
                width="stretch",
                hide_index=True,
                column_config={
                    "Amount (PKR)": st.column_config.NumberColumn(format="PKR %,.2f"),
                    "Share (%)": st.column_config.NumberColumn(format="%.1f%%"),
                },
            )

    with c_right:
        st.subheader(f"Cash Flow Trends ({trend_gran.title()})")
        trends = analytics_service.get_spending_trends(
            token=token,
            granularity=trend_gran,
        )
        if not trends:
            st.info("No transaction history available for trends.")
        else:
            df_trend = pd.DataFrame(trends)
            for col in ("income", "expense", "net"):
                df_trend[col] = pd.to_numeric(df_trend[col], errors="coerce").fillna(0.0)
            st.line_chart(
                df_trend.set_index("period")[["income", "expense", "net"]],
                width="stretch",
            )
            st.dataframe(
                df_trend.rename(
                    columns={
                        "period": "Period",
                        "income": "Income (PKR)",
                        "expense": "Expenses (PKR)",
                        "net": "Net (PKR)",
                    }
                ),
                width="stretch",
                hide_index=True,
                column_config={
                    "Income (PKR)": st.column_config.NumberColumn(format="PKR %,.2f"),
                    "Expenses (PKR)": st.column_config.NumberColumn(format="PKR %,.2f"),
                    "Net (PKR)": st.column_config.NumberColumn(format="PKR %,.2f"),
                },
            )


def render_transactions_page() -> None:
    ctx = _require_ui_auth()
    if not ctx:
        return
    token, _ = ctx

    st.title("Transactions")

    all_categories = category_service.list_categories(token)
    if not all_categories:
        st.warning("Create at least one category in Budgets & Categories first.")
        return

    with st.expander("Add Transaction", expanded=True):
        tx_type_choice = st.radio(
            "Type",
            options=["expense", "income"],
            horizontal=True,
            format_func=str.title,
            key="add_tx_type_radio",
        )
        typed_cats = [c for c in all_categories if c["type"] == tx_type_choice]
        if not typed_cats:
            st.info(f"No {tx_type_choice} categories available.")
        else:
            with st.form("add_tx_form", clear_on_submit=True):
                c1, c2, c3 = st.columns(3)
                selected_cat = c1.selectbox(
                    "Category",
                    options=typed_cats,
                    format_func=lambda c: c["name"],
                    key=f"add_tx_cat_{tx_type_choice}",
                )
                amount = c2.number_input("Amount (PKR)", min_value=0.01, value=1500.00, step=100.0)
                tx_dt = c3.date_input("Date", value=date.today())
                desc = st.text_input("Description", placeholder="Merchant or note")
                if st.form_submit_button("Save Transaction", type="primary"):
                    try:
                        transaction_service.create_transaction(
                            token=token,
                            category_id=int(selected_cat["id"]),
                            tx_type=tx_type_choice,
                            amount=amount,
                            tx_date=tx_dt,
                            description=desc,
                        )
                        st.success("Transaction saved.")
                        st.rerun()
                    except (ValidationError, AuthorizationError) as exc:
                        st.error(str(exc))

    st.subheader("Ledger")
    fc1, fc2, fc3, fc4, fc5 = st.columns([1.2, 1.2, 1.0, 1.3, 1.5])
    f_start = fc1.date_input("From", value=date.today() - timedelta(days=180))
    f_end = fc2.date_input("To", value=date.today() + timedelta(days=30))
    f_type = fc3.selectbox("Type", options=["all", "expense", "income"], format_func=str.title)
    cat_options = [{"id": None, "name": "All Categories"}] + all_categories
    f_cat = fc4.selectbox("Category", options=cat_options, format_func=lambda c: c["name"])
    f_search = fc5.text_input("Search", placeholder="Filter description or category")

    try:
        tx_rows = transaction_service.list_transactions(
            token=token,
            start_date=f_start,
            end_date=f_end,
            tx_type=None if f_type == "all" else f_type,
            category_id=f_cat["id"],
            search_query=f_search,
        )
    except ValidationError as exc:
        st.error(str(exc))
        return

    if not tx_rows:
        st.info("No transactions match the current filters.")
        return

    df_tx = pd.DataFrame(tx_rows)[
        ["id", "tx_date", "tx_type", "category_name", "amount", "description"]
    ].copy()
    df_tx["amount"] = pd.to_numeric(df_tx["amount"], errors="coerce").fillna(0.0)
    df_tx["tx_type"] = df_tx["tx_type"].str.title()

    st.dataframe(
        df_tx.rename(
            columns={
                "id": "ID",
                "tx_date": "Date",
                "tx_type": "Type",
                "category_name": "Category",
                "amount": "Amount (PKR)",
                "description": "Description",
            }
        ),
        width="stretch",
        hide_index=True,
        column_config={
            "Amount (PKR)": st.column_config.NumberColumn(format="PKR %,.2f"),
        },
    )

    st.subheader("Edit or Delete")
    tx_by_id = {int(tx["id"]): tx for tx in tx_rows}
    target_id = st.selectbox(
        "Transaction",
        options=list(tx_by_id.keys()),
        format_func=lambda tid: (
            f"#{tid} | {tx_by_id[tid]['tx_date']} | {tx_by_id[tid]['tx_type'].title()} | "
            f"{tx_by_id[tid]['category_name']} | {_format_pkr(tx_by_id[tid]['amount'])}"
        ),
    )
    target_tx = tx_by_id[target_id]

    edit_col, del_col = st.columns([3, 1])
    with edit_col:
        matching_cats = [c for c in all_categories if c["type"] == target_tx["tx_type"]]
        if not matching_cats:
            st.warning(f"No {target_tx['tx_type']} categories available.")
        else:
            cat_idx = next(
                (i for i, c in enumerate(matching_cats) if int(c["id"]) == int(target_tx["category_id"])),
                0,
            )
            with st.form(f"edit_tx_form_{target_id}"):
                ec1, ec2, ec3 = st.columns(3)
                e_cat = ec1.selectbox(
                    "Category",
                    options=matching_cats,
                    index=cat_idx,
                    format_func=lambda c: c["name"],
                    key=f"edit_cat_{target_id}",
                )
                e_amt = ec2.number_input(
                    "Amount (PKR)",
                    min_value=0.01,
                    value=float(target_tx["amount"]),
                    step=100.0,
                    key=f"edit_amt_{target_id}",
                )
                e_dt = ec3.date_input(
                    "Date",
                    value=_as_date(target_tx["tx_date"]),
                    key=f"edit_dt_{target_id}",
                )
                e_desc = st.text_input(
                    "Description",
                    value=str(target_tx["description"]),
                    key=f"edit_desc_{target_id}",
                )
                if st.form_submit_button("Update Transaction", type="primary"):
                    try:
                        transaction_service.update_transaction(
                            token=token,
                            transaction_id=target_id,
                            category_id=int(e_cat["id"]),
                            tx_type=target_tx["tx_type"],
                            amount=e_amt,
                            tx_date=e_dt,
                            description=e_desc,
                        )
                        st.success(f"Transaction #{target_id} updated.")
                        st.rerun()
                    except (ValidationError, AuthorizationError, LookupError) as exc:
                        st.error(str(exc))

    with del_col:
        st.write("")
        st.write("")
        if st.button(f"Delete #{target_id}", key=f"del_tx_btn_{target_id}", width="stretch"):
            try:
                transaction_service.delete_transaction(token=token, transaction_id=target_id)
                st.success(f"Transaction #{target_id} deleted.")
                st.rerun()
            except LookupError as exc:
                st.error(str(exc))


def render_budgets_categories_page() -> None:
    ctx = _require_ui_auth()
    if not ctx:
        return
    token, _ = ctx

    st.title("Budgets & Categories")
    tab_budgets, tab_cats = st.tabs(["Budgets", "Categories"])

    expense_cats = category_service.list_categories(token, cat_type="expense")

    with tab_budgets:
        with st.expander("Set or Update Budget", expanded=True):
            b_type = st.radio(
                "Period Type",
                options=["monthly", "weekly"],
                horizontal=True,
                format_func=str.title,
                key="budget_period_type_radio",
            )
            default_key = current_period_key(b_type, date.today())
            scope_options = [{"id": None, "name": "Overall Budget (All Expenses)"}] + expense_cats

            with st.form(f"budget_form_{b_type}"):
                bc1, bc2 = st.columns(2)
                b_key = bc1.text_input(
                    "Period Key (YYYY-MM or YYYY-Www)",
                    value=default_key,
                    key=f"budget_key_input_{b_type}",
                )
                b_scope = bc2.selectbox(
                    "Scope",
                    options=scope_options,
                    format_func=lambda c: c["name"],
                    key=f"budget_scope_select_{b_type}",
                )
                bc3, bc4 = st.columns(2)
                b_alloc = bc3.number_input(
                    "Allocated Amount (PKR)",
                    min_value=0.0,
                    value=50000.0,
                    step=1000.0,
                    key=f"budget_alloc_input_{b_type}",
                )
                b_savings = bc4.number_input(
                    "Savings Target (PKR)",
                    min_value=0.0,
                    value=0.0,
                    step=1000.0,
                    key=f"budget_savings_input_{b_type}",
                )
                if st.form_submit_button("Save Budget", type="primary"):
                    try:
                        budget_service.set_budget(
                            token=token,
                            period_type=b_type,
                            period_key=b_key,
                            allocated_amount=b_alloc,
                            savings_target=b_savings,
                            category_id=b_scope["id"],
                        )
                        st.success("Budget saved.")
                        st.rerun()
                    except (ValidationError, AuthorizationError) as exc:
                        st.error(str(exc))

        st.subheader("Configured Budgets")
        all_budgets = budget_service.list_budgets_with_status(token)
        if not all_budgets:
            st.info("No budgets configured.")
        else:
            for b in all_budgets:
                row_col, btn_col = st.columns([6, 1])
                with row_col:
                    _render_budget_status_row(b)
                with btn_col:
                    if st.button("Delete", key=f"del_b_{b['id']}", width="stretch"):
                        try:
                            budget_service.delete_budget(token, int(b["id"]))
                            st.rerun()
                        except LookupError as exc:
                            st.error(str(exc))

    with tab_cats:
        c_add, c_list = st.columns([1.1, 2])
        with c_add:
            st.subheader("New Category")
            with st.form("add_cat_form", clear_on_submit=True):
                c_name = st.text_input("Name", placeholder="Category name")
                c_type = st.selectbox("Type", options=["expense", "income"], format_func=str.title)
                if st.form_submit_button("Create Category", type="primary", width="stretch"):
                    try:
                        category_service.create_category(token, c_name, c_type)
                        st.success("Category created.")
                        st.rerun()
                    except ValidationError as exc:
                        st.error(str(exc))

        with c_list:
            st.subheader("Existing Categories")
            cats = category_service.list_categories(token)
            if not cats:
                st.info("No categories found.")
            else:
                df_cats = pd.DataFrame(cats)[["id", "name", "type"]].copy()
                df_cats["type"] = df_cats["type"].str.title()
                st.dataframe(
                    df_cats.rename(columns={"id": "ID", "name": "Name", "type": "Type"}),
                    width="stretch",
                    hide_index=True,
                )
                sel_cat = st.selectbox(
                    "Select Category",
                    options=cats,
                    format_func=lambda c: f"{c['name']} ({c['type']})",
                )
                rc1, rc2, rc3 = st.columns([2.2, 1, 1])
                new_cat_name = rc1.text_input(
                    "Rename",
                    value=sel_cat["name"],
                    key=f"rename_cat_input_{sel_cat['id']}",
                    label_visibility="collapsed",
                )
                if rc2.button("Rename", key=f"rename_cat_btn_{sel_cat['id']}", width="stretch"):
                    try:
                        category_service.rename_category(token, int(sel_cat["id"]), new_cat_name)
                        st.success("Category renamed.")
                        st.rerun()
                    except (ValidationError, LookupError) as exc:
                        st.error(str(exc))
                if rc3.button("Delete", key=f"del_cat_btn_{sel_cat['id']}", width="stretch"):
                    try:
                        category_service.delete_category(token, int(sel_cat["id"]))
                        st.success("Category deleted.")
                        st.rerun()
                    except (ValidationError, LookupError) as exc:
                        st.error(str(exc))


def render_recurring_page() -> None:
    ctx = _require_ui_auth()
    if not ctx:
        return
    token, _ = ctx

    st.title("Recurring Transactions")
    all_cats = category_service.list_categories(token)

    top_a, top_b = st.columns([2.2, 1])
    as_of = top_a.date_input("Post Due Rules Through", value=date.today())
    top_b.write("")
    if top_b.button("Post Due Rules", type="primary", width="stretch"):
        try:
            posted = recurring_service.post_due_recurring_transactions(token, as_of_date=as_of)
            if posted:
                st.success(f"Posted {len(posted)} recurring transaction(s).")
            else:
                st.info("No active rules due through the selected date.")
        except ValidationError as exc:
            st.error(str(exc))

    with st.expander("Add Recurring Rule", expanded=False):
        r_type = st.radio(
            "Type",
            options=["expense", "income"],
            horizontal=True,
            format_func=str.title,
            key="rec_type_radio",
        )
        typed_cats = [c for c in all_cats if c["type"] == r_type]
        if not typed_cats:
            st.info(f"No {r_type} categories available.")
        else:
            with st.form("recurring_form", clear_on_submit=True):
                rc1, rc2, rc3 = st.columns(3)
                r_title = rc1.text_input("Title", placeholder="e.g., Monthly Rent")
                r_cat = rc2.selectbox(
                    "Category",
                    options=typed_cats,
                    format_func=lambda c: c["name"],
                    key=f"rec_cat_select_{r_type}",
                )
                r_amt = rc3.number_input("Amount (PKR)", min_value=0.01, value=4500.0, step=500.0)
                rc4, rc5 = st.columns(2)
                r_freq = rc4.selectbox("Frequency", options=["monthly", "weekly"], format_func=str.title)
                r_due = rc5.date_input("Next Due Date", value=date.today() + timedelta(days=7))
                if st.form_submit_button("Save Rule", type="primary"):
                    try:
                        recurring_service.create_recurring_rule(
                            token=token,
                            category_id=int(r_cat["id"]),
                            title=r_title,
                            tx_type=r_type,
                            amount=r_amt,
                            frequency=r_freq,
                            next_due_date=r_due,
                        )
                        st.success("Recurring rule created.")
                        st.rerun()
                    except (ValidationError, AuthorizationError) as exc:
                        st.error(str(exc))

    st.subheader("Rules")
    rules = recurring_service.list_recurring_rules(token)
    if not rules:
        st.info("No recurring rules configured.")
    else:
        for r in rules:
            with st.container(border=True):
                c1, c2, c3, c4 = st.columns([3, 1.8, 0.9, 0.9])
                state_label = "Active" if r["is_active"] else "Paused"
                c1.markdown(
                    f"**{r['title']}** — {r['category_name']} ({r['tx_type'].title()}) • `{state_label}`"
                )
                c2.markdown(
                    f"{_format_pkr(r['amount'])} / {r['frequency']} • Next: `{r['next_due_date']}`"
                )
                if c3.button(
                    "Pause" if r["is_active"] else "Resume",
                    key=f"tog_rec_{r['id']}",
                    width="stretch",
                ):
                    try:
                        recurring_service.toggle_recurring_rule(token, int(r["id"]), not r["is_active"])
                        st.rerun()
                    except LookupError as exc:
                        st.error(str(exc))
                if c4.button("Delete", key=f"del_rec_{r['id']}", width="stretch"):
                    try:
                        recurring_service.delete_recurring_rule(token, int(r["id"]))
                        st.rerun()
                    except LookupError as exc:
                        st.error(str(exc))

    st.divider()
    st.subheader("Upcoming Schedule")
    horizon = st.slider("Projection Horizon (Days)", min_value=7, max_value=120, value=45, step=7)
    upcoming = recurring_service.get_upcoming_occurrences(token, horizon_days=horizon)
    if not upcoming:
        st.info(f"No occurrences scheduled within {horizon} days.")
    else:
        df_up = pd.DataFrame(upcoming)[
            ["due_date", "title", "tx_type", "category_name", "amount", "frequency"]
        ].copy()
        df_up["amount"] = pd.to_numeric(df_up["amount"], errors="coerce").fillna(0.0)
        df_up["tx_type"] = df_up["tx_type"].str.title()
        df_up["frequency"] = df_up["frequency"].str.title()
        st.dataframe(
            df_up.rename(
                columns={
                    "due_date": "Due Date",
                    "title": "Title",
                    "tx_type": "Type",
                    "category_name": "Category",
                    "amount": "Amount (PKR)",
                    "frequency": "Frequency",
                }
            ),
            width="stretch",
            hide_index=True,
            column_config={
                "Amount (PKR)": st.column_config.NumberColumn(format="PKR %,.2f"),
            },
        )


def render_reports_export_page() -> None:
    ctx = _require_ui_auth()
    if not ctx:
        return
    token, user = ctx

    st.title("Reports & Export")

    rc1, rc2, rc3, rc4 = st.columns(4)
    p_mode = rc1.selectbox(
        "Period",
        options=["month", "week", "day", "custom", "all"],
        format_func=lambda m: {
            "month": "Monthly",
            "week": "Weekly",
            "day": "Daily",
            "custom": "Custom Range",
            "all": "All Time",
        }[m],
    )
    ref_dt = rc2.date_input("Reference Date", value=date.today())
    s_dt: date | None = None
    e_dt: date | None = None
    if p_mode == "custom":
        s_dt = rc3.date_input("Start Date", value=date.today() - timedelta(days=90))
        e_dt = rc4.date_input("End Date", value=date.today())

    try:
        summary = analytics_service.get_period_summary(
            token=token,
            period_mode=p_mode,
            reference_date=ref_dt,
            start_date=s_dt,
            end_date=e_dt,
        )
        csv_data = report_service.export_transactions_csv(
            token=token,
            start_date=summary["start_date"],
            end_date=summary["end_date"],
        )
        json_data = report_service.export_financial_report_json(
            token=token,
            period_mode=p_mode,
            reference_date=ref_dt,
            start_date=s_dt,
            end_date=e_dt,
        )
    except ValidationError as exc:
        st.error(str(exc))
        return

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Income", _format_pkr(summary["total_income"]))
    m2.metric("Expenses", _format_pkr(summary["total_expenses"]))
    m3.metric("Net Balance", _format_pkr(summary["net_balance"]))
    m4.metric("Transactions", int(summary["transaction_count"]))

    d1, d2 = st.columns(2)
    file_suffix = f"{user.email.split('@')[0]}_{p_mode}_{date.today().isoformat()}"
    d1.download_button(
        label="Download CSV",
        data=csv_data.encode("utf-8"),
        file_name=f"transactions_{file_suffix}.csv",
        mime="text/csv",
        type="primary",
        width="stretch",
    )
    d2.download_button(
        label="Download JSON",
        data=json_data.encode("utf-8"),
        file_name=f"financial_report_{file_suffix}.json",
        mime="application/json",
        width="stretch",
    )

    with st.expander("CSV Preview", expanded=True):
        st.code(csv_data[:3000], language="csv")
    with st.expander("JSON Preview"):
        st.code(json_data[:3000], language="json")


def main() -> None:
    st.markdown(CUSTOM_CSS, unsafe_allow_html=True)

    try:
        _bootstrap_database()
    except Exception as exc:
        st.error(f"Database connection failed: {exc}")
        st.stop()

    token = _get_token()
    current_user = None
    if token:
        try:
            current_user = require_authenticated_user(token)
        except (AuthenticationError, AuthorizationError) as exc:
            auth_service.logout_user(st.session_state)
            st.session_state["auth_notice"] = f"Session invalid or expired: {exc}"
            token = None

    if current_user is None:
        with st.sidebar:
            st.markdown("### Personal Finance")
            st.caption("Sign in to access your workspace.")
        render_auth_page()
        return

    if st.session_state.get("nav_page") not in WORKSPACE_PAGES:
        st.session_state["nav_page"] = "Dashboard"

    with st.sidebar:
        st.markdown("### Personal Finance")
        st.markdown(f"**{current_user.full_name}**\n\n`{current_user.email}`")
        if st.button("Sign Out", width="stretch"):
            auth_service.logout_user(st.session_state)
            st.session_state.pop("nav_page", None)
            st.rerun()

        st.divider()
        selected = st.radio(
            "Workspace",
            options=WORKSPACE_PAGES,
            index=WORKSPACE_PAGES.index(st.session_state["nav_page"]),
        )
        if selected != st.session_state["nav_page"]:
            st.session_state["nav_page"] = selected
            st.rerun()

    page = st.session_state["nav_page"]
    if page == "Dashboard":
        render_dashboard_page()
    elif page == "Transactions":
        render_transactions_page()
    elif page == "Budgets & Categories":
        render_budgets_categories_page()
    elif page == "Recurring":
        render_recurring_page()
    elif page == "Reports & Export":
        render_reports_export_page()


if __name__ == "__main__":
    main()
