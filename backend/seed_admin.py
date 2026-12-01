"""Create the admin account from settings (YOGA_ADMIN_EMAIL / YOGA_ADMIN_PASSWORD); idempotent.

Admins are never created through the API (registration always makes members).

    python seed_admin.py
"""

from __future__ import annotations

import asyncio
import sys

from src.auth.jwt import hash_password_async
from src.config import get_settings
from src.database.db import SessionLocal, dispose_engine
from src.database.db_services import user as user_db
from src.database.models import UserRole


async def main() -> int:
    s = get_settings()
    if not s.admin_email or s.admin_password is None or len(s.admin_password.get_secret_value()) < 12:
        print("Set YOGA_ADMIN_EMAIL and YOGA_ADMIN_PASSWORD (12+ characters) in .env", file=sys.stderr)
        return 2
    try:
        async with SessionLocal() as db:
            existing = await user_db.get_by_email(db, s.admin_email)
            if existing is not None:
                print(f"admin exists ({existing.role.value}); nothing to do")
                return 0
            hashed = await hash_password_async(s.admin_password.get_secret_value())
            await user_db.create(db, email=s.admin_email, hashed_password=hashed, role=UserRole.admin)
    finally:
        await dispose_engine()
    print("admin created")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
