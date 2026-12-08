"""Personal Finance & Budget Manager — Streamlit Presentation Layer."""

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
    "Overview",
    "Transactions",
    "Budgets & Categories",
    "Scheduled Bills & Income",
    "Statements & Export",
]

PERIOD_OPTIONS = ["month", "week", "day", "custom", "all"]
PERIOD_LABELS = {
    "month": "Monthly",
    "week": "Weekly",
    "day": "Daily",
    "custom": "Custom Range",
    "all": "All Time",
}

BUDGET_STATUS_META = {
    "OK": ("On Track", "badge-ok", "#047857", "status"),
    "WARNING": ("Near Limit", "badge-warning", "#B45309", "alert"),
    "EXCEEDED": ("Over Budget", "badge-exceeded", "#B91C1C", "alert"),
    "UNALLOCATED": ("No Limit Set", "badge-unallocated", "#475569", "status"),
}

CUSTOM_CSS = """
<style>
html, body,
[data-testid="stAppViewContainer"],
[data-testid="stApp"],
.stApp {
    overflow-x: hidden;
    background-color: #F8FAFC;
    color: #0F172A;
    line-height: 1.5;
}
[data-testid="stSidebar"] {
    background-color: #FFFFFF;
    border-right: 1px solid #CBD5E1;
}
.main .block-container,
[data-testid="stMainBlockContainer"] {
    max-width: min(1360px, 100%);
    width: 100%;
    padding-left: clamp(1rem, 2.5vw, 2.5rem);
    padding-right: clamp(1rem, 2.5vw, 2.5rem);
    box-sizing: border-box;
    color: #0F172A;
}
/* Prevent flex/grid children from overflowing and clipping at the right edge */
[data-testid="stHorizontalBlock"],
[data-testid="column"],
[data-testid="stColumn"],
[data-testid="stVerticalBlock"],
[data-testid="stVerticalBlockBorderWrapper"],
[data-testid="stForm"],
[data-testid="stExpander"],
[data-testid="element-container"] {
    min-width: 0 !important;
    max-width: 100% !important;
    box-sizing: border-box !important;
}
[data-testid="stCaptionContainer"],
[data-testid="stCaptionContainer"] p,
.stCaption,
small {
    color: #334155 !important;
    line-height: 1.5;
}
.st-key-auth_card_box {
    width: min(100%, 440px);
    margin: 1.5rem auto;
    box-sizing: border-box;
}
[data-testid="stVerticalBlockBorderWrapper"] {
    background-color: #FFFFFF;
    border-color: #CBD5E1 !important;
    border-radius: 10px;
}
[data-testid="stMetric"] {
    background-color: #FFFFFF;
    border: 1px solid #CBD5E1;
    border-radius: 10px;
    padding: 0.9rem 1rem;
    box-shadow: none;
    min-width: 0;
    max-width: 100%;
    box-sizing: border-box;
}
[data-testid="stMetricLabel"],
[data-testid="stMetricLabel"] p {
    font-size: 0.875rem;
    font-weight: 600;
    color: #334155 !important;
}
[data-testid="stMetricValue"] {
    font-size: clamp(1.1rem, 2vw, 1.5rem);
    font-weight: 700;
    color: #0F172A !important;
    white-space: normal;
    overflow-wrap: anywhere;
}
[data-testid="stMetricDelta"] {
    font-size: clamp(0.78rem, 1.1vw, 0.875rem);
    color: #334155 !important;
    white-space: normal;
    overflow-wrap: anywhere;
}
/* High-contrast primary and secondary buttons */
[data-testid="stBaseButton-primary"],
[data-testid="stBaseButton-primaryFormSubmit"],
button[kind="primary"],
button[kind="primaryFormSubmit"] {
    background-color: #1D4ED8 !important;
    color: #FFFFFF !important;
    border: 1px solid #1D4ED8 !important;
    box-sizing: border-box !important;
    max-width: 100% !important;
}
[data-testid="stBaseButton-primary"] *,
[data-testid="stBaseButton-primaryFormSubmit"] *,
button[kind="primary"] *,
button[kind="primaryFormSubmit"] * {
    color: #FFFFFF !important;
}
[data-testid="stBaseButton-primary"]:hover:not(:disabled),
[data-testid="stBaseButton-primaryFormSubmit"]:hover:not(:disabled),
button[kind="primary"]:hover:not(:disabled),
button[kind="primaryFormSubmit"]:hover:not(:disabled) {
    background-color: #1E40AF !important;
    border-color: #1E40AF !important;
}
[data-testid="stBaseButton-primary"]:disabled,
[data-testid="stBaseButton-primaryFormSubmit"]:disabled,
button[kind="primary"]:disabled,
button[kind="primaryFormSubmit"]:disabled {
    background-color: #E2E8F0 !important;
    border-color: #CBD5E1 !important;
    color: #475569 !important;
    opacity: 1 !important;
}
[data-testid="stBaseButton-primary"]:disabled *,
[data-testid="stBaseButton-primaryFormSubmit"]:disabled *,
button[kind="primary"]:disabled *,
button[kind="primaryFormSubmit"]:disabled * {
    color: #475569 !important;
}
[data-testid="stBaseButton-secondary"],
[data-testid="stBaseButton-secondaryFormSubmit"],
button[kind="secondary"],
button[kind="secondaryFormSubmit"] {
    background-color: #FFFFFF !important;
    color: #0F172A !important;
    border: 1px solid #CBD5E1 !important;
    box-sizing: border-box !important;
    max-width: 100% !important;
}
[data-testid="stBaseButton-secondary"] *,
[data-testid="stBaseButton-secondaryFormSubmit"] *,
button[kind="secondary"] *,
button[kind="secondaryFormSubmit"] * {
    color: #0F172A !important;
}
[data-testid="stBaseButton-secondary"]:hover:not(:disabled),
[data-testid="stBaseButton-secondaryFormSubmit"]:hover:not(:disabled),
button[kind="secondary"]:hover:not(:disabled),
button[kind="secondaryFormSubmit"]:hover:not(:disabled) {
    background-color: #F1F5F9 !important;
    border-color: #94A3B8 !important;
}
[data-testid="stBaseButton-secondary"]:disabled,
[data-testid="stBaseButton-secondaryFormSubmit"]:disabled,
button[kind="secondary"]:disabled,
button[kind="secondaryFormSubmit"]:disabled {
    background-color: #F8FAFC !important;
    border-color: #E2E8F0 !important;
    color: #64748B !important;
    opacity: 1 !important;
}
[data-testid="stBaseButton-secondary"]:disabled *,
[data-testid="stBaseButton-secondaryFormSubmit"]:disabled *,
button[kind="secondary"]:disabled *,
button[kind="secondaryFormSubmit"]:disabled * {
    color: #64748B !important;
}
.budget-card {
    background-color: #FFFFFF;
    border: 1px solid #CBD5E1;
    border-radius: 8px;
    padding: 0.85rem 1rem;
    margin-bottom: 0.65rem;
    max-width: 100%;
    box-sizing: border-box;
}
.budget-row-head {
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 0.75rem;
    flex-wrap: wrap;
    margin-bottom: 0.5rem;
}
.budget-summary-text {
    font-size: 0.95rem;
    color: #0F172A;
    font-weight: 500;
    line-height: 1.5;
    overflow-wrap: anywhere;
}
.budget-badge {
    display: inline-block;
    padding: 0.2rem 0.65rem;
    border-radius: 999px;
    font-size: 0.78rem;
    font-weight: 700;
    letter-spacing: 0.02em;
    white-space: nowrap;
}
.badge-ok {
    background-color: #ECFDF5;
    color: #065F46;
    border: 1px solid #6EE7B7;
}
.badge-warning {
    background-color: #FFFBEB;
    color: #92400E;
    border: 1px solid #FCD34D;
}
.badge-exceeded {
    background-color: #FEF2F2;
    color: #991B1B;
    border: 1px solid #FCA5A5;
}
.badge-unallocated {
    background-color: #F1F5F9;
    color: #334155;
    border: 1px solid #CBD5E1;
}
.budget-track {
    width: 100%;
    height: 8px;
    background-color: #E2E8F0;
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
    color: #0F172A;
}
.auth-card-header p {
    margin: 0.3rem 0 0 0;
    color: #334155;
    font-size: 0.95rem;
    line-height: 1.5;
}
/* Enforce >=16px input text, >=44px touch targets, and prevent input clipping */
input,
textarea,
select,
[data-baseweb="input"] input,
[data-baseweb="textarea"] textarea,
[data-baseweb="select"] input,
[data-testid="stDateInput"] input,
[data-testid="stNumberInput"] input {
    font-size: 16px !important;
    line-height: 1.5 !important;
    color: #0F172A !important;
    min-width: 0 !important;
}
[data-baseweb="input"],
[data-baseweb="select"],
[data-testid="stNumberInput"],
[data-testid="stDateInput"] {
    max-width: 100% !important;
    box-sizing: border-box !important;
}
.stButton > button,
.stDownloadButton > button,
[data-testid="stFormSubmitButton"] > button,
[data-baseweb="input"] input,
[data-baseweb="select"] > div,
[data-testid="stDateInput"] input,
[data-testid="stNumberInput"] input,
[data-baseweb="tab"],
[data-testid="stCheckbox"] label,
[data-testid="stRadio"] label,
[data-testid="stSidebar"] [role="radiogroup"] label {
    min-height: 44px;
}
[data-testid="stCheckbox"] label,
[data-testid="stRadio"] label {
    display: flex;
    align-items: center;
    line-height: 1.5;
    overflow-wrap: anywhere;
}
[data-baseweb="input"] > div,
[data-baseweb="select"] > div,
[data-testid="stExpander"] details {
    background-color: #FFFFFF;
    border-color: #CBD5E1 !important;
    max-width: 100%;
    box-sizing: border-box;
}
/* Explicit keyboard focus-visible indicators */
button:focus-visible,
a:focus-visible,
input:focus-visible,
textarea:focus-visible,
select:focus-visible,
[tabindex]:focus-visible,
[role="tab"]:focus-visible,
[role="radio"]:focus-visible,
[role="checkbox"]:focus-visible,
[data-baseweb="input"] input:focus-visible,
[data-baseweb="select"] *:focus-visible,
[data-baseweb="tab"]:focus-visible,
[data-testid="stSidebar"] a:focus-visible,
[data-testid="stSidebar"] button:focus-visible,
[data-testid="stSidebar"] [role="radiogroup"] label:focus-within {
    outline: 2px solid #1D4ED8 !important;
    outline-offset: 2px !important;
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


def _format_date(value: Any) -> str:
    return _as_date(value).strftime("%d %b %Y")


def _flash_success(message: str) -> None:
    st.session_state["flash_success"] = message


def _render_flash_messages() -> None:
    msg = st.session_state.pop("flash_success", None)
    if msg:
        st.success(msg)
        st.toast(msg)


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
        st.session_state["auth_notice"] = f"Your session has expired. Please sign in again. ({exc})"
        st.rerun()
        return None


def _render_budget_status_row(budget: dict[str, Any]) -> None:
    status = str(budget["status"])
    label, badge_cls, fill_color, aria_role = BUDGET_STATUS_META.get(
        status, ("On Track", "badge-ok", "#047857", "status")
    )
    pct = float(budget["utilization_pct"])
    spent = float(budget["actual_spent"])
    allocated = float(budget["allocated_amount"])
    remaining = float(budget["remaining_budget"])
    overrun = float(budget["overrun_amount"])
    title = f"{budget['category_name']} ({budget['period_key']})"

    if status == "EXCEEDED":
        tail = f"{_format_pkr(overrun)} over budget" if overrun > 0 else "100% of limit used"
        detail = f"{pct:.1f}% used ({_format_pkr(spent)} spent of {_format_pkr(allocated)} limit • {tail})"
    elif status == "UNALLOCATED":
        detail = f"{_format_pkr(spent)} spent of {_format_pkr(allocated)} limit"
    else:
        detail = (
            f"{pct:.1f}% used ({_format_pkr(spent)} spent of {_format_pkr(allocated)} limit • "
            f"{_format_pkr(remaining)} remaining)"
        )

    summary_line = f"{title} — {detail}"
    bar_width = min(100.0, max(0.0, pct))
    safe_line = html.escape(summary_line)
    safe_label = html.escape(label)

    st.markdown(
        f"""
        <div class="budget-card" role="{aria_role}" aria-label="{safe_label}: {safe_line}">
          <div class="budget-row-head">
            <span class="budget-summary-text">{safe_line}</span>
            <span class="budget-badge {badge_cls}">{safe_label}</span>
          </div>
          <div class="budget-track" role="progressbar" aria-valuenow="{bar_width:.0f}" aria-valuemin="0" aria-valuemax="100">
            <div class="budget-fill" style="width: {bar_width:.1f}%; background-color: {fill_color};"></div>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def _period_caption(summary: dict[str, Any]) -> str:
    if summary.get("start_date") and summary.get("end_date"):
        return f"Showing {_format_date(summary['start_date'])} – {_format_date(summary['end_date'])}"
    return f"Showing all activity through {_format_date(date.today())}"


