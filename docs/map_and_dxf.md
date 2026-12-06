# Map and DXF boundaries

## Site overview and asset coordinates

The facility overview uses OpenStreetMap tiles and an illustrative pin near St. John's, Newfoundland and Labrador. The pin is a demo location only and does not identify a real operating facility or replace survey coordinates. Tile requests are made to the OpenStreetMap tile service.

The separate asset coordinate map uses imported or synthetic latitude/longitude records in a clearly declared coordinate system. Synthetic sample coordinates do not represent a real offshore facility.

Coordinate QA currently checks:

- Missing latitude or longitude
- Values outside latitude/longitude ranges
- Values outside configured synthetic facility bounds
- Missing coordinate-system declaration

The app does not perform silent coordinate-system transformations.

The workflow screen supports selecting an asset and placing a point by clicking the map or entering coordinates. Each saved manual mark records its coordinate-system label and audit event. A survey CSV can also be previewed and imported using `asset_tag,latitude,longitude`, with an optional per-row `coordinate_system`. Preview is non-mutating; commit is blocked if any row is invalid or does not match exactly one project asset. Coordinate review explicitly accepts valid records and flags missing, out-of-bounds, unmatched, or ambiguous records. Imported values are decimal latitude/longitude; projected Easting/Northing, UTM, and datum transformations are not implemented.

The model-alignment form records the survey origin, model origin, rotation, scale, and coordinate-system label. Markers are shown in 3D only for uniquely matched, explicitly reviewed coordinates whose coordinate-system label exactly matches the alignment. The local equirectangular conversion is a visualization aid, not a certified survey transformation. The coordinate review table also shows missing coordinates and unmatched/ambiguous tags.

The site pin and synthetic coordinate examples are illustrative only. Confirm all actual facility positions against approved survey data and coordinate references.

## DXF extraction

The DXF importer supports:

- LINE
- POLYLINE and LWPOLYLINE
- TEXT and MTEXT

The importer preserves the uploaded file and records extraction counts and unsupported entities. It is a limited geometry/text proof of concept, not CAD authoring or certified P&ID interpretation.

The separate 2D drawing viewer automatically opens an existing DXF extraction batch when the workspace loads. The browser preview draws supported geometry in an SVG for triage only. Text labels can be linked to project assets through an explicit exact-tag review action; line geometry is not automatically attributed to assets. The workspace provides two original fictional DXF examples: an offshore process-platform general arrangement with a sheet frame, grid, title block, equipment footprints, pipe routes and notes; and a P&ID-style seawater/utility schematic with equipment, valve and instrument symbols, line numbers, signals, legend and title block. These examples use supported line/polyline/text entities so they can be previewed and tag-reviewed. The P&ID is a visual schematic, not an intelligent diagram: symbols, process connectivity and control logic are not interpreted. Duplicate DXF files are rejected by checksum within the same project. DWG, Revit, IFC, Xrefs, full block/dimension semantics, CAD editing, and automatic CAD-to-3D conversion are not supported.

The demo spatial panel embeds Sketchfab's `Oil Platform Troll A` by Arkikon, licensed under CC BY 4.0. Attribution links are shown beside the viewer. This external low-detail model is a visual reference only: it is not the demo project's as-built model, not survey-aligned, and not suitable for engineering measurements. The embed requires internet access and is not stored in the repository. Sketchfab's API download endpoint requires authentication, so the app uses the official embed rather than copying the GLB.

Uploaded GLB or self-contained glTF 2.0 project models continue to use the local viewer and can display reviewed asset markers after survey-to-model alignment. This is still a visualization aid, not a certified survey transformation or engineering review. glTF files that reference external buffers or images are rejected; use a self-contained glTF or GLB file.
