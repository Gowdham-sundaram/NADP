from datetime import date

from fastapi.testclient import TestClient

from app.main import app
from app.core.config import settings


client = TestClient(app)


def test_health():
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.json()["status"] == "healthy"


def test_demo_seed_and_dashboard():
    client.post("/api/v1/demo/reset")
    seed = client.post("/api/v1/demo/seed")
    assert seed.status_code == 200
    projects = client.get("/api/v1/projects").json()
    project = next(item for item in projects if item["code"] == "NAOO-NADP-01")
    dashboard = client.get(f"/api/v1/projects/{project['id']}/dashboard")
    assert dashboard.status_code == 200
    payload = dashboard.json()
    assert payload["contracted_asset_limit"] == 250
    assert payload["takeoff_asset_count"] == 250
    assert payload["data_packages"]["required"] == 14
    assert payload["data_packages"]["received"] == 8
    assert payload["data_packages"]["outstanding"] == 6
    assert payload["modules"]["total"] == 8
    assert payload["project"]["target_go_live"] >= date.today().isoformat()
    client.post("/api/v1/demo/seed")
    repeated = client.get(f"/api/v1/projects/{project['id']}/dashboard").json()
    assert repeated["data_packages"]["required"] == 14


def test_csv_import_commits_and_rejects_duplicate():
    client.post("/api/v1/demo/reset")
    client.post("/api/v1/demo/seed")
    projects = client.get("/api/v1/projects").json()
    project = next(item for item in projects if item["code"] == "NAOO-NADP-01")
    csv_content = (
        "asset_tag,name,hierarchy_level,asset_class,sap_id\n"
        "EQ-PMP-011,Demo Standby Pump,Equipment,Pump,SAP-011\n"
        ",Missing Tag,Equipment,Pump,SAP-002\n"
    )
    response = client.post(
        f"/api/v1/imports/csv?project_id={project['id']}&source_type=Asset Tag Register",
        files={"file": ("asset_register.csv", csv_content, "text/csv")},
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["accepted_rows"] == 1
    assert payload["rejected_rows"] == 1
    assets = client.get(f"/api/v1/projects/{project['id']}/assets").json()
    assert any(asset["asset_tag"] == "EQ-PMP-010" for asset in assets)


def test_csv_column_mapping_duplicates_and_parent_hierarchy():
    import json

    client.post("/api/v1/demo/reset")
    projects = client.get("/api/v1/projects").json()
    project = next(item for item in projects if item["code"] == "NAOO-NADP-01")
    content = (
        "External Tag,Description,Level,Parent Tag,Equipment Class,SAP Equipment ID,Latitude,Longitude\n"
        "SYN-FAC-100,Demo facility,Facility,,,,,\n"
        "SYN-STR-100,Demo structure,Structure,SYN-FAC-100,,,,\n"
        "SYN-SYS-100,Demo system,System,SYN-STR-100,,,,\n"
        "SYN-EQ-100,Demo equipment,Equipment,SYN-SYS-100,Pump,SAP-SYN-100,-10,-25\n"
        "EQ-PMP-010,Duplicate existing tag,Equipment,,Pump,SAP-DUP-100,,\n"
    )
    mapping = {
        "asset_tag": "External Tag",
        "name": "Description",
        "hierarchy_level": "Level",
        "parent_asset_tag": "Parent Tag",
        "asset_class": "Equipment Class",
        "sap_id": "SAP Equipment ID",
        "latitude": "Latitude",
        "longitude": "Longitude",
    }
    params = {
        "project_id": project["id"],
        "source_type": "CMMS asset extract",
        "column_mapping": json.dumps(mapping),
    }
    preview = client.post(
        "/api/v1/imports/csv-preview",
        params=params,
        files={"file": ("customer_export.csv", content, "text/csv")},
    )
    assert preview.status_code == 200
    assert preview.json()["accepted_rows"] == 4
    assert preview.json()["rejected_rows"] == 1
    assert "Duplicate asset tag already exists" in preview.json()["rows"][-1]["errors"][0]

    committed = client.post(
        "/api/v1/imports/csv",
        params=params,
        files={"file": ("customer_export.csv", content, "text/csv")},
    )
    assert committed.status_code == 200
    assert committed.json()["accepted_rows"] == 4
    assets = client.get(f"/api/v1/projects/{project['id']}/assets").json()
    equipment = next(item for item in assets if item["asset_tag"] == "SYN-EQ-100")
    assert equipment["parent_asset_tag"] == "SYN-SYS-100"
    assert equipment["latitude"] == -10

    hierarchy = client.get(f"/api/v1/projects/{project['id']}/hierarchy")
    assert hierarchy.status_code == 200
    imported = {item["asset_tag"]: item for item in hierarchy.json()["items"]}
    assert imported["SYN-EQ-100"]["issues"] == []
    circular_parent = client.put(
        f"/api/v1/projects/{project['id']}/assets/{imported['SYN-SYS-100']['id']}/parent",
        json={"parent_asset_tag": "SYN-EQ-100"},
    )
    assert circular_parent.status_code == 422

    location = client.post(
        f"/api/v1/projects/{project['id']}/coordinates",
        json={
            "asset_tag": "SYN-EQ-100",
            "latitude": -10.2,
            "longitude": -24.8,
            "coordinate_system": "Synthetic Local Grid DEMO-01",
        },
    )
    assert location.status_code == 200
    assert location.json()["status"] == "Reviewed"


def test_onboarding_and_data_request_workflow():
    client.post("/api/v1/demo/reset")
    projects = client.get("/api/v1/projects").json()
    project = next(item for item in projects if item["code"] == "NAOO-NADP-01")
    onboarding = client.get(f"/api/v1/projects/{project['id']}/onboarding")
    assert onboarding.status_code == 200
    assert onboarding.json()["customer"]["synthetic"] is True
    assert any(item["source"] == "CMMS / EAM export" for item in onboarding.json()["synthetic_data_sources"])

    requests = client.get(f"/api/v1/projects/{project['id']}/data-requests")
    assert requests.status_code == 200
    assert len(requests.json()) == 14
    created = client.post(
        f"/api/v1/projects/{project['id']}/data-requests",
        json={"package_name": "Synthetic coordinate register", "package_type": "Survey", "due_date": "2027-01-15"},
    )
    assert created.status_code == 201
    updated = client.patch(
        f"/api/v1/data-requests/{created.json()['id']}",
        json={"status": "Received"},
    )
    assert updated.status_code == 200
    assert updated.json()["status"] == "Received"

    asset_csv = "asset_tag,name,hierarchy_level\nSYN-INTAKE-001,Intake facility,Facility\n"
    imported = client.post(
        f"/api/v1/imports/csv?project_id={project['id']}&source_type=Asset Register",
        files={"file": ("asset-intake.csv", asset_csv, "text/csv")},
    )
    assert imported.status_code == 200
    asset_request = next(
        item for item in client.get(f"/api/v1/projects/{project['id']}/data-requests").json()
        if item["package_type"] == "Asset Register"
    )
    assert asset_request["status"] == "Under Review"


def test_any_format_file_receipt_is_preserved_and_project_scoped(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "upload_dir", str(tmp_path))
    client.post("/api/v1/demo/reset")
    client.post("/api/v1/demo/seed")
    projects = client.get("/api/v1/projects").json()
    project = next(item for item in projects if item["code"] == "NAOO-NADP-01")
    request = client.post(
        f"/api/v1/projects/{project['id']}/data-requests",
        json={"package_name": "Vendor scan bundle", "package_type": "Vendor Archive", "required": True},
    ).json()
    content = b"\x00synthetic proprietary file payload\xff"
    form = {
        "package_name": "Vendor scan bundle",
        "package_type": "Vendor Archive",
        "revision": "R2",
        "data_request_id": request["id"],
    }

    received = client.post(
        f"/api/v1/projects/{project['id']}/files",
        data=form,
        files={"file": ("..\\vendor-scan.bundle", content, "application/octet-stream")},
    )
    assert received.status_code == 201
    result = received.json()
    assert result["file_name"] == "vendor-scan.bundle"
    assert result["status"] == "Received - not parsed"

    listed = client.get(f"/api/v1/projects/{project['id']}/files")
    assert listed.status_code == 200
    assert listed.json()[0]["checksum_sha256"] == result["checksum_sha256"]
    assert listed.json()[0]["revision"] == "R2"

    downloaded = client.get(result["download_url"])
    assert downloaded.status_code == 200
    assert downloaded.content == content
    assert "attachment" in downloaded.headers["content-disposition"]
    assert downloaded.headers["x-content-type-options"] == "nosniff"

    updated_requests = client.get(f"/api/v1/projects/{project['id']}/data-requests").json()
    linked_request = next(item for item in updated_requests if item["id"] == request["id"])
    assert linked_request["status"] == "Received"

    duplicate = client.post(
        f"/api/v1/projects/{project['id']}/files",
        data=form,
        files={"file": ("another-name.bin", content, "application/octet-stream")},
    )
    assert duplicate.status_code == 409
    assert client.get(f"/api/v1/projects/not-this-project/files/{result['id']}/download").status_code == 404


def test_new_project_starts_with_onboarding_defaults_and_can_define_site_structure():
    client.post("/api/v1/demo/reset")
    customer = client.get("/api/v1/customers").json()[0]
    created = client.post(
        "/api/v1/projects",
        json={
            "customer_id": customer["id"],
            "name": "Synthetic New Project",
            "code": "SYN-NEW-01",
            "contracted_asset_limit": 120,
            "project_manager": "Demo Project Manager",
            "implementation_lead": "Demo Implementation Engineer",
        },
    )
    assert created.status_code == 201
    project_id = created.json()["id"]
    dashboard = client.get(f"/api/v1/projects/{project_id}/dashboard").json()
    assert dashboard["modules"]["total"] == 8
    assert dashboard["project"]["status"] == "Planning"
    assert dashboard["project"]["target_go_live"] is None
    assert client.get(f"/api/v1/projects/{project_id}/model").status_code == 200

    requests = client.get(f"/api/v1/projects/{project_id}/data-requests").json()
    assert len(requests) == 14
    assert all(item["status"] == "Not Requested" for item in requests)
    checklist = client.get(f"/api/v1/projects/{project_id}/onboarding").json()["kickoff_checklist"]
    assert next(item for item in checklist if item["item"] == "Source data packages requested")["status"] == "Action required"

    facility = client.post(
        "/api/v1/facilities",
        json={"project_id": project_id, "name": "Synthetic Facility", "code": "SYN-FAC"},
    )
    assert facility.status_code == 201
    structure = client.post(
        "/api/v1/structures",
        json={
            "facility_id": facility.json()["id"],
            "name": "Synthetic Structure",
            "code": "SYN-STR",
            "estimated_asset_count": 35,
        },
    )
    assert structure.status_code == 201
    onboarding = client.get(f"/api/v1/projects/{project_id}/onboarding").json()
    assert onboarding["facilities"][0]["name"] == "Synthetic Facility"
    assert onboarding["structures"][0]["estimated_asset_count"] == 35


def test_quality_audit_is_deterministic_and_resolvable():
    client.post("/api/v1/demo/reset")
    projects = client.get("/api/v1/projects").json()
    project = next(item for item in projects if item["code"] == "NAOO-NADP-01")
    audit = client.post(f"/api/v1/projects/{project['id']}/quality/audit")
    assert audit.status_code == 200
    quality = client.get(f"/api/v1/projects/{project['id']}/quality").json()
    assert quality["issue_counts"]["High"] >= 1
    assert quality["issue_counts"]["Medium"] >= 1
    duplicate_issue = next(
        item for item in quality["issues"]
        if item["rule_id"] == "DQ-001"
    )
    resolution = client.post(
        f"/api/v1/quality/issues/{duplicate_issue['id']}/resolve",
        json={
            "status": "Accepted Exception",
            "resolution_note": "Duplicate confirmed and retained for explicit reconciliation review.",
            "resolved_by": "Demo Customer Reviewer",
        },
    )
    assert resolution.status_code == 200
    resolved = client.get(f"/api/v1/projects/{project['id']}/quality").json()
    assert resolved["issue_counts"]["High"] == 0


def test_reconciliation_uses_exact_identifier_matching():
    client.post("/api/v1/demo/reset")
    projects = client.get("/api/v1/projects").json()
    project = next(item for item in projects if item["code"] == "NAOO-NADP-01")
    result = client.post(f"/api/v1/projects/{project['id']}/reconciliation")
    assert result.status_code == 200
    payload = result.json()
    assert payload["method"].startswith("Exact identifier match")
    assert payload["matched_asset_tags"] >= 1
    assert "EQ-PMP-010" in payload["duplicate_asset_tags"]
    assert "unmatched_drawing_tags" in payload
    assert "missing_sap_asset_tags" in payload


def test_engineering_registers_and_asset_profile():
    client.post("/api/v1/demo/reset")
    projects = client.get("/api/v1/projects").json()
    project = next(item for item in projects if item["code"] == "NAOO-NADP-01")
    engineering = client.get(f"/api/v1/projects/{project['id']}/engineering")
    assert engineering.status_code == 200
    payload = engineering.json()
    assert any(item["document_id"] == "DOC-PID-001" for item in payload["documents"])
    assert any(item["valve_tag"] == "V-102" for item in payload["valves"])
    assert any(item["inspection_id"] == "INS-2026-014" for item in payload["inspections"])
    assert any(item["anomaly_id"] == "AN-2026-008" for item in payload["anomalies"])
    pid = client.post(f"/api/v1/projects/{project['id']}/pid/reconcile")
    assert pid.status_code == 200
    assert "EQ-PMP-010" in pid.json()["matched"]
    assert "EQ-PMP-999" in pid.json()["unmatched"]
    asset = next(
        item for item in client.get(f"/api/v1/projects/{project['id']}/assets").json()
        if item["asset_tag"] == "EQ-PMP-010" and item["name"] == "Demo seawater pump"
    )
    profile = client.get(f"/api/v1/assets/{asset['id']}/profile")
    assert profile.status_code == 200
    linked = profile.json()
    assert linked["documents"]
    assert linked["valves"]
    assert linked["inspections"]
    assert linked["anomalies"]


def test_coordinate_qa_and_missing_coordinate():
    client.post("/api/v1/demo/reset")
    projects = client.get("/api/v1/projects").json()
    project = next(item for item in projects if item["code"] == "NAOO-NADP-01")
    response = client.get(f"/api/v1/projects/{project['id']}/coordinates")
    assert response.status_code == 200
    payload = response.json()
    assert payload["coordinate_system"] == "Synthetic Local Grid DEMO-01"
    assert any("Missing coordinate" in record["qa_note"] for record in payload["records"])
    assert any("outside configured synthetic facility bounds" in record["qa_note"] for record in payload["records"])


def test_supported_dxf_entities_are_extracted():
    import ezdxf
    doc = ezdxf.new("R2010")
    modelspace = doc.modelspace()
    modelspace.add_line((0, 0), (10, 10), dxfattribs={"layer": "DEMO"})
    modelspace.add_lwpolyline([(0, 0), (5, 5), (10, 0)])
    modelspace.add_text("EQ-PMP-010", dxfattribs={"insert": (5, 6), "layer": "LABELS"})
    modelspace.add_circle((0, 0), 3)
    stream = __import__("io").StringIO()
    doc.write(stream)
    content = stream.getvalue().encode("ascii")
    client.post("/api/v1/demo/reset")
    projects = client.get("/api/v1/projects").json()
    project = next(item for item in projects if item["code"] == "NAOO-NADP-01")
    response = client.post(
        f"/api/v1/projects/{project['id']}/dxf/import",
        files={"file": ("synthetic.dxf", content, "application/dxf")},
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["line_count"] == 1
    assert payload["polyline_count"] == 1
    assert payload["text_count"] == 1
    assert payload["unsupported_count"] == 1
    batches = client.get(f"/api/v1/projects/{project['id']}/dxf").json()
    detail = client.get(f"/api/v1/projects/{project['id']}/dxf/{batches[0]['id']}")
    assert detail.status_code == 200
    assert any(entity["type"] == "LINE" for entity in detail.json()["entities"])
    assert any(entity["label"] == "EQ-PMP-010" for entity in detail.json()["entities"])
    duplicate = client.post(
        f"/api/v1/projects/{project['id']}/dxf/import",
        files={"file": ("synthetic-copy.dxf", content, "application/dxf")},
    )
    assert duplicate.status_code == 409


def test_synthetic_dxf_preview_is_read_only_and_available_without_import():
    client.post("/api/v1/demo/reset")
    project = next(
        item for item in client.get("/api/v1/projects").json()
        if item["code"] == "NAOO-NADP-01"
    )
    dxf_url = f"/api/v1/projects/{project['id']}/dxf"
    assert client.get(dxf_url).json() == []

    response = client.get(f"{dxf_url}/sample")
    assert response.status_code == 200
    preview = response.json()
    assert preview["id"] == "synthetic-demo-sample"
    assert preview["file_name"] == "naoo_demo_platform_layout.dxf"
    assert preview["line_count"] > 0
    assert preview["entities"]
    assert client.get(dxf_url).json() == []


def test_synthetic_cad_samples_import_and_preview():
    client.post("/api/v1/demo/reset")
    projects = client.get("/api/v1/projects").json()
    project = next(item for item in projects if item["code"] == "NAOO-NADP-01")

    pid_sample = client.get("/api/v1/samples/naoo_demo_seawater_pid.dxf")
    assert pid_sample.status_code == 200
    assert b"NAOO-NADP-PID-001" in pid_sample.content
    assert b"EQ-SEP-020" in pid_sample.content
    pid_import = client.post(
        f"/api/v1/projects/{project['id']}/dxf/import",
        files={"file": ("naoo_demo_seawater_pid.dxf", pid_sample.content, "application/dxf")},
    )
    assert pid_import.status_code == 200
    assert pid_import.json()["line_count"] > 0
    assert pid_import.json()["polyline_count"] > 0
    assert pid_import.json()["text_count"] > 0
    pid_detail = client.get(f"/api/v1/projects/{project['id']}/dxf/{pid_import.json()['batch_id']}")
    assert pid_detail.status_code == 200
    assert any(entity["label"] == "EQ-SEP-020" for entity in pid_detail.json()["entities"])
    customer = client.get("/api/v1/customers").json()[0]
    second_project = client.post(
        "/api/v1/projects",
        json={
            "customer_id": customer["id"],
            "name": "Second synthetic DXF project",
            "code": "NAOO-DXF-SECOND",
            "contracted_asset_limit": 10,
        },
    )
    assert second_project.status_code == 201
    cross_project_import = client.post(
        f"/api/v1/projects/{second_project.json()['id']}/dxf/import",
        files={"file": ("naoo_demo_seawater_pid.dxf", pid_sample.content, "application/dxf")},
    )
    assert cross_project_import.status_code == 200

    sample_dxf = client.get("/api/v1/samples/naoo_demo_platform_layout.dxf")
    assert sample_dxf.status_code == 200
    imported = client.post(
        f"/api/v1/projects/{project['id']}/dxf/import",
        files={"file": ("naoo_demo_platform_layout.dxf", sample_dxf.content, "application/dxf")},
    )
    assert imported.status_code == 200
    assert imported.json()["line_count"] > 0
    assert imported.json()["polyline_count"] > 0
    assert imported.json()["text_count"] > 0
    detail = client.get(f"/api/v1/projects/{project['id']}/dxf/{imported.json()['batch_id']}")
    assert detail.status_code == 200
    assert any(entity["label"] == "EQ-PMP-010" for entity in detail.json()["entities"])
    separator_label = next(entity for entity in detail.json()["entities"] if entity["label"] == "EQ-SEP-020")
    linked_label = client.post(
        f"/api/v1/projects/{project['id']}/dxf/{imported.json()['batch_id']}/entities/{separator_label['handle']}/map",
        json={"asset_tag": "EQ-SEP-020", "reviewer": "Demo Drawing Reviewer"},
    )
    assert linked_label.status_code == 200
    refreshed_drawing = client.get(f"/api/v1/projects/{project['id']}/dxf/{imported.json()['batch_id']}")
    linked = next(entity for entity in refreshed_drawing.json()["entities"] if entity["handle"] == separator_label["handle"])
    assert linked["asset_tag"] == "EQ-SEP-020"
    assert linked["review_status"] == "Mapped"

    survey_csv = b"asset_tag,latitude,longitude\nEQ-SEP-020,-10.2,-25.5\n"
    preview = client.post(
        f"/api/v1/projects/{project['id']}/coordinates/import",
        data={"coordinate_system": "EPSG:4326"},
        files={"file": ("survey.csv", survey_csv, "text/csv")},
    )
    assert preview.status_code == 200
    assert preview.json()["status"] == "Preview"
    assert preview.json()["accepted_count"] == 1
    committed = client.post(
        f"/api/v1/projects/{project['id']}/coordinates/import?commit=true",
        data={"coordinate_system": "EPSG:4326"},
        files={"file": ("survey.csv", survey_csv, "text/csv")},
    )
    assert committed.status_code == 200
    assert committed.json()["imported_count"] == 1
    coordinate_review = client.post(f"/api/v1/projects/{project['id']}/coordinates/review")
    assert coordinate_review.status_code == 200
    assert coordinate_review.json()["accepted_records"] == 1
    assert coordinate_review.json()["rejected_records"] >= 1
    blocked = client.post(
        f"/api/v1/projects/{project['id']}/coordinates/import?commit=true",
        data={"coordinate_system": "EPSG:4326"},
        files={"file": ("bad-survey.csv", b"asset_tag,latitude,longitude\nUNKNOWN-1,1,2\n", "text/csv")},
    )
    assert blocked.status_code == 200
    assert blocked.json()["status"] == "Blocked"
    assert blocked.json()["imported_count"] == 0

    placement = client.put(
        f"/api/v1/projects/{project['id']}/model/placement",
        json={
            "coordinate_system": "EPSG:4326",
            "survey_origin_latitude": -10.2,
            "survey_origin_longitude": -25.5,
            "model_origin_x": 1,
            "model_origin_y": 2,
            "model_origin_z": 3,
            "rotation_degrees": 0,
            "meters_per_model_unit": 1,
        },
    )
    assert placement.status_code == 200
    summary = client.get(f"/api/v1/projects/{project['id']}/model").json()
    placed = next(item for item in summary["positioned_assets"] if item["asset_tag"] == "EQ-SEP-020")
    assert placed["model_position"] == [1, 2, 3]

    sample_model = client.get(f"/api/v1/projects/{project['id']}/model/file")
    assert sample_model.status_code == 200
    assert sample_model.headers["content-type"] == "model/gltf-binary"
    assert sample_model.content.startswith(b"glTF")

    rejected = client.post(
        f"/api/v1/projects/{project['id']}/model/upload",
        files={"file": ("invalid.glb", b"not a GLB", "model/gltf-binary")},
    )
    assert rejected.status_code == 422

    external_gltf = client.post(
        f"/api/v1/projects/{project['id']}/model/upload",
        files={
            "file": (
                "external.gltf",
                b'{"asset":{"version":"2.0"},"buffers":[{"uri":"external.bin","byteLength":4}]}',
                "model/gltf+json",
            )
        },
    )
    assert external_gltf.status_code == 422
    assert "data URIs" in external_gltf.json()["detail"]

    uploaded = client.post(
        f"/api/v1/projects/{project['id']}/model/upload",
        files={"file": ("uploaded.glb", sample_model.content, "model/gltf-binary")},
    )
    assert uploaded.status_code == 200
    assert uploaded.json()["component_count"] == 49
    assert uploaded.json()["matched_count"] == 1
    served = client.get(f"/api/v1/projects/{project['id']}/model/file")
    assert served.status_code == 200
    assert served.content == sample_model.content
    model_summary = client.get(f"/api/v1/projects/{project['id']}/model").json()
    component_tags = {item["component_tag"] for item in model_summary["components"]}
    assert len(component_tags) == 50
    assert "EQ-PMP-999" in component_tags
    pump_component = next(
        item for item in model_summary["components"] if item["component_tag"] == "EQ-PMP-010"
    )
    duplicate_mapping = client.post(
        f"/api/v1/model/components/{pump_component['id']}/map",
        json={"asset_tag": "EQ-PMP-010", "reviewer": "Demo Specialist"},
    )
    assert duplicate_mapping.status_code == 409
    separator_component = next(
        item for item in model_summary["components"] if item["component_tag"] == "EQ-SEP-020"
    )
    updated_component = client.patch(
        f"/api/v1/model/components/{separator_component['id']}",
        json={"component_tag": "EQ-SEP-020", "component_name": "Separator vessel", "qa_status": "Accepted"},
    )
    assert updated_component.status_code == 200
    reuploaded = client.post(
        f"/api/v1/projects/{project['id']}/model/upload",
        files={"file": ("reuploaded.glb", sample_model.content, "model/gltf-binary")},
    )
    assert reuploaded.status_code == 200
    refreshed_components = client.get(f"/api/v1/projects/{project['id']}/model").json()["components"]
    preserved_separator = next(
        item for item in refreshed_components if item["id"] == separator_component["id"]
    )
    assert preserved_separator["asset_id"] == separator_component["asset_id"]
    assert preserved_separator["qa_status"] == "Accepted"
    tasks = model_summary["tasks"]
    assert {item["task_type"] for item in tasks} >= {"Scope", "Modelling", "QA"}
    task_update = client.patch(
        f"/api/v1/model/tasks/{tasks[0]['id']}",
        json={
            "assigned_to": "Named Specialist",
            "role": "3D Specialist",
            "due_date": None,
            "status": "In Review",
            "scope": tasks[0]["scope"],
            "acceptance_criteria": tasks[0]["acceptance_criteria"],
            "review_notes": "Coordinate alignment checked; one tag correction remains.",
        },
    )
    assert task_update.status_code == 200
    task_create = client.post(
        f"/api/v1/projects/{project['id']}/model/tasks",
        json={
            "task_type": "QA",
            "title": "Check delivery package",
            "assigned_to": "Model QA",
            "role": "3D Specialist",
            "scope": "Inspect the final model export.",
            "acceptance_criteria": "All accepted nodes are included.",
        },
    )
    assert task_create.status_code == 201


def test_lightweight_model_summary_mapping_and_review():
    client.post("/api/v1/demo/reset")
    projects = client.get("/api/v1/projects").json()
    project = next(item for item in projects if item["code"] == "NAOO-NADP-01")
    model = client.get(f"/api/v1/projects/{project['id']}/model")
    assert model.status_code == 200
    payload = model.json()
    assert payload["model"]["format"] == "GLB"
    unmatched = next(
        item for item in payload["components"]
        if item["component_tag"] == "EQ-PMP-999"
    )
    mapped = client.post(
        f"/api/v1/model/components/{unmatched['id']}/map",
        json={"asset_tag": "EQ-SEP-020", "reviewer": "Demo 3D Specialist"},
    )
    assert mapped.status_code == 200
    unmapped = next(
        item for item in payload["components"]
        if item["mapping_status"] == "Unmatched"
    )
    unmap = client.post(f"/api/v1/model/components/{unmapped['id']}/unmap")
    assert unmap.status_code == 200
    review = client.post(f"/api/v1/model/{payload['model']['id']}/review")
    assert review.status_code == 200
    assert review.json()["specialist_status"] == "Reviewed"


def test_management_review_change_control_and_readiness():
    client.post("/api/v1/demo/reset")
    projects = client.get("/api/v1/projects").json()
    project = next(item for item in projects if item["code"] == "NAOO-NADP-01")
    summary = client.get(f"/api/v1/projects/{project['id']}/management")
    assert summary.status_code == 200
    payload = summary.json()
    assert payload["readiness"] == "Not ready"
    assert payload["blocking_items"] == 5
    review = payload["reviews"][0]
    decision = client.post(
        f"/api/v1/review-packages/{review['id']}/decision",
        json={
            "reviewer": "Demo Customer Reviewer",
            "decision": "Rejected",
            "comments": "Correct duplicate tag before approval.",
        },
    )
    assert decision.status_code == 200
    change = payload["changes"][0]
    approved = client.post(
        f"/api/v1/change-requests/{change['request_id']}/decision",
        json={
            "decision": "Approved",
            "decision_owner": "Demo Project Manager",
            "decision_note": "Approved synthetic scope increase; target go-live baseline preserved.",
        },
    )
    assert approved.status_code == 200
    updated_project = client.get("/api/v1/projects").json()
    updated = next(item for item in updated_project if item["code"] == "NAOO-NADP-01")
    assert updated["contracted_asset_limit"] == 290


def test_support_triage_knowledge_and_safe_summary():
    client.post("/api/v1/demo/reset")
    projects = client.get("/api/v1/projects").json()
    project = next(item for item in projects if item["code"] == "NAOO-NADP-01")
    knowledge = client.get(f"/api/v1/projects/{project['id']}/knowledge")
    assert knowledge.status_code == 200
    payload = knowledge.json()
    assert payload["support"][0]["request_id"] == "SUP-2026-001"
    assert len(payload["sops"]) == 4
    assert payload["training"][0]["completion_status"] == "Scheduled"
    assert payload["mentoring"][0]["status"] == "In Review"
    updated = client.post(
        "/api/v1/support/SUP-2026-001/update",
        json={
            "status": "Resolved",
            "classification": "Data Correction",
            "assigned_owner": "Demo Support Engineer",
            "root_cause": "Synthetic source identifier mismatch.",
            "resolution": "Corrected and retained source trace.",
        },
    )
    assert updated.status_code == 200
    assert updated.json()["classification"] == "Data Correction"
    draft = client.post(f"/api/v1/projects/{project['id']}/ai/draft-summary")
    assert draft.status_code == 200
    assert draft.json()["external_ai_used"] is False
    assert draft.json()["label"].startswith("Draft suggestion")


def test_project_reports_and_audit_are_available():
    client.post("/api/v1/demo/reset")
    projects = client.get("/api/v1/projects").json()
    project = next(item for item in projects if item["code"] == "NAOO-NADP-01")
    summary = client.get(f"/api/v1/projects/{project['id']}/reports/project-summary.csv")
    assert summary.status_code == 200
    assert "DEMO / SYNTHETIC DATA" in summary.text
    assert "North Atlantic Offshore Operations" in summary.text
    quality = client.get(f"/api/v1/projects/{project['id']}/reports/quality.csv")
    assert quality.status_code == 200
    assets = client.get(f"/api/v1/projects/{project['id']}/reports/assets.xlsx")
    assert assets.status_code == 200
    assert assets.headers["content-type"].startswith("application/vnd.openxmlformats")
    audit = client.get(f"/api/v1/projects/{project['id']}/audit")
    assert audit.status_code == 200
    assert audit.json()[0]["action"] == "Seed reset"
