from logging.config import fileConfig

from alembic import context
from sqlalchemy import engine_from_config, pool

from app.core.config import settings
from app.db.session import Base
from app.models.project import Customer, Project, Facility
from app.models.asset import Structure, Asset
from app.models.intake import SourcePackage, StoredFile, ImportBatch, ImportRow
from app.models.quality import QualityRule, QualityIssue, QualityIssueHistory, IdentifierMapping
from app.models.engineering import Document, DrawingTag, Valve, Inspection, WorkPack, Anomaly, Risk, Media
from app.models.location import CoordinateRecord, DxfExtractionBatch, DxfEntity, ModelPlacement
from app.models.model3d import Model3D, ModelComponent, ModelQA, ModelTask
from app.models.management import ModuleAcceptance, Workshop, WorkshopAction, ReviewPackage, ChangeRequest, GoLiveItem
from app.models.knowledge import SupportRequest, SupportHistory, SOP, TrainingSession, MentoringTask, LessonLearned, ProductFeedback
from app.models.audit import AuditEvent
from app.models.auth import AuthSession, AuthUser

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

config.set_main_option("sqlalchemy.url", settings.database_url)
target_metadata = Base.metadata


def run_migrations_offline() -> None:
    context.configure(
        url=settings.database_url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with connectable.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()

