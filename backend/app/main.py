from datetime import date, datetime, timedelta, timezone
from hashlib import sha256
import csv
import io
import json
import math
import struct
from pathlib import Path
from urllib.parse import quote
from uuid import uuid4

from fastapi import Depends, FastAPI, HTTPException, UploadFile, File, Form, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select, text
from sqlalchemy.orm import Session

from app.core.config import settings
from app.auth import AUTH_COOKIE_NAME, get_authenticated_user, router as auth_router
from app.db.session import Base, engine, get_db, SessionLocal
from app.models.auth import AuthSession, AuthUser
from app.models.project import (
    Customer,
    Project,
    Facility,
    ScopeBaseline,
    ImplementationModule,
    Milestone,
    DataRequest,
)
from app.models.asset import Structure, Asset
from app.models.intake import SourcePackage, StoredFile, ImportBatch, ImportRow
from app.models.quality import QualityRule, QualityIssue, QualityIssueHistory, IdentifierMapping
from app.models.engineering import Document, DrawingTag, Valve, Inspection, WorkPack, Anomaly, Risk, Media
from app.models.location import CoordinateRecord, DxfExtractionBatch, DxfEntity, ModelPlacement
from app.models.model3d import Model3D, ModelComponent, ModelQA, ModelTask
from app.models.management import ModuleAcceptance, Workshop, WorkshopAction, ReviewPackage, ChangeRequest, GoLiveItem
from app.models.knowledge import SupportRequest, SupportHistory, SOP, TrainingSession, MentoringTask, LessonLearned, ProductFeedback
from app.models.audit import AuditEvent


app = FastAPI(title="OFI-AIP API", version="0.1.0")
APP_ROOT = Path(__file__).resolve().parents[1]
PROJECT_ROOT = APP_ROOT.parent if (APP_ROOT.parent / "sample-data").is_dir() else APP_ROOT
SYNTHETIC_SAMPLE_NAME = "naoo_demo_platform.glb"
SYNTHETIC_SAMPLE_PATH = PROJECT_ROOT / "sample-data" / "model" / SYNTHETIC_SAMPLE_NAME
SYNTHETIC_DXF_SAMPLE_NAME = "naoo_demo_platform_layout.dxf"
SYNTHETIC_DXF_SAMPLE_PATH = PROJECT_ROOT / "sample-data" / "engineering" / SYNTHETIC_DXF_SAMPLE_NAME
DXF_LIMITATIONS = "Limited extraction supports LINE, POLYLINE/LWPOLYLINE and TEXT/MTEXT only."
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(auth_router)


@app.middleware("http")
async def require_authenticated_session(request: Request, call_next):
    if settings.app_env.lower() == "test" or request.method == "OPTIONS":
        return await call_next(request)
    path = request.url.path
    public_paths = {
        "/api/v1/health",
        "/api/v1/auth/login",
        "/api/v1/auth/session",
        "/api/v1/auth/logout",
    }
    if not path.startswith("/api/v1/") or path in public_paths:
        return await call_next(request)
    user = get_authenticated_user(request.cookies.get(AUTH_COOKIE_NAME))
    if not user:
        if settings.public_demo_read_only and request.method in {"GET", "HEAD"}:
            return await call_next(request)
        return JSONResponse(status_code=401, content={"detail": "Not authenticated."})
    if (
        user.role == "read_only"
        and request.method in {"POST", "PUT", "PATCH", "DELETE"}
        and path != "/api/v1/imports/csv-preview"
    ):
        return JSONResponse(status_code=403, content={"detail": "This account has read-only access."})
    request.state.auth_user = user
    return await call_next(request)


def model_document_from_bytes(file_name: str, content: bytes) -> dict:
    if file_name.lower().endswith(".glb"):
        if len(content) < 20:
            raise HTTPException(status_code=422, detail="The uploaded file is not a valid GLB 2.0 model")
        magic, version, declared_length = struct.unpack_from("<4sII", content)
        json_length, json_type = struct.unpack_from("<I4s", content, 12)
        if (
            magic != b"glTF"
            or version != 2
            or declared_length != len(content)
            or json_type != b"JSON"
            or 20 + json_length > len(content)
        ):
            raise HTTPException(status_code=422, detail="The uploaded file is not a valid GLB 2.0 model")
        try:
            json_content = content[20:20 + json_length].decode("utf-8").rstrip(" \0")
        except UnicodeDecodeError as exc:
            raise HTTPException(status_code=422, detail="The uploaded GLB JSON chunk is not valid UTF-8") from exc
    else:
        try:
            json_content = content.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise HTTPException(status_code=422, detail="The uploaded file is not valid UTF-8 glTF JSON") from exc
    try:
        document = json.loads(json_content)
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=422, detail="The uploaded model does not contain valid glTF JSON") from exc
    asset = document.get("asset") if isinstance(document, dict) else None
    if not isinstance(asset, dict) or asset.get("version") != "2.0":
        raise HTTPException(status_code=422, detail="Only glTF 2.0 models are supported")
    if file_name.lower().endswith(".gltf"):
        resources = []
        for key in ("buffers", "images"):
            entries = document.get(key, [])
            if not isinstance(entries, list):
                raise HTTPException(status_code=422, detail=f"glTF {key} must be a list")
            resources.extend(entries)
        if any(
            isinstance(resource, dict)
            and resource.get("uri")
            and not resource["uri"].startswith("data:")
            for resource in resources
        ):
            raise HTTPException(
                status_code=422,
                detail="glTF preview requires buffers and images to be embedded as data URIs; use GLB for external resources",
            )
    if not isinstance(document.get("nodes"), list):
        raise HTTPException(status_code=422, detail="The glTF document does not contain a node breakdown")
    return document


def model_node_components(document: dict) -> list[tuple[str, str]]:
    components = []
    seen: set[str] = set()
    for index, node in enumerate(document["nodes"]):
        if not isinstance(node, dict) or "mesh" not in node:
            continue
        name = str(node.get("name") or f"MODEL-COMP-{index + 1:04d}").strip()
        if not name:
            name = f"MODEL-COMP-{index + 1:04d}"
        component_tag = name[:100]
        if component_tag in seen:
            component_tag = f"{component_tag[:88]}-{index + 1:04d}"
        seen.add(component_tag)
        components.append((component_tag, name[:200]))
        if len(components) >= 5000:
            break
    if not components:
        raise HTTPException(status_code=422, detail="The model contains no named or mesh-backed components to break down")
    return components


def seed_demo_data(db: Session) -> None:
    existing = db.scalar(select(Project).where(Project.code == "NAOO-NADP-01"))
    if existing:
        if not db.scalar(select(DataRequest.id).where(DataRequest.project_id == existing.id).limit(1)):
            existing.start_date = date.today() - timedelta(days=30)
            existing.target_go_live = date.today() + timedelta(days=210)
            for milestone in db.scalars(select(Milestone).where(Milestone.project_id == existing.id)).all():
                if milestone.name == "Data intake complete":
                    milestone.target_date = date.today() + timedelta(days=30)
                elif milestone.name == "Customer review":
                    milestone.target_date = date.today() + timedelta(days=90)
                elif milestone.name == "Go-live":
                    milestone.target_date = date.today() + timedelta(days=210)
            seed_data_requests(db, existing.id)
        model = db.scalar(select(Model3D).where(Model3D.project_id == existing.id))
        if model:
            components = db.scalars(select(ModelComponent).where(ModelComponent.model_id == model.id)).all()
            existing_tags = {component.component_tag for component in components}
            if SYNTHETIC_SAMPLE_PATH.is_file():
                document = model_document_from_bytes(SYNTHETIC_SAMPLE_NAME, SYNTHETIC_SAMPLE_PATH.read_bytes())
                for component_tag, component_name in model_node_components(document):
                    if component_tag not in existing_tags:
                        db.add(ModelComponent(
                            project_id=existing.id,
                            model_id=model.id,
                            component_tag=component_tag,
                            component_name=component_name,
                            mapping_status="Unmatched",
                            qa_status="Open",
                        ))
                        existing_tags.add(component_tag)
            if not db.scalar(select(ModelPlacement.id).where(ModelPlacement.project_id == existing.id)):
                db.add(ModelPlacement(
                    project_id=existing.id,
                    coordinate_system="Synthetic Local Grid DEMO-01",
                    survey_origin_latitude=-10.123,
                    survey_origin_longitude=-25.456,
                    model_origin_x=-2.8,
                    model_origin_y=10.55,
                    model_origin_z=1.7,
                    rotation_degrees=0,
                    meters_per_model_unit=1,
                ))
            if not db.scalar(select(ModelTask.id).where(ModelTask.model_id == model.id).limit(1)):
                db.add_all([
                    ModelTask(
                        project_id=existing.id,
                        model_id=model.id,
                        task_type="Scope",
                        title="Scope 3D model breakdown and specialist effort",
                        assigned_to="Demo 3D Specialist",
                        role="3D Specialist",
                        status="Not Started",
                        scope="Confirm source model, discipline coverage, required asset detail, model naming and delivery constraints with the implementation lead.",
                        acceptance_criteria="Approved component breakdown, naming/tagging rules, delivery format, effort estimate and review milestones are recorded.",
                    ),
                    ModelTask(
                        project_id=existing.id,
                        model_id=model.id,
                        task_type="Modelling",
                        title="Prepare tagged model package",
                        assigned_to="Demo Freelance Modeller",
                        role="Freelance Modeller",
                        status="Not Started",
                        scope="Break down model objects into maintainable equipment/structure components and apply agreed asset tags.",
                        acceptance_criteria="Deliverable opens, agreed components are separately selectable, tags are present, and export format matches the brief.",
                    ),
                    ModelTask(
                        project_id=existing.id,
                        model_id=model.id,
                        task_type="QA",
                        title="Review model geometry, tags and placement",
                        assigned_to="Demo 3D Specialist",
                        role="3D Specialist",
                        status="Not Started",
                        scope="Review model completeness, naming, component-to-register mapping, coordinate alignment and known limitations.",
                        acceptance_criteria="Review notes, rejected items, corrective actions and acceptance decision are recorded.",
                    ),
                ])
        db.commit()
        return
    customer = Customer(
        name="North Atlantic Offshore Operations",
        display_name="North Atlantic Offshore Operations (NAOO)",
        is_synthetic=True,
    )
    db.add(customer)
    db.flush()
    project = Project(
        customer_id=customer.id,
        name="NADP-01 Asset Intelligence Implementation",
        code="NAOO-NADP-01",
        status="In Implementation",
        phase="Phase 2 - Project and Scope",
        project_manager="Demo Project Manager",
        implementation_lead="Demo Implementation Engineer",
        start_date=date.today() - timedelta(days=30),
        target_go_live=date.today() + timedelta(days=210),
        contracted_asset_limit=250,
    )
    db.add(project)
    db.flush()
    db.add(ScopeBaseline(
        project_id=project.id,
        contracted_asset_limit=250,
        status="Baseline",
        scope_notes="Eight contracted modules; synthetic asset implementation limited to 250 assets.",
        exclusions="Real offshore operations, proprietary integrations, professional CAD authoring.",
    ))
    facility = Facility(
        project_id=project.id,
        name="North Atlantic Demonstration Platform",
        code="NADP-01",
        description="Fictional and synthetic offshore demonstration facility.",
    )
    db.add(facility)
    db.flush()
    structures = [
        ("Main Platform", "MAIN", 120),
        ("Wellhead Structure", "WELL", 55),
        ("Utilities Structure", "UTIL", 45),
        ("Subsea Tie-in Area", "SUBSEA", 30),
    ]
    for name, code, count in structures:
        db.add(Structure(
            facility_id=facility.id,
            name=name,
            code=f"{code}-01",
            estimated_asset_count=count,
            count_status="Customer-approved",
        ))
    db.flush()
    module_names = [
        ("Asset Foundation / Hierarchy", "Import, validate and review the synthetic asset hierarchy."),
        ("Documents and Drawings", "Track documents and P&ID reconciliation."),
        ("Valves", "Reconcile valve records and associated assets."),
        ("Inspections and Work Packs", "Link inspections and work packs."),
        ("Anomalies and Risk", "Track defects and synthetic risk."),
        ("2D Map", "Review synthetic coordinate data."),
        ("3D Model Integration", "Link prepared model components to assets."),
        ("Customer Review and Go-live", "Complete reviews and readiness."),
    ]
    for name, description in module_names:
        module = ImplementationModule(
            project_id=project.id,
            name=name,
            description=description,
            contracted_status="In Scope",
            status="Not Started",
        )
        db.add(module)
        db.flush()
        db.add(ModuleAcceptance(
            project_id=project.id,
            module_id=module.id,
            criterion=f"{name}: required evidence is recorded",
            evidence="",
            status="Not Met",
        ))
    db.add(Milestone(project_id=project.id, name="Kickoff completed", status="Complete"))
    db.add(Milestone(project_id=project.id, name="Data intake complete", target_date=date.today() + timedelta(days=30), status="In Progress"))
    db.add(Milestone(project_id=project.id, name="Customer review", target_date=date.today() + timedelta(days=90), status="Not Started"))
    db.add(Milestone(project_id=project.id, name="Go-live", target_date=date.today() + timedelta(days=210), status="Not Started"))
    seed_data_requests(db, project.id)
    main_structure = db.scalar(select(Structure).where(Structure.facility_id == facility.id, Structure.code == "MAIN-01"))
    if main_structure:
        db.flush()
        db.add(Asset(
            project_id=project.id,
            structure_id=main_structure.id,
            asset_tag="EQ-PMP-010",
            name="Demo seawater pump",
            hierarchy_level="Equipment",
            asset_class="Pump",
            sap_id="SAP-PMP-010",
            status="Draft",
            source_package="asset_register_v1.csv",
            source_row="2",
        ))
        db.add(Asset(
            project_id=project.id,
            structure_id=main_structure.id,
            asset_tag="EQ-PMP-010",
            name="Duplicate demo pump",
            hierarchy_level="Equipment",
            asset_class="Pump",
            sap_id=None,
            status="Draft",
            source_package="sap_equipment_v1.xlsx",
            source_row="6",
        ))
        db.add(Asset(
            project_id=project.id,
            structure_id=main_structure.id,
            asset_tag="EQ-SEP-020",
            name="Demo separator",
            hierarchy_level="Equipment",
            asset_class="Separator",
            sap_id="SAP-SEP-020",
            status="Draft",
            source_package="asset_register_v1.csv",
            source_row="3",
        ))
        db.flush()
        pump = db.scalar(select(Asset).where(Asset.project_id == project.id, Asset.asset_tag == "EQ-PMP-010", Asset.sap_id != None).order_by(Asset.asset_tag))
        separator = db.scalar(select(Asset).where(Asset.project_id == project.id, Asset.asset_tag == "EQ-SEP-020"))
        if pump:
            pid = Document(project_id=project.id, document_id="DOC-PID-001", title="NADP-01 Synthetic P&ID", document_type="P&ID", revision="A", status="For Review", asset_id=pump.id)
            db.add(pid)
            db.flush()
            db.add(DrawingTag(project_id=project.id, document_id=pid.id, tag="EQ-PMP-010", asset_id=pump.id))
            db.add(DrawingTag(project_id=project.id, document_id=pid.id, tag="EQ-PMP-999", asset_id=None))
            db.add(Valve(project_id=project.id, valve_tag="V-102", valve_type="Gate", asset_id=pump.id, source_register="valve_register_v1.csv", status="Unvalidated"))
            db.add(Inspection(project_id=project.id, inspection_id="INS-2026-014", asset_id=pump.id, inspection_type="Visual", inspection_date=date(2026, 2, 14), status="Recorded", finding_summary="Synthetic surface condition review recorded."))
            db.add(WorkPack(project_id=project.id, work_pack_id="WP-2026-003", title="Pump inspection work pack", planned_date=date(2026, 3, 5), status="Incomplete", owner="Demo Inspection Engineer"))
            db.add(Anomaly(project_id=project.id, anomaly_id="AN-2026-008", asset_id=pump.id, category="Corrosion", severity="Medium", description="Synthetic coating deterioration observation.", status="Open"))
            db.add(Risk(project_id=project.id, risk_id="RISK-2026-001", asset_id=pump.id, description="Synthetic monitoring gap for a demonstration pump.", likelihood="Medium", consequence="Moderate", mitigation="Review inspection evidence and assign follow-up.", owner="Demo Project Manager", status="Open"))
            db.add(Media(project_id=project.id, media_id="MED-2026-001", asset_id=pump.id, media_type="Photograph", file_name="demo-pump-synthetic.jpg", notes="Synthetic demonstration media reference."))
        if separator:
            db.add(Anomaly(project_id=project.id, anomaly_id="AN-2026-009", asset_id=separator.id, category="Instrument", severity="Low", description="Synthetic gauge verification item.", status="Open"))
        if pump:
            pump.latitude = -10.123
            pump.longitude = -25.456
            db.add(CoordinateRecord(project_id=project.id, asset_id=pump.id, asset_tag=pump.asset_tag, latitude=-10.123, longitude=-25.456, coordinate_system="Synthetic Local Grid DEMO-01", source_package="survey_synthetic_v1.csv", source_row="2", status="Reviewed", qa_note="Synthetic survey point reviewed for the demonstration model placement."))
        if separator:
            separator.latitude = None
            separator.longitude = None
            db.add(CoordinateRecord(project_id=project.id, asset_id=separator.id, asset_tag=separator.asset_tag, latitude=None, longitude=None, coordinate_system="Synthetic Local Grid DEMO-01", source_package="survey_synthetic_v1.csv", source_row="3", status="Exception"))
        db.add(CoordinateRecord(project_id=project.id, asset_id=None, asset_tag="EQ-VALVE-999", latitude=45.123, longitude=80.456, coordinate_system="Synthetic Local Grid DEMO-01", source_package="survey_synthetic_v1.csv", source_row="4", status="Exception"))
        model = Model3D(
            project_id=project.id,
            name="NAOO Synthetic Platform",
            file_name=SYNTHETIC_SAMPLE_NAME,
            format="GLB",
            status="Synthetic Sample Ready",
            customer_review_status="Pending",
            specialist_status="Handoff Required",
        )
        db.add(model)
        db.flush()
        if pump:
            db.add(ModelPlacement(
                project_id=project.id,
                coordinate_system="Synthetic Local Grid DEMO-01",
                survey_origin_latitude=-10.123,
                survey_origin_longitude=-25.456,
                model_origin_x=-2.8,
                model_origin_y=10.55,
                model_origin_z=1.7,
                rotation_degrees=0,
                meters_per_model_unit=1,
            ))
        if SYNTHETIC_SAMPLE_PATH.is_file():
            document = model_document_from_bytes(SYNTHETIC_SAMPLE_NAME, SYNTHETIC_SAMPLE_PATH.read_bytes())
            for component_tag, component_name in model_node_components(document):
                db.add(ModelComponent(
                    project_id=project.id,
                    model_id=model.id,
                    component_tag=component_tag,
                    component_name=component_name,
                    mapping_status="Unmatched",
                    qa_status="Open",
                ))
        db.add(ModelComponent(
            project_id=project.id,
            model_id=model.id,
            asset_id=None,
            component_tag="EQ-PMP-999",
            component_name="Synthetic unmatched model component",
            mapping_status="Unmatched",
            qa_status="Open",
        ))
        db.add_all([
            ModelTask(
                project_id=project.id,
                model_id=model.id,
                task_type="Scope",
                title="Scope 3D model breakdown and specialist effort",
                assigned_to="Demo 3D Specialist",
                role="3D Specialist",
                status="Not Started",
                scope="Confirm source model, discipline coverage, required asset detail, model naming and delivery constraints with the implementation lead.",
                acceptance_criteria="Approved component breakdown, naming/tagging rules, delivery format, effort estimate and review milestones are recorded.",
            ),
            ModelTask(
                project_id=project.id,
                model_id=model.id,
                task_type="Modelling",
                title="Prepare tagged model package",
                assigned_to="Demo Freelance Modeller",
                role="Freelance Modeller",
                status="Not Started",
                scope="Break down model objects into maintainable equipment/structure components and apply agreed asset tags.",
                acceptance_criteria="Deliverable opens, agreed components are separately selectable, tags are present, and export format matches the brief.",
            ),
            ModelTask(
                project_id=project.id,
                model_id=model.id,
                task_type="QA",
                title="Review model geometry, tags and placement",
                assigned_to="Demo 3D Specialist",
                role="3D Specialist",
                status="Not Started",
                scope="Review model completeness, naming, component-to-register mapping, coordinate alignment and known limitations.",
                acceptance_criteria="Review notes, rejected items, corrective actions and acceptance decision are recorded.",
            ),
        ])
        db.add(ModelQA(
            project_id=project.id,
            model_id=model.id,
            owner="Demo 3D Specialist",
            status="Handoff",
            review_result="Draft specialist review: verify component tag mapping and placement metadata.",
        ))
        workshop = Workshop(
            project_id=project.id,
            title="Data reconciliation technical workshop",
            workshop_type="Technical",
            workshop_date=date(2026, 4, 8),
            participants="Synthetic NAOO data owner; Demo implementation team",
            agenda="Review hierarchy, P&ID tags, coordinate exceptions.",
            decisions="Correct the duplicate pump tag and confirm survey coordinate system.",
            status="Complete",
        )
        db.add(workshop)
        db.flush()
        db.add(WorkshopAction(
            project_id=project.id,
            workshop_id=workshop.id,
            description="Confirm authoritative pump asset identity.",
            owner="Demo Implementation Engineer",
            due_date=date(2026, 4, 15),
            status="Open",
        ))
        db.add(ReviewPackage(
            project_id=project.id,
            title="NADP-01 hierarchy and key asset data review",
            scope="Synthetic asset hierarchy and key pump/separator records.",
            evidence_links="Quality audit; reconciliation report",
            outstanding_exceptions="Duplicate pump tag; missing separator coordinates",
            reviewer="Demo Customer Reviewer",
            decision="Pending",
            comments="One correction is required before approval.",
        ))
        db.add(ChangeRequest(
            project_id=project.id,
            request_id="CR-2026-001",
            description="Add 40 synthetic assets and an additional GIS package.",
            reason="Customer identifies additional utilities equipment after kickoff.",
            related_module="Asset Foundation / Hierarchy",
            asset_limit_impact=40,
            schedule_impact_days=15,
            scope_assessment="Out of Scope",
            decision="Submitted",
            decision_owner="Demo Project Manager",
            decision_note="Baseline impact calculated; decision required before acceptance.",
        ))
        for criterion, owner in [
            ("Contracted scope confirmed", "Demo Project Manager"),
            ("Hierarchy reviewed", "Demo Implementation Engineer"),
            ("Critical quality findings resolved or accepted", "Demo Implementation Engineer"),
            ("Required customer sign-off recorded", "Demo Customer Reviewer"),
            ("Training and support handover planned", "Demo Support Engineer"),
        ]:
            db.add(GoLiveItem(
                project_id=project.id,
                criterion=criterion,
                owner=owner,
                status="Not Started",
                evidence="",
                waiver="",
            ))
    db.add(SupportRequest(
        project_id=project.id,
        request_id="SUP-2026-001",
        customer_contact="Synthetic NAOO Support Contact",
        category="Data Update",
        description="Pump SAP identifier must be corrected after source reconciliation.",
        reproduction_steps="Open EQ-PMP-010; compare asset SAP ID with synthetic SAP export.",
        expected_result="The corrected SAP identifier is shown and traced.",
        actual_result="The demo register showed the old synthetic identifier.",
        severity="Medium",
        classification="Triage",
        assigned_owner="Demo Support Engineer",
        status="New",
    ))
    for sop_id, title, module_name in [
        ("SOP-INTAKE-001", "Customer data intake", "Data intake"),
        ("SOP-QA-001", "Data quality issue handling", "Data audit"),
        ("SOP-SIGNOFF-001", "Customer review and sign-off", "Go-live"),
        ("SOP-SUPPORT-001", "Post-go-live issue triage", "Support"),
    ]:
        db.add(SOP(
            project_id=project.id,
            sop_id=sop_id,
            title=title,
            purpose=f"Synthetic procedure for {title.lower()}.",
            applicable_module=module_name,
            owner="Demo Implementation Lead",
            version="1.0",
            status="Approved",
            steps="1. Verify scope\n2. Record evidence\n3. Review exceptions\n4. Obtain explicit approval",
            quality_checks="Preserve original source values and audit history.",
        ))
    db.add(TrainingSession(
        project_id=project.id,
        title="Asset hierarchy and customer sign-off",
        audience="Synthetic NAOO reviewers",
        trainer="Demo Implementation Engineer",
        training_date=date(2026, 5, 20),
        completion_status="Scheduled",
    ))
    db.add(MentoringTask(
        project_id=project.id,
        title="Review an imported asset register",
        description="Compare source rows with normalized asset records and document one finding.",
        assigned_trainee="Synthetic Co-op Trainee",
        reviewer="Demo Implementation Engineer",
        due_date=date(2026, 4, 20),
        status="In Review",
    ))
    db.add(LessonLearned(
        project_id=project.id,
        title="Capture identifier exceptions early",
        what_happened="A synthetic duplicate asset tag was found during reconciliation.",
        root_cause="Source identifiers were imported before customer ownership was confirmed.",
        impact="Added review effort and delayed hierarchy approval.",
        recommendation="Run duplicate and SAP checks at package receipt.",
        owner="Demo Implementation Lead",
        status="Approved",
    ))
    db.add(ProductFeedback(
        project_id=project.id,
        feedback_id="PF-2026-001",
        source="Implementation",
        related_module="Data audit",
        observation="Users need a direct view of source row and normalized value when resolving findings.",
        user_impact="Review teams spend extra time locating evidence.",
        proposed_improvement="Add side-by-side source and normalized evidence in issue detail.",
        priority="High",
        status="New",
    ))
    db.add(AuditEvent(
        project_id=project.id,
        actor="System process",
        action="Seed reset",
        entity_type="Demo scenario",
        entity_id="NAOO-NADP-01",
        before_summary="No synthetic scenario state",
        after_summary="Initial replayable synthetic scenario restored",
        comment="Synthetic demo data reset; no real customer data used.",
    ))
    db.commit()


