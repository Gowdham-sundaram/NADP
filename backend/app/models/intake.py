from sqlalchemy import ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.session import Base
from app.models.base import AuditMixin


class SourcePackage(AuditMixin, Base):
    __tablename__ = "source_packages"
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    package_type: Mapped[str] = mapped_column(String(100), nullable=False)
    revision: Mapped[str] = mapped_column(String(50), default="")
    status: Mapped[str] = mapped_column(String(50), default="Received")


class StoredFile(AuditMixin, Base):
    __tablename__ = "stored_files"
    __table_args__ = (
        UniqueConstraint("project_id", "checksum_sha256", name="uq_stored_files_project_checksum"),
    )
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"), nullable=False)
    package_id: Mapped[str | None] = mapped_column(ForeignKey("source_packages.id"), nullable=True)
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    safe_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    mime_type: Mapped[str] = mapped_column(String(100), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    checksum_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    storage_path: Mapped[str] = mapped_column(String(500), nullable=False)


class ImportBatch(AuditMixin, Base):
    __tablename__ = "import_batches"
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"), nullable=False)
    package_id: Mapped[str | None] = mapped_column(ForeignKey("source_packages.id"), nullable=True)
    file_id: Mapped[str | None] = mapped_column(ForeignKey("stored_files.id"), nullable=True)
    source_type: Mapped[str] = mapped_column(String(100), nullable=False)
    status: Mapped[str] = mapped_column(String(50), default="Preview")
    accepted_rows: Mapped[int] = mapped_column(Integer, default=0)
    rejected_rows: Mapped[int] = mapped_column(Integer, default=0)


class ImportRow(AuditMixin, Base):
    __tablename__ = "import_rows"
    batch_id: Mapped[str] = mapped_column(ForeignKey("import_batches.id"), nullable=False)
    source_row: Mapped[str] = mapped_column(String(100), nullable=False)
    original_json: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(50), nullable=False)
    error_message: Mapped[str] = mapped_column(Text, default="")
