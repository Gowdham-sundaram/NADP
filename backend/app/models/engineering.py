from datetime import date

from sqlalchemy import Boolean, Date, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.session import Base
from app.models.base import AuditMixin


class Document(AuditMixin, Base):
    __tablename__ = "engineering_documents"
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"), nullable=False)
    document_id: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    document_type: Mapped[str] = mapped_column(String(100), nullable=False)
    revision: Mapped[str] = mapped_column(String(50), nullable=False)
    status: Mapped[str] = mapped_column(String(50), default="Draft")
    asset_id: Mapped[str | None] = mapped_column(ForeignKey("assets.id"), nullable=True)
    notes: Mapped[str] = mapped_column(Text, default="")


class DrawingTag(AuditMixin, Base):
    __tablename__ = "drawing_tags"
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"), nullable=False)
    document_id: Mapped[str] = mapped_column(ForeignKey("engineering_documents.id"), nullable=False)
    tag: Mapped[str] = mapped_column(String(100), nullable=False)
    asset_id: Mapped[str | None] = mapped_column(ForeignKey("assets.id"), nullable=True)
    review_status: Mapped[str] = mapped_column(String(50), default="Unreviewed")


class Valve(AuditMixin, Base):
    __tablename__ = "valves"
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"), nullable=False)
    valve_tag: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    valve_type: Mapped[str] = mapped_column(String(100), nullable=False)
    asset_id: Mapped[str | None] = mapped_column(ForeignKey("assets.id"), nullable=True)
    source_register: Mapped[str] = mapped_column(String(200), default="")
    status: Mapped[str] = mapped_column(String(50), default="Unvalidated")


class Inspection(AuditMixin, Base):
    __tablename__ = "inspections"
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"), nullable=False)
    inspection_id: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    asset_id: Mapped[str | None] = mapped_column(ForeignKey("assets.id"), nullable=True)
    inspection_type: Mapped[str] = mapped_column(String(100), nullable=False)
    inspection_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(String(50), default="Recorded")
    finding_summary: Mapped[str] = mapped_column(Text, default="")


class WorkPack(AuditMixin, Base):
    __tablename__ = "work_packs"
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"), nullable=False)
    work_pack_id: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    planned_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(String(50), default="Draft")
    owner: Mapped[str] = mapped_column(String(200), default="")


class Anomaly(AuditMixin, Base):
    __tablename__ = "anomalies"
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"), nullable=False)
    anomaly_id: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    asset_id: Mapped[str | None] = mapped_column(ForeignKey("assets.id"), nullable=True)
    category: Mapped[str] = mapped_column(String(100), nullable=False)
    severity: Mapped[str] = mapped_column(String(20), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(50), default="Open")


class Risk(AuditMixin, Base):
    __tablename__ = "risks"
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"), nullable=False)
    risk_id: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    asset_id: Mapped[str | None] = mapped_column(ForeignKey("assets.id"), nullable=True)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    likelihood: Mapped[str] = mapped_column(String(20), nullable=False)
    consequence: Mapped[str] = mapped_column(String(20), nullable=False)
    mitigation: Mapped[str] = mapped_column(Text, default="")
    owner: Mapped[str] = mapped_column(String(200), default="")
    status: Mapped[str] = mapped_column(String(50), default="Open")


class Media(AuditMixin, Base):
    __tablename__ = "engineering_media"
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"), nullable=False)
    media_id: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    asset_id: Mapped[str | None] = mapped_column(ForeignKey("assets.id"), nullable=True)
    media_type: Mapped[str] = mapped_column(String(100), nullable=False)
    file_name: Mapped[str] = mapped_column(String(255), nullable=False)
    notes: Mapped[str] = mapped_column(Text, default="")