def seed_data_requests(db: Session, project_id: str) -> None:
    packages = [
        ("Asset/tag register", "Asset Register", "Received", 1),
        ("SAP equipment export", "Identifier Export", "Received", 5),
        ("Valve register", "Valve Register", "Under Review", 15),
        ("P&ID drawings and tag list", "P&ID", "Received", 20),
        ("Field layout drawings", "Field Layout", "Requested", 30),
        ("Survey and coordinate file", "Survey", "Received", 35),
        ("GIS map data", "GIS", "Requested", 38),
        ("Synthetic DXF sample", "DXF", "Received", 40),
        ("Inspection records", "Inspection", "Under Review", 45),
        ("Inspection work packs", "Work Pack", "Requested", 48),
        ("Anomaly and defect records", "Anomaly", "Received", 50),
        ("Asset documents and media", "Documents", "Requested", 54),
        ("Prepared 3D model", "3D Model", "Partially Received", 61),
        ("Metadata and data dictionary", "Metadata", "Requested", 65),
    ]
    for package_name, package_type, status, days_from_now in packages:
        db.add(DataRequest(
            project_id=project_id,
            package_name=package_name,
            package_type=package_type,
            required=True,
            due_date=date.today() + timedelta(days=days_from_now),
            received_date=date.today() - timedelta(days=1) if status in {"Received", "Under Review"} else None,
            status=status,
        ))

@app.get("/api/v1/health")
def health():
    with engine.connect() as connection:
        connection.execute(text("SELECT 1"))
    return {"status": "healthy", "database": "connected", "environment": settings.app_env}


@app.get("/api/v1/samples/naoo_demo_platform_layout.dxf")
def get_synthetic_dxf_sample():
    if not SYNTHETIC_DXF_SAMPLE_PATH.is_file():
        raise HTTPException(status_code=404, detail="Synthetic DXF sample is unavailable")
    return FileResponse(
        SYNTHETIC_DXF_SAMPLE_PATH,
        filename=SYNTHETIC_DXF_SAMPLE_NAME,
        media_type="application/dxf",
        headers={"X-Content-Type-Options": "nosniff"},
    )


@app.get("/api/v1/samples/naoo_demo_seawater_pid.dxf")
def get_synthetic_pid_sample():
    sample_path = PROJECT_ROOT / "sample-data" / "engineering" / "naoo_demo_seawater_pid.dxf"
    if not sample_path.is_file():
        raise HTTPException(status_code=404, detail="Synthetic P&ID sample is unavailable")
    return FileResponse(
        sample_path,
        filename=sample_path.name,
        media_type="application/dxf",
        headers={"X-Content-Type-Options": "nosniff"},
    )


@app.get("/api/v1/samples/naoo_demo_platform.glb")
def get_synthetic_model_sample():
    if not SYNTHETIC_SAMPLE_PATH.is_file():
        raise HTTPException(status_code=404, detail="Synthetic 3D sample is unavailable")
    return FileResponse(
        SYNTHETIC_SAMPLE_PATH,
        filename=SYNTHETIC_SAMPLE_PATH.name,
        media_type="model/gltf-binary",
        headers={"X-Content-Type-Options": "nosniff"},
    )


class CustomerCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    display_name: str = Field(min_length=1, max_length=200)


class ProjectCreate(BaseModel):
    customer_id: str
    name: str = Field(min_length=1, max_length=200)
    code: str = Field(min_length=1, max_length=50)
    contracted_asset_limit: int = Field(ge=0)
    project_manager: str = ""
    implementation_lead: str = ""
    target_go_live: date | None = None


class FacilityCreate(BaseModel):
    project_id: str
    name: str = Field(min_length=1, max_length=200)
    code: str = Field(min_length=1, max_length=50)
    description: str = ""


class StructureCreate(BaseModel):
    facility_id: str
    name: str = Field(min_length=1, max_length=200)
    code: str = Field(min_length=1, max_length=50)
    estimated_asset_count: int = Field(ge=0)
    count_status: str = "Preliminary"


class DataRequestCreate(BaseModel):
    package_name: str = Field(min_length=1, max_length=200)
    package_type: str = Field(min_length=1, max_length=100)
    required: bool = True
    due_date: date | None = None


class DataRequestStatusUpdate(BaseModel):
    status: str


@app.post("/api/v1/customers", status_code=201)
def create_customer(payload: CustomerCreate, db: Session = Depends(get_db)):
    customer = Customer(name=payload.name, display_name=payload.display_name, is_synthetic=True)
    db.add(customer)
    db.commit()
    db.refresh(customer)
    return {"id": customer.id, "name": customer.name, "display_name": customer.display_name}


@app.get("/api/v1/customers")
def list_customers(db: Session = Depends(get_db)):
    return [
        {"id": item.id, "name": item.name, "display_name": item.display_name}
        for item in db.scalars(select(Customer).order_by(Customer.name)).all()
    ]


@app.post("/api/v1/projects", status_code=201)
def create_project(payload: ProjectCreate, db: Session = Depends(get_db)):
    if not db.get(Customer, payload.customer_id):
        raise HTTPException(status_code=404, detail="Customer not found")
    if db.scalar(select(Project).where(Project.code == payload.code)):
        raise HTTPException(status_code=409, detail="Project code already exists")
    project = Project(
        customer_id=payload.customer_id,
        name=payload.name,
        code=payload.code,
        status="Planning",
        phase="Project kickoff",
        contracted_asset_limit=payload.contracted_asset_limit,
        project_manager=payload.project_manager,
        implementation_lead=payload.implementation_lead,
        start_date=date.today(),
        target_go_live=payload.target_go_live,
    )
    db.add(project)
    db.flush()
    db.add(ScopeBaseline(
        project_id=project.id,
        contracted_asset_limit=payload.contracted_asset_limit,
        scope_notes="Synthetic implementation baseline.",
        exclusions="No production offshore customer data.",
    ))
    model = Model3D(
        project_id=project.id,
        name=f"{project.code} Synthetic Platform Sample",
        file_name=SYNTHETIC_SAMPLE_NAME,
        format="GLB",
        status="Synthetic Sample Ready",
        customer_review_status="Not Started",
        specialist_status="Not Assigned",
    )
    db.add(model)
    db.flush()
    db.add_all([
        ModelTask(
            project_id=project.id,
            model_id=model.id,
            task_type="Scope",
            title="Scope source model and required asset detail",
            assigned_to="",
            role="3D Specialist",
            scope="Confirm source model, disciplines, model breakdown, tagging convention, deliverable format and schedule.",
            acceptance_criteria="Approved written scope, estimate, responsibilities and review gates.",
        ),
        ModelTask(
            project_id=project.id,
            model_id=model.id,
            task_type="Modelling",
            title="Break down and tag model components",
            assigned_to="",
            role="Freelance Modeller",
            scope="Separate required components, apply agreed tags and prepare the agreed exchange format.",
            acceptance_criteria="Model opens, required parts are selectable, naming and tag register are delivered.",
        ),
        ModelTask(
            project_id=project.id,
            model_id=model.id,
            task_type="QA",
            title="Specialist model quality review",
            assigned_to="",
            role="3D Specialist",
            scope="Review geometry, component tags, asset mappings, coordinates, alignment and delivery completeness.",
            acceptance_criteria="Review decision and issues/actions are recorded with clear ownership.",
        ),
    ])
    module_names = [
        ("Asset Foundation / Hierarchy", "Import, validate and review the asset hierarchy."),
        ("Documents and Drawings", "Track documents and drawing reconciliation."),
        ("Valves", "Reconcile valve records against assets."),
        ("Inspections and Work Packs", "Link inspection and work-pack records."),
        ("Anomalies and Risk", "Track synthetic defects and risk."),
        ("2D Map", "Review synthetic coordinate data."),
        ("3D Model Integration", "Link prepared model components to assets."),
        ("Customer Review and Go-live", "Complete reviews and readiness checks."),
    ]
    for name, description in module_names:
        db.add(ImplementationModule(project_id=project.id, name=name, description=description, status="Not Started"))
    db.add_all([
        Milestone(project_id=project.id, name="Kickoff completed", target_date=date.today() + timedelta(days=7), status="Not Started"),
        Milestone(project_id=project.id, name="Data intake complete", target_date=date.today() + timedelta(days=30), status="Not Started"),
        Milestone(project_id=project.id, name="Customer review", target_date=date.today() + timedelta(days=90), status="Not Started"),
        Milestone(project_id=project.id, name="Go-live", target_date=project.target_go_live, status="Not Started"),
    ])
    for package_name, package_type in [
        ("Asset/tag register", "Asset Register"),
        ("SAP equipment export", "Identifier Export"),
        ("Valve register", "Valve Register"),
        ("P&ID drawings and tag list", "P&ID"),
        ("Field layout drawings", "Field Layout"),
        ("Survey and coordinate file", "Survey"),
        ("GIS map data", "GIS"),
        ("AutoCAD DXF sample", "DXF"),
        ("Inspection records", "Inspection"),
        ("Inspection work packs", "Work Pack"),
        ("Anomaly and defect records", "Anomaly"),
        ("Asset documents and media", "Documents"),
        ("Prepared 3D model", "3D Model"),
        ("Metadata and data dictionary", "Metadata"),
    ]:
        db.add(DataRequest(
            project_id=project.id,
            package_name=package_name,
            package_type=package_type,
            required=True,
            due_date=date.today() + timedelta(days=30),
            status="Not Requested",
        ))
    db.commit()
    db.refresh(project)
    return {"id": project.id, "name": project.name, "code": project.code}


