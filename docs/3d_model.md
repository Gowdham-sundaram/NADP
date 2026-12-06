# Synthetic 3D model preview

The spatial workspace includes a fictional GLB model of a jacket platform, generated locally by `scripts/generate_synthetic_platform_samples.py`. The model includes named jacket legs and braces, three decks, safety rails, process equipment, vessels, a flare boom, and a crane.

The viewer renders the bundled GLB sample, uploaded GLB files, and self-contained glTF 2.0 files. The API rejects malformed model containers and glTF files that refer to separately uploaded buffers or images. Uploaded model files are associated with the selected project and served from the local upload directory.

The adjacent model register extracts named mesh-backed nodes (up to 5,000) as editable components. Components can be linked to assets by exact tag, with duplicate asset tags blocked, and each component has a QA state. Re-uploading a model refreshes matching component names while preserving existing component IDs, mappings, and QA decisions; newly encountered nodes are added and prior component records remain available rather than being silently deleted.

The spatial workflow also records a survey-to-model alignment using the survey origin, model origin, rotation, scale, and coordinate-system label. Only uniquely matched and reviewed survey coordinates with the same coordinate-system label are positioned in the viewer. Coordinate placement uses a local equirectangular approximation for visualization and is not certified.

Scope, modelling, and QA work items can be assigned to a named 3D Specialist or freelance modeller, with due dates, scope, acceptance criteria, status, and review notes. These records support handoff and review; they do not themselves perform professional modelling or establish contractual acceptance.

The SVG DXF preview and GLB viewer are separate: DXF geometry is not converted into 3D and component tags are not automatically linked from model node names.

All bundled geometry and identifiers are invented. The sample is for interface and workflow demonstrations only, not a survey-accurate or engineering-certified model. DWG conversion, CAD authoring, mesh optimization, advanced model breakdown, placement certification, and real customer model integrations remain out of scope.
