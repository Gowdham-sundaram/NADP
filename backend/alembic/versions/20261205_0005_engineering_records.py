"""engineering linked records

Revision ID: 20261205_0005
Revises: 20261205_0004
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "20261205_0005"
down_revision: Union[str, None] = "20261205_0004"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    common = lambda name: [sa.Column("id", sa.String(36), nullable=False), sa.Column("created_at", sa.DateTime(timezone=True), nullable=False), sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False), sa.Column("project_id", sa.String(36), nullable=False), sa.ForeignKeyConstraint(["project_id"], ["projects.id"]), sa.PrimaryKeyConstraint("id")]

    op.create_table("engineering_documents", *common("engineering_documents"),
        sa.Column("document_id", sa.String(100), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("document_type", sa.String(100), nullable=False),
        sa.Column("revision", sa.String(50), nullable=False),
        sa.Column("status", sa.String(50), nullable=False),
        sa.Column("asset_id", sa.String(36), nullable=True),
        sa.Column("notes", sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(["asset_id"], ["assets.id"]),
        sa.UniqueConstraint("document_id"))
    op.create_table("drawing_tags", *common("drawing_tags"),
        sa.Column("document_id", sa.String(36), nullable=False),
        sa.Column("tag", sa.String(100), nullable=False),
        sa.Column("asset_id", sa.String(36), nullable=True),
        sa.Column("review_status", sa.String(50), nullable=False),
        sa.ForeignKeyConstraint(["document_id"], ["engineering_documents.id"]),
        sa.ForeignKeyConstraint(["asset_id"], ["assets.id"]))
    op.create_table("valves", *common("valves"),
        sa.Column("valve_tag", sa.String(100), nullable=False),
        sa.Column("valve_type", sa.String(100), nullable=False),
        sa.Column("asset_id", sa.String(36), nullable=True),
        sa.Column("source_register", sa.String(200), nullable=False),
        sa.Column("status", sa.String(50), nullable=False),
        sa.ForeignKeyConstraint(["asset_id"], ["assets.id"]),
        sa.UniqueConstraint("valve_tag"))
    op.create_table("inspections", *common("inspections"),
        sa.Column("inspection_id", sa.String(100), nullable=False),
        sa.Column("asset_id", sa.String(36), nullable=True),
        sa.Column("inspection_type", sa.String(100), nullable=False),
        sa.Column("inspection_date", sa.Date(), nullable=True),
        sa.Column("status", sa.String(50), nullable=False),
        sa.Column("finding_summary", sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(["asset_id"], ["assets.id"]),
        sa.UniqueConstraint("inspection_id"))
    op.create_table("work_packs", *common("work_packs"),
        sa.Column("work_pack_id", sa.String(100), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("planned_date", sa.Date(), nullable=True),
        sa.Column("status", sa.String(50), nullable=False),
        sa.Column("owner", sa.String(200), nullable=False),
        sa.UniqueConstraint("work_pack_id"))
    op.create_table("anomalies", *common("anomalies"),
        sa.Column("anomaly_id", sa.String(100), nullable=False),
        sa.Column("asset_id", sa.String(36), nullable=True),
        sa.Column("category", sa.String(100), nullable=False),
        sa.Column("severity", sa.String(20), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("status", sa.String(50), nullable=False),
        sa.ForeignKeyConstraint(["asset_id"], ["assets.id"]),
        sa.UniqueConstraint("anomaly_id"))
    op.create_table("risks", *common("risks"),
        sa.Column("risk_id", sa.String(100), nullable=False),
        sa.Column("asset_id", sa.String(36), nullable=True),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("likelihood", sa.String(20), nullable=False),
        sa.Column("consequence", sa.String(20), nullable=False),
        sa.Column("mitigation", sa.Text(), nullable=False),
        sa.Column("owner", sa.String(200), nullable=False),
        sa.Column("status", sa.String(50), nullable=False),
        sa.ForeignKeyConstraint(["asset_id"], ["assets.id"]),
        sa.UniqueConstraint("risk_id"))
    op.create_table("engineering_media", *common("engineering_media"),
        sa.Column("media_id", sa.String(100), nullable=False),
        sa.Column("asset_id", sa.String(36), nullable=True),
        sa.Column("media_type", sa.String(100), nullable=False),
        sa.Column("file_name", sa.String(255), nullable=False),
        sa.Column("notes", sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(["asset_id"], ["assets.id"]),
        sa.UniqueConstraint("media_id"))


def downgrade() -> None:
    for table in ("engineering_media", "risks", "anomalies", "work_packs", "inspections", "valves", "drawing_tags", "engineering_documents"):
        op.drop_table(table)