@app.get("/api/v1/projects")
def list_projects(db: Session = Depends(get_db)):
    rows = db.scalars(select(Project).order_by(Project.name)).all()
    return [
        {
            "id": item.id,
            "name": item.name,
            "code": item.code,
            "phase": item.phase,
            "status": item.status,
            "contracted_asset_limit": item.contracted_asset_limit,
        }
        for item in rows
    ]


@app.get("/api/v1/projects/{project_id}/onboarding")
def project_onboarding(project_id: str, db: Session = Depends(get_db)):
    project = db.get(Project, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    customer = db.get(Customer, project.customer_id)
    facilities = db.scalars(select(Facility).where(Facility.project_id == project_id).order_by(Facility.name)).all()
    facility_ids = [facility.id for facility in facilities]
    structures = db.scalars(select(Structure).where(Structure.facility_id.in_(facility_ids))).all() if facility_ids else []
    baseline = db.scalar(select(ScopeBaseline).where(ScopeBaseline.project_id == project_id))
    data_requests = db.scalars(select(DataRequest).where(DataRequest.project_id == project_id, DataRequest.required.is_(True))).all()
    requested_packages = sum(1 for item in data_requests if item.status != "Not Requested")
    package_request_status = (
        "Complete" if data_requests and requested_packages == len(data_requests)
        else "In progress" if requested_packages
        else "Action required"
    )
    return {
        "customer": {
            "id": customer.id,
            "name": customer.name,
            "display_name": customer.display_name,
            "synthetic": customer.is_synthetic,
        } if customer else None,
        "project": {
            "id": project.id,
            "name": project.name,
            "code": project.code,
            "status": project.status,
            "phase": project.phase,
            "project_manager": project.project_manager,
            "implementation_lead": project.implementation_lead,
            "start_date": project.start_date,
            "target_go_live": project.target_go_live,
            "contracted_asset_limit": project.contracted_asset_limit,
        },
        "scope": {
            "status": baseline.status,
            "notes": baseline.scope_notes,
            "exclusions": baseline.exclusions,
        } if baseline else None,
        "facilities": [{"id": item.id, "name": item.name, "code": item.code, "description": item.description} for item in facilities],
        "structures": [
            {
                "id": item.id,
                "facility_id": item.facility_id,
                "name": item.name,
                "code": item.code,
                "estimated_asset_count": item.estimated_asset_count,
                "count_status": item.count_status,
            }
            for item in structures
        ],
        "kickoff_checklist": [
            {"item": "Customer and project contacts confirmed", "status": "Complete" if project.project_manager and project.implementation_lead else "Action required"},
            {"item": "Contracted asset limit and scope baseline", "status": "Complete" if baseline else "Action required"},
            {"item": "Facility and structure take-off confirmed", "status": "Complete" if facilities and structures else "Action required"},
            {"item": "Source data packages requested", "status": package_request_status},
            {"item": "Acceptance criteria and go-live date agreed", "status": "In progress" if project.target_go_live else "Action required"},
        ],
        "synthetic_data_sources": [
            {"source": "CMMS / EAM export", "examples": "Asset tags, SAP or equipment IDs, parent relationships", "formats": "CSV / XLSX"},
            {"source": "Engineering document control", "examples": "P&IDs, datasheets, revisions, document index", "formats": "CSV / XLSX / PDF"},
            {"source": "Survey / GIS", "examples": "Asset coordinates, coordinate reference, structure bounds", "formats": "CSV / XLSX"},
            {"source": "Inspection / maintenance system", "examples": "Inspections, work packs, anomalies, risk", "formats": "CSV / XLSX"},
            {"source": "CAD / model team", "examples": "Drawing geometry and labels; prepared model", "formats": "DXF (limited) / GLB or glTF"},
        ],
    }


@app.post("/api/v1/facilities", status_code=201)
def create_facility(payload: FacilityCreate, db: Session = Depends(get_db)):
    facility = Facility(
        project_id=payload.project_id,
        name=payload.name,
        code=payload.code,
        description=payload.description,
    )
    db.add(facility)
    db.commit()
    db.refresh(facility)
    return {"id": facility.id, "name": facility.name, "code": facility.code}


@app.post("/api/v1/structures", status_code=201)
def create_structure(payload: StructureCreate, db: Session = Depends(get_db)):
    structure = Structure(
        facility_id=payload.facility_id,
        name=payload.name,
        code=payload.code,
        estimated_asset_count=payload.estimated_asset_count,
        count_status=payload.count_status,
    )
    db.add(structure)
    db.commit()
    db.refresh(structure)
    return {
        "id": structure.id,
        "name": structure.name,
        "estimated_asset_count": structure.estimated_asset_count,
    }


class SourcePackageCreate(BaseModel):
    project_id: str
    name: str = Field(min_length=1, max_length=200)
    package_type: str = Field(min_length=1, max_length=100)
    revision: str = ""


@app.post("/api/v1/source-packages", status_code=201)
def create_source_package(payload: SourcePackageCreate, db: Session = Depends(get_db)):
    package = SourcePackage(
        project_id=payload.project_id,
        name=payload.name,
        package_type=payload.package_type,
        revision=payload.revision,
    )
    db.add(package)
    db.commit()
    db.refresh(package)
    return {"id": package.id, "name": package.name, "package_type": package.package_type}


@app.post("/api/v1/projects/{project_id}/files", status_code=201)
async def receive_source_file(
    project_id: str,
    file: UploadFile = File(...),
    package_name: str = Form(..., min_length=1, max_length=200),
    package_type: str = Form(..., min_length=1, max_length=100),
    revision: str = Form("", max_length=50),
    data_request_id: str | None = Form(None),
    db: Session = Depends(get_db),
):
    if not db.get(Project, project_id):
        raise HTTPException(status_code=404, detail="Project not found")
    if not file.filename:
        raise HTTPException(status_code=422, detail="A filename is required")

    data_request = None
    if data_request_id:
        data_request = db.scalar(
            select(DataRequest).where(
                DataRequest.id == data_request_id,
                DataRequest.project_id == project_id,
            )
        )
        if not data_request:
            raise HTTPException(status_code=404, detail="Data request not found for this project")
        if data_request.package_type != package_type:
            raise HTTPException(status_code=422, detail="Package type must match the linked data request")

    size_limit = settings.max_upload_mb * 1024 * 1024
    content = await file.read(size_limit + 1)
    if len(content) > size_limit:
        raise HTTPException(status_code=413, detail="Upload exceeds the configured size limit")
    checksum = sha256(content).hexdigest()
    if db.scalar(select(StoredFile.id).where(
        StoredFile.project_id == project_id,
        StoredFile.checksum_sha256 == checksum,
    )):
        raise HTTPException(status_code=409, detail="Duplicate file detected; identical content was already received for this project")

    original_filename = Path(file.filename.replace("\\", "/")).name[:255] or "received-file"
    upload_dir = Path(settings.upload_dir)
    upload_dir.mkdir(parents=True, exist_ok=True)
    safe_filename = uuid4().hex
    storage_path = (upload_dir / safe_filename).resolve()
    storage_path.write_bytes(content)

    package = SourcePackage(
        project_id=project_id,
        name=package_name,
        package_type=package_type,
        revision=revision,
        status="Received",
    )
    db.add(package)
    db.flush()
    stored = StoredFile(
        project_id=project_id,
        package_id=package.id,
        original_filename=original_filename,
        safe_filename=safe_filename,
        mime_type="application/octet-stream",
        size_bytes=len(content),
        checksum_sha256=checksum,
        storage_path=str(storage_path),
    )
    db.add(stored)
    db.flush()
    batch = ImportBatch(
        project_id=project_id,
        package_id=package.id,
        file_id=stored.id,
        source_type=package_type,
        status="Received - not parsed",
    )
    db.add(batch)
    if data_request:
        data_request.status = "Received"
        data_request.received_date = date.today()
    db.commit()
    return {
        "id": stored.id,
        "package_id": package.id,
        "file_name": stored.original_filename,
        "size_bytes": stored.size_bytes,
        "checksum_sha256": stored.checksum_sha256,
        "package_type": package.package_type,
        "status": batch.status,
        "download_url": f"/api/v1/projects/{project_id}/files/{stored.id}/download",
    }


@app.get("/api/v1/projects/{project_id}/files")
def list_received_files(project_id: str, db: Session = Depends(get_db)):
    if not db.get(Project, project_id):
        raise HTTPException(status_code=404, detail="Project not found")
    rows = db.execute(
        select(StoredFile, SourcePackage, ImportBatch)
        .outerjoin(SourcePackage, StoredFile.package_id == SourcePackage.id)
        .outerjoin(ImportBatch, ImportBatch.file_id == StoredFile.id)
        .where(StoredFile.project_id == project_id)
        .order_by(StoredFile.created_at.desc())
    ).all()
    return [
        {
            "id": stored.id,
            "file_name": stored.original_filename,
            "mime_type": stored.mime_type,
            "size_bytes": stored.size_bytes,
            "checksum_sha256": stored.checksum_sha256,
            "package_name": package.name if package else "Imported source file",
            "package_type": package.package_type if package else "Unclassified",
            "revision": package.revision if package else "",
            "status": batch.status if batch else "Received",
            "received_at": stored.created_at.isoformat(),
            "download_url": f"/api/v1/projects/{project_id}/files/{stored.id}/download",
        }
        for stored, package, batch in rows
    ]


@app.get("/api/v1/projects/{project_id}/files/{file_id}/download")
def download_received_file(project_id: str, file_id: str, db: Session = Depends(get_db)):
    stored = db.scalar(
        select(StoredFile).where(
            StoredFile.id == file_id,
            StoredFile.project_id == project_id,
        )
    )
    if not stored:
        raise HTTPException(status_code=404, detail="File not found for this project")
    upload_dir = Path(settings.upload_dir).resolve()
    storage_path = Path(stored.storage_path).resolve()
    if upload_dir not in storage_path.parents or not storage_path.is_file():
        raise HTTPException(status_code=404, detail="Stored file is missing from local storage")
    return FileResponse(
        storage_path,
        filename=stored.original_filename,
        media_type="application/octet-stream",
        headers={"X-Content-Type-Options": "nosniff"},
    )


@app.get("/api/v1/projects/{project_id}/data-requests")
def list_data_requests(project_id: str, db: Session = Depends(get_db)):
    requests = db.scalars(
        select(DataRequest).where(DataRequest.project_id == project_id).order_by(DataRequest.due_date, DataRequest.package_name)
    ).all()
    return [
        {
            "id": item.id,
            "package_name": item.package_name,
            "package_type": item.package_type,
            "required": item.required,
            "due_date": item.due_date,
            "received_date": item.received_date,
            "status": item.status,
        }
        for item in requests
    ]


@app.post("/api/v1/projects/{project_id}/data-requests", status_code=201)
def create_data_request(project_id: str, payload: DataRequestCreate, db: Session = Depends(get_db)):
    if not db.get(Project, project_id):
        raise HTTPException(status_code=404, detail="Project not found")
    request = DataRequest(
        project_id=project_id,
        package_name=payload.package_name,
        package_type=payload.package_type,
        required=payload.required,
        due_date=payload.due_date,
        status="Requested",
    )
    db.add(request)
    db.commit()
    db.refresh(request)
    return {"id": request.id, "package_name": request.package_name, "status": request.status}


@app.patch("/api/v1/data-requests/{request_id}")
def update_data_request(request_id: str, payload: DataRequestStatusUpdate, db: Session = Depends(get_db)):
    allowed = {"Not Requested", "Requested", "Partially Received", "Received", "Under Review", "Accepted", "Rejected", "Superseded"}
    if payload.status not in allowed:
        raise HTTPException(status_code=422, detail="Invalid data request status")
    request = db.get(DataRequest, request_id)
    if not request:
        raise HTTPException(status_code=404, detail="Data request not found")
    request.status = payload.status
    request.received_date = date.today() if payload.status in {"Received", "Under Review", "Accepted"} else request.received_date
    db.commit()
    return {"id": request.id, "status": request.status, "received_date": request.received_date}


ASSET_IMPORT_FIELDS = {
    "asset_tag", "name", "hierarchy_level", "asset_class", "sap_id",
    "parent_asset_tag", "latitude", "longitude",
}


def parse_import_mapping(mapping_json: str, columns: list[str]) -> dict[str, str]:
    try:
        supplied = json.loads(mapping_json)
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=422, detail="Column mapping must be valid JSON") from exc
    if not isinstance(supplied, dict):
        raise HTTPException(status_code=422, detail="Column mapping must be an object")
    mapping: dict[str, str] = {}
    for target, source in supplied.items():
        if target not in ASSET_IMPORT_FIELDS or not isinstance(source, str):
            raise HTTPException(status_code=422, detail=f"Unsupported column mapping for {target}")
        if source and source not in columns:
            raise HTTPException(status_code=422, detail=f"Source column {source} does not exist")
        mapping[target] = source
    return mapping


def validate_asset_import_rows(
    project_id: str,
    rows: list[dict[str, str]],
    mapping: dict[str, str],
    db: Session,
) -> list[dict]:
    existing_assets = db.scalars(select(Asset).where(Asset.project_id == project_id)).all()
    existing_tags = {asset.asset_tag.strip() for asset in existing_assets}
    existing_tag_counts: dict[str, int] = {}
    existing_levels: dict[str, str] = {}
    for asset in existing_assets:
        tag = asset.asset_tag.strip()
        existing_tag_counts[tag] = existing_tag_counts.get(tag, 0) + 1
        existing_levels[tag] = asset.hierarchy_level
    existing_sap_ids = {asset.sap_id.strip() for asset in existing_assets if asset.sap_id and asset.sap_id.strip()}

    def mapped_values(row: dict[str, str]) -> dict[str, str]:
        return {
            target: str(row.get(mapping.get(target, target) or "", "") or "").strip()
            for target in ASSET_IMPORT_FIELDS
        }

    mapped_rows = [mapped_values(row) for row in rows]
    source_tag_counts: dict[str, int] = {}
    source_sap_counts: dict[str, int] = {}
    for values in mapped_rows:
        if values["asset_tag"]:
            source_tag_counts[values["asset_tag"]] = source_tag_counts.get(values["asset_tag"], 0) + 1
        if values["sap_id"]:
            source_sap_counts[values["sap_id"]] = source_sap_counts.get(values["sap_id"], 0) + 1

    source_levels = {
        values["asset_tag"]: values["hierarchy_level"]
        for values in mapped_rows
        if values["asset_tag"] and source_tag_counts[values["asset_tag"]] == 1
    }
    source_parents = {
        values["asset_tag"]: values["parent_asset_tag"]
        for values in mapped_rows
        if values["asset_tag"] and source_tag_counts[values["asset_tag"]] == 1
    }
    result = []
    seen_tags: set[str] = set()
    seen_sap_ids: set[str] = set()
    known_tags = existing_tags | set(source_tag_counts)
    level_order = {"Facility": 0, "Structure": 1, "System": 2, "Equipment": 3, "Component": 4}
    for index, (raw, values) in enumerate(zip(rows, mapped_rows), start=2):
        errors: list[str] = []
        for field in ("asset_tag", "name", "hierarchy_level"):
            if not values[field]:
                errors.append(f"Missing required field: {field}")
        tag = values["asset_tag"]
        if tag in existing_tags:
            errors.append("Duplicate asset tag already exists in this project")
        elif tag and tag in seen_tags:
            errors.append("Duplicate asset tag in this file")
        if tag:
            seen_tags.add(tag)
        sap_id = values["sap_id"]
        if sap_id and (sap_id in existing_sap_ids or sap_id in seen_sap_ids or source_sap_counts[sap_id] > 1):
            errors.append("Duplicate SAP/source identifier")
        if sap_id:
            seen_sap_ids.add(sap_id)
        parent_tag = values["parent_asset_tag"]
        if parent_tag and parent_tag not in known_tags:
            errors.append(f"Parent asset tag not found: {parent_tag}")
        if parent_tag:
            if existing_tag_counts.get(parent_tag, 0) > 1 or source_tag_counts.get(parent_tag, 0) > 1:
                errors.append(f"Parent asset tag is ambiguous because it is duplicated: {parent_tag}")
            parent_level = existing_levels.get(parent_tag) or source_levels.get(parent_tag)
            if (
                values["hierarchy_level"] in level_order
                and parent_level in level_order
                and level_order[values["hierarchy_level"]] != level_order[parent_level] + 1
            ):
                errors.append(f"Parent level {parent_level} cannot directly parent {values['hierarchy_level']}")
            visited_tags = {values["asset_tag"]}
            current_tag = parent_tag
            while current_tag in source_parents:
                if current_tag in visited_tags:
                    errors.append("Parent relationships in this file contain a cycle")
                    break
                visited_tags.add(current_tag)
                current_tag = source_parents[current_tag]
        latitude_text = values["latitude"]
        longitude_text = values["longitude"]
        if bool(latitude_text) != bool(longitude_text):
            errors.append("Latitude and longitude must both be provided")
        for field, lower, upper in (("latitude", -90, 90), ("longitude", -180, 180)):
            if values[field]:
                try:
                    number = float(values[field])
                    if not lower <= number <= upper:
                        errors.append(f"{field} is outside the valid range")
                except ValueError:
                    errors.append(f"{field} must be numeric")
        result.append({
            "source_row": str(index),
            "values": raw,
            "mapped_values": values,
            "errors": errors,
        })
    return result


