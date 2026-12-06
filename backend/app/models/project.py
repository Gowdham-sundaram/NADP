from datetime import date

from sqlalchemy import Boolean, Date, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import AuditMixin
from app.db.session import Base


class Customer(AuditMixin, Base):
    __tablename__ = "customers"
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    display_name: Mapped[str] = mapped_column(String(200), nullable=False)
    is_synthetic: Mapped[bool] = mapped_column(Boolean, default=True)


class Project(AuditMixin, Base):
    __tablename__ = "projects"
    customer_id: Mapped[str] = mapped_column(ForeignKey("customers.id"), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    code: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    status: Mapped[str] = mapped_column(String(50), default="Planning")
    phase: Mapped[str] = mapped_column(String(100), default="Phase 0")
    project_manager: Mapped[str] = mapped_column(String(200), default="")
    implementation_lead: Mapped[str] = mapped_column(String(200), default="")
    start_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    target_go_live: Mapped[date | None] = mapped_column(Date, nullable=True)
    contracted_asset_limit: Mapped[int] = mapped_column(Integer, default=0)


class Facility(AuditMixin, Base):
    __tablename__ = "facilities"
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    code: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    description: Mapped[str] = mapped_column(Text, default="")


class ScopeBaseline(AuditMixin, Base):
    __tablename__ = "scope_baselines"
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"), nullable=False)
    contracted_asset_limit: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(50), default="Baseline")
    scope_notes: Mapped[str] = mapped_column(Text, default="")
    exclusions: Mapped[str] = mapped_column(Text, default="")


class ImplementationModule(AuditMixin, Base):
    __tablename__ = "implementation_modules"
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="")
    contracted_status: Mapped[str] = mapped_column(String(50), default="In Scope")
    owner: Mapped[str] = mapped_column(String(200), default="")
    status: Mapped[str] = mapped_column(String(50), default="Not Started")


class Milestone(AuditMixin, Base):
    __tablename__ = "milestones"
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    target_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(String(50), default="Not Started")


class DataRequest(AuditMixin, Base):
    __tablename__ = "data_requests"
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"), nullable=False)
    package_name: Mapped[str] = mapped_column(String(200), nullable=False)
    package_type: Mapped[str] = mapped_column(String(100), nullable=False)
    required: Mapped[bool] = mapped_column(Boolean, default=True)
    due_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    received_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(String(50), default="Not Requested")

