# OFI-AIP architecture

## Monorepo

- `frontend/`: React, TypeScript, Vite presentation and workflow UI.
- `backend/`: FastAPI REST API, SQLAlchemy persistence, imports, validation, reports.
- `storage/`: Local file storage abstraction.
- `scripts/`: Repeatable seed/reset and sample validation.
- `docs/`: Architecture and portfolio documentation.

## Initial data model

The foundation includes:

- Customer -> Project -> Facility -> Structure
- Project -> Asset -> optional parent Asset

Phase 2+ will add scope baselines, take-off, modules, data requests, import batches, quality findings, engineering records, workshops, reviews, change control, go-live, support, and knowledge entities.

## API

REST endpoints use `/api/v1`. FastAPI generates the OpenAPI schema at `/docs`.

## Database

SQLAlchemy 2.x and Alembic. SQLite is used for a zero-container local developer setup. PostgreSQL 16 is the containerized target.

## Security boundary

This demonstration uses synthetic data only. Authentication and authorization are documented demo features and must not be treated as production identity controls.