def parse_csv_upload(content: bytes) -> tuple[list[str], list[dict[str, str]]]:
    try:
        reader = csv.DictReader(io.StringIO(content.decode("utf-8-sig")))
        rows = list(reader)
    except UnicodeDecodeError as exc:
        raise HTTPException(status_code=422, detail="CSV must use UTF-8 encoding") from exc
    if not reader.fieldnames:
        raise HTTPException(status_code=422, detail="CSV contains no header row")
    return reader.fieldnames, rows


@app.post("/api/v1/imports/csv-preview")
async def preview_csv_import(
    project_id: str,
    source_type: str,
    file: UploadFile = File(...),
    column_mapping: str = "{}",
    db: Session = Depends(get_db),
):
    if not file.filename or not file.filename.lower().endswith(".csv"):
        raise HTTPException(status_code=415, detail="Only .csv files are supported")
    content = await file.read()
    if len(content) > settings.max_upload_mb * 1024 * 1024:
        raise HTTPException(status_code=413, detail="Upload exceeds the configured size limit")
    checksum = sha256(content).hexdigest()
    if db.scalar(select(StoredFile).where(
        StoredFile.project_id == project_id,
        StoredFile.checksum_sha256 == checksum,
    )):
        raise HTTPException(status_code=409, detail="Duplicate file detected; checksum already imported for this project")
    columns, rows = parse_csv_upload(content)
    mapping = parse_import_mapping(column_mapping, columns)
    preview_rows = validate_asset_import_rows(project_id, rows, mapping, db)
    accepted = sum(1 for row in preview_rows if not row["errors"])
    return {
        "columns": columns,
        "target_fields": sorted(ASSET_IMPORT_FIELDS),
        "column_mapping": mapping,
        "rows": preview_rows,
        "accepted_rows": accepted,
        "rejected_rows": len(preview_rows) - accepted,
        "checksum": checksum,
        "file_name": Path(file.filename).name,
        "source_type": source_type,
        "project_id": project_id,
        "duplicate_detected": False,
    }


@app.post("/api/v1/imports/csv")
async def commit_csv_import(
    project_id: str,
    source_type: str,
    file: UploadFile = File(...),
    column_mapping: str = "{}",
    db: Session = Depends(get_db),
):
    if not file.filename or not file.filename.lower().endswith(".csv"):
        raise HTTPException(status_code=415, detail="Only .csv files are supported")
    content = await file.read()
    checksum = sha256(content).hexdigest()
    if db.scalar(select(StoredFile).where(
        StoredFile.project_id == project_id,
        StoredFile.checksum_sha256 == checksum,
    )):
        raise HTTPException(status_code=409, detail="Duplicate file detected; import was not committed")
    columns, rows = parse_csv_upload(content)
    mapping = parse_import_mapping(column_mapping, columns)
    validated_rows = validate_asset_import_rows(project_id, rows, mapping, db)

    upload_dir = Path(settings.upload_dir)
    upload_dir.mkdir(parents=True, exist_ok=True)
    safe_name = f"{uuid4().hex}.csv"
    (upload_dir / safe_name).write_bytes(content)
    stored = StoredFile(
        project_id=project_id,
        original_filename=Path(file.filename).name,
        safe_filename=safe_name,
        mime_type=file.content_type or "text/csv",
        size_bytes=len(content),
        checksum_sha256=checksum,
        storage_path=str(upload_dir / safe_name),
    )
    db.add(stored)
    db.flush()
    batch = ImportBatch(project_id=project_id, file_id=stored.id, source_type=source_type, status="Committed")
    db.add(batch)
    db.flush()

    existing_assets = db.scalars(select(Asset).where(Asset.project_id == project_id)).all()
    assets_by_tag = {asset.asset_tag.strip(): asset for asset in existing_assets}
    imported_by_tag: dict[str, Asset] = {}
    parent_links: list[tuple[Asset, str]] = []
    accepted = rejected = 0
    for row in validated_rows:
        raw = row["values"]
        values = row["mapped_values"]
        errors = row["errors"]
        if errors:
            rejected += 1
            db.add(ImportRow(
                batch_id=batch.id,
                source_row=row["source_row"],
                original_json=json.dumps(raw),
                status="Rejected",
                error_message="; ".join(errors),
            ))
            continue
        asset = Asset(
            project_id=project_id,
            asset_tag=values["asset_tag"],
            name=values["name"],
            hierarchy_level=values["hierarchy_level"],
            asset_class=values["asset_class"],
            sap_id=values["sap_id"] or None,
            latitude=float(values["latitude"]) if values["latitude"] else None,
            longitude=float(values["longitude"]) if values["longitude"] else None,
            status="Draft",
            source_package=stored.original_filename,
            source_row=row["source_row"],
        )
        db.add(asset)
        imported_by_tag[asset.asset_tag] = asset
        if values["parent_asset_tag"]:
            parent_links.append((asset, values["parent_asset_tag"]))
        db.add(ImportRow(
            batch_id=batch.id,
            source_row=row["source_row"],
            original_json=json.dumps(raw),
            status="Accepted",
        ))
        accepted += 1

    db.flush()
    for asset, parent_tag in parent_links:
        parent = imported_by_tag.get(parent_tag) or assets_by_tag.get(parent_tag)
        if parent:
            asset.parent_id = parent.id
    batch.accepted_rows = accepted
    batch.rejected_rows = rejected
    data_request = db.scalar(
        select(DataRequest).where(
            DataRequest.project_id == project_id,
            DataRequest.package_type == source_type,
            DataRequest.status.notin_(["Under Review", "Accepted", "Rejected", "Superseded"]),
        ).order_by(DataRequest.due_date)
    )
    if data_request and accepted:
        data_request.status = "Under Review"
        data_request.received_date = date.today()
    db.commit()
    return {
        "batch_id": batch.id,
        "accepted_rows": accepted,
        "rejected_rows": rejected,
        "checksum": checksum,
        "source_file": stored.original_filename,
    }


@app.get("/api/v1/projects/{project_id}/assets")
def list_assets(project_id: str, db: Session = Depends(get_db)):
    rows = db.scalars(select(Asset).where(Asset.project_id == project_id).order_by(Asset.asset_tag)).all()
    parents = {item.id: item for item in rows}
    return [
        {
            "id": item.id,
            "asset_tag": item.asset_tag,
            "name": item.name,
            "asset_class": item.asset_class,
            "hierarchy_level": item.hierarchy_level,
            "parent_id": item.parent_id,
            "parent_asset_tag": parents[item.parent_id].asset_tag if item.parent_id in parents else None,
            "structure_id": item.structure_id,
            "sap_id": item.sap_id,
            "latitude": item.latitude,
            "longitude": item.longitude,
            "status": item.status,
            "source_package": item.source_package,
        }
        for item in rows
    ]


@app.get("/api/v1/projects/{project_id}/hierarchy")
def project_hierarchy(project_id: str, db: Session = Depends(get_db)):
    rows = db.scalars(select(Asset).where(Asset.project_id == project_id).order_by(Asset.asset_tag)).all()
    by_id = {item.id: item for item in rows}
    tag_counts: dict[str, int] = {}
    for item in rows:
        tag_counts[item.asset_tag] = tag_counts.get(item.asset_tag, 0) + 1

    levels = {"Facility": 0, "Structure": 1, "System": 2, "Equipment": 3, "Component": 4}
    issues_by_asset: dict[str, list[str]] = {item.id: [] for item in rows}
    for item in rows:
        if tag_counts[item.asset_tag] > 1:
            issues_by_asset[item.id].append("Duplicate asset tag")
        if item.hierarchy_level not in levels:
            issues_by_asset[item.id].append(f"Unrecognized hierarchy level: {item.hierarchy_level}")
        if item.parent_id:
            parent = by_id.get(item.parent_id)
            if not parent:
                issues_by_asset[item.id].append("Parent is missing or belongs to another project")
            elif item.hierarchy_level in levels and parent.hierarchy_level in levels:
                if levels[item.hierarchy_level] != levels[parent.hierarchy_level] + 1:
                    issues_by_asset[item.id].append(
                        f"Level mismatch: {parent.hierarchy_level} cannot directly parent {item.hierarchy_level}"
                    )
        elif item.hierarchy_level in {"System", "Equipment", "Component"}:
            issues_by_asset[item.id].append("Required parent is missing")

    for item in rows:
        visited: set[str] = set()
        current = item
        while current.parent_id and current.parent_id in by_id:
            if current.id in visited:
                issues_by_asset[item.id].append("Circular parent relationship")
                break
            visited.add(current.id)
            current = by_id[current.parent_id]

    issues = [
        {"asset_id": asset_id, "asset_tag": by_id[asset_id].asset_tag, "messages": messages}
        for asset_id, messages in issues_by_asset.items()
        if messages
    ]
    return {
        "levels": ["Facility", "Structure", "System", "Equipment", "Component"],
        "asset_count": len(rows),
        "issue_count": sum(len(item["messages"]) for item in issues),
        "duplicate_tag_count": sum(1 for count in tag_counts.values() if count > 1),
        "items": [
            {
                "id": item.id,
                "asset_tag": item.asset_tag,
                "name": item.name,
                "asset_class": item.asset_class,
                "hierarchy_level": item.hierarchy_level,
                "parent_id": item.parent_id,
                "parent_asset_tag": by_id[item.parent_id].asset_tag if item.parent_id in by_id else None,
                "structure_id": item.structure_id,
                "sap_id": item.sap_id,
                "status": item.status,
                "issues": issues_by_asset[item.id],
            }
            for item in rows
        ],
        "issues": issues,
    }


class AssetParentUpdate(BaseModel):
    parent_asset_tag: str | None = None
    reviewer: str = Field(default="Demo Implementation Engineer", min_length=1, max_length=200)


@app.put("/api/v1/projects/{project_id}/assets/{asset_id}/parent")
def update_asset_parent(project_id: str, asset_id: str, payload: AssetParentUpdate, db: Session = Depends(get_db)):
    asset = db.scalar(select(Asset).where(Asset.id == asset_id, Asset.project_id == project_id))
    if not asset:
        raise HTTPException(status_code=404, detail="Asset was not found in this project")
    parent = None
    if payload.parent_asset_tag:
        parent_matches = db.scalars(
            select(Asset).where(
                Asset.project_id == project_id,
                Asset.asset_tag == payload.parent_asset_tag,
            )
        ).all()
        if not parent_matches:
            raise HTTPException(status_code=404, detail="Parent asset tag was not found in this project")
        if len(parent_matches) > 1:
            raise HTTPException(status_code=409, detail="Parent asset tag is duplicated; resolve duplicate tags first")
        parent = parent_matches[0]
        if parent.id == asset.id:
            raise HTTPException(status_code=422, detail="An asset cannot be its own parent")
        current = parent
        visited: set[str] = set()
        while current.parent_id and current.parent_id not in visited:
            if current.parent_id == asset.id:
                raise HTTPException(status_code=422, detail="Parent assignment would create a circular hierarchy")
            visited.add(current.parent_id)
            next_parent = db.get(Asset, current.parent_id)
            if not next_parent:
                break
            current = next_parent
        levels = {"Facility": 0, "Structure": 1, "System": 2, "Equipment": 3, "Component": 4}
        if asset.hierarchy_level in levels and parent.hierarchy_level in levels:
            if levels[asset.hierarchy_level] != levels[parent.hierarchy_level] + 1:
                raise HTTPException(status_code=422, detail="Parent and child hierarchy levels are not consecutive")
    old_parent = db.get(Asset, asset.parent_id) if asset.parent_id else None
    asset.parent_id = parent.id if parent else None
    db.add(AuditEvent(
        project_id=project_id,
        actor=payload.reviewer,
        action="Asset parent relationship updated",
        entity_type="Asset",
        entity_id=asset.asset_tag,
        before_summary=old_parent.asset_tag if old_parent else "",
        after_summary=parent.asset_tag if parent else "",
        comment="Parent relationship changed through hierarchy review.",
    ))
    db.commit()
    return {
        "asset_id": asset.id,
        "asset_tag": asset.asset_tag,
        "parent_asset_tag": parent.asset_tag if parent else None,
    }


@app.get("/api/v1/projects/{project_id}/engineering")
def engineering_registers(project_id: str, db: Session = Depends(get_db)):
    documents = db.scalars(select(Document).where(Document.project_id == project_id)).all()
    valves = db.scalars(select(Valve).where(Valve.project_id == project_id)).all()
    inspections = db.scalars(select(Inspection).where(Inspection.project_id == project_id)).all()
    work_packs = db.scalars(select(WorkPack).where(WorkPack.project_id == project_id)).all()
    anomalies = db.scalars(select(Anomaly).where(Anomaly.project_id == project_id)).all()
    risks = db.scalars(select(Risk).where(Risk.project_id == project_id)).all()
    media = db.scalars(select(Media).where(Media.project_id == project_id)).all()
    drawing_tags = db.scalars(select(DrawingTag).where(DrawingTag.project_id == project_id)).all()
    return {
        "documents": [{"id": item.id, "document_id": item.document_id, "title": item.title, "document_type": item.document_type, "revision": item.revision, "status": item.status} for item in documents],
        "drawing_tags": [{"id": item.id, "tag": item.tag, "asset_id": item.asset_id, "review_status": item.review_status} for item in drawing_tags],
        "valves": [{"id": item.id, "valve_tag": item.valve_tag, "valve_type": item.valve_type, "asset_id": item.asset_id, "status": item.status} for item in valves],
        "inspections": [{"id": item.id, "inspection_id": item.inspection_id, "asset_id": item.asset_id, "inspection_type": item.inspection_type, "status": item.status} for item in inspections],
        "work_packs": [{"id": item.id, "work_pack_id": item.work_pack_id, "title": item.title, "status": item.status, "owner": item.owner} for item in work_packs],
        "anomalies": [{"id": item.id, "anomaly_id": item.anomaly_id, "asset_id": item.asset_id, "category": item.category, "severity": item.severity, "status": item.status} for item in anomalies],
        "risks": [{"id": item.id, "risk_id": item.risk_id, "asset_id": item.asset_id, "likelihood": item.likelihood, "consequence": item.consequence, "status": item.status} for item in risks],
        "media": [{"id": item.id, "media_id": item.media_id, "asset_id": item.asset_id, "media_type": item.media_type, "file_name": item.file_name} for item in media],
    }


@app.post("/api/v1/projects/{project_id}/pid/reconcile")
def reconcile_pid(project_id: str, db: Session = Depends(get_db)):
    asset_tags = {
        asset.asset_tag.strip()
        for asset in db.scalars(select(Asset).where(Asset.project_id == project_id)).all()
        if asset.asset_tag
    }
    tags = db.scalars(select(DrawingTag).where(DrawingTag.project_id == project_id)).all()
    matched: list[str] = []
    unmatched: list[str] = []
    for drawing_tag in tags:
        if drawing_tag.tag in asset_tags:
            matched.append(drawing_tag.tag)
            drawing_tag.review_status = "Matched"
            asset = db.scalar(select(Asset).where(Asset.project_id == project_id, Asset.asset_tag == drawing_tag.tag))
            drawing_tag.asset_id = asset.id if asset else None
        else:
            unmatched.append(drawing_tag.tag)
            drawing_tag.review_status = "Unmatched"
    db.commit()
    return {"matched": sorted(set(matched)), "unmatched": sorted(set(unmatched)), "method": "Exact P&ID tag comparison"}


