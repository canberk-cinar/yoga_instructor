"""account archive window

Revision ID: c3d9f1a27b64
Revises: a1c4e7b90d52
Create Date: 2026-12-15 12:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "c3d9f1a27b64"
down_revision: Union[str, Sequence[str], None] = "a1c4e7b90d52"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("users", sa.Column("deletion_requested_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column("users", "deletion_requested_at")
