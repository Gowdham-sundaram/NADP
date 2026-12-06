# Initial data dictionary

| Entity | Purpose | Key relationships |
|---|---|---|
| Customer | Fictional customer identity | 1:N with Project |
| Project | Implementation project and contractual context | Customer; Facility; ScopeBaseline |
| Facility | Synthetic implementation facility | Project; Structure |
| Structure | Structure-by-structure take-off record | Facility |
| ScopeBaseline | Contracted asset limit and exclusions | Project |
| ImplementationModule | Contracted implementation module | Project |
| Milestone | Schedule milestone | Project |
| SourcePackage | Received source package metadata | Project |
| StoredFile | Safe file metadata and SHA-256 checksum | Project; optional package |
| ImportBatch | Transactional import summary | Project; file/package |
| ImportRow | Original row, status and rejection detail | ImportBatch |
| Asset | Central synthetic engineering record | Project; Structure; optional parent Asset |

No raw server paths are returned to the browser. Original filenames and checksum metadata are retained for traceability.
