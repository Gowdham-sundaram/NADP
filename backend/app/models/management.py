from datetime import date

from sqlalchemy import Date, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.session import Base
from app.models.base import AuditMixin


class ModuleAcceptance(AuditMixin, Base):
    __tablename__ = "module_acceptance"
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"), nullable=False)
    module_id: Mapped[str] = mapped_column(ForeignKey("implementation_modules.id"), nullable=False)
    criterion: Mapped[str] = mapped_column(String(300), nullable=False)
    evidence: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(50), default="Not Met")


class Workshop(AuditMixin, Base):
    __tablename__ = "workshops"
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    workshop_type: Mapped[str] = mapped_column(String(100), nullable=False)
    workshop_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    participants: Mapped[str] = mapped_column(Text, default="")
    agenda: Mapped[str] = mapped_column(Text, default="")
    decisions: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(50), default="Scheduled")


class WorkshopAction(AuditMixin, Base):
    __tablename__ = "workshop_actions"
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"), nullable=False)
    workshop_id: Mapped[str] = mapped_column(ForeignKey("workshops.id"), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    owner: Mapped[str] = mapped_column(String(200), nullable=False)
    due_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(String(50), default="Open")


class ReviewPackage(AuditMixin, Base):
    __tablename__ = "review_packages"
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    scope: Mapped[str] = mapped_column(Text, default="")
    evidence_links: Mapped[str] = mapped_column(Text, default="")
    outstanding_exceptions: Mapped[str] = mapped_column(Text, default="")
    reviewer: Mapped[str] = mapped_column(String(200), default="")
    decision: Mapped[str] = mapped_column(String(50), default="Pending")
    comments: Mapped[str] = mapped_column(Text, default="")


class ChangeRequest(AuditMixin, Base):
    __tablename__ = "change_requests"
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"), nullable=False)
    request_id: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    reason: Mapped[str] = mapped_column(Text, default="")
    related_module: Mapped[str] = mapped_column(String(200), default="")
    asset_limit_impact: Mapped[int] = mapped_column(Integer, default=0)
    schedule_impact_days: Mapped[int] = mapped_column(Integer, default=0)
    scope_assessment: Mapped[str] = mapped_column(String(50), default="Out of Scope")
    decision: Mapped[str] = mapped_column(String(50), default="Submitted")
    decision_owner: Mapped[str] = mapped_column(String(200), default="")
    decision_note: Mapped[str] = mapped_column(Text, default="")


class GoLiveItem(AuditMixin, Base):
    __tablename__ = "go_live_items"
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"), nullable=False)
    criterion: Mapped[str] = mapped_column(String(300), nullable=False)
    owner: Mapped[str] = mapped_column(String(200), default="")
    status: Mapped[str] = mapped_column(String(50), default="Not Started")
    evidence: Mapped[str] = mapped_column(Text, default="")
    waiver: Mapped[str] = mapped_column(Text, default="")
