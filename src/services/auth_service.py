"""User registration, authentication, and session lifecycle service (FR-01, FR-02)."""

from __future__ import annotations

from typing import Any

from pymysql.err import IntegrityError

from src.auth.jwt_handler import (
    AuthenticationError,
    create_access_token,
    hash_password,
    verify_password,
)
from src.repositories import category_repo, user_repo
from src.services.validators import ValidationError, validate_email

DEFAULT_STARTER_CATEGORIES: list[tuple[str, str]] = [
    ("Salary", "income"),
    ("Freelance & Side Income", "income"),
    ("Investments & Dividends", "income"),
    ("Groceries", "expense"),
    ("Rent & Housing", "expense"),
    ("Utilities & Internet", "expense"),
    ("Transport & Fuel", "expense"),
    ("Dining Out", "expense"),
    ("Healthcare", "expense"),
]


def _public_user(user_row: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": int(user_row["id"]),
        "full_name": str(user_row["full_name"]),
        "email": str(user_row["email"]),
        "created_at": user_row.get("created_at"),
    }


def register_user(
    full_name: str,
    email: str,
    password: str,
    seed_defaults: bool = True,
) -> dict[str, Any]:
    """Register a new user account, hash password with bcrypt, and issue an initial JWT."""
    if not isinstance(full_name, str) or len(full_name.strip()) < 2:
        raise ValidationError("Full name must be at least 2 characters long.")
    normalized_email = validate_email(email)
    if not isinstance(password, str) or len(password) < 6:
        raise ValidationError("Password must be at least 6 characters long.")

    existing = user_repo.get_user_by_email(normalized_email)
    if existing is not None:
        raise ValidationError("An account with this email already exists.")

    pw_hash = hash_password(password)
    try:
        created_user = user_repo.create_user(
            full_name=full_name.strip(),
            email=normalized_email,
            password_hash=pw_hash,
        )
    except IntegrityError as exc:
        raise ValidationError("An account with this email already exists.") from exc

    user_id = int(created_user["id"])
    if seed_defaults:
        for cat_name, cat_type in DEFAULT_STARTER_CATEGORIES:
            category_repo.create_category(user_id=user_id, name=cat_name, cat_type=cat_type)

    token = create_access_token(user_id=user_id, email=normalized_email)
    return {
        "user": _public_user(created_user),
        "token": token,
    }


def login_user(email: str, password: str) -> dict[str, Any]:
    """Authenticate user credentials and return a signed JWT access token."""
    normalized_email = validate_email(email)
    if not isinstance(password, str) or not password:
        raise AuthenticationError("Invalid email or password.")

    user_row = user_repo.get_user_by_email(normalized_email)
    if user_row is None:
        raise AuthenticationError("Invalid email or password.")

    if not verify_password(password, str(user_row["password_hash"])):
        raise AuthenticationError("Invalid email or password.")

    token = create_access_token(
        user_id=int(user_row["id"]),
        email=str(user_row["email"]),
    )
    return {
        "user": _public_user(user_row),
        "token": token,
    }


def logout_user(session_store: dict[str, Any] | None = None) -> dict[str, bool]:
    """Clear JWT and user state from the provided UI/client session store."""
    if session_store is not None:
        session_store.pop("jwt_token", None)
        session_store.pop("current_user", None)
    return {"logged_out": True}
