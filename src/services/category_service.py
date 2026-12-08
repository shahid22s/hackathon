"""User-scoped category management service (FR-03, FR-04, NFR-08)."""

from __future__ import annotations

from typing import Any

from pymysql.err import IntegrityError

from src.auth.authorization import require_authenticated_user
from src.repositories import category_repo
from src.services.validators import ValidationError, validate_tx_type


def create_category(token: str | None, name: str, cat_type: str) -> dict[str, Any]:
    """Create a custom income or expense category owned by the authenticated user."""
    auth_user = require_authenticated_user(token)
    if not isinstance(name, str) or not name.strip():
        raise ValidationError("Category name cannot be empty.")
    clean_name = name.strip()
    if len(clean_name) > 100:
        raise ValidationError("Category name must be 100 characters or fewer.")
    clean_type = validate_tx_type(cat_type)

    existing = category_repo.get_category_by_name_and_type(
        auth_user.user_id,
        clean_name,
        clean_type,
    )
    if existing is not None:
        raise ValidationError(
            f"Category '{clean_name}' ({clean_type}) already exists."
        )

    try:
        return category_repo.create_category(
            user_id=auth_user.user_id,
            name=clean_name,
            cat_type=clean_type,
        )
    except IntegrityError as exc:
        raise ValidationError(
            f"Category '{clean_name}' ({clean_type}) already exists."
        ) from exc


def list_categories(
    token: str | None,
    cat_type: str | None = None,
) -> list[dict[str, Any]]:
    """List categories owned strictly by the authenticated user."""
    auth_user = require_authenticated_user(token)
    clean_type = validate_tx_type(cat_type) if cat_type else None
    return category_repo.list_categories(auth_user.user_id, cat_type=clean_type)


def rename_category(
    token: str | None,
    category_id: int,
    new_name: str,
) -> dict[str, Any]:
    """Rename an existing category owned by the authenticated user."""
    auth_user = require_authenticated_user(token)
    if not isinstance(new_name, str) or not new_name.strip():
        raise ValidationError("New category name cannot be empty.")
    clean_name = new_name.strip()

    existing = category_repo.get_category_by_id(auth_user.user_id, int(category_id))
    if existing is None:
        raise LookupError("Category not found or access denied.")

    dup = category_repo.get_category_by_name_and_type(
        auth_user.user_id,
        clean_name,
        str(existing["type"]),
    )
    if dup is not None and int(dup["id"]) != int(category_id):
        raise ValidationError(f"Category '{clean_name}' already exists.")

    category_repo.update_category(auth_user.user_id, int(category_id), clean_name)
    updated = category_repo.get_category_by_id(auth_user.user_id, int(category_id))
    if updated is None:
        raise RuntimeError("Failed to load renamed category.")
    return updated


def delete_category(token: str | None, category_id: int) -> bool:
    """Delete an unused category owned by the authenticated user."""
    auth_user = require_authenticated_user(token)
    existing = category_repo.get_category_by_id(auth_user.user_id, int(category_id))
    if existing is None:
        raise LookupError("Category not found or access denied.")

    usage = category_repo.count_category_usage(auth_user.user_id, int(category_id))
    if usage > 0:
        raise ValidationError(
            "Cannot delete category because transactions or recurring rules reference it."
        )
    return category_repo.delete_category(auth_user.user_id, int(category_id))