@app.get("/api/v1/projects/{project_id}/coordinates")
def coordinate_qa(project_id: str, db: Session = Depends(get_db)):
    records = db.scalars(
        select(CoordinateRecord).where(CoordinateRecord.project_id == project_id)
    ).all()
    findings = []
    for record in records:
        issues = []
        if record.latitude is None or record.longitude is None:
            issues.append("Missing coordinate")
        else:
            if not (-90 <= record.latitude <= 90 and -180 <= record.longitude <= 180):
                issues.append("Coordinate outside valid latitude/longitude range")
            if (
                record.coordinate_system == "Synthetic Local Grid DEMO-01"
                and not (-11 <= record.latitude <= -9 and -26 <= record.longitude <= -24)
            ):
                issues.append("Point outside configured synthetic facility bounds")
        if not record.coordinate_system:
            issues.append("Coordinate system not declared")
        status = "Accepted" if record.status == "Accepted" else (
            "Exception" if issues else "Reviewed" if record.status == "Reviewed" else "Unreviewed"
        )
        qa_note = "; ".join(issues) if issues else (
            record.qa_note or (
                "Coordinate is within configured synthetic demo bounds."
                if record.coordinate_system == "Synthetic Local Grid DEMO-01"
                else "Coordinate is within valid latitude/longitude ranges; confirm survey datum and reference."
            )
        )
        findings.append({
            "id": record.id,
            "asset_tag": record.asset_tag,
            "latitude": record.latitude,
            "longitude": record.longitude,
            "coordinate_system": record.coordinate_system,
            "source_package": record.source_package,
            "source_row": record.source_row,
            "status": status,
            "qa_note": qa_note,
        })
    db.commit()
    return {
        "coordinate_system": (
            records[0].coordinate_system
            if records and len({record.coordinate_system for record in records}) == 1
            else "Multiple coordinate reference systems" if records else "No coordinate reference system"
        ),
        "bounds": {"latitude": [-11, -9], "longitude": [-26, -24]} if any(
            record.coordinate_system == "Synthetic Local Grid DEMO-01" for record in records
        ) else None,
        "records": findings,
        "limitations": "Coordinates are retained in their supplied reference system. Geographic latitude/longitude is required for the map; no datum or projected-coordinate transformation is performed.",
    }


def parse_survey_csv(content: bytes, default_coordinate_system: str, project_id: str, db: Session):
    try:
        text_content = content.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise HTTPException(status_code=422, detail="Survey CSV must be UTF-8 encoded") from exc
    reader = csv.DictReader(io.StringIO(text_content))
    required = {"asset_tag", "latitude", "longitude"}
    headers = {header.strip().lower() for header in (reader.fieldnames or [])}
    if not required.issubset(headers):
        raise HTTPException(status_code=422, detail="Survey CSV requires asset_tag, latitude, and longitude columns")
    normalized_rows = []
    seen_tags: set[str] = set()
    all_assets = db.scalars(select(Asset).where(Asset.project_id == project_id)).all()
    assets_by_tag: dict[str, list[Asset]] = {}
    for asset in all_assets:
        assets_by_tag.setdefault(asset.asset_tag.strip(), []).append(asset)
    for row_number, raw in enumerate(reader, 2):
        if row_number > 10002:
            raise HTTPException(status_code=413, detail="Survey CSV exceeds the 10,000 row limit")
        row = {
            key.strip().lower(): str(value or "").strip()
            for key, value in raw.items()
            if key is not None
        }
        tag = row.get("asset_tag", "")
        coordinate_system = row.get("coordinate_system") or default_coordinate_system.strip()
        errors: list[str] = []
        if not tag:
            errors.append("Asset tag is required.")
        matches = assets_by_tag.get(tag, [])
        if tag and not matches:
            errors.append("No project asset has this exact tag.")
        elif len(matches) > 1:
            errors.append("Asset tag is duplicated in the project.")
        if tag in seen_tags:
            errors.append("Asset tag appears more than once in this survey file.")
        seen_tags.add(tag)
        try:
            latitude = float(row.get("latitude", ""))
            if not math.isfinite(latitude) or not -90 <= latitude <= 90:
                errors.append("Latitude must be between -90 and 90.")
        except ValueError:
            latitude = None
            errors.append("Latitude must be numeric.")
        try:
            longitude = float(row.get("longitude", ""))
            if not math.isfinite(longitude) or not -180 <= longitude <= 180:
                errors.append("Longitude must be between -180 and 180.")
        except ValueError:
            longitude = None
            errors.append("Longitude must be numeric.")
        if not coordinate_system:
            errors.append("Coordinate system/datum is required in the form or CSV.")
        elif len(coordinate_system) > 100:
            errors.append("Coordinate system/datum must be 100 characters or fewer.")
        normalized_rows.append({
            "source_row": str(row_number),
            "asset_tag": tag,
            "latitude": latitude,
            "longitude": longitude,
            "coordinate_system": coordinate_system,
            "errors": errors,
        })
    if not normalized_rows:
        raise HTTPException(status_code=422, detail="Survey CSV contains no data rows")
    return normalized_rows, assets_by_tag


@app.post("/api/v1/projects/{project_id}/coordinates/import")
async def import_survey_coordinates(
    project_id: str,
    file: UploadFile = File(...),
    coordinate_system: str = Form(default=""),
    commit: bool = Query(default=False),
    db: Session = Depends(get_db),
):
    if not file.filename or not file.filename.lower().endswith(".csv"):
        raise HTTPException(status_code=415, detail="Survey coordinate import requires a CSV file")
    content = await file.read(settings.max_upload_mb * 1024 * 1024 + 1)
    if len(content) > settings.max_upload_mb * 1024 * 1024:
        raise HTTPException(status_code=413, detail="Upload exceeds configured limit")
    rows, assets_by_tag = parse_survey_csv(content, coordinate_system, project_id, db)
    accepted = [row for row in rows if not row["errors"]]
    rejected = [row for row in rows if row["errors"]]
    if commit and rejected:
        return {
            "status": "Blocked",
            "coordinate_system": coordinate_system,
            "imported_count": 0,
            "accepted_count": len(accepted),
            "rejected_count": len(rejected),
            "rows": rows,
            "message": "No coordinates were saved because the preview contains rows requiring correction.",
        }
    if commit:
        for row in accepted:
            asset = assets_by_tag[row["asset_tag"]][0]
            record = db.scalar(
                select(CoordinateRecord)
                .where(CoordinateRecord.project_id == project_id, CoordinateRecord.asset_id == asset.id)
                .order_by(CoordinateRecord.created_at.desc())
            )
            if not record:
                record = CoordinateRecord(project_id=project_id, asset_tag=asset.asset_tag, asset_id=asset.id)
                db.add(record)
            record.latitude = row["latitude"]
            record.longitude = row["longitude"]
            record.coordinate_system = row["coordinate_system"]
            record.source_package = file.filename
            record.source_row = row["source_row"]
            record.status = "Unreviewed"
            record.qa_note = "Imported from survey CSV; review datum, position and model alignment."
            asset.latitude = row["latitude"]
            asset.longitude = row["longitude"]
        db.commit()
    return {
        "status": "Committed" if commit else "Preview",
        "coordinate_system": coordinate_system or "Per-row CSV coordinate system",
        "imported_count": len(accepted) if commit else 0,
        "accepted_count": len(accepted),
        "rejected_count": len(rejected),
        "rows": rows,
    }


@app.post("/api/v1/projects/{project_id}/coordinates/review")
def review_coordinates(project_id: str, db: Session = Depends(get_db)):
    records = db.scalars(
        select(CoordinateRecord).where(CoordinateRecord.project_id == project_id)
    ).all()
    assets = db.scalars(select(Asset).where(Asset.project_id == project_id)).all()
    asset_tag_counts: dict[str, int] = {}
    for asset in assets:
        asset_tag_counts[asset.asset_tag] = asset_tag_counts.get(asset.asset_tag, 0) + 1
    accepted = 0
    rejected = []
    for record in records:
        issues = []
        if record.latitude is None or record.longitude is None:
            issues.append("Missing latitude/longitude.")
        elif not (-90 <= record.latitude <= 90 and -180 <= record.longitude <= 180):
            issues.append("Coordinate is outside valid latitude/longitude ranges.")
        elif (
            record.coordinate_system == "Synthetic Local Grid DEMO-01"
            and not (-11 <= record.latitude <= -9 and -26 <= record.longitude <= -24)
        ):
            issues.append("Coordinate is outside configured synthetic bounds.")
        if asset_tag_counts.get(record.asset_tag, 0) != 1:
            issues.append("Asset tag is unmatched or ambiguous.")
        if not record.coordinate_system:
            issues.append("Coordinate reference is missing.")
        if issues:
            record.status = "Exception"
            record.qa_note = "; ".join(issues)
            rejected.append({"asset_tag": record.asset_tag, "issues": issues})
            continue
        record.status = "Accepted"
        record.qa_note = "Coordinate record explicitly accepted after review."
        accepted += 1
    db.commit()
    return {"accepted_records": accepted, "rejected_records": len(rejected), "rejected": rejected}


class AssetLocationUpdate(BaseModel):
    asset_tag: str = Field(min_length=1, max_length=100)
    latitude: float = Field(ge=-90, le=90, allow_inf_nan=False)
    longitude: float = Field(ge=-180, le=180, allow_inf_nan=False)
    coordinate_system: str = Field(min_length=1, max_length=100)
    reviewer: str = Field(default="Demo Implementation Engineer", min_length=1, max_length=200)


@app.post("/api/v1/projects/{project_id}/coordinates")
def update_asset_location(project_id: str, payload: AssetLocationUpdate, db: Session = Depends(get_db)):
    asset_matches = db.scalars(
        select(Asset).where(Asset.project_id == project_id, Asset.asset_tag == payload.asset_tag)
    ).all()
    if not asset_matches:
        raise HTTPException(status_code=404, detail="Asset tag was not found in this project")
    if len(asset_matches) > 1:
        raise HTTPException(status_code=409, detail="Asset tag is duplicated; resolve duplicate tags before marking its location")
    asset = asset_matches[0]
    record = db.scalar(
        select(CoordinateRecord).where(
            CoordinateRecord.project_id == project_id,
            CoordinateRecord.asset_tag == asset.asset_tag,
        ).order_by(CoordinateRecord.created_at)
    )
    before = f"{asset.latitude},{asset.longitude}"
    if not record:
        record = CoordinateRecord(
            project_id=project_id,
            asset_id=asset.id,
            asset_tag=asset.asset_tag,
            coordinate_system=payload.coordinate_system,
        )
        db.add(record)
    record.asset_id = asset.id
    record.latitude = payload.latitude
    record.longitude = payload.longitude
    record.coordinate_system = payload.coordinate_system
    record.source_package = "Manual synthetic map marking"
    record.source_row = ""
    in_demo_bounds = (
        payload.coordinate_system != "Synthetic Local Grid DEMO-01"
        or (-11 <= payload.latitude <= -9 and -26 <= payload.longitude <= -24)
    )
    record.status = "Reviewed" if in_demo_bounds else "Exception"
    record.qa_note = (
        "Manually placed within valid latitude/longitude ranges; confirm survey datum and model alignment."
        if in_demo_bounds
        else "Manually placed outside configured synthetic facility bounds; review required."
    )
    asset.latitude = payload.latitude
    asset.longitude = payload.longitude
    db.add(AuditEvent(
        project_id=project_id,
        actor=payload.reviewer,
        action="Synthetic location updated",
        entity_type="Asset",
        entity_id=asset.asset_tag,
        before_summary=before,
        after_summary=f"{payload.latitude},{payload.longitude}",
        comment=record.qa_note,
    ))
    db.commit()
    return {
        "asset_tag": asset.asset_tag,
        "latitude": record.latitude,
        "longitude": record.longitude,
        "coordinate_system": record.coordinate_system,
        "status": record.status,
        "qa_note": record.qa_note,
    }


def parse_dxf_content(
    content: bytes,
) -> tuple[int, int, int, int, list[tuple[str, str, str, dict[str, object], str]]]:
    try:
        import ezdxf

        doc = ezdxf.read(io.StringIO(content.decode("ascii")))
        modelspace = doc.modelspace()
    except Exception as exc:
        raise ValueError(type(exc).__name__) from exc

    line_count = polyline_count = text_count = unsupported_count = 0
    entities: list[tuple[str, str, str, dict[str, object], str]] = []
    for entity in modelspace:
        entity_type = entity.dxftype()
        handle = getattr(entity.dxf, "handle", "") or ""
        layer = getattr(entity.dxf, "layer", "") or ""
        label = ""
        if entity_type == "LINE":
            line_count += 1
            geometry = {"start": list(entity.dxf.start), "end": list(entity.dxf.end)}
        elif entity_type in {"POLYLINE", "LWPOLYLINE"}:
            polyline_count += 1
            if entity_type == "LWPOLYLINE":
                geometry = {"points": [list(point) for point in entity.get_points("xyseb")]}
            else:
                geometry = {"points": [[vertex.dxf.location.x, vertex.dxf.location.y] for vertex in entity.vertices]}
        elif entity_type in {"TEXT", "MTEXT"}:
            text_count += 1
            label = entity.dxf.text if entity_type == "TEXT" else entity.plain_text()
            geometry = {"insert": list(entity.dxf.insert)}
        else:
            unsupported_count += 1
            continue
        entities.append((entity_type, handle, layer, geometry, label))
    return line_count, polyline_count, text_count, unsupported_count, entities


@app.post("/api/v1/projects/{project_id}/dxf/import")
async def import_dxf(
    project_id: str,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
):
    if not file.filename or not file.filename.lower().endswith(".dxf"):
        raise HTTPException(status_code=415, detail="Only DXF files are supported")
    content = await file.read()
    checksum = sha256(content).hexdigest()
    if len(content) > settings.max_upload_mb * 1024 * 1024:
        raise HTTPException(status_code=413, detail="Upload exceeds configured limit")
    if db.scalar(select(StoredFile).where(
        StoredFile.project_id == project_id,
        StoredFile.checksum_sha256 == checksum,
    )):
        raise HTTPException(status_code=409, detail="Duplicate DXF detected; this file has already been imported")
    upload_dir = Path(settings.upload_dir)
    upload_dir.mkdir(parents=True, exist_ok=True)
    safe_name = f"{uuid4().hex}.dxf"
    (upload_dir / safe_name).write_bytes(content)
    stored = StoredFile(
        project_id=project_id,
        original_filename=Path(file.filename).name,
        safe_filename=safe_name,
        mime_type=file.content_type or "application/dxf",
        size_bytes=len(content),
        checksum_sha256=checksum,
        storage_path=str(upload_dir / safe_name),
    )
    db.add(stored)
    db.flush()
    batch = DxfExtractionBatch(
        project_id=project_id,
        file_id=stored.id,
        limitations=DXF_LIMITATIONS,
    )
    db.add(batch)
    db.flush()
    try:
        line_count, polyline_count, text_count, unsupported_count, entities = parse_dxf_content(content)
    except ValueError as exc:
        batch.status = "Failed"
        batch.limitations = f"DXF could not be read: {exc}. {batch.limitations}"
        db.commit()
        raise HTTPException(status_code=422, detail="The uploaded file could not be read as a supported DXF") from exc
    for entity_type, handle, layer, geometry, label in entities:
        db.add(DxfEntity(
            batch_id=batch.id,
            entity_type=entity_type,
            handle=handle,
            layer=layer,
            geometry_json=json.dumps(geometry),
            label=label,
        ))
    batch.line_count = line_count
    batch.polyline_count = polyline_count
    batch.text_count = text_count
    batch.unsupported_count = unsupported_count
    batch.status = "Extracted"
    db.commit()
    return {
        "batch_id": batch.id,
        "checksum": checksum,
        "line_count": line_count,
        "polyline_count": polyline_count,
        "text_count": text_count,
        "unsupported_count": unsupported_count,
        "limitations": batch.limitations,
    }


@app.get("/api/v1/projects/{project_id}/dxf")
def list_dxf(project_id: str, db: Session = Depends(get_db)):
    batches = db.scalars(
        select(DxfExtractionBatch)
        .where(DxfExtractionBatch.project_id == project_id)
        .order_by(DxfExtractionBatch.created_at.desc())
    ).all()
    return [
        {
            "id": item.id,
            "status": item.status,
            "line_count": item.line_count,
            "polyline_count": item.polyline_count,
            "text_count": item.text_count,
            "unsupported_count": item.unsupported_count,
            "limitations": item.limitations,
        }
        for item in batches
    ]


@app.get("/api/v1/projects/{project_id}/dxf/sample")
def get_synthetic_dxf_preview(project_id: str, db: Session = Depends(get_db)):
    if not db.get(Project, project_id):
        raise HTTPException(status_code=404, detail="Project not found")
    if not SYNTHETIC_DXF_SAMPLE_PATH.is_file():
        raise HTTPException(status_code=503, detail="Synthetic DXF sample is unavailable")

    try:
        line_count, polyline_count, text_count, unsupported_count, parsed_entities = parse_dxf_content(
            SYNTHETIC_DXF_SAMPLE_PATH.read_bytes()
        )
    except ValueError as exc:
        raise HTTPException(status_code=500, detail="Synthetic DXF sample could not be read") from exc

    entities = [
        {
            "type": entity_type,
            "handle": handle,
            "layer": layer,
            "geometry": geometry,
            "label": label,
            "asset_id": None,
            "asset_tag": None,
            "review_status": "Unreviewed",
            "reviewer": "",
        }
        for entity_type, handle, layer, geometry, label in parsed_entities[:5000]
    ]
    return {
        "id": "synthetic-demo-sample",
        "status": "Extracted",
        "file_name": SYNTHETIC_DXF_SAMPLE_NAME,
        "line_count": line_count,
        "polyline_count": polyline_count,
        "text_count": text_count,
        "unsupported_count": unsupported_count,
        "limitations": f"Synthetic read-only sample. {DXF_LIMITATIONS}",
        "entities": entities,
        "truncated": len(parsed_entities) > len(entities),
    }


