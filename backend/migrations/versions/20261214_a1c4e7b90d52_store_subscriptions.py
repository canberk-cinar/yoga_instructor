"""app store subscriptions

Revision ID: a1c4e7b90d52
Revises: 5eb00986d8fc
Create Date: 2026-12-14 18:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "a1c4e7b90d52"
down_revision: Union[str, Sequence[str], None] = "5eb00986d8fc"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("subscriptions", sa.Column("external_id", sa.String(length=120), nullable=True))
    op.add_column("subscriptions", sa.Column("event_at", sa.DateTime(timezone=True), nullable=True))
    op.create_unique_constraint("uq_subscriptions_external_id", "subscriptions", ["external_id"])


def downgrade() -> None:
    op.drop_constraint("uq_subscriptions_external_id", "subscriptions", type_="unique")
    op.drop_column("subscriptions", "event_at")
    op.drop_column("subscriptions", "external_id")
