"""Authorization guard enforcing authenticated user context and resource ownership (NFR-08)."""

from __future__ import annotations

from dataclasses import dataclass

from src.auth.jwt_handler import AuthenticationError, verify_token
from src.repositories import user_repo


class AuthorizationError(PermissionError):
    """Raised when an authenticated user attempts cross-user or unauthorized access."""


@dataclass(frozen=True)
class AuthenticatedUser:
    """Verified user identity extracted from a valid JWT and confirmed in persistence."""

    user_id: int
    email: str
    full_name: str


def require_authenticated_user(
    token: str | None,
    verify_db_existence: bool = True,
) -> AuthenticatedUser:
    """Validate JWT token and return the authenticated user context."""
    payload = verify_token(token)
    user_id = int(payload["user_id"])
    email = str(payload["email"]).strip().lower()

    if verify_db_existence:
        user_record = user_repo.get_user_by_id(user_id)
        if not user_record:
            raise AuthenticationError("Authenticated user no longer exists.")
        if str(user_record["email"]).strip().lower() != email:
            raise AuthenticationError("Token identity mismatch.")
        return AuthenticatedUser(
            user_id=int(user_record["id"]),
            email=str(user_record["email"]),
            full_name=str(user_record["full_name"]),
        )

    return AuthenticatedUser(user_id=user_id, email=email, full_name="")


def enforce_ownership(authenticated_user_id: int, resource_owner_id: int) -> None:
    """Ensure the authenticated user strictly owns the target resource (NFR-08)."""
    if int(authenticated_user_id) != int(resource_owner_id):
        raise AuthorizationError(
            "Access denied: cannot access or modify another user's financial data."
        )
