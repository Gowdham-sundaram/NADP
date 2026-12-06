from datetime import date

from sqlalchemy import Date, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.session import Base
from app.models.base import AuditMixin


class SupportRequest(AuditMixin, Base):
    __tablename__ = "support_requests"
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"), nullable=False)
    request_id: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    customer_contact: Mapped[str] = mapped_column(String(200), nullable=False)
    category: Mapped[str] = mapped_column(String(100), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    reproduction_steps: Mapped[str] = mapped_column(Text, default="")
    expected_result: Mapped[str] = mapped_column(Text, default="")
    actual_result: Mapped[str] = mapped_column(Text, default="")
    severity: Mapped[str] = mapped_column(String(20), nullable=False)
    classification: Mapped[str] = mapped_column(String(50), default="Triage")
    assigned_owner: Mapped[str] = mapped_column(String(200), default="")
    status: Mapped[str] = mapped_column(String(50), default="New")
    root_cause: Mapped[str] = mapped_column(Text, default="")
    resolution: Mapped[str] = mapped_column(Text, default="")
    closure_date: Mapped[date | None] = mapped_column(Date, nullable=True)


class SupportHistory(AuditMixin, Base):
    __tablename__ = "support_history"
    support_request_id: Mapped[str] = mapped_column(ForeignKey("support_requests.id"), nullable=False)
    actor: Mapped[str] = mapped_column(String(200), nullable=False)
    action: Mapped[str] = mapped_column(String(100), nullable=False)
    before_status: Mapped[str] = mapped_column(String(50), default="")
    after_status: Mapped[str] = mapped_column(String(50), default="")
    note: Mapped[str] = mapped_column(Text, default="")


class SOP(AuditMixin, Base):
    __tablename__ = "sops"
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"), nullable=False)
    sop_id: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    purpose: Mapped[str] = mapped_column(Text, default="")
    applicable_module: Mapped[str] = mapped_column(String(200), default="")
    owner: Mapped[str] = mapped_column(String(200), default="")
    version: Mapped[str] = mapped_column(String(50), default="1.0")
    status: Mapped[str] = mapped_column(String(50), default="Draft")
    steps: Mapped[str] = mapped_column(Text, default="")
    quality_checks: Mapped[str] = mapped_column(Text, default="")


class TrainingSession(AuditMixin, Base):
    __tablename__ = "training_sessions"
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    audience: Mapped[str] = mapped_column(String(200), nullable=False)
    trainer: Mapped[str] = mapped_column(String(200), nullable=False)
    training_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    completion_status: Mapped[str] = mapped_column(String(50), default="Scheduled")
    attendance: Mapped[str] = mapped_column(Text, default="")
    feedback: Mapped[str] = mapped_column(Text, default="")


class MentoringTask(AuditMixin, Base):
    __tablename__ = "mentoring_tasks"
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    assigned_trainee: Mapped[str] = mapped_column(String(200), nullable=False)
    reviewer: Mapped[str] = mapped_column(String(200), nullable=False)
    due_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(String(50), default="Assigned")
    review_comments: Mapped[str] = mapped_column(Text, default="")
    learning_outcome: Mapped[str] = mapped_column(Text, default="")


class LessonLearned(AuditMixin, Base):
    __tablename__ = "lessons_learned"
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    what_happened: Mapped[str] = mapped_column(Text, nullable=False)
    root_cause: Mapped[str] = mapped_column(Text, default="")
    impact: Mapped[str] = mapped_column(Text, default="")
    recommendation: Mapped[str] = mapped_column(Text, default="")
    owner: Mapped[str] = mapped_column(String(200), default="")
    status: Mapped[str] = mapped_column(String(50), default="Open")


class ProductFeedback(AuditMixin, Base):
    __tablename__ = "product_feedback"
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"), nullable=False)
    feedback_id: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    source: Mapped[str] = mapped_column(String(100), nullable=False)
    related_module: Mapped[str] = mapped_column(String(200), default="")
    observation: Mapped[str] = mapped_column(Text, nullable=False)
    user_impact: Mapped[str] = mapped_column(Text, default="")
    proposed_improvement: Mapped[str] = mapped_column(Text, default="")
    priority: Mapped[str] = mapped_column(String(20), default="Medium")
    status: Mapped[str] = mapped_column(String(50), default="New")
    decision_notes: Mapped[str] = mapped_column(Text, default="")