@app.get("/api/v1/projects/{project_id}/dxf/{batch_id}")
def get_dxf_batch(project_id: str, batch_id: str, db: Session = Depends(get_db)):
    batch = db.get(DxfExtractionBatch, batch_id)
    if not batch or batch.project_id != project_id:
        raise HTTPException(status_code=404, detail="DXF extraction batch not found")
    total_entities = db.scalar(
        select(func.count(DxfEntity.id)).where(DxfEntity.batch_id == batch_id)
    ) or 0
    entities = db.scalars(
        select(DxfEntity).where(DxfEntity.batch_id == batch_id).order_by(DxfEntity.id).limit(5000)
    ).all()
    stored_file = db.get(StoredFile, batch.file_id) if batch.file_id else None
    return {
        "id": batch.id,
        "status": batch.status,
        "file_name": stored_file.original_filename if stored_file else "Unknown source file",
        "line_count": batch.line_count,
        "polyline_count": batch.polyline_count,
        "text_count": batch.text_count,
        "unsupported_count": batch.unsupported_count,
        "limitations": batch.limitations,
        "entities": [
            {
                "type": entity.entity_type,
                "handle": entity.handle,
                "layer": entity.layer,
                "geometry": json.loads(entity.geometry_json),
                "label": entity.label,
                "asset_id": entity.asset_id,
                "asset_tag": db.get(Asset, entity.asset_id).asset_tag if entity.asset_id and db.get(Asset, entity.asset_id) else None,
                "review_status": entity.review_status,
                "reviewer": entity.reviewer,
            }
            for entity in entities
        ],
        "truncated": total_entities > len(entities),
    }


class DxfTagMapping(BaseModel):
    asset_tag: str = Field(min_length=1, max_length=100)
    reviewer: str = Field(min_length=1, max_length=200)


@app.post("/api/v1/projects/{project_id}/dxf/{batch_id}/entities/{handle}/map")
def map_dxf_entity(
    project_id: str,
    batch_id: str,
    handle: str,
    payload: DxfTagMapping,
    db: Session = Depends(get_db),
):
    batch = db.get(DxfExtractionBatch, batch_id)
    if not batch or batch.project_id != project_id:
        raise HTTPException(status_code=404, detail="DXF extraction batch not found")
    entity = db.scalar(
        select(DxfEntity).where(DxfEntity.batch_id == batch_id, DxfEntity.handle == handle)
    )
    if not entity or entity.entity_type not in {"TEXT", "MTEXT"} or not entity.label.strip():
        raise HTTPException(status_code=404, detail="Text label was not found in this DXF batch")
    matches = db.scalars(
        select(Asset).where(Asset.project_id == project_id, Asset.asset_tag == payload.asset_tag.strip())
    ).all()
    if not matches:
        raise HTTPException(status_code=404, detail="No project asset has this exact tag")
    if len(matches) > 1:
        raise HTTPException(status_code=409, detail="Asset tag is duplicated; resolve duplicate tags before drawing assignment")
    entity.asset_id = matches[0].id
    entity.review_status = "Mapped"
    entity.reviewer = payload.reviewer
    db.commit()
    return {
        "handle": entity.handle,
        "asset_tag": matches[0].asset_tag,
        "review_status": entity.review_status,
        "reviewer": entity.reviewer,
    }


@app.get("/api/v1/assets/{asset_id}/profile")
def asset_profile(asset_id: str, db: Session = Depends(get_db)):
    asset = db.get(Asset, asset_id)
    if not asset:
        raise HTTPException(status_code=404, detail="Asset not found")
    def rows(items):
        return [{"id": item.id, "summary": getattr(item, "name", getattr(item, "title", getattr(item, "description", getattr(item, "finding_summary", ""))))} for item in items]
    return {
        "asset": {"id": asset.id, "asset_tag": asset.asset_tag, "name": asset.name, "hierarchy_level": asset.hierarchy_level, "status": asset.status},
        "documents": rows(db.scalars(select(Document).where(Document.asset_id == asset_id)).all()),
        "drawing_tags": [{"id": item.id, "tag": item.tag, "review_status": item.review_status} for item in db.scalars(select(DrawingTag).where(DrawingTag.asset_id == asset_id)).all()],
        "valves": [{"id": item.id, "valve_tag": item.valve_tag, "status": item.status} for item in db.scalars(select(Valve).where(Valve.asset_id == asset_id)).all()],
        "inspections": [{"id": item.id, "inspection_id": item.inspection_id, "status": item.status} for item in db.scalars(select(Inspection).where(Inspection.asset_id == asset_id)).all()],
        "anomalies": [{"id": item.id, "anomaly_id": item.anomaly_id, "severity": item.severity, "status": item.status} for item in db.scalars(select(Anomaly).where(Anomaly.asset_id == asset_id)).all()],
        "risks": [{"id": item.id, "risk_id": item.risk_id, "status": item.status} for item in db.scalars(select(Risk).where(Risk.asset_id == asset_id)).all()],
        "media": [{"id": item.id, "media_id": item.media_id, "file_name": item.file_name} for item in db.scalars(select(Media).where(Media.asset_id == asset_id)).all()],
    }


@app.get("/api/v1/projects/{project_id}/model")
def get_model_summary(project_id: str, db: Session = Depends(get_db)):
    model = db.scalar(select(Model3D).where(Model3D.project_id == project_id))
    if not model:
        raise HTTPException(status_code=404, detail="Synthetic 3D model not found")
    components = db.scalars(
        select(ModelComponent).where(ModelComponent.model_id == model.id)
    ).all()
    qa = db.scalars(select(ModelQA).where(ModelQA.model_id == model.id)).all()
    tasks = db.scalars(select(ModelTask).where(ModelTask.model_id == model.id).order_by(ModelTask.created_at)).all()
    placement = db.scalar(select(ModelPlacement).where(ModelPlacement.project_id == project_id))
    placed_assets = []
    if placement:
        asset_rows = db.scalars(select(Asset).where(Asset.project_id == project_id)).all()
        tag_counts: dict[str, int] = {}
        for asset in asset_rows:
            tag_counts[asset.asset_tag] = tag_counts.get(asset.asset_tag, 0) + 1
        coordinate_rows = db.scalars(
            select(CoordinateRecord)
            .where(CoordinateRecord.project_id == project_id)
            .order_by(CoordinateRecord.created_at.desc())
        ).all()
        coordinate_by_asset: dict[str, CoordinateRecord] = {}
        for record in coordinate_rows:
            if record.asset_id and record.asset_id not in coordinate_by_asset:
                coordinate_by_asset[record.asset_id] = record
        for asset in asset_rows:
            coordinate = coordinate_by_asset.get(asset.id)
            if (
                tag_counts[asset.asset_tag] != 1
                or not coordinate
                or coordinate.coordinate_system != placement.coordinate_system
                or coordinate.latitude is None
                or coordinate.longitude is None
                or coordinate.status not in {"Accepted", "Reviewed"}
            ):
                continue
            lat_delta = math.radians(coordinate.latitude - placement.survey_origin_latitude)
            lon_delta = math.radians(coordinate.longitude - placement.survey_origin_longitude)
            east_m = 6378137.0 * lon_delta * math.cos(math.radians(placement.survey_origin_latitude))
            north_m = 6378137.0 * lat_delta
            rotation = math.radians(placement.rotation_degrees)
            x = placement.model_origin_x + (
                east_m * math.cos(rotation) + north_m * math.sin(rotation)
            ) / placement.meters_per_model_unit
            z = placement.model_origin_z + (
                -east_m * math.sin(rotation) + north_m * math.cos(rotation)
            ) / placement.meters_per_model_unit
            placed_assets.append({
                "id": asset.id,
                "asset_tag": asset.asset_tag,
                "name": asset.name,
                "coordinate_system": coordinate.coordinate_system,
                "model_position": [x, placement.model_origin_y, z],
            })
    uses_synthetic_sample = model.file_name in {
        "",
        SYNTHETIC_SAMPLE_NAME,
        "synthetic-nadp-01-original.glb",
    }
    return {
        "model": {
            "id": model.id,
            "name": model.name,
            "file_name": SYNTHETIC_SAMPLE_NAME if uses_synthetic_sample else model.file_name,
            "format": "GLB" if uses_synthetic_sample else model.format,
            "status": model.status,
            "customer_review_status": model.customer_review_status,
            "specialist_status": model.specialist_status,
        },
        "components": [
            {
                "id": item.id,
                "component_tag": item.component_tag,
                "component_name": item.component_name,
                "asset_id": item.asset_id,
                "mapping_status": item.mapping_status,
                "qa_status": item.qa_status,
            }
            for item in components
        ],
        "placement": {
            "coordinate_system": placement.coordinate_system,
            "survey_origin_latitude": placement.survey_origin_latitude,
            "survey_origin_longitude": placement.survey_origin_longitude,
            "model_origin_x": placement.model_origin_x,
            "model_origin_y": placement.model_origin_y,
            "model_origin_z": placement.model_origin_z,
            "rotation_degrees": placement.rotation_degrees,
            "meters_per_model_unit": placement.meters_per_model_unit,
        } if placement else None,
        "positioned_assets": placed_assets,
        "tasks": [
            {
                "id": item.id,
                "task_type": item.task_type,
                "title": item.title,
                "assigned_to": item.assigned_to,
                "role": item.role,
                "due_date": item.due_date.isoformat() if item.due_date else None,
                "status": item.status,
                "scope": item.scope,
                "acceptance_criteria": item.acceptance_criteria,
                "review_notes": item.review_notes,
            }
            for item in tasks
        ],
        "qa": [
            {"id": item.id, "owner": item.owner, "status": item.status, "review_result": item.review_result}
            for item in qa
        ],
        "limitations": "The fictional GLB sample and uploaded GLB or self-contained glTF files can be previewed. This does not provide DWG conversion, professional modelling, or placement certification.",
    }


class ModelPlacementUpdate(BaseModel):
    coordinate_system: str = Field(min_length=1, max_length=100)
    survey_origin_latitude: float = Field(ge=-90, le=90, allow_inf_nan=False)
    survey_origin_longitude: float = Field(ge=-180, le=180, allow_inf_nan=False)
    model_origin_x: float = Field(allow_inf_nan=False)
    model_origin_y: float = Field(allow_inf_nan=False)
    model_origin_z: float = Field(allow_inf_nan=False)
    rotation_degrees: float = Field(default=0, ge=-360, le=360, allow_inf_nan=False)
    meters_per_model_unit: float = Field(default=1, gt=0, le=1000000, allow_inf_nan=False)


@app.put("/api/v1/projects/{project_id}/model/placement")
def update_model_placement(
    project_id: str,
    payload: ModelPlacementUpdate,
    db: Session = Depends(get_db),
):
    model = db.scalar(select(Model3D).where(Model3D.project_id == project_id))
    if not model:
        raise HTTPException(status_code=404, detail="3D model not found")
    placement = db.scalar(select(ModelPlacement).where(ModelPlacement.project_id == project_id))
    if not placement:
        placement = ModelPlacement(project_id=project_id)
        db.add(placement)
    for field_name, value in payload.model_dump().items():
        setattr(placement, field_name, value)
    db.commit()
    return {"status": "Saved", **payload.model_dump()}


class ModelComponentUpdate(BaseModel):
    component_tag: str = Field(min_length=1, max_length=100)
    component_name: str = Field(min_length=1, max_length=200)
    qa_status: str = Field(min_length=1, max_length=50)


@app.patch("/api/v1/model/components/{component_id}")
def update_model_component(
    component_id: str,
    payload: ModelComponentUpdate,
    db: Session = Depends(get_db),
):
    component = db.get(ModelComponent, component_id)
    if not component:
        raise HTTPException(status_code=404, detail="Model component not found")
    component.component_tag = payload.component_tag.strip()
    component.component_name = payload.component_name.strip()
    component.qa_status = payload.qa_status
    db.commit()
    return {
        "id": component.id,
        "component_tag": component.component_tag,
        "component_name": component.component_name,
        "qa_status": component.qa_status,
    }


class ModelTaskCreate(BaseModel):
    task_type: str = Field(pattern="^(Scope|Modelling|QA)$")
    title: str = Field(min_length=1, max_length=200)
    assigned_to: str = Field(min_length=1, max_length=200)
    role: str = Field(default="", max_length=100)
    due_date: date | None = None
    scope: str = Field(default="", max_length=5000)
    acceptance_criteria: str = Field(default="", max_length=5000)


class ModelTaskUpdate(BaseModel):
    assigned_to: str = Field(min_length=1, max_length=200)
    role: str = Field(default="", max_length=100)
    due_date: date | None = None
    status: str = Field(pattern="^(Not Started|Ready|In Progress|In Review|Accepted|Changes Requested|Blocked)$")
    scope: str = Field(default="", max_length=5000)
    acceptance_criteria: str = Field(default="", max_length=5000)
    review_notes: str = Field(default="", max_length=5000)


@app.post("/api/v1/projects/{project_id}/model/tasks", status_code=201)
def create_model_task(project_id: str, payload: ModelTaskCreate, db: Session = Depends(get_db)):
    model = db.scalar(select(Model3D).where(Model3D.project_id == project_id))
    if not model:
        raise HTTPException(status_code=404, detail="3D model not found")
    task = ModelTask(project_id=project_id, model_id=model.id, **payload.model_dump())
    db.add(task)
    db.commit()
    db.refresh(task)
    return {"id": task.id, "task_type": task.task_type, "title": task.title, "status": task.status}


@app.patch("/api/v1/model/tasks/{task_id}")
def update_model_task(task_id: str, payload: ModelTaskUpdate, db: Session = Depends(get_db)):
    task = db.get(ModelTask, task_id)
    if not task:
        raise HTTPException(status_code=404, detail="Model task not found")
    for field_name, value in payload.model_dump().items():
        setattr(task, field_name, value)
    db.commit()
    return {"id": task.id, "status": task.status, "assigned_to": task.assigned_to}


@app.get("/api/v1/projects/{project_id}/model/file")
def get_model_file(project_id: str, db: Session = Depends(get_db)):
    model = db.scalar(select(Model3D).where(Model3D.project_id == project_id))
    if not model:
        raise HTTPException(status_code=404, detail="3D model not found")
    if model.file_name in {"", SYNTHETIC_SAMPLE_NAME, "synthetic-nadp-01-original.glb"}:
        file_path = SYNTHETIC_SAMPLE_PATH
        file_name = SYNTHETIC_SAMPLE_NAME
    else:
        file_name = model.file_name
        if Path(file_name).name != file_name or Path(file_name).suffix.lower() not in {".glb", ".gltf"}:
            raise HTTPException(status_code=415, detail="This model file cannot be previewed")
        upload_root = Path(settings.upload_dir).resolve()
        file_path = (upload_root / file_name).resolve()
        if upload_root not in file_path.parents:
            raise HTTPException(status_code=404, detail="3D model file not found")
    if not file_path.is_file():
        raise HTTPException(status_code=404, detail="3D model file not found")
    media_type = "model/gltf-binary" if file_path.suffix.lower() == ".glb" else "model/gltf+json"
    return FileResponse(
        file_path,
        filename=file_name,
        media_type=media_type,
        headers={"X-Content-Type-Options": "nosniff"},
    )


class ModelMapping(BaseModel):
    asset_tag: str = Field(min_length=1, max_length=100)
    reviewer: str = Field(min_length=1, max_length=200)


@app.post("/api/v1/model/components/{component_id}/map")
def map_model_component(component_id: str, payload: ModelMapping, db: Session = Depends(get_db)):
    component = db.get(ModelComponent, component_id)
    if not component:
        raise HTTPException(status_code=404, detail="Model component not found")
    assets = db.scalars(
        select(Asset).where(
            Asset.project_id == component.project_id,
            Asset.asset_tag == payload.asset_tag.strip(),
        )
    ).all()
    if not assets:
        raise HTTPException(status_code=404, detail="No asset has that exact tag")
    if len(assets) > 1:
        raise HTTPException(status_code=409, detail="Asset tag is duplicated; resolve duplicate tags before model mapping")
    asset = assets[0]
    component.asset_id = asset.id
    component.mapping_status = "Mapped"
    component.qa_status = "Review"
    db.commit()
    return {"id": component.id, "asset_id": asset.id, "mapping_status": "Mapped", "reviewer": payload.reviewer}


@app.post("/api/v1/model/components/{component_id}/unmap")
def unmap_model_component(component_id: str, db: Session = Depends(get_db)):
    component = db.get(ModelComponent, component_id)
    if not component:
        raise HTTPException(status_code=404, detail="Model component not found")
    component.asset_id = None
    component.mapping_status = "Unmatched"
    component.qa_status = "Open"
    db.commit()
    return {"id": component.id, "mapping_status": "Unmatched"}


