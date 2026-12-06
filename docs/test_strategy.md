# Test strategy

## Automated

- pytest covers API health, repeatable seed/reset, CSV import, quality scoring, issue resolution, reconciliation, engineering links, P&ID, coordinates, DXF, 3D mapping, management decisions and support triage.
- Vitest/React Testing Library verifies the demo shell and renders a Three.js canvas mock.
- `npm run build` verifies TypeScript and Vite production compilation.
- GitHub Actions runs backend tests and frontend build/tests.

## Manual acceptance

- Run clean migration on SQLite and PostgreSQL.
- Reset and replay the scenario twice.
- Verify downloads contain the synthetic header and persisted values.
- Verify no real facility coordinates or real customer data appear.

## Known limitations

No Playwright suite is currently committed. The final UI is not yet organized into complete routed workflow screens for every backend register.
