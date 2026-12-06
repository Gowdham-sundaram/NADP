"""scope file checksum uniqueness to the owning project

Revision ID: 20261205_0012
Revises: 20261205_0011
"""

from typing import Sequence, Union

from alembic import op


revision: str = "20261205_0012"
down_revision: Union[str, None] = "20261205_0011"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table(
        "stored_files",
        naming_convention={"uq": "uq_%(table_name)s_%(column_0_name)s"},
    ) as batch_op:
        batch_op.drop_constraint("uq_stored_files_checksum_sha256", type_="unique")
        batch_op.create_unique_constraint(
            "uq_stored_files_project_checksum",
            ["project_id", "checksum_sha256"],
        )


def downgrade() -> None:
    with op.batch_alter_table("stored_files") as batch_op:
        batch_op.drop_constraint("uq_stored_files_project_checksum", type_="unique")
        batch_op.create_unique_constraint(
            "uq_stored_files_checksum_sha256",
            ["checksum_sha256"],
        )
