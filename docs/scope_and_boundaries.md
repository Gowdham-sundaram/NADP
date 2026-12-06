# Scope and boundaries

OFI-AIP is a synthetic portfolio implementation platform. It is not an actual Enaimco product, production offshore system, CAD authoring application, engineering source-of-record, or evidence of a real customer deployment.

Current implementation includes:

- Synthetic customer, project, facility and structure setup
- Contracted asset limit and structure take-off
- Real database-backed dashboard values
- Repeatable seed/reset
- Any-extension file receipt as an opaque attachment, with size limit, project-scoped checksum duplicate detection, package/revision metadata, optional data-request association, local storage, listing and attachment download
- CSV upload, mapped preview, row validation, committed import rows and source traceability
- Asset register and hierarchy review workflows
- Deterministic quality checks, exact identifier/P&ID reconciliation, coordinate placement and QA
- Limited DXF extraction and SVG preview, synthetic and uploaded GLB/self-contained glTF preview, component mapping, engineering/support registers and report APIs

Not yet implemented or incomplete:

- Content interpretation for formats outside the explicit CSV, DXF and GLB/glTF workflows; no XLSX/PDF/image/GIS parser or OCR
- Malware scanning, production access controls, or production-ready customer file gateway
- Full engineering-record import and asset linking for documents, valves, inspections, work packs, anomalies, risk and media
- CAD conversion/authoring, full DWG/Revit/IFC processing, or engineering-certified 3D model interpretation and placement
- Complete customer-facing management, sign-off, support, SOP, training and mentoring workflows; several are seeded, read-only, or API-only
- Live CMMS/SAP/GIS/document-control/email integrations or certified engineering interpretation

Receiving a file means only that its original bytes and traceability metadata are stored. It does not mean that the application has inspected, validated, or understood its contents.

