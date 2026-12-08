"""Streamlit Multi-Page Personal Finance & Budget Management Application (FR-10)."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

import pandas as pd
import streamlit as st

from src.auth.authorization import AuthorizationError, require_authenticated_user
from src.auth.jwt_handler import AuthenticationError
from src.db.database import init_db
from src.seed.demo_seeder import DEMO_USERS, seed_demo_data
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
    page_title="Smart Personal Finance & Budget Manager",
    page_icon="💳",
    layout="wide",
    initial_sidebar_state="expanded",
)

NAV_PAGES = [
    "Login / Register",
    "Dashboard & Analytics",
    "Transactions (Add/Edit/Delete)",
    "Categories & Budgets",
    "Recurring Rules",
    "Reports & Export (CSV/JSON)",
    "Architecture & Traceability",
]


@st.cache_resource(show_spinner=False)
def _bootstrap_database() -> bool:
    """Initialize MySQL schema and idempotently ensure demo data exists."""
    init_db()
    seed_demo_data()
    return True


def _format_pkr(value: float | int) -> str:
    return f"PKR {float(value):,.2f}"


def _get_token() -> str | None:
    return st.session_state.get("jwt_token")


def _require_ui_auth() -> tuple[str, Any] | None:
    """Verify session JWT before rendering any protected view."""
    token = _get_token()
    if not token:
        st.warning("Please sign in on the **Login / Register** page to access your financial workspace.")
        return None
    try:
        user = require_authenticated_user(token)
        return token, user
    except (AuthenticationError, AuthorizationError) as exc:
        auth_service.logout_user(st.session_state)
        st.error(f"Session expired or invalid: {exc}. Please sign in again.")
        return None


def _handle_demo_login(email: str, password: str) -> None:
    seed_demo_data()
    result = auth_service.login_user(email=email, password=password)
    st.session_state["jwt_token"] = result["token"]
    st.session_state["current_user"] = result["user"]
    st.session_state["nav_page"] = "Dashboard & Analytics"
    st.rerun()


def render_login_register_page() -> None:
    st.title("🔐 Smart Personal Finance & Budget Manager")
    st.caption("5-Layer JWT-Secured Financial Workspace • MySQL 8.0 InnoDB Persistence")

    token = _get_token()
    if token:
        try:
            user = require_authenticated_user(token)
            st.success(f"Authenticated as **{user.full_name}** (`{user.email}`)")
            col_a, col_b = st.columns([1, 4])
            if col_a.button("Go to Dashboard →", type="primary", use_container_width=True):
                st.session_state["nav_page"] = "Dashboard & Analytics"
                st.rerun()
            if col_b.button("Logout Session"):
                auth_service.logout_user(st.session_state)
                st.rerun()
            st.divider()
        except AuthenticationError:
            auth_service.logout_user(st.session_state)

    st.subheader("⚡ Instant One-Click Judge Demo Access")
    dcol1, dcol2 = st.columns(2)
    with dcol1:
        st.info("**Ayesha Khan** (`ayesha.demo@example.com`)\n\nSoftware Engineer • 5 months PKR data • WARNING & EXCEEDED budget alerts")
        if st.button("Demo Login: Ayesha Khan", type="primary", use_container_width=True):
            _handle_demo_login(DEMO_USERS[0]["email"], DEMO_USERS[0]["password"])
    with dcol2:
        st.info("**Bilal Ahmed** (`bilal.demo@example.com`)\n\nAgency Founder • Isolated multi-tenant ledger • Weekly & Monthly budgets")
        if st.button("Demo Login: Bilal Ahmed", type="primary", use_container_width=True):
            _handle_demo_login(DEMO_USERS[1]["email"], DEMO_USERS[1]["password"])

    st.divider()
    tab_login, tab_register = st.tabs(["🔑 Sign In", "📝 Create New Account"])

    with tab_login:
        with st.form("login_form", clear_on_submit=False):
            email = st.text_input("Email Address", placeholder="you@example.com")
            password = st.text_input("Password", type="password", placeholder="••••••••")
            submitted = st.form_submit_button("Sign In", type="primary")
            if submitted:
                try:
                    res = auth_service.login_user(email=email, password=password)
                    st.session_state["jwt_token"] = res["token"]
                    st.session_state["current_user"] = res["user"]
                    st.session_state["nav_page"] = "Dashboard & Analytics"
                    st.rerun()
                except (AuthenticationError, ValidationError) as exc:
                    st.error(str(exc))

    with tab_register:
        with st.form("register_form", clear_on_submit=True):
            full_name = st.text_input("Full Name", placeholder="Zainab Malik")
            reg_email = st.text_input("Email Address", placeholder="zainab@example.com")
            reg_pw = st.text_input("Password (minimum 6 characters)", type="password")
            reg_submit = st.form_submit_button("Register & Issue JWT", type="primary")
            if reg_submit:
                try:
                    res = auth_service.register_user(
                        full_name=full_name,
                        email=reg_email,
                        password=reg_pw,
                        seed_defaults=True,
                    )
                    st.session_state["jwt_token"] = res["token"]
                    st.session_state["current_user"] = res["user"]
                    st.session_state["nav_page"] = "Dashboard & Analytics"
                    st.rerun()
                except ValidationError as exc:
                    st.error(str(exc))


def render_dashboard_page() -> None:
    ctx = _require_ui_auth()
    if not ctx:
        return
    token, user = ctx

    st.title(f"📊 Financial Dashboard — {user.full_name}")

    fcol1, fcol2, fcol3, fcol4 = st.columns([1.4, 1.3, 1.3, 1.2])
    mode_label = fcol1.selectbox(
        "Summary Window",
        options=["month", "week", "day", "custom", "all"],
        format_func=lambda m: {
            "month": "Monthly View",
            "week": "Weekly View",
            "day": "Daily View",
            "custom": "Custom Date Range",
            "all": "All-Time Ledger",
        }[m],
    )
    ref_date = fcol2.date_input("Reference Date", value=date.today())
    custom_start: date | None = None
    custom_end: date | None = None
    if mode_label == "custom":
        custom_start = fcol3.date_input("Start Date", value=date.today() - timedelta(days=90))
        custom_end = fcol4.date_input("End Date", value=date.today())
    else:
        trend_gran = fcol3.selectbox("Trend Granularity", options=["monthly", "weekly"])

    if mode_label == "custom":
        trend_gran = "monthly"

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
    k1.metric("Total Income", _format_pkr(summary["total_income"]))
    k2.metric("Total Expenses", _format_pkr(summary["total_expenses"]))
    k3.metric(
        "Net Balance",
        _format_pkr(summary["net_balance"]),
        delta=f"{summary['savings_rate_pct']:.1f}% net rate",
    )
    target_val = summary["savings_target"]
    k4.metric(
        "Period Savings",
        _format_pkr(summary["savings"]),
        delta=(
            f"{summary['savings_target_progress_pct']:.1f}% of {_format_pkr(target_val)} target"
            if target_val > 0
            else "No savings target set"
        ),
    )

    # Budget threshold alerts section (FR-07)
    st.subheader("🚨 Active Budget Utilization & Threshold Alerts")
    b_period_type = "weekly" if mode_label == "week" else "monthly"
    b_period_key = current_period_key(b_period_type, ref_date)
    budgets = budget_service.list_budgets_with_status(
        token=token,
        period_type=b_period_type,
        period_key=b_period_key,
    )
    if not budgets:
        st.info(f"No {b_period_type} budgets configured for `{b_period_key}` yet.")
    else:
        for b in budgets:
            label = f"**{b['category_name']}** (`{b['period_key']}`) — {_format_pkr(b['actual_spent'])} / {_format_pkr(b['allocated_amount'])}"
            if b["status"] == "EXCEEDED":
                st.error(f"🛑 **EXCEEDED ({b['utilization_pct']:.1f}%)** • {label} • {b['alert_message']}")
            elif b["status"] == "WARNING":
                st.warning(f"⚠️ **WARNING ({b['utilization_pct']:.1f}%)** • {label} • {b['alert_message']}")
            elif b["status"] == "UNALLOCATED":
                st.info(f"ℹ️ **UNALLOCATED** • {label}")
            else:
                st.success(f"✅ **OK ({b['utilization_pct']:.1f}%)** • {label} • {b['alert_message']}")

    st.divider()
    c_left, c_right = st.columns(2)

    with c_left:
        st.subheader("🍕 Expense Breakdown by Category")
        breakdown = analytics_service.get_category_breakdown(
            token=token,
            tx_type="expense",
            start_date=summary["start_date"],
            end_date=summary["end_date"],
        )
        if not breakdown:
            st.info("No expenses recorded in this window.")
        else:
            df_cat = pd.DataFrame(breakdown)
            chart_df = df_cat.set_index("category_name")[["total_amount"]]
            st.bar_chart(chart_df)
            st.dataframe(
                df_cat[["category_name", "total_amount", "share_pct", "transaction_count"]].rename(
                    columns={
                        "category_name": "Category",
                        "total_amount": "Amount (PKR)",
                        "share_pct": "Share (%)",
                        "transaction_count": "Tx Count",
                    }
                ),
                use_container_width=True,
                hide_index=True,
            )

    with c_right:
        st.subheader(f"📈 Income vs. Expense Trends ({trend_gran.title()})")
        trends = analytics_service.get_spending_trends(
            token=token,
            granularity=trend_gran,
        )
        if not trends:
            st.info("Not enough transaction history to plot trends.")
        else:
            df_trend = pd.DataFrame(trends).set_index("period")
            st.line_chart(df_trend[["income", "expense", "net"]])
            st.dataframe(df_trend.reset_index(), use_container_width=True, hide_index=True)


def render_transactions_page() -> None:
    ctx = _require_ui_auth()
    if not ctx:
        return
    token, _ = ctx

    st.title("💸 Transactions Management (CRUD)")

    all_categories = category_service.list_categories(token)
    if not all_categories:
        st.warning("Create at least one category in **Categories & Budgets** first.")
        return

    with st.expander("➕ Record New Transaction", expanded=True):
        tx_type_choice = st.radio(
            "Transaction Type",
            options=["expense", "income"],
            horizontal=True,
            format_func=str.title,
        )
        typed_cats = [c for c in all_categories if c["type"] == tx_type_choice]
        if not typed_cats:
            st.info(f"No {tx_type_choice} categories found. Add one under Categories & Budgets.")
        else:
            with st.form("add_tx_form", clear_on_submit=True):
                c1, c2, c3 = st.columns(3)
                selected_cat = c1.selectbox(
                    "Category",
                    options=typed_cats,
                    format_func=lambda c: c["name"],
                )
                amount = c2.number_input("Amount (PKR)", min_value=0.01, value=1500.00, step=100.0)
                tx_dt = c3.date_input("Transaction Date", value=date.today())
                desc = st.text_input("Description / Memo", placeholder="e.g., Weekly groceries at Metro")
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
                        st.success("Transaction recorded!")
                        st.rerun()
                    except (ValidationError, AuthorizationError) as exc:
                        st.error(str(exc))

    st.subheader("🔍 Filter & Manage Existing Transactions")
    fc1, fc2, fc3, fc4, fc5 = st.columns([1.2, 1.2, 1.1, 1.3, 1.5])
    f_start = fc1.date_input("From Date", value=date.today() - timedelta(days=180))
    f_end = fc2.date_input("To Date", value=date.today() + timedelta(days=30))
    f_type = fc3.selectbox("Type", options=["all", "expense", "income"])
    cat_options = [{"id": None, "name": "All Categories"}] + all_categories
    f_cat = fc4.selectbox("Category Filter", options=cat_options, format_func=lambda c: c["name"])
    f_search = fc5.text_input("Keyword Search", placeholder="Search description or category...")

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
        st.info("No transactions match the selected filters.")
        return

    df_tx = pd.DataFrame(tx_rows)[
        ["id", "tx_date", "tx_type", "category_name", "amount", "description"]
    ]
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
        use_container_width=True,
        hide_index=True,
    )

    st.subheader("✏️ Edit or Delete Transaction")
    tx_by_id = {tx["id"]: tx for tx in tx_rows}
    target_id = st.selectbox(
        "Select Transaction to Modify",
        options=list(tx_by_id.keys()),
        format_func=lambda tid: (
            f"#{tid} | {tx_by_id[tid]['tx_date']} | {tx_by_id[tid]['tx_type'].upper()} | "
            f"{tx_by_id[tid]['category_name']} | PKR {tx_by_id[tid]['amount']:,.2f}"
        ),
    )
    target_tx = tx_by_id[target_id]

    edit_col, del_col = st.columns([3, 1])
    with edit_col:
        matching_cats = [c for c in all_categories if c["type"] == target_tx["tx_type"]]
        cat_idx = next(
            (i for i, c in enumerate(matching_cats) if int(c["id"]) == int(target_tx["category_id"])),
            0,
        )
        with st.form("edit_tx_form"):
            ec1, ec2, ec3 = st.columns(3)
            e_cat = ec1.selectbox(
                "Category",
                options=matching_cats,
                index=cat_idx,
                format_func=lambda c: c["name"],
            )
            e_amt = ec2.number_input(
                "Amount (PKR)",
                min_value=0.01,
                value=float(target_tx["amount"]),
                step=100.0,
            )
            e_dt = ec3.date_input("Date", value=target_tx["tx_date"])
            e_desc = st.text_input("Description", value=target_tx["description"])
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
        if st.button(f"🗑️ Delete Transaction #{target_id}", use_container_width=True):
            try:
                transaction_service.delete_transaction(token=token, transaction_id=target_id)
                st.success(f"Transaction #{target_id} deleted.")
                st.rerun()
            except LookupError as exc:
                st.error(str(exc))


def render_categories_budgets_page() -> None:
    ctx = _require_ui_auth()
    if not ctx:
        return
    token, _ = ctx

    st.title("🎯 Categories & Budget Thresholds")
    tab_budgets, tab_cats = st.tabs(["💰 Monthly & Weekly Budgets", "🏷️ Custom Categories"])

    expense_cats = category_service.list_categories(token, cat_type="expense")

    with tab_budgets:
        with st.expander("➕ Set or Update Budget & Savings Target", expanded=True):
            b_type = st.radio("Budget Period Type", options=["monthly", "weekly"], horizontal=True)
            default_key = current_period_key(b_type, date.today())
            scope_options = [{"id": None, "name": "Overall Spending Budget (All Expense Categories)"}] + expense_cats

            with st.form("budget_form"):
                bc1, bc2 = st.columns(2)
                b_key = bc1.text_input(
                    "Period Key ('YYYY-MM' for monthly, 'YYYY-Www' for weekly)",
                    value=default_key,
                )
                b_scope = bc2.selectbox(
                    "Budget Scope",
                    options=scope_options,
                    format_func=lambda c: c["name"],
                )
                bc3, bc4 = st.columns(2)
                b_alloc = bc3.number_input(
                    "Allocated Budget Amount (PKR)",
                    min_value=0.0,
                    value=50000.0,
                    step=1000.0,
                )
                b_savings = bc4.number_input(
                    "Period Savings Target (PKR)",
                    min_value=0.0,
                    value=25000.0 if b_scope["id"] is None else 0.0,
                    step=1000.0,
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
                        st.success("Budget saved!")
                        st.rerun()
                    except (ValidationError, AuthorizationError) as exc:
                        st.error(str(exc))

        st.subheader("📋 Configured Budgets & Utilization Status")
        all_budgets = budget_service.list_budgets_with_status(token)
        if not all_budgets:
            st.info("No budgets configured yet.")
        else:
            for b in all_budgets:
                with st.container(border=True):
                    h1, h2, h3 = st.columns([3, 1.5, 0.7])
                    h1.markdown(
                        f"**{b['category_name']}** • `{b['period_type'].upper()}` `{b['period_key']}`"
                    )
                    h2.markdown(
                        f"**Status:** `{b['status']}` ({b['utilization_pct']:.1f}%)"
                    )
                    if h3.button("Delete", key=f"del_b_{b['id']}"):
                        budget_service.delete_budget(token, b["id"])
                        st.rerun()

                    progress_ratio = min(1.0, max(0.0, b["utilization_pct"] / 100.0))
                    st.progress(progress_ratio, text=b["alert_message"])
                    m1, m2, m3, m4 = st.columns(4)
                    m1.caption(f"Allocated: {_format_pkr(b['allocated_amount'])}")
                    m2.caption(f"Spent: {_format_pkr(b['actual_spent'])}")
                    m3.caption(f"Remaining: {_format_pkr(b['remaining_budget'])}")
                    m4.caption(f"Savings Target: {_format_pkr(b['savings_target'])}")

    with tab_cats:
        c_add, c_list = st.columns([1.2, 2])
        with c_add:
            st.subheader("Add Category")
            with st.form("add_cat_form", clear_on_submit=True):
                c_name = st.text_input("Category Name", placeholder="e.g., Charity / Zakat")
                c_type = st.selectbox("Category Type", options=["expense", "income"])
                if st.form_submit_button("Create Category", type="primary"):
                    try:
                        category_service.create_category(token, c_name, c_type)
                        st.success(f"Category '{c_name}' created.")
                        st.rerun()
                    except ValidationError as exc:
                        st.error(str(exc))

        with c_list:
            st.subheader("Your Categories")
            cats = category_service.list_categories(token)
            st.dataframe(
                pd.DataFrame(cats)[["id", "name", "type"]].rename(
                    columns={"id": "ID", "name": "Category Name", "type": "Type"}
                ),
                use_container_width=True,
                hide_index=True,
            )
            if cats:
                sel_cat = st.selectbox(
                    "Manage Category",
                    options=cats,
                    format_func=lambda c: f"{c['name']} ({c['type']})",
                )
                rc1, rc2 = st.columns([2, 1])
                new_cat_name = rc1.text_input("Rename To", value=sel_cat["name"])
                if rc1.button("Rename Category"):
                    try:
                        category_service.rename_category(token, sel_cat["id"], new_cat_name)
                        st.success("Category renamed.")
                        st.rerun()
                    except (ValidationError, LookupError) as exc:
                        st.error(str(exc))
                if rc2.button("🗑️ Delete Category"):
                    try:
                        category_service.delete_category(token, sel_cat["id"])
                        st.success("Category deleted.")
                        st.rerun()
                    except (ValidationError, LookupError) as exc:
                        st.error(str(exc))


def render_recurring_page() -> None:
    ctx = _require_ui_auth()
    if not ctx:
        return
    token, _ = ctx

    st.title("🔁 Recurring Transactions & Schedule Projection")
    all_cats = category_service.list_categories(token)

    top_a, top_b = st.columns([2, 1])
    as_of = top_a.date_input("Process Due Rules As Of Date", value=date.today())
    top_b.write("")
    if top_b.button("⚡ Post Due Recurring Transactions", type="primary", use_container_width=True):
        posted = recurring_service.post_due_recurring_transactions(token, as_of_date=as_of)
        if posted:
            st.success(f"Posted {len(posted)} due recurring transaction(s) and advanced due dates!")
        else:
            st.info("No active recurring rules were due on or before the selected date.")

    with st.expander("➕ Create Recurring Rule", expanded=False):
        r_type = st.radio("Rule Type", options=["expense", "income"], horizontal=True)
        typed_cats = [c for c in all_cats if c["type"] == r_type]
        if typed_cats:
            with st.form("recurring_form", clear_on_submit=True):
                rc1, rc2, rc3 = st.columns(3)
                r_title = rc1.text_input("Rule Title", placeholder="e.g., Monthly Fiber Internet")
                r_cat = rc2.selectbox("Category", options=typed_cats, format_func=lambda c: c["name"])
                r_amt = rc3.number_input("Amount (PKR)", min_value=0.01, value=4500.0, step=500.0)
                rc4, rc5 = st.columns(2)
                r_freq = rc4.selectbox("Frequency", options=["monthly", "weekly"])
                r_due = rc5.date_input("Next Due Date", value=date.today() + timedelta(days=7))
                if st.form_submit_button("Save Recurring Rule", type="primary"):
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

    st.subheader("📑 Configured Recurring Templates")
    rules = recurring_service.list_recurring_rules(token)
    if not rules:
        st.info("No recurring templates configured yet.")
    else:
        for r in rules:
            with st.container(border=True):
                c1, c2, c3, c4 = st.columns([3, 1.5, 1, 1])
                status_badge = "🟢 Active" if r["is_active"] else "⏸️ Paused"
                c1.markdown(
                    f"**{r['title']}** ({r['category_name']} • `{r['tx_type'].upper()}`)"
                )
                c2.markdown(
                    f"{_format_pkr(r['amount'])} / `{r['frequency']}` • Next: `{r['next_due_date']}`"
                )
                if c3.button(
                    "Pause" if r["is_active"] else "Activate",
                    key=f"tog_rec_{r['id']}",
                ):
                    recurring_service.toggle_recurring_rule(token, r["id"], not r["is_active"])
                    st.rerun()
                if c4.button(f"Delete ({status_badge})", key=f"del_rec_{r['id']}"):
                    recurring_service.delete_recurring_rule(token, r["id"])
                    st.rerun()

    st.divider()
    st.subheader("📅 Upcoming Occurrences Projection")
    horizon = st.slider("Projection Horizon (Days)", min_value=7, max_value=120, value=45, step=7)
    upcoming = recurring_service.get_upcoming_occurrences(token, horizon_days=horizon)
    if not upcoming:
        st.info(f"No occurrences scheduled within the next {horizon} days.")
    else:
        st.dataframe(
            pd.DataFrame(upcoming)[
                ["due_date", "title", "tx_type", "category_name", "amount", "frequency"]
            ].rename(
                columns={
                    "due_date": "Projected Date",
                    "title": "Rule Title",
                    "tx_type": "Type",
                    "category_name": "Category",
                    "amount": "Amount (PKR)",
                    "frequency": "Frequency",
                }
            ),
            use_container_width=True,
            hide_index=True,
        )


def render_reports_export_page() -> None:
    ctx = _require_ui_auth()
    if not ctx:
        return
    token, user = ctx

    st.title("📥 Financial Reports & Data Export (CSV / JSON)")
    st.caption("Exports strictly include only persisted records owned by your authenticated JWT identity.")

    rc1, rc2, rc3, rc4 = st.columns(4)
    p_mode = rc1.selectbox("Report Period", options=["month", "week", "day", "custom", "all"])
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
    m4.metric("Exported Rows", summary["transaction_count"])

    d1, d2 = st.columns(2)
    file_suffix = f"{user.email.split('@')[0]}_{p_mode}_{date.today().isoformat()}"
    d1.download_button(
        label="⬇️ Download Transactions (.CSV)",
        data=csv_data.encode("utf-8"),
        file_name=f"transactions_{file_suffix}.csv",
        mime="text/csv",
        type="primary",
        use_container_width=True,
    )
    d2.download_button(
        label="⬇️ Download Full Summary Report (.JSON)",
        data=json_data.encode("utf-8"),
        file_name=f"financial_report_{file_suffix}.json",
        mime="application/json",
        use_container_width=True,
    )

    with st.expander("Preview CSV Output", expanded=True):
        st.code(csv_data[:3000], language="csv")
    with st.expander("Preview JSON Report Output"):
        st.code(json_data[:3000], language="json")


def render_architecture_page() -> None:
    st.title("🏗️ 5-Layer Architecture & Requirement Traceability")
    st.markdown(
        """
        ### Layered Architecture (`NFR-01`)
        1. **Presentation Layer (`app.py`)** — Multi-page Streamlit UI passing session `jwt_token` on every action (`FR-10`).
        2. **Security & Guard Layer (`src/auth/`)** — `bcrypt` salted password hashing (`NFR-02`), `PyJWT` HS256 signed tokens (`NFR-03`), and `require_authenticated_user` ownership guard (`NFR-08`).
        3. **Service / Domain Layer (`src/services/`)** — Deterministic validation (`NFR-05`), budget threshold state machine (`OK`/`WARNING`/`EXCEEDED`/`UNALLOCATED`), recurring rule engine, analytics, and CSV/JSON export.
        4. **Repository Layer (`src/repositories/`)** — 100% parameterized `%s` SQL statements (`NFR-04`) explicitly scoped by `user_id = %s` (`NFR-08`).
        5. **Persistence Layer (`src/db/database.py`)** — MySQL 8.0 InnoDB relational schema (`utf8mb4_unicode_ci`) with foreign-key constraints and composite uniqueness indices.
        """
    )

    trace_rows = [
        ("FR-01", "User Registration & Validation", "src/services/auth_service.py", "tests/test_auth_jwt.py"),
        ("FR-02", "JWT Login & Session Lifecycle", "src/auth/jwt_handler.py, auth_service.py", "tests/test_auth_jwt.py"),
        ("FR-03", "Income & Expense Creation (>0 validation)", "src/services/transaction_service.py", "tests/test_transactions_budgets.py"),
        ("FR-04", "Transaction Read/Filter/Update/Delete", "src/repositories/transaction_repo.py", "tests/test_transactions_budgets.py"),
        ("FR-05", "Monthly/Weekly Budgets & Savings Targets", "src/services/budget_service.py", "tests/test_transactions_budgets.py"),
        ("FR-06", "Period Summaries (Day/Week/Month/Custom)", "src/services/analytics_service.py", "tests/test_recurring_analytics.py"),
        ("FR-07", "Budget Alerts (OK / WARNING / EXCEEDED / 0)", "src/services/budget_service.py", "tests/test_transactions_budgets.py"),
        ("FR-08", "Category Breakdown & Spending Trends", "src/services/analytics_service.py", "tests/test_recurring_analytics.py"),
        ("FR-09", "Recurring Rules & Auto-Posting Engine", "src/services/recurring_service.py", "tests/test_recurring_analytics.py"),
        ("FR-10", "Interactive Multi-Page Web UI", "app.py", "Manual & E2E Smoke Verification"),
        ("FR-11", "Authenticated CSV & JSON Export", "src/services/report_service.py", "tests/test_integration_isolation.py"),
        ("NFR-01", "5-Layer Modular Separation of Concerns", "src/auth, services, repositories, db", "Architecture Review"),
        ("NFR-02", "Bcrypt Salted Password Hashing", "src/auth/jwt_handler.py", "tests/test_auth_jwt.py"),
        ("NFR-03", "HS256 JWT Verification & Expiry Guard", "src/auth/jwt_handler.py", "tests/test_auth_jwt.py"),
        ("NFR-04", "Parameterized SQL Queries (%s)", "src/repositories/*.py", "tests/test_integration_isolation.py"),
        ("NFR-05", "Strict Input & Boundary Validation", "src/services/validators.py", "tests/test_transactions_budgets.py"),
        ("NFR-06", "Reproducible Setup, Seeder & CI Pipeline", "README.md, .github/workflows/ci.yml", "GitHub Actions CI"),
        ("NFR-07", "Complete Requirement-to-Test Traceability", "docs/TRACEABILITY.md", "All Pytest Suites"),
        ("NFR-08", "Strict Multi-User Data Isolation", "src/auth/authorization.py, repositories", "tests/test_integration_isolation.py"),
    ]
    st.dataframe(
        pd.DataFrame(trace_rows, columns=["Req ID", "Requirement", "Implementation Module", "Verification"]),
        use_container_width=True,
        hide_index=True,
    )


def main() -> None:
    try:
        _bootstrap_database()
    except Exception as exc:
        st.error(
            f"Database connection error: {exc}. Verify MySQL is running and `.env` credentials are valid."
        )
        st.stop()

    if "nav_page" not in st.session_state:
        st.session_state["nav_page"] = (
            "Dashboard & Analytics" if _get_token() else "Login / Register"
        )

    with st.sidebar:
        st.markdown("## 💳 Finance Manager")
        token = _get_token()
        if token:
            try:
                u = require_authenticated_user(token)
                st.caption(f"Signed in: **{u.full_name}**\n\n`{u.email}`")
                if st.button("🚪 Logout", use_container_width=True):
                    auth_service.logout_user(st.session_state)
                    st.session_state["nav_page"] = "Login / Register"
                    st.rerun()
            except AuthenticationError:
                auth_service.logout_user(st.session_state)
        else:
            st.caption("Status: **Not Authenticated**")

        st.divider()
        selected = st.radio(
            "Navigation",
            options=NAV_PAGES,
            index=NAV_PAGES.index(st.session_state["nav_page"]),
        )
        if selected != st.session_state["nav_page"]:
            st.session_state["nav_page"] = selected
            st.rerun()

    page = st.session_state["nav_page"]
    if page == "Login / Register":
        render_login_register_page()
    elif page == "Dashboard & Analytics":
        render_dashboard_page()
    elif page == "Transactions (Add/Edit/Delete)":
        render_transactions_page()
    elif page == "Categories & Budgets":
        render_categories_budgets_page()
    elif page == "Recurring Rules":
        render_recurring_page()
    elif page == "Reports & Export (CSV/JSON)":
        render_reports_export_page()
    elif page == "Architecture & Traceability":
        render_architecture_page()


if __name__ == "__main__":
    main()
