# Implementation checklist

Legend: **Done**, **In progress**, **Not yet implemented**.

| Phase | Scope | Status |
|---|---|---|
| 0 | Repository assessment, architecture, checklist | Done |
| 1 | Monorepo, API, frontend, database, Docker, CI | Done |
| 2 | Customer/project/facility/scope/take-off/modules | Done (onboarding screen, project defaults, facility and structure setup) |
| 3 | File intake, traceability, assets, hierarchy, mapping | In progress (any-format opaque file receipt and download, plus mapped CSV preview/commit, row validation, asset search and hierarchy review; other formats are not parsed) |
| 4 | Deterministic audit, reconciliation, issues, scoring | Done (issue disposition with notes, duplicate/missing ID review and exact P&ID matching) |
| 5 | Documents, P&ID, valves, inspections, work packs, anomalies, risks, media | Done (initial register foundation) |
| 6 | Coordinates, Leaflet, DXF extraction | Done (manual coordinate placement/QA and limited DXF SVG preview) |
| 7 | GLB/glTF viewer, component mappings, specialist QA | In progress (synthetic and uploaded GLB/self-contained glTF preview, component mapping and review metadata; detailed specialist QA remains limited) |
| 8 | Workshops, reviews, change control, milestones, go-live | Done (initial management foundation) |
| 9 | Support, SOPs, training, mentoring, lessons, feedback | Done (initial support and knowledge foundation) |
| 10 | Reports, tests, portfolio documentation, polish | In progress (responsive overview and routed workflow workspace; API/UI tests and production build pass; full browser E2E suite pending) |

The frontend now has dedicated screens for onboarding, file receipt and CSV intake, issue disposition, reconciliation, hierarchy review, asset search, map/model review, engineering/support registers, and reports. The product remains a prototype: several back-office workflows (such as management decisions), integrations, and acceptance steps are still API-only or incomplete. See the [job responsibility coverage matrix](jd_coverage_matrix.md) for a current, evidence-based assessment and the README for file-format limitations.

