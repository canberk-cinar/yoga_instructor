"""Who may decide what in the expert review (pure)."""

from __future__ import annotations

from src.database.models import Expertise, User, UserRole
from src.shared.constants import REVIEW_EXPERTISE
from src.shared.errors import ForbiddenError, InvalidRequestError


def check_can_review(user: User, target_type: str) -> None:
    """Reviewers only (admins manage accounts, they do not judge content), with the expertise
    the target needs: health content -> health professional, Turkish pose names -> yoga teacher."""
    if user.role != UserRole.reviewer or user.expertise is None:
        raise ForbiddenError("Only reviewers can decide on review items")
    needed = REVIEW_EXPERTISE[target_type]
    if user.expertise != Expertise(needed):
        raise ForbiddenError(f"A {target_type} needs a reviewer with expertise {needed!r}")


def check_access_change(target: User, role: UserRole, expertise: Expertise | None) -> None:
    """What an admin may change on another account through the API: member <-> reviewer only.
    Admin accounts come from seed_admin.py and are never created, changed or demoted here."""
    if target.role == UserRole.admin or role == UserRole.admin:
        raise ForbiddenError("Admin accounts are managed with seed_admin.py, not through the API")
    if role == UserRole.reviewer and expertise is None:
        raise InvalidRequestError("A reviewer needs an expertise")
    if role != UserRole.reviewer and expertise is not None:
        raise InvalidRequestError("Only reviewers have an expertise")
