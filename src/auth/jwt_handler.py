"""Password hashing (bcrypt) and JWT token issuance/verification (PyJWT HS256)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

import bcrypt
import jwt
from jwt import ExpiredSignatureError, InvalidTokenError

from src.config import load_config


class AuthenticationError(Exception):
    """Raised when credentials or JWT tokens are missing, invalid, or expired."""


def hash_password(plain_password: str) -> str:
    """Hash a plaintext password using bcrypt with a random salt (NFR-02)."""
    if not isinstance(plain_password, str) or not plain_password:
        raise ValueError("Password must be a non-empty string.")
    salt = bcrypt.gensalt(rounds=12)
    hashed = bcrypt.hashpw(plain_password.encode("utf-8"), salt)
    return hashed.decode("utf-8")


def verify_password(plain_password: str, password_hash: str) -> bool:
    """Verify a plaintext password against a stored bcrypt hash."""
    if not plain_password or not password_hash:
        return False
    try:
        return bcrypt.checkpw(
            plain_password.encode("utf-8"),
            password_hash.encode("utf-8"),
        )
    except (ValueError, TypeError):
        return False


def create_access_token(
    user_id: int,
    email: str,
    expires_delta: timedelta | None = None,
    secret_override: str | None = None,
) -> str:
    """Issue a signed HS256 JWT containing user_id, email, iat, and exp (NFR-03)."""
    if not isinstance(user_id, int) or user_id <= 0:
        raise ValueError("user_id must be a positive integer.")
    if not email or not isinstance(email, str):
        raise ValueError("email must be a non-empty string.")

    cfg = load_config()
    now = datetime.now(timezone.utc)
    delta = (
        expires_delta
        if expires_delta is not None
        else timedelta(minutes=cfg.jwt_expiry_minutes)
    )
    payload: dict[str, Any] = {
        "sub": str(user_id),
        "user_id": user_id,
        "email": email.strip().lower(),
        "iat": now,
        "exp": now + delta,
    }
    secret = secret_override if secret_override is not None else cfg.jwt_secret
    return jwt.encode(payload, secret, algorithm=cfg.jwt_algorithm)


def verify_token(token: str | None) -> dict[str, Any]:
    """Validate JWT signature, structure, required claims, and expiration."""
    if token is None or not isinstance(token, str) or not token.strip():
        raise AuthenticationError("Authentication token is missing.")

    cleaned = token.strip()
    if cleaned.lower() == "bearer":
        raise AuthenticationError("Authentication token is missing.")
    if cleaned.lower().startswith("bearer "):
        cleaned = cleaned[7:].strip()
    if not cleaned:
        raise AuthenticationError("Authentication token is missing.")

    cfg = load_config()
    try:
        payload = jwt.decode(
            cleaned,
            cfg.jwt_secret,
            algorithms=[cfg.jwt_algorithm],
            options={"require": ["user_id", "email", "iat", "exp"]},
        )
    except ExpiredSignatureError as exc:
        raise AuthenticationError("Authentication token has expired.") from exc
    except InvalidTokenError as exc:
        raise AuthenticationError("Invalid or malformed authentication token.") from exc

    user_id = payload.get("user_id")
    email = payload.get("email")
    if not isinstance(user_id, int) or user_id <= 0 or not isinstance(email, str) or not email:
        raise AuthenticationError("Token payload contains invalid user claims.")

    return payload