@app.post("/api/v1/projects/{project_id}/model/upload")
async def upload_model(project_id: str, file: UploadFile = File(...), db: Session = Depends(get_db)):
    if not file.filename or not file.filename.lower().endswith((".glb", ".gltf")):
        raise HTTPException(status_code=415, detail="Only GLB or glTF model files are supported")
    model = db.scalar(select(Model3D).where(Model3D.project_id == project_id))
    if not model:
        raise HTTPException(status_code=404, detail="3D model not found")
    content = await file.read(settings.max_upload_mb * 1024 * 1024 + 1)
    if len(content) > settings.max_upload_mb * 1024 * 1024:
        raise HTTPException(status_code=413, detail="Upload exceeds configured limit")
    document = model_document_from_bytes(file.filename, content)
    components = model_node_components(document)
    upload_dir = Path(settings.upload_dir)
    upload_dir.mkdir(parents=True, exist_ok=True)
    safe_name = f"{uuid4().hex}{Path(file.filename).suffix.lower()}"
    (upload_dir / safe_name).write_bytes(content)
    model.file_name = safe_name
    model.format = "GLB" if safe_name.endswith(".glb") else "glTF"
    model.status = "Uploaded"
    model.specialist_status = "Handoff Required"
    existing_components = db.scalars(
        select(ModelComponent).where(ModelComponent.model_id == model.id)
    ).all()
    components_by_tag = {component.component_tag: component for component in existing_components}
    project_assets = db.scalars(select(Asset).where(Asset.project_id == project_id)).all()
    assets_by_tag: dict[str, list[Asset]] = {}
    for asset in project_assets:
        assets_by_tag.setdefault(asset.asset_tag.strip(), []).append(asset)
    for component_tag, component_name in components:
        existing_component = components_by_tag.get(component_tag)
        if existing_component:
            existing_component.component_name = component_name
            continue
        exact_matches = assets_by_tag.get(component_tag, [])
        linked_asset = exact_matches[0] if len(exact_matches) == 1 else None
        db.add(ModelComponent(
            project_id=project_id,
            model_id=model.id,
            asset_id=linked_asset.id if linked_asset else None,
            component_tag=component_tag,
            component_name=component_name,
            mapping_status="Mapped" if linked_asset else "Unmatched",
            qa_status="Review" if linked_asset else "Open",
        ))
    db.commit()
    return {
        "model_id": model.id,
        "file_name": safe_name,
        "format": model.format,
        "status": "Uploaded",
        "component_count": len(components),
        "tagged_count": len(components),
        "matched_count": sum(1 for tag, _ in components if len(assets_by_tag.get(tag, [])) == 1),
    }


@app.post("/api/v1/model/{model_id}/review")
def review_model(model_id: str, db: Session = Depends(get_db)):
    model = db.get(Model3D, model_id)
    if not model:
        raise HTTPException(status_code=404, detail="3D model not found")
    model.specialist_status = "Reviewed"
    model.customer_review_status = "Pending"
    for qa in db.scalars(select(ModelQA).where(ModelQA.model_id == model_id)).all():
        qa.status = "Reviewed"
        qa.review_result = "Specialist handoff reviewed; customer review remains explicit."
    db.commit()
    return {"id": model.id, "specialist_status": "Reviewed", "customer_review_status": "Pending"}


@app.get("/api/v1/projects/{project_id}/management")
def management_summary(project_id: str, db: Session = Depends(get_db)):
    workshops = db.scalars(select(Workshop).where(Workshop.project_id == project_id)).all()
    actions = db.scalars(select(WorkshopAction).where(WorkshopAction.project_id == project_id)).all()
    reviews = db.scalars(select(ReviewPackage).where(ReviewPackage.project_id == project_id)).all()
    changes = db.scalars(select(ChangeRequest).where(ChangeRequest.project_id == project_id)).all()
    items = db.scalars(select(GoLiveItem).where(GoLiveItem.project_id == project_id)).all()
    blocking = [item for item in items if item.status not in {"Complete", "Accepted Exception"}]
    accepted = [item for item in items if item.status == "Accepted Exception"]
    if blocking:
        readiness = "Not ready"
    elif accepted:
        readiness = "Ready with accepted exceptions"
    else:
        readiness = "Ready"
    return {
        "workshops": [{"id": item.id, "title": item.title, "status": item.status, "workshop_date": item.workshop_date} for item in workshops],
        "actions": [{"id": item.id, "description": item.description, "owner": item.owner, "due_date": item.due_date, "status": item.status} for item in actions],
        "reviews": [{"id": item.id, "title": item.title, "reviewer": item.reviewer, "decision": item.decision, "comments": item.comments} for item in reviews],
        "changes": [{
            "id": item.id,
            "request_id": item.request_id,
            "description": item.description,
            "asset_limit_impact": item.asset_limit_impact,
            "schedule_impact_days": item.schedule_impact_days,
            "scope_assessment": item.scope_assessment,
            "decision": item.decision,
        } for item in changes],
        "go_live": [{"id": item.id, "criterion": item.criterion, "owner": item.owner, "status": item.status, "evidence": item.evidence, "waiver": item.waiver} for item in items],
        "readiness": readiness,
        "blocking_items": len(blocking),
        "accepted_exceptions": len(accepted),
    }


class ReviewDecision(BaseModel):
    reviewer: str = Field(min_length=1, max_length=200)
    decision: str
    comments: str = Field(min_length=1, max_length=2000)


@app.post("/api/v1/review-packages/{review_id}/decision")
def review_decision(review_id: str, payload: ReviewDecision, db: Session = Depends(get_db)):
    allowed = {"Pending", "Approved", "Rejected", "Approved with Exceptions"}
    if payload.decision not in allowed:
        raise HTTPException(status_code=422, detail="Invalid review decision")
    review = db.get(ReviewPackage, review_id)
    if not review:
        raise HTTPException(status_code=404, detail="Review package not found")
    review.reviewer = payload.reviewer
    review.decision = payload.decision
    review.comments = payload.comments
    db.commit()
    return {"id": review.id, "decision": review.decision, "reviewer": review.reviewer}


class ChangeDecision(BaseModel):
    decision: str
    decision_owner: str = Field(min_length=1, max_length=200)
    decision_note: str = Field(min_length=1, max_length=2000)


@app.post("/api/v1/change-requests/{request_id}/decision")
def change_decision(request_id: str, payload: ChangeDecision, db: Session = Depends(get_db)):
    allowed = {"Draft", "Submitted", "Under Review", "Approved", "Rejected", "Deferred"}
    if payload.decision not in allowed:
        raise HTTPException(status_code=422, detail="Invalid change request decision")
    request = db.scalar(select(ChangeRequest).where(ChangeRequest.request_id == request_id))
    if not request:
        raise HTTPException(status_code=404, detail="Change request not found")
    project = db.get(Project, request.project_id)
    if payload.decision == "Approved" and project:
        project.contracted_asset_limit += request.asset_limit_impact
    request.decision = payload.decision
    request.decision_owner = payload.decision_owner
    request.decision_note = payload.decision_note
    db.commit()
    return {
        "request_id": request.request_id,
        "decision": request.decision,
        "asset_limit_impact": request.asset_limit_impact,
        "schedule_impact_days": request.schedule_impact_days,
    }


class GoLiveUpdate(BaseModel):
    status: str
    evidence: str = Field(min_length=1, max_length=2000)
    waiver: str = ""
    owner: str = Field(min_length=1, max_length=200)


@app.post("/api/v1/go-live-items/{item_id}")
def update_go_live_item(item_id: str, payload: GoLiveUpdate, db: Session = Depends(get_db)):
    allowed = {"Not Started", "In Progress", "Complete", "Accepted Exception"}
    if payload.status not in allowed:
        raise HTTPException(status_code=422, detail="Invalid go-live status")
    item = db.get(GoLiveItem, item_id)
    if not item:
        raise HTTPException(status_code=404, detail="Go-live item not found")
    item.status = payload.status
    item.evidence = payload.evidence
    item.waiver = payload.waiver if payload.status == "Accepted Exception" else ""
    item.owner = payload.owner
    db.commit()
    return {"id": item.id, "status": item.status, "readiness": "Updated"}


@app.get("/api/v1/projects/{project_id}/knowledge")
def knowledge_summary(project_id: str, db: Session = Depends(get_db)):
    support = db.scalars(select(SupportRequest).where(SupportRequest.project_id == project_id)).all()
    sops = db.scalars(select(SOP).where(SOP.project_id == project_id)).all()
    training = db.scalars(select(TrainingSession).where(TrainingSession.project_id == project_id)).all()
    mentoring = db.scalars(select(MentoringTask).where(MentoringTask.project_id == project_id)).all()
    lessons = db.scalars(select(LessonLearned).where(LessonLearned.project_id == project_id)).all()
    feedback = db.scalars(select(ProductFeedback).where(ProductFeedback.project_id == project_id)).all()
    return {
        "support": [
            {
                "id": item.id,
                "request_id": item.request_id,
                "category": item.category,
                "description": item.description,
                "severity": item.severity,
                "classification": item.classification,
                "assigned_owner": item.assigned_owner,
                "status": item.status,
            }
            for item in support
        ],
        "sops": [
            {"id": item.id, "sop_id": item.sop_id, "title": item.title, "version": item.version, "status": item.status}
            for item in sops
        ],
        "training": [
            {"id": item.id, "title": item.title, "audience": item.audience, "trainer": item.trainer, "completion_status": item.completion_status}
            for item in training
        ],
        "mentoring": [
            {"id": item.id, "title": item.title, "assigned_trainee": item.assigned_trainee, "reviewer": item.reviewer, "status": item.status}
            for item in mentoring
        ],
        "lessons": [
            {"id": item.id, "title": item.title, "recommendation": item.recommendation, "owner": item.owner, "status": item.status}
            for item in lessons
        ],
        "feedback": [
            {"id": item.id, "feedback_id": item.feedback_id, "source": item.source, "observation": item.observation, "priority": item.priority, "status": item.status}
            for item in feedback
        ],
    }


class SupportUpdate(BaseModel):
    status: str
    classification: str
    assigned_owner: str = Field(min_length=1, max_length=200)
    root_cause: str = ""
    resolution: str = ""
    actor: str = "Demo Support Engineer"


@app.post("/api/v1/support/{request_id}/update")
def update_support(request_id: str, payload: SupportUpdate, db: Session = Depends(get_db)):
    status_allowed = {
        "New", "Triage", "In Progress", "Awaiting Customer", "Data Fix Pending",
        "Bug Raised", "Verification", "Resolved", "Closed",
    }
    class_allowed = {"Triage", "Data Correction", "Software Defect", "How-to", "Other"}
    if payload.status not in status_allowed:
        raise HTTPException(status_code=422, detail="Invalid support status")
    if payload.classification not in class_allowed:
        raise HTTPException(status_code=422, detail="Invalid support classification")
    request = db.scalar(select(SupportRequest).where(SupportRequest.request_id == request_id))
    if not request:
        raise HTTPException(status_code=404, detail="Support request not found")
    before = request.status
    request.status = payload.status
    request.classification = payload.classification
    request.assigned_owner = payload.assigned_owner
    request.root_cause = payload.root_cause
    request.resolution = payload.resolution
    if payload.status == "Closed":
        request.closure_date = date.today()
    db.add(SupportHistory(
        support_request_id=request.id,
        actor=payload.actor,
        action="Triage or resolution update",
        before_status=before,
        after_status=payload.status,
        note=f"{payload.classification}: {payload.resolution or payload.root_cause or 'Status updated'}",
    ))
    db.commit()
    return {
        "request_id": request.request_id,
        "classification": request.classification,
        "status": request.status,
        "closure_date": request.closure_date,
    }


@app.post("/api/v1/projects/{project_id}/ai/draft-summary")
def draft_ai_summary(project_id: str, db: Session = Depends(get_db)):
    support_count = db.scalar(
        select(func.count(SupportRequest.id)).where(SupportRequest.project_id == project_id)
    ) or 0
    open_support = db.scalar(
        select(func.count(SupportRequest.id)).where(
            SupportRequest.project_id == project_id,
            SupportRequest.status.not_in(["Resolved", "Closed"]),
        )
    ) or 0
    feedback_count = db.scalar(
        select(func.count(ProductFeedback.id)).where(ProductFeedback.project_id == project_id)
    ) or 0
    return {
        "label": "Draft suggestion - review required",
        "summary": (
            f"The project has {support_count} synthetic support request(s), "
            f"{open_support} currently open, and {feedback_count} product insight(s). "
            "Review support classification and evidence before customer communication."
        ),
        "external_ai_used": False,
        "data_source": "Stored synthetic project records only",
    }


def csv_response(title: str, fieldnames: list[str], rows: list[dict]) -> StreamingResponse:
    buffer = io.StringIO()
    buffer.write("DEMO / SYNTHETIC DATA\n")
    buffer.write(f"{title}\n")
    buffer.write("North Atlantic Offshore Operations (NAOO) / NADP-01\n")
    buffer.write(f"Generated, {datetime.now(timezone.utc).isoformat()}\n")
    buffer.write("\n")
    writer = csv.DictWriter(buffer, fieldnames=fieldnames)
    writer.writeheader()
    writer.writerows(rows)
    buffer.seek(0)
    return StreamingResponse(
        iter([buffer.getvalue().encode("utf-8-sig")]),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{title.lower().replace(" ", "-")}.csv"'},
    )


@app.get("/api/v1/projects/{project_id}/reports/project-summary.csv")
def project_summary_report(project_id: str, db: Session = Depends(get_db)):
    project = db.get(Project, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    facility = db.scalar(select(Facility).where(Facility.project_id == project_id))
    takeoff = db.scalar(
        select(func.coalesce(func.sum(Structure.estimated_asset_count), 0)).join(
            Facility, Structure.facility_id == Facility.id
        ).where(Facility.project_id == project_id)
    ) or 0
    asset_count = db.scalar(select(func.count(Asset.id)).where(Asset.project_id == project_id)) or 0
    return csv_response(
        "OFI-AIP Project Implementation Summary",
        ["field", "value"],
        [
            {"field": "Customer", "value": "North Atlantic Offshore Operations"},
            {"field": "Facility", "value": facility.name if facility else ""},
            {"field": "Project", "value": project.name},
            {"field": "Project code", "value": project.code},
            {"field": "Implementation phase", "value": project.phase},
            {"field": "Contracted asset limit", "value": project.contracted_asset_limit},
            {"field": "Structure take-off", "value": takeoff},
            {"field": "Imported asset records", "value": asset_count},
            {"field": "Target go-live", "value": project.target_go_live.isoformat() if project.target_go_live else ""},
        ],
    )


@app.get("/api/v1/projects/{project_id}/reports/quality.csv")
def quality_report(project_id: str, db: Session = Depends(get_db)):
    summary = quality_summary(project_id, db)
    issues = db.scalars(select(QualityIssue).where(QualityIssue.project_id == project_id)).all()
    rows = [{
        "issue_id": item.id,
        "rule_id": item.rule_id,
        "rule_name": item.rule_name,
        "entity_id": item.entity_id,
        "severity": item.severity,
        "status": item.status,
        "owner": item.owner,
        "evidence": item.evidence,
        "suggested_action": item.suggested_action,
        "resolution_note": item.resolution_note,
    } for item in issues]
    rows.append({
        "issue_id": "QUALITY-SUMMARY",
        "rule_id": "",
        "rule_name": "Transparent score formula",
        "entity_id": "",
        "severity": "",
        "status": f"Score={summary['score']}; open={summary['open_issue_count']}",
        "owner": "",
        "evidence": f"Denominator={summary['denominator']}",
        "suggested_action": summary["formula"],
        "resolution_note": "",
    })
    return csv_response(
        "OFI-AIP Data Quality Report",
        ["issue_id", "rule_id", "rule_name", "entity_id", "severity", "status", "owner", "evidence", "suggested_action", "resolution_note"],
        rows,
    )


@app.get("/api/v1/projects/{project_id}/reports/support.csv")
def support_report(project_id: str, db: Session = Depends(get_db)):
    requests = db.scalars(select(SupportRequest).where(SupportRequest.project_id == project_id)).all()
    return csv_response(
        "OFI-AIP Post-Go-Live Support Report",
        ["request_id", "category", "classification", "severity", "owner", "status", "root_cause", "resolution"],
        [{
            "request_id": item.request_id,
            "category": item.category,
            "classification": item.classification,
            "severity": item.severity,
            "owner": item.assigned_owner,
            "status": item.status,
            "root_cause": item.root_cause,
            "resolution": item.resolution,
        } for item in requests],
    )


@app.get("/api/v1/projects/{project_id}/reports/management.csv")
def management_report(project_id: str, db: Session = Depends(get_db)):
    payload = management_summary(project_id, db)
    rows = []
    for review in payload["reviews"]:
        rows.append({"record_type": "Review", "record_id": review["title"], "status": review["decision"], "impact": "", "owner": review["reviewer"]})
    for change in payload["changes"]:
        rows.append({"record_type": "Change", "record_id": change["request_id"], "status": change["decision"], "impact": f"{change['asset_limit_impact']} assets / {change['schedule_impact_days']} days", "owner": ""})
    for item in payload["go_live"]:
        rows.append({"record_type": "Go-live", "record_id": item["criterion"], "status": item["status"], "impact": "", "owner": item["owner"]})
    return csv_response(
        "OFI-AIP Management Report",
        ["record_type", "record_id", "status", "impact", "owner"],
        rows,
    )


@app.get("/api/v1/projects/{project_id}/reports/assets.xlsx")
def assets_report(project_id: str, db: Session = Depends(get_db)):
    from openpyxl import Workbook

    assets = db.scalars(select(Asset).where(Asset.project_id == project_id).order_by(Asset.asset_tag)).all()
    workbook = Workbook()
    worksheet = workbook.active
    worksheet.title = "Assets"
    worksheet.append(["DEMO / SYNTHETIC DATA"])
    worksheet.append(["OFI-AIP Asset Register Report"])
    worksheet.append(["North Atlantic Offshore Operations (NAOO) / NADP-01"])
    worksheet.append(["Generated", datetime.now(timezone.utc).isoformat()])
    worksheet.append([])
    worksheet.append(["asset_tag", "name", "hierarchy_level", "asset_class", "sap_id", "status", "source_package", "source_row"])
    for item in assets:
        worksheet.append([item.asset_tag, item.name, item.hierarchy_level, item.asset_class, item.sap_id or "", item.status, item.source_package, item.source_row])
    output = io.BytesIO()
    workbook.save(output)
    output.seek(0)
    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="ofi-aip-assets.xlsx"'},
    )


