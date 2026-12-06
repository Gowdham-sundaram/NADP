"""scope file checksum uniqueness to the owning project

Revision ID: 20261205_0012
Revises: 20261205_0011
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "20261205_0012"
down_revision: Union[str, None] = "20261205_0011"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    constraints = sa.inspect(bind).get_unique_constraints("stored_files")
    checksum_constraint = next(
        (constraint for constraint in constraints if constraint["column_names"] == ["checksum_sha256"]),
        None,
    )
    project_constraint_exists = any(
        constraint["column_names"] == ["project_id", "checksum_sha256"]
        for constraint in constraints
    )

    if bind.dialect.name == "postgresql":
        if checksum_constraint:
            op.drop_constraint(checksum_constraint["name"], "stored_files", type_="unique")
        if not project_constraint_exists:
            op.create_unique_constraint(
                "uq_stored_files_project_checksum",
                "stored_files",
                ["project_id", "checksum_sha256"],
            )
        return

    with op.batch_alter_table(
        "stored_files",
        naming_convention={"uq": "uq_%(table_name)s_%(column_0_name)s"},
    ) as batch_op:
        if checksum_constraint:
            batch_op.drop_constraint(
                checksum_constraint["name"] or "uq_stored_files_checksum_sha256",
                type_="unique",
            )
        if not project_constraint_exists:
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
