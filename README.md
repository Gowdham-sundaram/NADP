# OFI-AIP

Offshore Field Implementation & Asset Intelligence Platform is a self-directed, synthetic-data portfolio application for demonstrating offshore engineering implementation workflows.

## Repository status

The project has a working API and responsive project workspace for its synthetic demo portfolio. The overview is backed by workflow screens for customer/project kickoff, source-data requests, mapped CSV intake, data-quality issue disposition, exact identifier/P&ID reconciliation, asset search and hierarchy review, coordinate placement and QA, limited DXF preview, model handoff, engineering/support registers, and report exports. These are prototype workflows—not live customer-system integrations or a production engineering source of record. See the [implementation checklist](docs/implementation_checklist.md) and [map and DXF boundaries](docs/map_and_dxf.md) for the supported scope.

### Workflow coverage and limits

- New projects start with a scope baseline, eight implementation modules, milestones, a model handoff record, and fourteen data-request items in **Not Requested** status. Facilities and structures can be added from onboarding.
- Any file extension can be received as an opaque attachment within the configured upload-size limit. The app records its original name, package/revision, optional data-request link, size and SHA-256 checksum; exact duplicate contents are rejected, and the original can be downloaded.
- Asset/tag and identifier CSVs can be column-mapped, previewed, checked for duplicate tags/IDs and hierarchy/coordinate errors, then committed with source-row traceability. CSV is the only general register-import workflow; XLSX and direct CMMS/SAP/database connectors are not implemented.
- Quality issues can be filtered and resolved or accepted as exceptions with a note. Exact tag/SAP/P&ID reconciliation lists duplicate, unmatched, and missing identifiers; it never fuzzy-matches or merges assets.
- Coordinates can be manually placed on the synthetic map and reviewed against configured demo bounds. The 3D view renders a fictional jacket-platform GLB sample and uploaded GLB or self-contained glTF 2.0 files; it is not survey-grade geometry.
- DXF extraction and SVG preview cover LINE, POLYLINE/LWPOLYLINE, TEXT, and MTEXT only. A fictional 2D platform sample can be imported from the spatial workspace. GLB rendering does not convert DXF or DWG into 3D.
- Arbitrary attachments are stored but not parsed, extracted, or executed. Format-specific processing is limited to the workflows above; XLSX/PDF/image/GIS ingestion, OCR, DWG/Revit/IFC conversion, automatic CAD-to-3D conversion, CAD authoring, and certified engineering interpretation are not implemented.

## Local setup

### Backend

```powershell
cd backend
py -m venv .venv
.venv\Scripts\activate
py -m pip install -e ".[dev]"
py -m alembic upgrade head
py -m app.auth_admin create-user --email engineer@example.com
py -m uvicorn app.main:app --reload --port 8000
```

The account command prompts for a password (minimum 12 characters); passwords are not stored in plaintext. Accounts are invite-only; use `py -m app.auth_admin reset-password --email engineer@example.com` to reset one. The browser session is held in an HTTP-only cookie and expires after 12 hours by default.
Resetting the synthetic demo data preserves provisioned accounts and their active sessions.

Create a view-only demo account with `py -m app.auth_admin create-user --email demo.viewer@example.com --role read-only --generate-password`. The generated password is displayed once. Read-only users can view and export records, but the API rejects changes; CSV preview remains available and does not save imported data.

Use `DATABASE_URL=postgresql+psycopg://...` for PostgreSQL. SQLite is the default local database. Set `AUTH_SECURE_COOKIES=true` when serving over HTTPS; it defaults to enabled outside local/development/test environments.

### Frontend

```powershell
cd frontend
npm.cmd install
npm.cmd run dev
```

Open http://localhost:5173. The development server proxies `/api` requests to the local backend at port 8000. If that port is already in use, set `OFI_AIP_API_PROXY_TARGET` to the backend URL before starting Vite. The API is documented at http://localhost:8000/docs.

### Docker

```powershell
docker compose up --build
docker compose exec api python -m app.auth_admin create-user --email engineer@example.com
```

The API container applies database migrations on startup. The account command prompts for the initial password.

### Public demo deployment

The API can be deployed to Render, with PostgreSQL on Neon and the frontend on Cloudflare Pages. The Render blueprint is in `render.yaml`. Configure `DATABASE_URL` on Render with the Neon pooled connection string (`postgresql+psycopg://...`) and use a direct Neon connection string only for one-off migrations. The API container applies Alembic migrations when it starts.

For Cloudflare Pages, use `frontend` as the root directory, `npm run build` as the build command, and `dist` as the build output directory. `frontend/wrangler.toml` sets the Pages Function variable `API_ORIGIN` to the Render service origin (`https://nadp.onrender.com`) and identifies the Pages project. The Pages Function proxies `/api/*` through the frontend origin so the secure, HTTP-only login cookie remains same-site.

The Render blueprint assumes the Pages hostname `https://ofi-aip-nadp.pages.dev`; update `CORS_ORIGINS` in Render if the Pages project uses another hostname. Set `PUBLIC_DEMO_READ_ONLY=true` to allow unauthenticated visitors to view and export the shared synthetic workspace. The container seeds the synthetic demo records at startup in this mode. Anonymous API requests can use `GET` and `HEAD`; write requests still require an authenticated editor. Set the flag to `false` for a private deployment, then create an application account with `python -m app.auth_admin create-user --email <email>` in the API environment.

This is a public portfolio prototype, not a production customer-data service. Render's free service uses ephemeral local storage, so uploaded file bytes are not durable across redeploys or restarts. Do not upload real customer, personal, confidential, or operational files.

### Repeatable demo

```powershell
py scripts\reset_demo.py
py scripts\seed_demo.py
```

## Safety boundary

All records are synthetic. With `PUBLIC_DEMO_READ_ONLY=true`, the shared workspace is publicly viewable and exportable, while anonymous writes are rejected; there is no per-project data separation. Disable the flag to require login for all API access. Public registration, email verification, and password-reset emails are not implemented. The local attachment store is a prototype, not a production customer-file gateway: it has no malware scanning or enterprise access controls. Do not upload real customer, personal, confidential, or operational files. This application is not a CAD authoring system, engineering source-of-record system, or evidence of an actual offshore customer deployment.

## Testing

```powershell
cd backend
py -m pytest

cd ../frontend
npm.cmd run build
npm.cmd test
```

## Report downloads

The API provides project, quality, support, management and asset reports from persisted records:

- `/api/v1/projects/{project_id}/reports/project-summary.csv`
- `/api/v1/projects/{project_id}/reports/quality.csv`
- `/api/v1/projects/{project_id}/reports/support.csv`
- `/api/v1/projects/{project_id}/reports/management.csv`
- `/api/v1/projects/{project_id}/reports/assets.xlsx`

