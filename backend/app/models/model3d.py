from datetime import date

from sqlalchemy import Date, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.session import Base
from app.models.base import AuditMixin


class Model3D(AuditMixin, Base):
    __tablename__ = "models_3d"
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    file_name: Mapped[str] = mapped_column(String(255), default="")
    format: Mapped[str] = mapped_column(String(20), default="Synthetic")
    status: Mapped[str] = mapped_column(String(50), default="Prepared")
    customer_review_status: Mapped[str] = mapped_column(String(50), default="Pending")
    specialist_status: Mapped[str] = mapped_column(String(50), default="Not Assigned")


class ModelComponent(AuditMixin, Base):
    __tablename__ = "model_components"
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"), nullable=False)
    model_id: Mapped[str] = mapped_column(ForeignKey("models_3d.id"), nullable=False)
    asset_id: Mapped[str | None] = mapped_column(ForeignKey("assets.id"), nullable=True)
    component_tag: Mapped[str] = mapped_column(String(100), nullable=False)
    component_name: Mapped[str] = mapped_column(String(200), nullable=False)
    mapping_status: Mapped[str] = mapped_column(String(50), default="Unmatched")
    qa_status: Mapped[str] = mapped_column(String(50), default="Open")


class ModelQA(AuditMixin, Base):
    __tablename__ = "model_qa"
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"), nullable=False)
    model_id: Mapped[str] = mapped_column(ForeignKey("models_3d.id"), nullable=False)
    owner: Mapped[str] = mapped_column(String(200), nullable=False)
    status: Mapped[str] = mapped_column(String(50), default="Open")
    review_result: Mapped[str] = mapped_column(Text, default="")


class ModelTask(AuditMixin, Base):
    __tablename__ = "model_tasks"
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"), nullable=False)
    model_id: Mapped[str] = mapped_column(ForeignKey("models_3d.id"), nullable=False)
    task_type: Mapped[str] = mapped_column(String(30), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    assigned_to: Mapped[str] = mapped_column(String(200), nullable=False)
    role: Mapped[str] = mapped_column(String(100), default="")
    due_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(String(50), default="Not Started")
    scope: Mapped[str] = mapped_column(Text, default="")
    acceptance_criteria: Mapped[str] = mapped_column(Text, default="")
    review_notes: Mapped[str] = mapped_column(Text, default="")
