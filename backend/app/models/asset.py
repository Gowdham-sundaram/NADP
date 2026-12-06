from sqlalchemy import Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.session import Base
from app.models.base import AuditMixin


class Structure(AuditMixin, Base):
    __tablename__ = "structures"
    facility_id: Mapped[str] = mapped_column(ForeignKey("facilities.id"), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    code: Mapped[str] = mapped_column(String(50), nullable=False)
    estimated_asset_count: Mapped[int] = mapped_column(Integer, default=0)
    count_status: Mapped[str] = mapped_column(String(50), default="Preliminary")


class Asset(AuditMixin, Base):
    __tablename__ = "assets"
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"), nullable=False)
    structure_id: Mapped[str | None] = mapped_column(ForeignKey("structures.id"), nullable=True)
    parent_id: Mapped[str | None] = mapped_column(ForeignKey("assets.id"), nullable=True)
    asset_tag: Mapped[str] = mapped_column(String(100), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    asset_class: Mapped[str] = mapped_column(String(100), default="")
    hierarchy_level: Mapped[str] = mapped_column(String(50), nullable=False)
    sap_id: Mapped[str | None] = mapped_column(String(100), nullable=True)
    latitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    longitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    status: Mapped[str] = mapped_column(String(50), default="Draft")
    source_package: Mapped[str] = mapped_column(String(200), default="")
    source_row: Mapped[str] = mapped_column(String(100), default="")

