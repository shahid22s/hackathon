"""Unit and DB-backed tests for bcrypt hashing, JWT lifecycle, registration, and login."""

from __future__ import annotations

from datetime import timedelta

import pytest

from src.auth.authorization import require_authenticated_user
from src.auth.jwt_handler import (
    AuthenticationError,
    create_access_token,
    hash_password,
    verify_password,
    verify_token,
)
from src.repositories import user_repo
from src.services import auth_service
from src.services.validators import ValidationError


def test_bcrypt_password_hashing_and_verification() -> None:
    plain = "SecurePass#2026"
    h1 = hash_password(plain)
    h2 = hash_password(plain)

    assert h1 != plain
    assert h1.startswith("$2b$") or h1.startswith("$2a$")
    # Salted hashes for identical input must differ
    assert h1 != h2
    assert verify_password(plain, h1) is True
    assert verify_password(plain, h2) is True
    assert verify_password("WrongPassword", h1) is False
    assert verify_password("", h1) is False
    assert verify_password(plain, "not-a-valid-bcrypt-hash") is False


def test_jwt_valid_token_creation_and_verification() -> None:
    token = create_access_token(user_id=42, email="Alice@Example.com")
    payload = verify_token(token)

    assert payload["user_id"] == 42
    assert payload["email"] == "alice@example.com"
    assert "iat" in payload
    assert "exp" in payload

    # Also supports Authorization Bearer header format
    bearer_payload = verify_token(f"Bearer {token}")
    assert bearer_payload["user_id"] == 42


@pytest.mark.parametrize("bad_token", [None, "", "   ", "Bearer   "])
def test_jwt_rejects_missing_token(bad_token: str | None) -> None:
    with pytest.raises(AuthenticationError, match="missing"):
        verify_token(bad_token)


@pytest.mark.parametrize(
    "malformed",
    ["not-a-jwt", "abc.def", "eyJhbGciOiJIUzI1NiJ9.invalid_payload.invalid_sig"],
)
def test_jwt_rejects_malformed_token(malformed: str) -> None:
    with pytest.raises(AuthenticationError):
        verify_token(malformed)


def test_jwt_rejects_bad_signature_and_tampered_payload() -> None:
    forged = create_access_token(
        user_id=1,
        email="victim@example.com",
        secret_override="wrong-attacker-signing-secret-32bytes!",
    )
    with pytest.raises(AuthenticationError):
        verify_token(forged)

    valid = create_access_token(user_id=1, email="victim@example.com")
    parts = valid.split(".")
    tampered_sig = f"{parts[0]}.{parts[1]}.tamperedSignatureBytes123"
    with pytest.raises(AuthenticationError):
        verify_token(tampered_sig)


def test_jwt_rejects_expired_token() -> None:
    expired_token = create_access_token(
        user_id=7,
        email="expired@example.com",
        expires_delta=timedelta(seconds=-10),
    )
    with pytest.raises(AuthenticationError, match="expired"):
        verify_token(expired_token)


def test_register_login_and_logout_lifecycle() -> None:
    reg = auth_service.register_user(
        full_name="Ayesha Test",
        email="Ayesha.Test@Example.com",
        password="Password123",
    )
    assert reg["user"]["full_name"] == "Ayesha Test"
    assert reg["user"]["email"] == "ayesha.test@example.com"
    assert "password_hash" not in reg["user"]
    assert isinstance(reg["token"], str) and len(reg["token"]) > 20

    # Verify DB stored bcrypt hash rather than plaintext
    db_row = user_repo.get_user_by_email("ayesha.test@example.com")
    assert db_row is not None
    assert db_row["password_hash"] != "Password123"
    assert db_row["password_hash"].startswith("$2")

    # Authenticated guard resolves persisted user
    auth_ctx = require_authenticated_user(reg["token"])
    assert auth_ctx.user_id == reg["user"]["id"]
    assert auth_ctx.email == "ayesha.test@example.com"

    # Login succeeds with right password and fails with wrong password
    login_res = auth_service.login_user("ayesha.test@example.com", "Password123")
    assert login_res["user"]["id"] == reg["user"]["id"]
    assert verify_token(login_res["token"])["user_id"] == reg["user"]["id"]

    with pytest.raises(AuthenticationError):
        auth_service.login_user("ayesha.test@example.com", "WrongPass999")

    with pytest.raises(AuthenticationError):
        auth_service.login_user("nonexistent@example.com", "Password123")

    # Logout clears session store
    session = {"jwt_token": login_res["token"], "current_user": login_res["user"]}
    out = auth_service.logout_user(session)
    assert out == {"logged_out": True}
    assert "jwt_token" not in session
    assert "current_user" not in session


def test_registration_validation_and_duplicate_email_rejection() -> None:
    auth_service.register_user("First User", "dup@example.com", "secret123")

    with pytest.raises(ValidationError, match="already exists"):
        auth_service.register_user("Second User", "DUP@example.com", "secret456")

    with pytest.raises(ValidationError, match="6 characters"):
        auth_service.register_user("Short Pw", "short@example.com", "12345")

    with pytest.raises(ValidationError, match="email"):
        auth_service.register_user("Bad Email", "not-an-email", "secret123")