@app.get("/api/v1/projects/{project_id}/audit")
def audit_events(project_id: str, db: Session = Depends(get_db)):
    events = db.scalars(
        select(AuditEvent).where(AuditEvent.project_id == project_id).order_by(AuditEvent.created_at.desc())
    ).all()
    return [
        {
            "id": item.id,
            "actor": item.actor,
            "action": item.action,
            "entity_type": item.entity_type,
            "entity_id": item.entity_id,
            "before_summary": item.before_summary,
            "after_summary": item.after_summary,
            "comment": item.comment,
            "timestamp": item.created_at,
        }
        for item in events
    ]


class IssueResolution(BaseModel):
    status: str
    resolution_note: str = Field(min_length=1, max_length=2000)
    resolved_by: str = Field(min_length=1, max_length=200)
    actor: str = "Demo Implementation Engineer"


@app.post("/api/v1/projects/{project_id}/quality/audit")
def run_quality_audit(project_id: str, db: Session = Depends(get_db)):
    project = db.get(Project, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    assets = db.scalars(select(Asset).where(Asset.project_id == project_id)).all()
    rules = [
        ("DQ-001", "Duplicate asset tags", "Uniqueness", "High"),
        ("DQ-002", "Missing asset parent", "Completeness", "Medium"),
        ("DQ-003", "Parent reference not found", "Referential integrity", "Critical"),
        ("DQ-004", "SAP identifier missing", "Completeness", "Medium"),
        ("DQ-005", "Asset count above contractual limit", "Scope", "Critical"),
    ]
    for rule_id, name, category, severity in rules:
        existing_rule = db.scalar(
            select(QualityRule).where(QualityRule.project_id == project_id, QualityRule.rule_id == rule_id)
        )
        if not existing_rule:
            db.add(QualityRule(
                project_id=project_id,
                rule_id=rule_id,
                name=name,
                category=category,
                severity=severity,
                description=f"Deterministic rule {rule_id}: {name}.",
            ))
    db.flush()
    open_findings = db.scalars(
        select(QualityIssue).where(QualityIssue.project_id == project_id, QualityIssue.status.in_(["Open", "In Progress", "Awaiting Customer", "Reopened"]))
    ).all()
    if not open_findings:
        tag_groups: dict[str, list[Asset]] = {}
        for asset in assets:
            tag_groups.setdefault(asset.asset_tag, []).append(asset)
        for tag, duplicates in tag_groups.items():
            if len(duplicates) > 1:
                db.add(QualityIssue(
                    project_id=project_id,
                    rule_id="DQ-001",
                    rule_name="Duplicate asset tags",
                    entity_type="Asset",
                    entity_id=tag,
                    description=f"The asset tag {tag} appears in {len(duplicates)} records.",
                    severity="High",
                    evidence=f"Duplicate asset records: {', '.join(item.id for item in duplicates)}",
                    suggested_action="Confirm which source record is authoritative, then reconcile or map explicitly.",
                    owner="Demo Implementation Engineer",
                ))
        for asset in assets:
            if asset.hierarchy_level != "Facility" and not asset.parent_id:
                db.add(QualityIssue(
                    project_id=project_id,
                    rule_id="DQ-002",
                    rule_name="Missing asset parent",
                    entity_type="Asset",
                    entity_id=asset.asset_tag,
                    description=f"Asset {asset.asset_tag} has no parent in the configured hierarchy.",
                    severity="Medium",
                    evidence=f"Source row {asset.source_row or 'not recorded'}",
                    suggested_action="Link the asset to the approved parent or record a customer-reviewed exception.",
                    owner="Demo Implementation Engineer",
                ))
            if asset.sap_id is None or not asset.sap_id.strip():
                db.add(QualityIssue(
                    project_id=project_id,
                    rule_id="DQ-004",
                    rule_name="SAP identifier missing",
                    entity_type="Asset",
                    entity_id=asset.asset_tag,
                    description=f"Asset {asset.asset_tag} does not have a SAP identifier.",
                    severity="Medium",
                    evidence=f"Asset source package: {asset.source_package or 'not recorded'}",
                    suggested_action="Reconcile against the SAP equipment export and retain the source trace.",
                    owner="Demo Implementation Engineer",
                ))
        asset_ids = {asset.id for asset in assets}
        for asset in assets:
            if asset.parent_id and asset.parent_id not in asset_ids:
                db.add(QualityIssue(
                    project_id=project_id,
                    rule_id="DQ-003",
                    rule_name="Parent reference not found",
                    entity_type="Asset",
                    entity_id=asset.asset_tag,
                    description=f"Asset {asset.asset_tag} references a parent that does not exist.",
                    severity="Critical",
                    evidence=f"Parent ID {asset.parent_id}",
                    suggested_action="Correct the parent mapping or restore the missing parent record.",
                    owner="Demo Implementation Engineer",
                ))
        takeoff = db.scalar(
            select(func.coalesce(func.sum(Structure.estimated_asset_count), 0)).join(
                Facility, Structure.facility_id == Facility.id
            ).where(Facility.project_id == project_id)
        ) or 0
        if takeoff > project.contracted_asset_limit:
            db.add(QualityIssue(
                project_id=project_id,
                rule_id="DQ-005",
                rule_name="Asset count above contractual limit",
                entity_type="Project",
                entity_id=project.code,
                description=f"Structure take-off is {takeoff}, above the contracted limit of {project.contracted_asset_limit}.",
                severity="Critical",
                evidence=f"Take-off: {takeoff}; contractual limit: {project.contracted_asset_limit}",
                suggested_action="Initiate change control; do not silently expand contracted scope.",
                owner="Demo Project Manager",
            ))
    db.commit()
    return quality_summary(project_id, db)


def quality_summary(project_id: str, db: Session) -> dict:
    issues = db.scalars(select(QualityIssue).where(QualityIssue.project_id == project_id)).all()
    open_statuses = {"Open", "In Progress", "Awaiting Customer", "Reopened"}
    open_issues = [issue for issue in issues if issue.status in open_statuses]
    penalties = {"Critical": 25, "High": 15, "Medium": 8, "Low": 3, "Informational": 0}
    denominator = max(db.scalar(select(func.count(Asset.id)).where(Asset.project_id == project_id)) or 0, 1)
    penalty_total = sum(penalties.get(issue.severity, 0) for issue in open_issues)
    score = max(0, 100 - (penalty_total * 100 // denominator))
    counts = {
        severity: sum(1 for issue in open_issues if issue.severity == severity)
        for severity in ("Critical", "High", "Medium", "Low", "Informational")
    }
    return {
        "formula": "100 - (sum(open finding penalties / asset count) * 100); penalties: Critical 25, High 15, Medium 8, Low 3, Informational 0.",
        "denominator": denominator,
        "penalty_total": penalty_total,
        "score": score,
        "issue_counts": counts,
        "open_issue_count": len(open_issues),
    }


@app.get("/api/v1/projects/{project_id}/quality")
def get_quality(project_id: str, db: Session = Depends(get_db)):
    summary = quality_summary(project_id, db)
    issues = db.scalars(
        select(QualityIssue).where(QualityIssue.project_id == project_id).order_by(QualityIssue.created_at.desc())
    ).all()
    summary["issues"] = [
        {
            "id": item.id,
            "rule_id": item.rule_id,
            "rule_name": item.rule_name,
            "entity_type": item.entity_type,
            "entity_id": item.entity_id,
            "description": item.description,
            "severity": item.severity,
            "evidence": item.evidence,
            "suggested_action": item.suggested_action,
            "owner": item.owner,
            "status": item.status,
            "resolution_note": item.resolution_note,
        }
        for item in issues
    ]
    return summary


@app.post("/api/v1/quality/issues/{issue_id}/resolve")
def resolve_issue(issue_id: str, payload: IssueResolution, db: Session = Depends(get_db)):
    allowed = {"Open", "In Progress", "Awaiting Customer", "Resolved", "Accepted Exception", "Reopened"}
    if payload.status not in allowed:
        raise HTTPException(status_code=422, detail="Invalid quality issue status")
    issue = db.get(QualityIssue, issue_id)
    if not issue:
        raise HTTPException(status_code=404, detail="Quality issue not found")
    before = issue.status
    issue.status = payload.status
    issue.resolution_note = payload.resolution_note
    issue.resolved_by = payload.resolved_by
    issue.resolved_date = datetime.now(timezone.utc) if payload.status in {"Resolved", "Accepted Exception"} else None
    db.add(QualityIssueHistory(
        issue_id=issue.id,
        actor=payload.actor,
        action="Status changed",
        before_status=before,
        after_status=payload.status,
        note=payload.resolution_note,
    ))
    db.commit()
    return {"id": issue.id, "status": issue.status, "resolution_note": issue.resolution_note}


@app.post("/api/v1/projects/{project_id}/reconciliation")
def reconcile_identifiers(project_id: str, db: Session = Depends(get_db)):
    assets = db.scalars(select(Asset).where(Asset.project_id == project_id)).all()
    tag_matches: dict[str, list[Asset]] = {}
    sap_matches: dict[str, list[Asset]] = {}
    for asset in assets:
        if asset.asset_tag and asset.asset_tag.strip():
            tag_matches.setdefault(asset.asset_tag.strip(), []).append(asset)
        if asset.sap_id and asset.sap_id.strip():
            sap_matches.setdefault(asset.sap_id.strip(), []).append(asset)
    unique_asset_tags = {tag: matches[0] for tag, matches in tag_matches.items() if len(matches) == 1}
    unique_sap_ids = {identifier: matches[0] for identifier, matches in sap_matches.items() if len(matches) == 1}
    db.query(IdentifierMapping).filter(IdentifierMapping.project_id == project_id).delete(synchronize_session=False)
    matched_asset_tags = 0
    matched_sap_ids = 0
    for identifier, asset in unique_asset_tags.items():
        db.add(IdentifierMapping(
            project_id=project_id,
            asset_id=asset.id,
            source_type="Customer Asset Tag",
            source_identifier=identifier,
            normalized_identifier=asset.asset_tag,
            method="Exact",
            confidence="Calculated",
            reviewer="Deterministic reconciliation",
            status="Matched",
        ))
        matched_asset_tags += 1
    for identifier, asset in unique_sap_ids.items():
        db.add(IdentifierMapping(
            project_id=project_id,
            asset_id=asset.id,
            source_type="SAP Equipment ID",
            source_identifier=identifier,
            normalized_identifier=asset.asset_tag,
            method="Exact",
            confidence="Calculated",
            reviewer="Deterministic reconciliation",
            status="Matched",
        ))
        matched_sap_ids += 1
    drawing_tags = db.scalars(select(DrawingTag).where(DrawingTag.project_id == project_id)).all()
    matched_drawing_tags = 0
    unmatched_drawing_tags = []
    for drawing_tag in drawing_tags:
        asset = unique_asset_tags.get(drawing_tag.tag.strip())
        drawing_tag.asset_id = asset.id if asset else None
        drawing_tag.review_status = "Matched" if asset else "Unmatched"
        if asset:
            db.add(IdentifierMapping(
                project_id=project_id,
                asset_id=asset.id,
                source_type="P&ID Tag",
                source_identifier=drawing_tag.tag.strip(),
                normalized_identifier=asset.asset_tag,
                method="Exact",
                confidence="Calculated",
                reviewer="Deterministic reconciliation",
                status="Matched",
            ))
            matched_drawing_tags += 1
        else:
            unmatched_drawing_tags.append(drawing_tag.tag)
    db.commit()
    return {
        "matched_asset_tags": matched_asset_tags,
        "matched_sap_ids": matched_sap_ids,
        "matched_drawing_tags": matched_drawing_tags,
        "unmatched_drawing_tags": sorted(unmatched_drawing_tags),
        "missing_sap_asset_tags": sorted(asset.asset_tag for asset in assets if not asset.sap_id or not asset.sap_id.strip()),
        "duplicate_asset_tags": sorted(tag for tag, matches in tag_matches.items() if len(matches) > 1),
        "duplicate_sap_ids": sorted(identifier for identifier, matches in sap_matches.items() if len(matches) > 1),
        "method": "Exact identifier match only; no AI guesses.",
    }


@app.get("/api/v1/projects/{project_id}/dashboard")
def project_dashboard(project_id: str, db: Session = Depends(get_db)):
    project = db.get(Project, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    validated_assets = db.scalar(
        select(func.count(Asset.id)).where(Asset.project_id == project_id, Asset.status == "Validated")
    ) or 0
    asset_count = db.scalar(select(func.count(Asset.id)).where(Asset.project_id == project_id)) or 0
    facility = db.scalar(select(Facility).where(Facility.project_id == project_id))
    takeoff = db.scalar(
        select(func.coalesce(func.sum(Structure.estimated_asset_count), 0)).join(
            Facility, Structure.facility_id == Facility.id
        ).where(Facility.project_id == project_id)
    ) or 0
    data_requests = db.scalars(
        select(DataRequest).where(DataRequest.project_id == project_id).order_by(DataRequest.due_date, DataRequest.package_name)
    ).all()
    modules = db.scalars(
        select(ImplementationModule).where(ImplementationModule.project_id == project_id)
    ).all()
    milestones = db.scalars(
        select(Milestone).where(Milestone.project_id == project_id).order_by(Milestone.target_date)
    ).all()
    quality = quality_summary(project_id, db)
    open_statuses = {"Open", "In Progress", "Awaiting Customer", "Reopened"}
    open_issues = db.scalars(
        select(QualityIssue).where(
            QualityIssue.project_id == project_id,
            QualityIssue.status.in_(open_statuses),
        ).order_by(QualityIssue.created_at.desc())
    ).all()
    completed_modules = sum(1 for module in modules if module.status == "Complete")
    received_packages = sum(1 for request in data_requests if request.status in {"Received", "Under Review", "Accepted"})
    outstanding_packages = sum(
        1 for request in data_requests
        if request.required and request.status not in {"Received", "Under Review", "Accepted"}
    )
    if open_issues:
        next_action = f"Resolve {len(open_issues)} open data-quality findings"
    elif outstanding_packages:
        next_action = f"Follow up on {outstanding_packages} outstanding data packages"
    elif validated_assets < takeoff:
        next_action = "Validate the remaining asset records"
    else:
        next_action = "Review the next project milestone"
    return {
        "project": {
            "id": project.id,
            "name": project.name,
            "code": project.code,
            "phase": project.phase,
            "status": project.status,
            "project_manager": project.project_manager,
            "implementation_lead": project.implementation_lead,
            "target_go_live": project.target_go_live,
        },
        "facility": {"name": facility.name, "code": facility.code} if facility else None,
        "contracted_asset_limit": project.contracted_asset_limit,
        "takeoff_asset_count": takeoff,
        "takeoff_over_limit": takeoff > project.contracted_asset_limit,
        "asset_record_count": asset_count,
        "validated_asset_count": validated_assets,
        "data_packages": {
            "required": len([request for request in data_requests if request.required]),
            "received": received_packages,
            "outstanding": outstanding_packages,
            "requests": [
                {
                    "name": request.package_name,
                    "type": request.package_type,
                    "status": request.status,
                    "due_date": request.due_date,
                }
                for request in data_requests
            ],
        },
        "modules": {
            "total": len(modules),
            "complete": completed_modules,
            "items": [{"name": module.name, "status": module.status, "owner": module.owner} for module in modules],
        },
        "milestones": [
            {"name": milestone.name, "target_date": milestone.target_date, "status": milestone.status}
            for milestone in milestones
        ],
        "quality": quality,
        "open_findings": [
            {
                "id": issue.id,
                "title": issue.rule_name,
                "asset": issue.entity_id,
                "severity": issue.severity,
                "status": issue.status,
                "action": issue.suggested_action,
            }
            for issue in open_issues[:5]
        ],
        "next_recommended_action": next_action,
    }


@app.post("/api/v1/demo/seed")
def seed_demo(db: Session = Depends(get_db)):
    seed_demo_data(db)
    return {"status": "seeded", "customer": "North Atlantic Offshore Operations"}


@app.post("/api/v1/demo/reset")
def reset_demo(db: Session = Depends(get_db)):
    preserved_tables = {AuthUser.__table__, AuthSession.__table__}
    reset_tables = [table for table in Base.metadata.sorted_tables if table not in preserved_tables]
    Base.metadata.drop_all(bind=engine, tables=reset_tables)
    Base.metadata.create_all(bind=engine)
    seed_demo_data(SessionLocal())
    return {"status": "reset", "demo": "Synthetic data restored"}


