"""add account roles for read-only access

Revision ID: 20261205_0014
Revises: 20261205_0013
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "20261205_0014"
down_revision: Union[str, None] = "20261205_0013"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "auth_users",
        sa.Column("role", sa.String(length=20), server_default=sa.text("'editor'"), nullable=False),
    )


def downgrade() -> None:
    op.drop_column("auth_users", "role")
