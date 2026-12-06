from sqlalchemy import Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.session import Base
from app.models.base import AuditMixin


class CoordinateRecord(AuditMixin, Base):
    __tablename__ = "coordinate_records"
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"), nullable=False)
    asset_id: Mapped[str | None] = mapped_column(ForeignKey("assets.id"), nullable=True)
    asset_tag: Mapped[str] = mapped_column(String(100), nullable=False)
    latitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    longitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    coordinate_system: Mapped[str] = mapped_column(String(100), nullable=False)
    source_package: Mapped[str] = mapped_column(String(200), default="")
    source_row: Mapped[str] = mapped_column(String(100), default="")
    status: Mapped[str] = mapped_column(String(50), default="Unreviewed")
    qa_note: Mapped[str] = mapped_column(Text, default="")


class DxfExtractionBatch(AuditMixin, Base):
    __tablename__ = "dxf_extraction_batches"
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"), nullable=False)
    file_id: Mapped[str | None] = mapped_column(ForeignKey("stored_files.id"), nullable=True)
    status: Mapped[str] = mapped_column(String(50), default="Extracted")
    line_count: Mapped[int] = mapped_column(Integer, default=0)
    polyline_count: Mapped[int] = mapped_column(Integer, default=0)
    text_count: Mapped[int] = mapped_column(Integer, default=0)
    unsupported_count: Mapped[int] = mapped_column(Integer, default=0)
    limitations: Mapped[str] = mapped_column(Text, default="")


class DxfEntity(AuditMixin, Base):
    __tablename__ = "dxf_entities"
    batch_id: Mapped[str] = mapped_column(ForeignKey("dxf_extraction_batches.id"), nullable=False)
    entity_type: Mapped[str] = mapped_column(String(50), nullable=False)
    handle: Mapped[str] = mapped_column(String(100), nullable=False)
    layer: Mapped[str] = mapped_column(String(100), default="")
    geometry_json: Mapped[str] = mapped_column(Text, nullable=False)
    label: Mapped[str] = mapped_column(Text, default="")
    asset_id: Mapped[str | None] = mapped_column(ForeignKey("assets.id"), nullable=True)
    review_status: Mapped[str] = mapped_column(String(50), default="Unreviewed")
    reviewer: Mapped[str] = mapped_column(String(200), default="")


class ModelPlacement(AuditMixin, Base):
    __tablename__ = "model_placements"
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"), nullable=False, unique=True)
    coordinate_system: Mapped[str] = mapped_column(String(100), nullable=False)
    survey_origin_latitude: Mapped[float] = mapped_column(Float, nullable=False)
    survey_origin_longitude: Mapped[float] = mapped_column(Float, nullable=False)
    model_origin_x: Mapped[float] = mapped_column(Float, default=0)
    model_origin_y: Mapped[float] = mapped_column(Float, default=0)
    model_origin_z: Mapped[float] = mapped_column(Float, default=0)
    rotation_degrees: Mapped[float] = mapped_column(Float, default=0)
    meters_per_model_unit: Mapped[float] = mapped_column(Float, default=1)
