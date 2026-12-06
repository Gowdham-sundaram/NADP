"""survey placement and model breakdown workflows

Revision ID: 20261205_0011
Revises: 20261205_0010
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "20261205_0011"
down_revision: Union[str, None] = "20261205_0010"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("dxf_entities") as batch_op:
        batch_op.add_column(sa.Column("asset_id", sa.String(36), nullable=True))
        batch_op.add_column(sa.Column("review_status", sa.String(50), nullable=False, server_default="Unreviewed"))
        batch_op.add_column(sa.Column("reviewer", sa.String(200), nullable=False, server_default=""))
        batch_op.create_foreign_key("fk_dxf_entities_asset_id_assets", "assets", ["asset_id"], ["id"])
    op.create_table(
        "model_placements",
        sa.Column("id", sa.String(36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("project_id", sa.String(36), nullable=False),
        sa.Column("coordinate_system", sa.String(100), nullable=False),
        sa.Column("survey_origin_latitude", sa.Float(), nullable=False),
        sa.Column("survey_origin_longitude", sa.Float(), nullable=False),
        sa.Column("model_origin_x", sa.Float(), nullable=False),
        sa.Column("model_origin_y", sa.Float(), nullable=False),
        sa.Column("model_origin_z", sa.Float(), nullable=False),
        sa.Column("rotation_degrees", sa.Float(), nullable=False),
        sa.Column("meters_per_model_unit", sa.Float(), nullable=False),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("project_id"),
    )
    op.create_table(
        "model_tasks",
        sa.Column("id", sa.String(36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("project_id", sa.String(36), nullable=False),
        sa.Column("model_id", sa.String(36), nullable=False),
        sa.Column("task_type", sa.String(30), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("assigned_to", sa.String(200), nullable=False),
        sa.Column("role", sa.String(100), nullable=False),
        sa.Column("due_date", sa.Date(), nullable=True),
        sa.Column("status", sa.String(50), nullable=False),
        sa.Column("scope", sa.Text(), nullable=False),
        sa.Column("acceptance_criteria", sa.Text(), nullable=False),
        sa.Column("review_notes", sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(["model_id"], ["models_3d.id"]),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"]),
        sa.PrimaryKeyConstraint("id"),
    )


def downgrade() -> None:
    op.drop_table("model_tasks")
    op.drop_table("model_placements")
    with op.batch_alter_table("dxf_entities") as batch_op:
        batch_op.drop_constraint("fk_dxf_entities_asset_id_assets", type_="foreignkey")
        batch_op.drop_column("reviewer")
        batch_op.drop_column("review_status")
        batch_op.drop_column("asset_id")