def render_auth_page() -> None:
    with st.container(key="auth_card_box"):
        st.markdown(
            """
            <div class="auth-card-header">
              <h2>Personal Finance Manager</h2>
              <p>Sign in or create an account to track income, expenses, budgets, and statements.</p>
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
                            st.session_state["nav_page"] = "Overview"
                            st.rerun()
                        except (AuthenticationError, ValidationError) as exc:
                            st.error(str(exc))

            with tab_register:
                with st.form("register_form", clear_on_submit=True):
                    full_name = st.text_input("Full Name", placeholder="e.g., Ayesha Khan")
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
                            st.session_state["nav_page"] = "Overview"
                            _flash_success("Account created. Welcome to Personal Finance Manager.")
                            st.rerun()
                        except ValidationError as exc:
                            st.error(str(exc))


def render_dashboard_page() -> None:
    ctx = _require_ui_auth()
    if not ctx:
        return
    token, user = ctx

    st.title("Overview")
    _render_flash_messages()
    st.caption(f"Account: {user.full_name}")

    fcol1, fcol2, fcol3, fcol4 = st.columns([1.3, 1.2, 1.2, 1.2])
    mode_label = fcol1.selectbox(
        "Period",
        options=PERIOD_OPTIONS,
        format_func=lambda m: PERIOD_LABELS[m],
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
            "Group By",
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

    st.caption(_period_caption(summary))

    has_any_transactions = bool(transaction_service.list_transactions(token))
    b_period_type = "weekly" if mode_label == "week" else "monthly"
    b_period_key = current_period_key(b_period_type, ref_date)
    budgets = budget_service.list_budgets_with_status(
        token=token,
        period_type=b_period_type,
        period_key=b_period_key,
    )

    if not has_any_transactions:
        st.info(
            "You have no transactions yet—select Transactions in the sidebar to record your first income or expense."
        )
    else:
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
                else "No goal set"
            ),
        )

    st.subheader("Budget Status")
    if not budgets:
        st.info(
            f"No {b_period_type} budgets set for {b_period_key}—open Budgets & Categories in the sidebar to set a spending limit."
        )
    else:
        for b in budgets:
            _render_budget_status_row(b)

    if not has_any_transactions:
        return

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
            df_cat_display = pd.DataFrame(
                {
                    "Category": df_cat["category_name"],
                    "Amount": df_cat["total_amount"].map(_format_pkr),
                    "Share": df_cat["share_pct"].map(lambda p: f"{p:.1f}%"),
                    "Count": df_cat["transaction_count"],
                }
            )
            st.dataframe(df_cat_display, width="stretch", hide_index=True)

    with c_right:
        st.subheader(f"Income & Spending Trends ({trend_gran.title()})")
        trends = analytics_service.get_spending_trends(
            token=token,
            granularity=trend_gran,
        )
        if not trends:
            st.info("No transaction history available for trends yet.")
        else:
            df_trend = pd.DataFrame(trends)
            for col in ("income", "expense", "net"):
                df_trend[col] = pd.to_numeric(df_trend[col], errors="coerce").fillna(0.0)
            st.line_chart(
                df_trend.set_index("period")[["income", "expense", "net"]],
                width="stretch",
            )
            df_trend_display = pd.DataFrame(
                {
                    "Period": df_trend["period"],
                    "Income": df_trend["income"].map(_format_pkr),
                    "Expenses": df_trend["expense"].map(_format_pkr),
                    "Net": df_trend["net"].map(_format_pkr),
                }
            )
            st.dataframe(df_trend_display, width="stretch", hide_index=True)


def render_transactions_page() -> None:
    ctx = _require_ui_auth()
    if not ctx:
        return
    token, _ = ctx

    st.title("Transactions")
    _render_flash_messages()

    all_categories = category_service.list_categories(token)
    if not all_categories:
        st.info("You have no categories yet—open Budgets & Categories to create one first.")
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
            st.info(f"No {tx_type_choice} categories available—add one in Budgets & Categories.")
        else:
            with st.form("add_tx_form", clear_on_submit=True):
                c1, c2, c3 = st.columns(3)
                selected_cat = c1.selectbox(
                    "Category",
                    options=typed_cats,
                    format_func=lambda c: c["name"],
                    key=f"add_tx_cat_{tx_type_choice}",
                )
                amount = c2.number_input(
                    "Amount (PKR)",
                    min_value=0.01,
                    value=1500.00,
                    step=100.0,
                    help="e.g., 2500",
                )
                tx_dt = c3.date_input("Date", value=date.today())
                desc = st.text_input("Description", placeholder="e.g., Monthly groceries")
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
                        _flash_success("Transaction saved.")
                        st.rerun()
                    except (ValidationError, AuthorizationError) as exc:
                        st.error(str(exc))

    all_user_tx = transaction_service.list_transactions(token)
    if not all_user_tx:
        st.info("No transactions recorded yet—use the Add Transaction form above to record your first entry.")
        return

    st.subheader("Transaction History")
    fc_search, fc_type, fc_cat = st.columns([2.0, 1.0, 1.4])
    f_search = fc_search.text_input(
        "Search description",
        placeholder="e.g., Monthly groceries or rent",
    )
    f_type = fc_type.selectbox(
        "Type",
        options=["all", "income", "expense"],
        format_func=lambda v: "All" if v == "all" else v.title(),
    )
    cat_options = [{"id": None, "name": "All"}] + all_categories
    f_cat = fc_cat.selectbox("Category", options=cat_options, format_func=lambda c: c["name"])

    fd_from, fd_to = st.columns(2)
    f_start = fd_from.date_input("From", value=date.today() - timedelta(days=365))
    f_end = fd_to.date_input("To", value=date.today() + timedelta(days=30))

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
        st.info("No transactions match your current search or filters.")
        return

    df_tx = pd.DataFrame(tx_rows)[
        ["id", "tx_date", "tx_type", "category_name", "amount", "description"]
    ].copy()
    df_tx_display = pd.DataFrame(
        {
            "ID": df_tx["id"],
            "Date": df_tx["tx_date"].map(_format_date),
            "Type": df_tx["tx_type"].str.title(),
            "Category": df_tx["category_name"],
            "Amount": pd.to_numeric(df_tx["amount"], errors="coerce").fillna(0.0).map(_format_pkr),
            "Description": df_tx["description"],
        }
    )
    st.dataframe(df_tx_display, width="stretch", hide_index=True)

    st.subheader("Edit or Delete Transaction")
    tx_by_id = {int(tx["id"]): tx for tx in tx_rows}
    target_id = st.selectbox(
        "Select Transaction",
        options=list(tx_by_id.keys()),
        format_func=lambda tid: (
            f"#{tid} | {_format_date(tx_by_id[tid]['tx_date'])} | "
            f"{tx_by_id[tid]['tx_type'].title()} | {tx_by_id[tid]['category_name']} | "
            f"{_format_pkr(tx_by_id[tid]['amount'])}"
        ),
    )
    target_tx = tx_by_id[target_id]

    edit_col, del_col = st.columns([3, 1.3])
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
                    placeholder="e.g., Monthly groceries",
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
                        _flash_success(f"Transaction #{target_id} updated.")
                        st.rerun()
                    except (ValidationError, AuthorizationError, LookupError) as exc:
                        st.error(str(exc))

    with del_col:
        with st.container(border=True):
            confirm_tx_del = st.checkbox(
                f"Confirm deleting #{target_id}",
                key=f"confirm_del_tx_{target_id}",
            )
            if st.button(
                "Delete Transaction",
                key=f"del_tx_btn_{target_id}",
                disabled=not confirm_tx_del,
                width="stretch",
            ):
                try:
                    transaction_service.delete_transaction(token=token, transaction_id=target_id)
                    _flash_success(f"Transaction #{target_id} deleted.")
                    st.rerun()
                except LookupError as exc:
                    st.error(str(exc))


def render_budgets_categories_page() -> None:
    ctx = _require_ui_auth()
    if not ctx:
        return
    token, _ = ctx

    st.title("Budgets & Categories")
    _render_flash_messages()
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
            scope_options = [{"id": None, "name": "All Expenses (Overall Budget)"}] + expense_cats

            with st.form(f"budget_form_{b_type}"):
                bc1, bc2 = st.columns(2)
                b_key = bc1.text_input(
                    "Period (YYYY-MM or YYYY-Www)",
                    value=default_key,
                    placeholder="e.g., 2026-12",
                    key=f"budget_key_input_{b_type}",
                )
                b_scope = bc2.selectbox(
                    "Category",
                    options=scope_options,
                    format_func=lambda c: c["name"],
                    key=f"budget_scope_select_{b_type}",
                )
                bc3, bc4 = st.columns(2)
                b_alloc = bc3.number_input(
                    "Spending Limit (PKR)",
                    min_value=0.0,
                    value=50000.0,
                    step=1000.0,
                    key=f"budget_alloc_input_{b_type}",
                )
                b_savings = bc4.number_input(
                    "Savings Goal (PKR)",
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
                        _flash_success(f"Budget saved for {b_scope['name']} ({b_key}).")
                        st.rerun()
                    except (ValidationError, AuthorizationError) as exc:
                        st.error(str(exc))

        st.subheader("Your Budgets")
        all_budgets = budget_service.list_budgets_with_status(token)
        if not all_budgets:
            st.info("No budgets set yet—use the Set or Update Budget form above to add your first spending limit.")
        else:
            for b in all_budgets:
                row_col, ctrl_col = st.columns([4.5, 1.5])
                with row_col:
                    _render_budget_status_row(b)
                with ctrl_col:
                    confirm_b = st.checkbox(
                        "Confirm delete",
                        key=f"confirm_del_b_{b['id']}",
                    )
                    if st.button(
                        "Delete",
                        key=f"del_b_{b['id']}",
                        disabled=not confirm_b,
                        width="stretch",
                    ):
                        try:
                            budget_service.delete_budget(token, int(b["id"]))
                            _flash_success(
                                f"Budget for {b['category_name']} ({b['period_key']}) deleted."
                            )
                            st.rerun()
                        except LookupError as exc:
                            st.error(str(exc))

    with tab_cats:
        c_add, c_list = st.columns([1.1, 2])
        with c_add:
            st.subheader("New Category")
            with st.form("add_cat_form", clear_on_submit=True):
                c_name = st.text_input("Name", placeholder="e.g., Groceries")
                c_type = st.selectbox("Type", options=["expense", "income"], format_func=str.title)
                if st.form_submit_button("Create Category", type="primary", width="stretch"):
                    try:
                        category_service.create_category(token, c_name, c_type)
                        _flash_success(f"Category '{c_name.strip()}' created.")
                        st.rerun()
                    except ValidationError as exc:
                        st.error(str(exc))

        with c_list:
            st.subheader("Your Categories")
            cats = category_service.list_categories(token)
            if not cats:
                st.info("No categories found—use the New Category form on the left to add one.")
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
                    format_func=lambda c: f"{c['name']} ({c['type'].title()})",
                )
                rc1, rc2 = st.columns([2.5, 1])
                new_cat_name = rc1.text_input(
                    "Rename Category",
                    value=sel_cat["name"],
                    placeholder="e.g., Household Supplies",
                    key=f"rename_cat_input_{sel_cat['id']}",
                    label_visibility="collapsed",
                )
                if rc2.button("Rename", key=f"rename_cat_btn_{sel_cat['id']}", width="stretch"):
                    try:
                        category_service.rename_category(token, int(sel_cat["id"]), new_cat_name)
                        _flash_success(f"Category renamed to '{new_cat_name.strip()}'.")
                        st.rerun()
                    except (ValidationError, LookupError) as exc:
                        st.error(str(exc))

                dc1, dc2 = st.columns([2.5, 1])
                confirm_cat_del = dc1.checkbox(
                    f"Confirm deleting '{sel_cat['name']}'",
                    key=f"confirm_del_cat_{sel_cat['id']}",
                )
                if dc2.button(
                    "Delete",
                    key=f"del_cat_btn_{sel_cat['id']}",
                    disabled=not confirm_cat_del,
                    width="stretch",
                ):
                    try:
                        category_service.delete_category(token, int(sel_cat["id"]))
                        _flash_success(f"Category '{sel_cat['name']}' deleted.")
                        st.rerun()
                    except (ValidationError, LookupError) as exc:
                        st.error(str(exc))


def render_recurring_page() -> None:
    ctx = _require_ui_auth()
    if not ctx:
        return
    token, _ = ctx

    st.title("Scheduled Bills & Income")
    _render_flash_messages()
    all_cats = category_service.list_categories(token)

    top_a, top_b = st.columns([2.2, 1])
    as_of = top_a.date_input("Post Due Items Through", value=date.today())
    top_b.write("")
    if top_b.button("Post Due Items", type="primary", width="stretch"):
        try:
            posted = recurring_service.post_due_recurring_transactions(token, as_of_date=as_of)
            if posted:
                _flash_success(f"Posted {len(posted)} scheduled transaction(s).")
                st.rerun()
            else:
                st.info("No active items are due through the selected date.")
        except ValidationError as exc:
            st.error(str(exc))

    with st.expander("Add Scheduled Bill or Income", expanded=False):
        r_type = st.radio(
            "Type",
            options=["expense", "income"],
            horizontal=True,
            format_func=str.title,
            key="rec_type_radio",
        )
        typed_cats = [c for c in all_cats if c["type"] == r_type]
        if not typed_cats:
            st.info(f"No {r_type} categories available—add one in Budgets & Categories.")
        else:
            with st.form("recurring_form", clear_on_submit=True):
                rc1, rc2, rc3 = st.columns(3)
                r_title = rc1.text_input("Title", placeholder="e.g., Monthly rent")
                r_cat = rc2.selectbox(
                    "Category",
                    options=typed_cats,
                    format_func=lambda c: c["name"],
                    key=f"rec_cat_select_{r_type}",
                )
                r_amt = rc3.number_input(
                    "Amount (PKR)",
                    min_value=0.01,
                    value=4500.0,
                    step=500.0,
                    help="e.g., 25000",
                )
                rc4, rc5 = st.columns(2)
                r_freq = rc4.selectbox("Frequency", options=["monthly", "weekly"], format_func=str.title)
                r_due = rc5.date_input("Next Due Date", value=date.today() + timedelta(days=7))
                if st.form_submit_button("Save Scheduled Item", type="primary"):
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
                        _flash_success("Scheduled item saved.")
                        st.rerun()
                    except (ValidationError, AuthorizationError) as exc:
                        st.error(str(exc))

    st.subheader("Scheduled Items")
    rules = recurring_service.list_recurring_rules(token)
    if not rules:
        st.info("No scheduled bills or income yet—use the Add Scheduled Bill or Income form above to create one.")
        return

    for r in rules:
        with st.container(border=True):
            c1, c2, c3, c4 = st.columns([2.5, 1.8, 1.1, 1.4])
            state_label = "Active" if r["is_active"] else "Paused"
            c1.markdown(
                f"**{r['title']}** — {r['category_name']} ({r['tx_type'].title()}) • **{state_label}**"
            )
            c2.markdown(
                f"{_format_pkr(r['amount'])} / {r['frequency']} • Next due: **{_format_date(r['next_due_date'])}**"
            )
            if c3.button(
                "Pause" if r["is_active"] else "Resume",
                key=f"tog_rec_{r['id']}",
                width="stretch",
            ):
                try:
                    recurring_service.toggle_recurring_rule(token, int(r["id"]), not r["is_active"])
                    new_state = "paused" if r["is_active"] else "resumed"
                    _flash_success(f"'{r['title']}' {new_state}.")
                    st.rerun()
                except LookupError as exc:
                    st.error(str(exc))
            with c4:
                confirm_rec = st.checkbox("Confirm delete", key=f"confirm_del_rec_{r['id']}")
                if st.button(
                    "Delete",
                    key=f"del_rec_{r['id']}",
                    disabled=not confirm_rec,
                    width="stretch",
                ):
                    try:
                        recurring_service.delete_recurring_rule(token, int(r["id"]))
                        _flash_success(f"Scheduled item '{r['title']}' deleted.")
                        st.rerun()
                    except LookupError as exc:
                        st.error(str(exc))

    st.divider()
    st.subheader("Upcoming Schedule")
    horizon = st.slider("Show Next (Days)", min_value=7, max_value=120, value=45, step=7)
    upcoming = recurring_service.get_upcoming_occurrences(token, horizon_days=horizon)
    if not upcoming:
        st.info(f"No scheduled bills or income due within the next {horizon} days.")
    else:
        df_up = pd.DataFrame(upcoming)[
            ["due_date", "title", "tx_type", "category_name", "amount", "frequency"]
        ].copy()
        df_up_display = pd.DataFrame(
            {
                "Due Date": df_up["due_date"].map(_format_date),
                "Title": df_up["title"],
                "Type": df_up["tx_type"].str.title(),
                "Category": df_up["category_name"],
                "Amount": pd.to_numeric(df_up["amount"], errors="coerce").fillna(0.0).map(_format_pkr),
                "Frequency": df_up["frequency"].str.title(),
            }
        )
        st.dataframe(df_up_display, width="stretch", hide_index=True)


def render_reports_export_page() -> None:
    ctx = _require_ui_auth()
    if not ctx:
        return
    token, user = ctx

    st.title("Statements & Export")
    _render_flash_messages()

    rc1, rc2, rc3, rc4 = st.columns(4)
    p_mode = rc1.selectbox(
        "Period",
        options=PERIOD_OPTIONS,
        format_func=lambda m: PERIOD_LABELS[m],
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

    st.caption(_period_caption(summary))

    if int(summary["transaction_count"]) == 0:
        st.info(
            "No transactions found for this period—record transactions or choose another period to download a statement."
        )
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
            st.session_state["auth_notice"] = f"Your session has expired. Please sign in again. ({exc})"
            token = None

    if current_user is None:
        with st.sidebar:
            st.markdown("### Personal Finance")
            st.caption("Sign in to access your account.")
        render_auth_page()
        return

    if st.session_state.get("nav_page") not in WORKSPACE_PAGES:
        st.session_state["nav_page"] = "Overview"

    with st.sidebar:
        st.markdown("### Personal Finance")
        st.markdown(f"**{current_user.full_name}**\n\n`{current_user.email}`")
        if st.button("Sign Out", width="stretch"):
            auth_service.logout_user(st.session_state)
            st.session_state.pop("nav_page", None)
            st.rerun()

        st.divider()
        selected = st.radio(
            "Navigation",
            options=WORKSPACE_PAGES,
            index=WORKSPACE_PAGES.index(st.session_state["nav_page"]),
        )
        if selected != st.session_state["nav_page"]:
            st.session_state["nav_page"] = selected
            st.rerun()

    page = st.session_state["nav_page"]
    if page == "Overview":
        render_dashboard_page()
    elif page == "Transactions":
        render_transactions_page()
    elif page == "Budgets & Categories":
        render_budgets_categories_page()
    elif page == "Scheduled Bills & Income":
        render_recurring_page()
    elif page == "Statements & Export":
        render_reports_export_page()


if __name__ == "__main__":
    main()
