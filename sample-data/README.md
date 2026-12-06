# Synthetic sample data

This directory is reserved for synthetic demonstration packages. All names, tags, coordinates and records must be invented and must not correspond to real offshore facilities or people.

The seed scenario currently creates:

- NAOO/NADP-01 synthetic project
- Four structures
- Duplicate pump asset tag
- Missing SAP identifier
- P&ID matched/unmatched tags
- Synthetic coordinate exceptions
- 40-asset change request
- Data-correction support request

## Synthetic CAD/model samples

- `engineering/naoo_demo_platform_layout.dxf` is a fictional offshore process-platform general arrangement. It includes a sheet frame, grid, title block, revision/status fields, equipment footprints, pipe routes, dimensions, notes, and named layers.
- `engineering/naoo_demo_seawater_pid.dxf` is a fictional process-and-instrumentation schematic with pump, valve, filter, vessel, instrument, line-number, signal, legend, and title-block examples. It is intended for visual preview and tag-linking workflow demonstrations, not engineering interpretation.
- `model/naoo_demo_platform.glb` is a fictional jacket platform with named decks, braces, equipment and vessels. It is generated as a self-contained glTF 2.0 binary model.

The demo UI uses the externally hosted [Oil Platform Troll A model by Arkikon](https://sketchfab.com/3d-models/oil-platform-troll-a-6b0c42c58598434986d59073ff360429), licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), as a visual reference. The official Sketchfab embed and attribution are shown in the app; the model is not copied into this repository and requires internet access. It is low-detail reference geometry, not an engineering or survey model.

Regenerate the samples from the repository root with `py scripts\generate_synthetic_platform_samples.py`. These samples are original, invented examples and are not engineering deliverables or valid for construction/operations.
