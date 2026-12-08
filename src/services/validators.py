"""Shared domain validation helpers for amounts, dates, emails, and periods."""

from __future__ import annotations

import calendar
import math
import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Any

EMAIL_REGEX = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
MONTHLY_KEY_REGEX = re.compile(r"^(\d{4})-(0[1-9]|1[0-2])$")
WEEKLY_KEY_REGEX = re.compile(r"^(\d{4})-W(0[1-9]|[1-4]\d|5[0-3])$")
MAX_DECIMAL_12_2 = Decimal("9999999999.99")


class ValidationError(ValueError):
    """Domain validation error inheriting from ValueError."""


def validate_email(email: Any) -> str:
    """Validate and normalize an email address."""
    if not isinstance(email, str) or not email.strip():
        raise ValidationError("Email address is required.")
    normalized = email.strip().lower()
    if len(normalized) > 190 or not EMAIL_REGEX.match(normalized):
        raise ValidationError("Invalid email address format.")
    return normalized


def validate_tx_type(tx_type: Any) -> str:
    """Ensure transaction/category type is strictly 'income' or 'expense'."""
    if not isinstance(tx_type, str) or tx_type.strip().lower() not in ("income", "expense"):
        raise ValidationError("Type must be 'income' or 'expense'.")
    return tx_type.strip().lower()


def _to_clean_decimal(raw_value: Any, field_name: str = "Amount") -> Decimal:
    if raw_value is None or isinstance(raw_value, bool):
        raise ValidationError(f"{field_name} must be a valid number.")
    if isinstance(raw_value, float) and (math.isnan(raw_value) or math.isinf(raw_value)):
        raise ValidationError(f"{field_name} cannot be NaN or infinite.")
    if isinstance(raw_value, str) and not raw_value.strip():
        raise ValidationError(f"{field_name} cannot be empty.")

    try:
        dec = Decimal(str(raw_value).strip())
    except (InvalidOperation, ValueError, TypeError) as exc:
        raise ValidationError(f"{field_name} must be a valid decimal number.") from exc

    if dec.is_nan() or dec.is_infinite():
        raise ValidationError(f"{field_name} cannot be NaN or infinite.")

    quantized = dec.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    if abs(quantized) > MAX_DECIMAL_12_2:
        raise ValidationError(f"{field_name} exceeds maximum allowed limit.")
    return quantized


def parse_positive_amount(raw_amount: Any, field_name: str = "Amount") -> Decimal:
    """Strictly enforce amount > 0 (reject 0, negative, NaN, Infinite, non-numeric)."""
    raw_dec = _to_clean_decimal(raw_amount, field_name=field_name)
    if raw_dec <= Decimal("0.00"):
        raise ValidationError(f"{field_name} must be strictly greater than zero.")
    return raw_dec


def parse_non_negative_amount(raw_amount: Any, field_name: str = "Amount") -> Decimal:
    """Strictly enforce amount >= 0 (reject negative, NaN, Infinite, non-numeric)."""
    raw_dec = _to_clean_decimal(raw_amount, field_name=field_name)
    if raw_dec < Decimal("0.00"):
        raise ValidationError(f"{field_name} cannot be negative.")
    return raw_dec


def parse_date(raw_date: Any, field_name: str = "Date") -> date:
    """Parse a date object or ISO YYYY-MM-DD string."""
    if raw_date is None or isinstance(raw_date, bool):
        raise ValidationError(f"{field_name} is required.")
    if isinstance(raw_date, datetime):
        return raw_date.date()
    if isinstance(raw_date, date):
        return raw_date
    if isinstance(raw_date, str):
        cleaned = raw_date.strip()
        try:
            return date.fromisoformat(cleaned)
        except ValueError as exc:
            raise ValidationError(
                f"{field_name} must be in ISO YYYY-MM-DD format."
            ) from exc
    raise ValidationError(f"Unsupported {field_name} value: {raw_date!r}")


def current_period_key(period_type: str, ref_date: date | None = None) -> str:
    """Compute canonical period_key ('YYYY-MM' or 'YYYY-Www') for a reference date."""
    d = ref_date or date.today()
    p_type = period_type.strip().lower()
    if p_type == "monthly":
        return f"{d.year:04d}-{d.month:02d}"
    if p_type == "weekly":
        iso_year, iso_week, _ = d.isocalendar()
        return f"{iso_year:04d}-W{iso_week:02d}"
    raise ValidationError("period_type must be 'monthly' or 'weekly'.")


def period_key_to_date_range(period_type: str, period_key: str) -> tuple[date, date]:
    """Resolve ('monthly', 'YYYY-MM') or ('weekly', 'YYYY-Www') into (start_date, end_date)."""
    if not isinstance(period_type, str) or not isinstance(period_key, str):
        raise ValidationError("period_type and period_key are required.")
    p_type = period_type.strip().lower()
    p_key = period_key.strip()

    if p_type == "monthly":
        match = MONTHLY_KEY_REGEX.match(p_key)
        if not match:
            raise ValidationError("Monthly period_key must follow 'YYYY-MM' format.")
        year, month = int(match.group(1)), int(match.group(2))
        last_day = calendar.monthrange(year, month)[1]
        return date(year, month, 1), date(year, month, last_day)

    if p_type == "weekly":
        match = WEEKLY_KEY_REGEX.match(p_key)
        if not match:
            raise ValidationError("Weekly period_key must follow 'YYYY-Www' format (e.g. 2026-W50).")
        iso_year, iso_week = int(match.group(1)), int(match.group(2))
        try:
            start = date.fromisocalendar(iso_year, iso_week, 1)
            end = date.fromisocalendar(iso_year, iso_week, 7)
        except ValueError as exc:
            raise ValidationError(f"Invalid ISO calendar week: {p_key}") from exc
        return start, end

    raise ValidationError("period_type must be 'monthly' or 'weekly'.")
