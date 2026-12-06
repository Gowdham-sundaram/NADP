import { lazy, Suspense, useEffect, useMemo, useRef, useState, type FormEvent, type ReactNode } from "react";
import { API_BASE, api } from "./api";
import type { CoordinateResponse } from "./LocationMap";
import { DEMO_SITE_LOCATION } from "./siteLocation";
import { isDefaultDemoModel, REFERENCE_MODEL } from "./referenceModel";
import DxfPreview, { type DxfEntity } from "./DxfPreview";

const LocationMap = lazy(() => import("./LocationMap"));
const ModelPreview = lazy(() => import("./ModelPreview"));

type Asset = {
  id: string;
  asset_tag: string;
  name: string;
  asset_class?: string;
  hierarchy_level: string;
  parent_id?: string | null;
  parent_asset_tag?: string | null;
  structure_id?: string | null;
  sap_id?: string | null;
  latitude?: number | null;
  longitude?: number | null;
  status: string;
  source_package?: string | null;
};
type Onboarding = {
  customer: { id: string; display_name: string; synthetic: boolean } | null;
  project: { id: string; name: string; code: string; status: string; phase: string; project_manager: string; implementation_lead: string; target_go_live: string | null; contracted_asset_limit: number };
  facilities: Array<{ id: string; name: string; code: string; description: string }>;
  structures: Array<{ id: string; facility_id: string; name: string; code: string; estimated_asset_count: number; count_status: string }>;
  kickoff_checklist: Array<{ item: string; status: string }>;
  synthetic_data_sources: Array<{ source: string; examples: string; formats: string }>;
};
type DataRequest = { id: string; package_name: string; package_type: string; required: boolean; due_date: string | null; received_date: string | null; status: string };
type ReceivedFile = {
  id: string;
  file_name: string;
  mime_type: string;
  size_bytes: number;
  checksum_sha256: string;
  package_name: string;
  package_type: string;
  revision: string;
  status: string;
  received_at: string;
};
type CsvPreview = {
  columns: string[];
  target_fields: string[];
  rows: Array<{ source_row: string; values: Record<string, string>; mapped_values: Record<string, string>; errors: string[] }>;
  accepted_rows: number;
  rejected_rows: number;
  file_name: string;
  checksum: string;
};
type QualityIssue = { id: string; rule_id: string; rule_name: string; entity_type: string; entity_id: string; description: string; severity: string; evidence: string; suggested_action: string; owner: string; status: string; resolution_note: string };
type QualitySummary = { score: number; open_issue_count: number; issue_counts: Record<string, number>; issues: QualityIssue[] };
type HierarchyData = { asset_count: number; issue_count: number; duplicate_tag_count: number; items: Array<Asset & { issues: string[] }> };
type EngineeringData = {
  documents: Array<{ document_id: string; title: string; document_type: string; revision: string; status: string }>;
  drawing_tags: Array<{ tag: string; asset_id: string | null; review_status: string }>;
  valves: Array<{ valve_tag: string; valve_type: string; status: string }>;
  inspections: Array<{ inspection_id: string; inspection_type: string; status: string }>;
  work_packs: Array<{ work_pack_id: string; title: string; status: string; owner: string }>;
  anomalies: Array<{ anomaly_id: string; category: string; severity: string; status: string }>;
  risks: Array<{ risk_id: string; likelihood: string; consequence: string; status: string }>;
  media: Array<{ media_id: string; media_type: string; file_name: string }>;
};

type Props = {
  active: string;
  projectId: string;
  projectName: string;
  assets: Asset[];
  coordinates: CoordinateResponse | null;
  onRefresh: () => void;
  onNavigate: (page: string) => void;
  readOnly: boolean;
  onProjectSelected: (projectId: string) => void;
};

const importFields = [
  { key: "asset_tag", label: "Asset tag", required: true },
  { key: "name", label: "Asset name", required: true },
  { key: "hierarchy_level", label: "Hierarchy level", required: true },
  { key: "asset_class", label: "Asset class", required: false },
  { key: "sap_id", label: "SAP / source ID", required: false },
  { key: "parent_asset_tag", label: "Parent asset tag", required: false },
  { key: "latitude", label: "Latitude", required: false },
  { key: "longitude", label: "Longitude", required: false },
] as const;

const dataRequestStatuses = ["Not Requested", "Requested", "Partially Received", "Received", "Under Review", "Accepted", "Rejected", "Superseded"];

function requestError(error: unknown) {
  return error instanceof Error ? error.message : "The request failed.";
}

function statusStyle(status: string) {
  if (["Complete", "Accepted", "Received", "Reviewed", "Resolved"].includes(status)) return "status-good";
  if (["Critical", "Rejected", "Exception", "Action required", "Missing", "Unmatched", "Ambiguous"].includes(status)) return "status-danger";
  if (["Requested", "Under Review", "In progress", "Open", "In Progress", "Not Requested"].includes(status)) return "status-warn";
  return "status-neutral";
}

function Status({ value }: { value: string }) {
  return <span className={`status-pill ${statusStyle(value)}`}>{value}</span>;
}

function WorkflowHeader({ eyebrow, title, description, action }: { eyebrow: string; title: string; description: string; action?: ReactNode }) {
  return (
    <div className="workflow-header">
      <div><p className="section-kicker">{eyebrow}</p><h2>{title}</h2><p>{description}</p></div>
      {action}
    </div>
  );
}

function Alert({ message, kind = "error" }: { message: string; kind?: "error" | "success" }) {
  return message ? <div className={`workflow-alert workflow-alert-${kind}`} role={kind === "error" ? "alert" : "status"}>{message}</div> : null;
}

function OnboardingWorkspace({ projectId, onNavigate, onProjectSelected }: Pick<Props, "projectId" | "onNavigate" | "onProjectSelected">) {
  const [onboarding, setOnboarding] = useState<Onboarding | null>(null);
  const [requests, setRequests] = useState<DataRequest[]>([]);
  const [customers, setCustomers] = useState<Array<{ id: string; display_name: string }>>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [customerName, setCustomerName] = useState("");
  const [customerDisplayName, setCustomerDisplayName] = useState("");
  const [projectName, setProjectName] = useState("");
  const [projectCode, setProjectCode] = useState("");
  const [customerId, setCustomerId] = useState("");
  const [assetLimit, setAssetLimit] = useState("250");
  const [projectManager, setProjectManager] = useState("");
  const [implementationLead, setImplementationLead] = useState("");
  const [targetDate, setTargetDate] = useState("");
  const [facilityName, setFacilityName] = useState("");
  const [facilityCode, setFacilityCode] = useState("");
  const [selectedFacility, setSelectedFacility] = useState("");
  const [structureName, setStructureName] = useState("");
  const [structureCode, setStructureCode] = useState("");
  const [structureCount, setStructureCount] = useState("0");
  const [requestName, setRequestName] = useState("");
  const [requestType, setRequestType] = useState("Asset Register");
  const [requestDueDate, setRequestDueDate] = useState("");

  async function load() {
    setLoading(true);
    setError("");
    try {
      const [setup, packageRequests, customerRows] = await Promise.all([
        api<Onboarding>(`/projects/${projectId}/onboarding`),
        api<DataRequest[]>(`/projects/${projectId}/data-requests`),
        api<Array<{ id: string; display_name: string }>>("/customers"),
      ]);
      setOnboarding(setup);
      setRequests(packageRequests);
      setCustomers(customerRows);
      setCustomerId((current) => current || customerRows[0]?.id || "");
      setSelectedFacility(setup.facilities[0]?.id ?? "");
    } catch (reason) {
      setError(requestError(reason));
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => { void load(); }, [projectId]);

  async function submitCustomer(event: FormEvent) {
    event.preventDefault();
    setError("");
    setNotice("");
    try {
      const customer = await api<{ id: string }>("/customers", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ name: customerName, display_name: customerDisplayName || customerName }),
      });
      setCustomers((items) => [...items, { id: customer.id, display_name: customerDisplayName || customerName }]);
      setCustomerId(customer.id);
      setCustomerName("");
      setCustomerDisplayName("");
      setNotice("Synthetic customer created. Create a project and capture its kickoff details next.");
    } catch (reason) {
      setError(requestError(reason));
    }
  }

  async function submitProject(event: FormEvent) {
    event.preventDefault();
    setError("");
    setNotice("");
    try {
      const project = await api<{ id: string }>("/projects", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          customer_id: customerId,
          name: projectName,
          code: projectCode,
          contracted_asset_limit: Number(assetLimit),
          project_manager: projectManager,
          implementation_lead: implementationLead,
          target_go_live: targetDate || null,
        }),
      });
      onProjectSelected(project.id);
      setNotice("Project created with the kickoff checklist, eight delivery modules, milestones, scope baseline and initial data requests.");
    } catch (reason) {
      setError(requestError(reason));
    }
  }

  async function submitFacility(event: FormEvent) {
    event.preventDefault();
    setError("");
    try {
      await api("/facilities", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ project_id: projectId, name: facilityName, code: facilityCode, description: "Synthetic facility for project implementation." }),
      });
      setFacilityName("");
      setFacilityCode("");
      setNotice("Facility added to the project.");
      await load();
    } catch (reason) {
      setError(requestError(reason));
    }
  }

  async function submitStructure(event: FormEvent) {
    event.preventDefault();
    setError("");
    try {
      await api("/structures", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          facility_id: selectedFacility,
          name: structureName,
          code: structureCode,
          estimated_asset_count: Number(structureCount),
          count_status: "Preliminary",
        }),
      });
      setStructureName("");
      setStructureCode("");
      setStructureCount("0");
      setNotice("Structure take-off saved. Confirmed counts should be customer-reviewed before scope is expanded.");
      await load();
    } catch (reason) {
      setError(requestError(reason));
    }
  }

  async function submitRequest(event: FormEvent) {
    event.preventDefault();
    setError("");
    try {
      await api(`/projects/${projectId}/data-requests`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ package_name: requestName, package_type: requestType, required: true, due_date: requestDueDate || null }),
      });
      setRequestName("");
      setRequestDueDate("");
      setNotice("Data request added to the customer delivery register.");
      await load();
    } catch (reason) {
      setError(requestError(reason));
    }
  }

  async function changeRequestStatus(requestId: string, status: string) {
    setError("");
    try {
      await api(`/data-requests/${requestId}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ status }),
      });
      await load();
    } catch (reason) {
      setError(requestError(reason));
    }
  }

  const unfinished = onboarding?.kickoff_checklist.filter((item) => item.status !== "Complete").length ?? 0;
  return (
    <div className="workflow-stack">
      <Alert message={error} />
      <Alert message={notice} kind="success" />
      <section className="workflow-card">
        <WorkflowHeader eyebrow="CUSTOMER KICKOFF" title="Onboarding & implementation setup" description="Capture the delivery baseline, project contacts, and site structure, then turn the kickoff into tracked next steps." action={<span className="workflow-progress">{unfinished === 0 ? "Kickoff ready" : `${unfinished} setup items open`}</span>} />
        {loading && <p className="workflow-muted">Loading the project setup…</p>}
        {onboarding && (
          <>
            <div className="onboarding-facts">
              <div><small>CUSTOMER</small><strong>{onboarding.customer?.display_name ?? "Not assigned"}</strong></div>
              <div><small>PROJECT CODE</small><strong>{onboarding.project.code}</strong></div>
              <div><small>CONTRACTED ASSET LIMIT</small><strong>{onboarding.project.contracted_asset_limit.toLocaleString()}</strong></div>
              <div><small>TARGET GO-LIVE</small><strong>{onboarding.project.target_go_live ?? "Not scheduled"}</strong></div>
            </div>
            <div className="workflow-two-col">
              <div>
                <h3 className="workflow-subtitle">Kickoff checklist</h3>
                <div className="kickoff-list">
                  {onboarding.kickoff_checklist.map((item) => <div className="kickoff-item" key={item.item}><span className={item.status === "Complete" ? "checkmark checkmark-done" : "checkmark"}>{item.status === "Complete" ? "✓" : "!"}</span><span>{item.item}</span><Status value={item.status} /></div>)}
                </div>
                <div className="next-steps-box">
                  <strong>Recommended next steps</strong>
                  <ol>
                    <li>Confirm facility structures and structure-by-structure take-off.</li>
                    <li>Agree the customer contact and due date for each required data package; this register tracks dates and statuses, not package owners.</li>
                    <li>Upload the asset/tag register, map its columns, and review duplicates before commit.</li>
                    <li>Resolve or formally accept hierarchy and coordinate exceptions before customer sign-off.</li>
                  </ol>
                  <button className="button button-primary" onClick={() => onNavigate("data")}>Start data intake</button>
                </div>
              </div>
              <div>
                <h3 className="workflow-subtitle">Scope and site structure</h3>
                <div className="structure-summary">
                  {(onboarding.facilities ?? []).map((facility) => (
                    <div className="facility-summary" key={facility.id}>
                      <strong>{facility.name}</strong><small>{facility.code}</small>
                      {(onboarding.structures ?? []).filter((item) => item.facility_id === facility.id).map((structure) => (
                        <div className="structure-summary-row" key={structure.id}><span>{structure.name}</span><small>{structure.estimated_asset_count} planned · {structure.count_status}</small></div>
                      ))}
                    </div>
                  ))}
                  {!onboarding.facilities.length && <p className="workflow-muted">No facility is configured yet. Add one before defining the structure take-off.</p>}
                </div>
                <details className="workflow-details">
                  <summary>Add facility</summary>
                  <form className="inline-form" onSubmit={(event) => void submitFacility(event)}>
                    <label>Facility name<input required value={facilityName} onChange={(event) => setFacilityName(event.target.value)} /></label>
                    <label>Facility code<input required value={facilityCode} onChange={(event) => setFacilityCode(event.target.value)} /></label>
                    <button className="button button-primary">Add facility</button>
                  </form>
                </details>
                {onboarding.facilities.length > 0 && (
                  <details className="workflow-details">
                    <summary>Add structure and estimated take-off</summary>
                    <form className="inline-form" onSubmit={(event) => void submitStructure(event)}>
                      <label>Facility<select required value={selectedFacility} onChange={(event) => setSelectedFacility(event.target.value)}>{onboarding.facilities.map((facility) => <option value={facility.id} key={facility.id}>{facility.name}</option>)}</select></label>
                      <label>Structure name<input required value={structureName} onChange={(event) => setStructureName(event.target.value)} /></label>
                      <label>Structure code<input required value={structureCode} onChange={(event) => setStructureCode(event.target.value)} /></label>
                      <label>Estimated asset count<input type="number" min="0" required value={structureCount} onChange={(event) => setStructureCount(event.target.value)} /></label>
                      <button className="button button-primary">Save take-off</button>
                    </form>
                  </details>
                )}
              </div>
            </div>
            <details className="workflow-details">
              <summary>Create a customer or start a new project</summary>
              <div className="workflow-two-col setup-forms">
                <form className="inline-form" onSubmit={(event) => void submitCustomer(event)}>
                  <h3 className="workflow-subtitle">Customer profile</h3>
                  <label>Legal / source name<input required value={customerName} onChange={(event) => setCustomerName(event.target.value)} /></label>
                  <label>Display name<input value={customerDisplayName} onChange={(event) => setCustomerDisplayName(event.target.value)} /></label>
                  <button className="button button-secondary">Create synthetic customer</button>
                </form>
                <form className="inline-form" onSubmit={(event) => void submitProject(event)}>
                  <h3 className="workflow-subtitle">Project kickoff record</h3>
                  <label>Customer<select required value={customerId} onChange={(event) => setCustomerId(event.target.value)}>{customers.map((customer) => <option key={customer.id} value={customer.id}>{customer.display_name}</option>)}</select></label>
                  <label>Project name<input required value={projectName} onChange={(event) => setProjectName(event.target.value)} /></label>
                  <label>Unique project code<input required value={projectCode} onChange={(event) => setProjectCode(event.target.value)} /></label>
                  <label>Contracted asset limit<input required type="number" min="0" value={assetLimit} onChange={(event) => setAssetLimit(event.target.value)} /></label>
                  <label>Project manager<input value={projectManager} onChange={(event) => setProjectManager(event.target.value)} /></label>
                  <label>Implementation lead<input value={implementationLead} onChange={(event) => setImplementationLead(event.target.value)} /></label>
                  <label>Target go-live<input type="date" value={targetDate} onChange={(event) => setTargetDate(event.target.value)} /></label>
                  <button className="button button-primary">Create project and open workspace</button>
                </form>
              </div>
            </details>
          </>
        )}
      </section>

      <section className="workflow-card">
        <WorkflowHeader eyebrow="CUSTOMER DATA REQUESTS" title="What data to request and where to get it" description="These are source suggestions, not live integrations. Ask the customer for controlled exports and record the owner, revision, and delivery status." />
        <div className="table-scroll">
          <table><thead><tr><th>SOURCE</th><th>ASK FOR</th><th>CUSTOMER SOURCE FORMAT (REQUEST GUIDE)</th></tr></thead>
            <tbody>{onboarding?.synthetic_data_sources.map((source) => <tr key={source.source}><td className="table-primary">{source.source}</td><td>{source.examples}</td><td>{source.formats}</td></tr>)}</tbody>
          </table>
        </div>
        <p className="format-boundary">This demo does not connect to customer CMMS, SAP, GIS, document control, or email systems. Use Data intake to receive any file format as a traceable, unprocessed attachment. CSV asset/identifier mapping, limited DXF extraction, and GLB/glTF handoff are the only format-specific workflows; other files require manual review or conversion.</p>
      </section>

      <section className="workflow-card">
        <WorkflowHeader eyebrow="PACKAGE REGISTER" title="Requested and received data" description="Track package requests, due dates, receipt and review status. Importing an asset or identifier CSV marks its matching request as under review." />
        <form className="request-form" onSubmit={(event) => void submitRequest(event)}>
          <label>Package name<input required value={requestName} onChange={(event) => setRequestName(event.target.value)} placeholder="e.g. Latest valve register" /></label>
          <label>Package type<select value={requestType} onChange={(event) => setRequestType(event.target.value)}>{["Asset Register", "Identifier Export", "Valve Register", "P&ID", "Field Layout", "Survey", "GIS", "DXF", "Inspection", "Work Pack", "Anomaly", "Risk", "Documents", "Media", "3D Model", "Metadata"].map((item) => <option key={item}>{item}</option>)}</select></label>
          <label>Due date<input type="date" value={requestDueDate} onChange={(event) => setRequestDueDate(event.target.value)} /></label>
          <button className="button button-primary">Add request</button>
        </form>
        <div className="table-scroll">
          <table><thead><tr><th>DATA PACKAGE</th><th>TYPE</th><th>REQUIRED</th><th>DUE</th><th>STATUS</th><th>UPDATE</th></tr></thead>
            <tbody>{requests.map((item) => <tr key={item.id}><td className="table-primary">{item.package_name}</td><td>{item.package_type}</td><td>{item.required ? "Yes" : "Optional"}</td><td>{item.due_date ?? "—"}</td><td><Status value={item.status} /></td><td><select className="compact-select" value={item.status} onChange={(event) => void changeRequestStatus(item.id, event.target.value)}>{dataRequestStatuses.map((status) => <option key={status}>{status}</option>)}</select></td></tr>)}</tbody>
          </table>
        </div>
      </section>
    </div>
  );
}

function autoMapping(columns: string[]) {
  const aliases: Record<string, string[]> = {
    asset_tag: ["assettag", "tag", "tagno", "equipmenttag", "equipmentnumber", "equipmentid"],
    name: ["name", "assetname", "equipmentname", "description", "longtext"],
    hierarchy_level: ["hierarchylevel", "level", "assetlevel"],
    asset_class: ["assetclass", "equipmentclass", "class", "type"],
    sap_id: ["sapid", "sapequipmentid", "sourceid", "externalid"],
    parent_asset_tag: ["parentassettag", "parenttag", "parentid", "parent"],
    latitude: ["latitude", "lat"],
    longitude: ["longitude", "lon", "long"],
  };
  const normalized = columns.map((column) => ({ original: column, key: column.toLowerCase().replace(/[^a-z0-9]/g, "") }));
  return Object.fromEntries(importFields.map((field) => {
    const column = normalized.find((item) => aliases[field.key].includes(item.key));
    return [field.key, column?.original ?? ""];
  })) as Record<string, string>;
}

function AnyFormatFileIntake({ projectId }: Pick<Props, "projectId">) {
  const [requests, setRequests] = useState<DataRequest[]>([]);
  const [files, setFiles] = useState<ReceivedFile[]>([]);
  const [file, setFile] = useState<File | null>(null);
  const [packageName, setPackageName] = useState("");
  const [packageType, setPackageType] = useState("Other / unclassified");
  const [revision, setRevision] = useState("");
  const [dataRequestId, setDataRequestId] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);

  async function loadIntake() {
    const [requestRows, fileRows] = await Promise.all([
      api<DataRequest[]>(`/projects/${projectId}/data-requests`),
      api<ReceivedFile[]>(`/projects/${projectId}/files`),
    ]);
    setRequests(requestRows);
    setFiles(fileRows);
  }

  useEffect(() => {
    void loadIntake().catch((reason: unknown) => setError(requestError(reason)));
  }, [projectId]);

  const packageTypes = [...new Set([
    "Asset Register", "Identifier Export", "Valve Register", "P&ID", "Field Layout", "Survey", "GIS",
    "DXF", "Inspection", "Work Pack", "Anomaly", "Risk", "Documents", "Media", "3D Model",
    "Other / unclassified", ...requests.map((request) => request.package_type),
  ])];

  async function receiveFile(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!file) {
      setError("Choose a file to receive.");
      return;
    }
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const data = new FormData();
      data.append("file", file);
      data.append("package_name", packageName.trim() || file.name);
      data.append("package_type", packageType);
      data.append("revision", revision);
      if (dataRequestId) data.append("data_request_id", dataRequestId);
      const result = await api<{ file_name: string; status: string }>(`/projects/${projectId}/files`, { method: "POST", body: data });
      setNotice(`${result.file_name} received and stored (${result.status}). It has not been parsed.`);
      setFile(null);
      setPackageName("");
      setRevision("");
      setDataRequestId("");
      if (inputRef.current) inputRef.current.value = "";
      await loadIntake();
    } catch (reason) {
      setError(requestError(reason));
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="workflow-card">
      <WorkflowHeader eyebrow="CUSTOMER FILE RECEIPT" title="Receive files in any format" description="Keep the original file, package context, revision and checksum together. Receiving a file does not claim that its contents are understood or validated." />
      <Alert message={error} />
      <Alert message={notice} kind="success" />
      <form className="request-form any-file-form" onSubmit={(event) => void receiveFile(event)}>
        <label>Package or file name<input value={packageName} onChange={(event) => setPackageName(event.target.value)} placeholder={file?.name ?? "e.g. Vendor inspection archive"} maxLength={200} /></label>
        <label>Package type<select value={packageType} onChange={(event) => setPackageType(event.target.value)}>{packageTypes.map((type) => <option key={type}>{type}</option>)}</select></label>
        <label>Revision<input value={revision} onChange={(event) => setRevision(event.target.value)} placeholder="Optional" maxLength={50} /></label>
        <label>Related data request<select value={dataRequestId} onChange={(event) => {
          const value = event.target.value;
          setDataRequestId(value);
          const request = requests.find((item) => item.id === value);
          if (request) {
            setPackageType(request.package_type);
            setPackageName(request.package_name);
          }
        }}><option value="">Unlinked / ad hoc receipt</option>{requests.map((request) => <option key={request.id} value={request.id}>{request.package_name} · {request.status}</option>)}</select></label>
        <label className="file-picker">Any file type<input ref={inputRef} type="file" onChange={(event) => {
          const selected = event.target.files?.[0] ?? null;
          setFile(selected);
          if (selected && !packageName) setPackageName(selected.name);
        }} /></label>
        {file && <div className="selected-file"><strong>{file.name}</strong><small>{(file.size / 1024).toFixed(1)} KB · server size limit applies</small></div>}
        <button className="button button-primary" disabled={busy || !file}>{busy ? "Receiving…" : "Receive original file"}</button>
      </form>
      <p className="format-boundary">Files are stored as attachments and never executed. Only CSV asset/identifier imports, limited DXF extraction, and GLB/glTF handoff have format-specific processing. Other formats remain unprocessed for manual review or conversion.</p>
      <div className="table-scroll">
        <table><thead><tr><th>FILE</th><th>PACKAGE</th><th>TYPE / REVISION</th><th>SIZE</th><th>SHA-256</th><th>STATUS</th><th>RECEIVED</th><th></th></tr></thead>
          <tbody>{files.map((item) => <tr key={item.id}>
            <td className="table-primary">{item.file_name}<small className="table-subtext">{item.mime_type}</small></td>
            <td>{item.package_name}</td>
            <td>{item.package_type}{item.revision ? ` · ${item.revision}` : ""}</td>
            <td>{(item.size_bytes / 1024).toFixed(1)} KB</td>
            <td><code title={item.checksum_sha256}>{item.checksum_sha256.slice(0, 12)}…</code></td>
            <td><Status value={item.status} /></td>
            <td>{new Date(item.received_at).toLocaleDateString()}</td>
            <td><a className="file-download-link" href={`${API_BASE}/projects/${projectId}/files/${item.id}/download`}>Download</a></td>
          </tr>)}</tbody>
        </table>
        {!files.length && <p className="workflow-muted">No files received yet. Uploads are retained privately in local development storage; the app does not connect to customer systems.</p>}
      </div>
    </section>
  );
}

function AssetImportWorkspace({ projectId, onRefresh }: Pick<Props, "projectId" | "onRefresh">) {
  const [file, setFile] = useState<File | null>(null);
  const [sourceType, setSourceType] = useState("Asset Register");
  const [mapping, setMapping] = useState<Record<string, string>>({});
  const [preview, setPreview] = useState<CsvPreview | null>(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);

  async function previewFile(selectedFile: File, selectedMapping: Record<string, string>, selectedSourceType = sourceType) {
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const query = new URLSearchParams({
        project_id: projectId,
        source_type: selectedSourceType,
        column_mapping: JSON.stringify(selectedMapping),
      });
      const data = new FormData();
      data.append("file", selectedFile);
      const result = await api<CsvPreview>(`/imports/csv-preview?${query}`, { method: "POST", body: data });
      if (!Object.values(selectedMapping).some(Boolean)) {
        const suggested = autoMapping(result.columns);
        if (Object.values(suggested).some(Boolean)) {
          setMapping(suggested);
          await previewFile(selectedFile, suggested, selectedSourceType);
          return;
        }
      }
      setPreview(result);
      if (!result.accepted_rows && result.rows.length) setNotice("No rows are ready to import. Map the source columns and preview again to see row-level errors.");
    } catch (reason) {
      setError(requestError(reason));
      setPreview(null);
    } finally {
      setBusy(false);
    }
  }

  function chooseFile(selectedFile: File | null) {
    setFile(selectedFile);
    setPreview(null);
    if (!selectedFile) return;
    setMapping({});
    void previewFile(selectedFile, {});
  }

  async function rerunPreview() {
    if (file) await previewFile(file, mapping);
  }

  async function commitImport() {
    if (!file || !preview || preview.accepted_rows < 1) return;
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const query = new URLSearchParams({
        project_id: projectId,
        source_type: sourceType,
        column_mapping: JSON.stringify(mapping),
      });
      const data = new FormData();
      data.append("file", file);
      const result = await api<{ accepted_rows: number; rejected_rows: number; batch_id: string }>(`/imports/csv?${query}`, { method: "POST", body: data });
      setNotice(`Import batch ${result.batch_id.slice(0, 8)} committed: ${result.accepted_rows} accepted, ${result.rejected_rows} rejected. Source rows were retained for traceability.`);
      setFile(null);
      setPreview(null);
      if (inputRef.current) inputRef.current.value = "";
      onRefresh();
    } catch (reason) {
      setError(requestError(reason));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="workflow-stack">
      <section className="workflow-card">
        <WorkflowHeader eyebrow="DATA INTAKE · STEP 1–3" title="Upload, map and preview a source register" description="Start with a customer asset/tag or equipment-ID CSV. Original column names and source rows are preserved; nothing is imported until you confirm." />
        <Alert message={error} />
        <Alert message={notice} kind="success" />
        <div className="upload-controls">
          <label>Source package<select value={sourceType} onChange={(event) => { const value = event.target.value; setSourceType(value); if (file) void previewFile(file, mapping, value); }}>{["Asset Register", "Identifier Export"].map((item) => <option key={item}>{item}</option>)}</select></label>
          <label className="file-picker">CSV file<input ref={inputRef} type="file" accept=".csv,text/csv" onChange={(event) => chooseFile(event.target.files?.[0] ?? null)} /></label>
          {file && <div className="selected-file"><strong>{file.name}</strong><small>{(file.size / 1024).toFixed(1)} KB · SHA-256 checked at preview and commit</small></div>}
        </div>
        {preview && (
          <>
            <div className="mapping-toolbar">
              <div><strong>Map source columns to OFI-AIP fields</strong><small>Exact header matches are suggested. Verify every required field before import.</small></div>
              <button className="button button-secondary" disabled={busy} onClick={() => void rerunPreview()}>{busy ? "Validating…" : "Run validation again"}</button>
            </div>
            <div className="field-mapping-grid">
              {importFields.map((field) => (
                <label key={field.key}>{field.label}{field.required && <span className="required-mark"> *</span>}
                  <select value={mapping[field.key] ?? ""} onChange={(event) => setMapping((current) => ({ ...current, [field.key]: event.target.value }))}>
                    <option value="">Not mapped</option>
                    {preview.columns.map((column) => <option value={column} key={column}>{column}</option>)}
                  </select>
                </label>
              ))}
            </div>
            <div className="preview-summary">
              <span><strong>{preview.accepted_rows}</strong> ready</span><span><strong>{preview.rejected_rows}</strong> need correction</span><span><strong>{preview.columns.length}</strong> source columns</span>
            </div>
            <div className="table-scroll preview-table">
              <table><thead><tr><th>ROW</th><th>ASSET TAG</th><th>NAME</th><th>LEVEL</th><th>PARENT</th><th>VALIDATION</th></tr></thead>
                <tbody>{preview.rows.slice(0, 20).map((row) => <tr key={row.source_row}><td>{row.source_row}</td><td className="table-primary">{row.mapped_values.asset_tag || "—"}</td><td>{row.mapped_values.name || "—"}</td><td>{row.mapped_values.hierarchy_level || "—"}</td><td>{row.mapped_values.parent_asset_tag || "—"}</td><td>{row.errors.length ? <span className="validation-errors">{row.errors.join("; ")}</span> : <Status value="Ready" />}</td></tr>)}</tbody>
              </table>
              {preview.rows.length > 20 && <p className="workflow-muted">Showing the first 20 of {preview.rows.length} source rows.</p>}
            </div>
            <div className="wizard-actions">
              <span>Duplicate tags, duplicate source IDs, missing required values, unresolved parents and invalid coordinates are rejected with row-level reasons.</span>
              <button className="button button-primary" disabled={busy || preview.accepted_rows === 0} onClick={() => void commitImport()}>{busy ? "Working…" : "Confirm and import accepted rows"}</button>
            </div>
          </>
        )}
        {!preview && !file && <p className="workflow-muted">This importer interprets UTF-8 CSV asset/tag or identifier registers. To preserve other incoming formats, use the any-format file receipt below; unsupported contents are not silently interpreted as CSV.</p>}
      </section>
      <section className="workflow-card">
        <WorkflowHeader eyebrow="IMPORT CONTROL" title="How source mapping works" description="Mapping only renames columns for this import. It does not change original customer values or make unreviewed engineering decisions." />
        <div className="workflow-three-col">
          <div className="info-step"><span>01</span><strong>Choose source fields</strong><p>Tell the importer which customer column contains tag, name, hierarchy level, SAP ID, parent tag and coordinates.</p></div>
          <div className="info-step"><span>02</span><strong>Review deterministic checks</strong><p>Duplicate tags, duplicated SAP IDs, missing fields, invalid numbers and unresolved parent tags are shown row by row.</p></div>
          <div className="info-step"><span>03</span><strong>Commit only accepted rows</strong><p>Accepted rows keep their source package and row reference. Rejected rows are retained in the import batch.</p></div>
        </div>
      </section>
      <AnyFormatFileIntake projectId={projectId} />
    </div>
  );
}

function QualityWorkspace({ projectId, onRefresh }: Pick<Props, "projectId" | "onRefresh">) {
  const [quality, setQuality] = useState<QualitySummary | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [filters, setFilters] = useState({ status: "Open", severity: "All" });
  const [resolution, setResolution] = useState<Record<string, { status: string; note: string }>>({});

  async function load() {
    setError("");
    try {
      setQuality(await api<QualitySummary>(`/projects/${projectId}/quality`));
    } catch (reason) {
      setError(requestError(reason));
    }
  }
  useEffect(() => { void load(); }, [projectId]);

  async function runAudit() {
    setBusy(true);
    setError("");
    try {
      await api(`/projects/${projectId}/quality/audit`, { method: "POST" });
      await load();
      onRefresh();
    } catch (reason) {
      setError(requestError(reason));
    } finally {
      setBusy(false);
    }
  }

  async function saveIssue(issue: QualityIssue) {
    const values = resolution[issue.id] ?? { status: issue.status, note: issue.resolution_note ?? "" };
    if (["Resolved", "Accepted Exception"].includes(values.status) && !values.note.trim()) {
      setError("Add a resolution note or evidence reference before closing or accepting an issue.");
      return;
    }
    setBusy(true);
    setError("");
    try {
      await api(`/quality/issues/${issue.id}/resolve`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ status: values.status, resolution_note: values.note, actor: "Demo Implementation Engineer" }),
      });
      await load();
      onRefresh();
    } catch (reason) {
      setError(requestError(reason));
    } finally {
      setBusy(false);
    }
  }

  const filtered = (quality?.issues ?? []).filter((issue) =>
    (filters.status === "All" || issue.status === filters.status) &&
    (filters.severity === "All" || issue.severity === filters.severity),
  );
  return (
    <div className="workflow-stack">
      <section className="workflow-card">
        <WorkflowHeader eyebrow="DATA GOVERNANCE" title="Data quality issue review" description="Review evidence, assign a disposition, and retain an auditable note. Accepted exceptions remain visible and are not represented as corrected data." action={<button className="button button-primary" disabled={busy} onClick={() => void runAudit()}>{busy ? "Running checks…" : "Run quality checks"}</button>} />
        <Alert message={error} />
        <div className="quality-work-summary">
          <div className="quality-work-score"><strong>{quality?.score ?? "—"}</strong><span>/100 data quality</span></div>
          <div><strong>{quality?.open_issue_count ?? 0} open findings</strong><small>Computed using the project's deterministic audit rules.</small></div>
          <div className="severity-counts">{["Critical", "High", "Medium", "Low"].map((item) => <span key={item}><strong>{quality?.issue_counts[item] ?? 0}</strong>{item}</span>)}</div>
        </div>
        <div className="filter-toolbar">
          <label>Status<select value={filters.status} onChange={(event) => setFilters((value) => ({ ...value, status: event.target.value }))}>{["Open", "In Progress", "Awaiting Customer", "Reopened", "Resolved", "Accepted Exception", "All"].map((item) => <option key={item}>{item}</option>)}</select></label>
          <label>Severity<select value={filters.severity} onChange={(event) => setFilters((value) => ({ ...value, severity: event.target.value }))}>{["All", "Critical", "High", "Medium", "Low"].map((item) => <option key={item}>{item}</option>)}</select></label>
          <span>{filtered.length} issue{filtered.length === 1 ? "" : "s"} shown</span>
        </div>
        <div className="issue-list">
          {filtered.map((issue) => {
            const values = resolution[issue.id] ?? { status: issue.status, note: issue.resolution_note ?? "" };
            return (
              <article className="issue-card" key={issue.id}>
                <div className="issue-card-heading">
                  <div><span className={`severity-label severity-label-${issue.severity.toLowerCase()}`}>{issue.severity}</span><span className="issue-rule">{issue.rule_id} · {issue.rule_name}</span></div>
                  <Status value={issue.status} />
                </div>
                <h3>{issue.description}</h3>
                <div className="issue-evidence"><strong>Evidence</strong><p>{issue.evidence || "No additional evidence recorded."}</p></div>
                <div className="issue-meta"><span>Entity: <strong>{issue.entity_type} · {issue.entity_id}</strong></span><span>Suggested action: <strong>{issue.suggested_action}</strong></span><span>Owner: <strong>{issue.owner || "Unassigned"}</strong></span></div>
                <div className="issue-action-row">
                  <label>Disposition<select value={values.status} onChange={(event) => setResolution((current) => ({ ...current, [issue.id]: { ...values, status: event.target.value } }))}>{["Open", "In Progress", "Awaiting Customer", "Resolved", "Accepted Exception", "Reopened"].map((item) => <option key={item}>{item}</option>)}</select></label>
                  <label className="issue-note-field">Resolution note / evidence reference<textarea rows={2} value={values.note} onChange={(event) => setResolution((current) => ({ ...current, [issue.id]: { ...values, note: event.target.value } }))} placeholder="Record source reference, correction, or customer acceptance." /></label>
                  <button className="button button-secondary" disabled={busy} onClick={() => void saveIssue(issue)}>Save disposition</button>
                </div>
              </article>
            );
          })}
          {!filtered.length && <div className="empty-work-state">No issues match these filters. Re-run the audit to refresh deterministic checks.</div>}
        </div>
      </section>
      <section className="workflow-card">
        <WorkflowHeader eyebrow="IDENTIFIER RECONCILIATION" title="Compare tags against source identifiers" description="Exact identifier reconciliation is deterministic: it does not guess fuzzy matches or merge records automatically." />
        <ReconciliationWorkspace projectId={projectId} />
      </section>
    </div>
  );
}

function ReconciliationWorkspace({ projectId }: { projectId: string }) {
  const [result, setResult] = useState<{
    matched_asset_tags: number;
    matched_sap_ids: number;
    matched_drawing_tags: number;
    unmatched_drawing_tags: string[];
    missing_sap_asset_tags: string[];
    duplicate_asset_tags: string[];
    duplicate_sap_ids: string[];
    method: string;
  } | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  async function reconcile() {
    setBusy(true);
    setError("");
    try {
      setResult(await api<NonNullable<typeof result>>(`/projects/${projectId}/reconciliation`, { method: "POST" }));
    } catch (reason) {
      setError(requestError(reason));
    } finally {
      setBusy(false);
    }
  }
  return (
    <>
      <Alert message={error} />
      <div className="reconciliation-controls"><p>Compare asset tags and SAP IDs across loaded records, then match P&amp;ID tags against unique asset tags. Matches are exact only; duplicates and missing IDs are listed for human review.</p><button className="button button-secondary" disabled={busy} onClick={() => void reconcile()}>{busy ? "Reconciling…" : "Run exact reconciliation"}</button></div>
      {result && <div className="reconciliation-results">
        <div><strong>{result.matched_asset_tags}</strong><small>unique asset tags</small></div>
        <div><strong>{result.matched_sap_ids}</strong><small>unique SAP IDs</small></div>
        <div><strong>{result.matched_drawing_tags}</strong><small>exact P&amp;ID matches</small></div>
        <div><strong>{result.unmatched_drawing_tags.length}</strong><small>unmatched drawing tags</small></div>
        <div><strong>{result.missing_sap_asset_tags.length}</strong><small>assets missing SAP IDs</small></div>
        <div><strong>{result.duplicate_asset_tags.length + result.duplicate_sap_ids.length}</strong><small>duplicate tag / SAP IDs</small></div>
        {(result.unmatched_drawing_tags.length || result.missing_sap_asset_tags.length || result.duplicate_asset_tags.length || result.duplicate_sap_ids.length) > 0 &&
          <p>Exceptions: {[...result.unmatched_drawing_tags, ...result.missing_sap_asset_tags, ...result.duplicate_asset_tags, ...result.duplicate_sap_ids].slice(0, 15).join(", ")}{result.unmatched_drawing_tags.length + result.missing_sap_asset_tags.length + result.duplicate_asset_tags.length + result.duplicate_sap_ids.length > 15 ? " …" : ""}</p>}
      </div>}
    </>
  );
}

function HierarchyWorkspace({ projectId, assets, onRefresh }: Pick<Props, "projectId" | "assets" | "onRefresh">) {
  const [hierarchy, setHierarchy] = useState<HierarchyData | null>(null);
  const [parentChoices, setParentChoices] = useState<Record<string, string>>({});
  const [error, setError] = useState("");
  const [busyAsset, setBusyAsset] = useState("");

  async function load() {
    setError("");
    try {
      const data = await api<HierarchyData>(`/projects/${projectId}/hierarchy`);
      setHierarchy(data);
      setParentChoices(Object.fromEntries(data.items.map((item) => [item.id, item.parent_asset_tag ?? ""])));
    } catch (reason) {
      setError(requestError(reason));
    }
  }
  useEffect(() => { void load(); }, [projectId]);

  async function saveParent(asset: Asset) {
    setBusyAsset(asset.id);
    setError("");
    try {
      await api(`/projects/${projectId}/assets/${asset.id}/parent`, {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ parent_asset_tag: parentChoices[asset.id] || null }),
      });
      await load();
      onRefresh();
    } catch (reason) {
      setError(requestError(reason));
    } finally {
      setBusyAsset("");
    }
  }

  const itemById = useMemo(() => new Map((hierarchy?.items ?? []).map((item) => [item.id, item])), [hierarchy]);
  const childrenByParent = useMemo(() => {
    const children = new Map<string, HierarchyData["items"]>();
    for (const item of hierarchy?.items ?? []) {
      if (!item.parent_id) continue;
      const childrenForParent = children.get(item.parent_id) ?? [];
      childrenForParent.push(item);
      children.set(item.parent_id, childrenForParent);
    }
    return children;
  }, [hierarchy]);
  function treeRows() {
    const rendered = new Set<string>();
    const rows: Array<{ item: HierarchyData["items"][number]; depth: number }> = [];
    function visit(item: HierarchyData["items"][number], depth: number, ancestry: Set<string>) {
      if (rendered.has(item.id) || ancestry.has(item.id)) return;
      rendered.add(item.id);
      rows.push({ item, depth });
      const nextAncestry = new Set(ancestry);
      nextAncestry.add(item.id);
      for (const child of childrenByParent.get(item.id) ?? []) visit(child, depth + 1, nextAncestry);
    }
    for (const item of hierarchy?.items ?? []) if (!item.parent_id || !itemById.has(item.parent_id)) visit(item, 0, new Set());
    for (const item of hierarchy?.items ?? []) if (!rendered.has(item.id)) visit(item, 0, new Set());
    return rows;
  }
  const rows = treeRows();
  const levels = ["Facility", "Structure", "System", "Equipment", "Component"];
  const uniqueParentsFor = (asset: Asset) => {
    const parentLevel = levels[levels.indexOf(asset.hierarchy_level) - 1];
    return assets.filter((candidate) => candidate.hierarchy_level === parentLevel &&
      assets.filter((item) => item.asset_tag === candidate.asset_tag).length === 1);
  };

  return (
    <div className="workflow-stack">
      <section className="workflow-card">
        <WorkflowHeader eyebrow="ASSET FOUNDATION" title="Hierarchy review" description="Inspect the Facility → Structure → System → Equipment → Component tree. Parent edits are validated for duplicate tags, self-links, cycles, and consecutive levels." action={<button className="button button-secondary" onClick={() => void load()}>Refresh validation</button>} />
        <Alert message={error} />
        <div className="hierarchy-summary"><strong>{hierarchy?.asset_count ?? 0} assets</strong><strong>{hierarchy?.issue_count ?? 0} hierarchy findings</strong><strong>{hierarchy?.duplicate_tag_count ?? 0} duplicated tags</strong></div>
        <div className="table-scroll">
          <table className="hierarchy-table"><thead><tr><th>ASSET / TREE POSITION</th><th>LEVEL</th><th>SAP / SOURCE ID</th><th>PARENT RELATIONSHIP</th><th>VALIDATION</th><th></th></tr></thead>
            <tbody>{rows.map(({ item, depth }) => (
              <tr key={item.id}>
                <td><div className="tree-asset" style={{ paddingLeft: 12 + depth * 20 }}><span className="tree-branch">{depth > 0 ? "↳" : "•"}</span><span><strong>{item.asset_tag}</strong><small>{item.name}</small></span></div></td>
                <td>{item.hierarchy_level}</td><td>{item.sap_id || "—"}</td>
                <td><select className="compact-select" value={parentChoices[item.id] ?? ""} onChange={(event) => setParentChoices((current) => ({ ...current, [item.id]: event.target.value }))}><option value="">No parent</option>{uniqueParentsFor(item).filter((candidate) => candidate.id !== item.id).map((parent) => <option key={parent.id} value={parent.asset_tag}>{parent.asset_tag} · {parent.hierarchy_level}</option>)}</select></td>
                <td>{item.issues.length ? <span className="validation-errors">{item.issues.join(" · ")}</span> : <Status value="Valid" />}</td>
                <td><button className="button button-mini" disabled={busyAsset === item.id || parentChoices[item.id] === (item.parent_asset_tag ?? "")} onClick={() => void saveParent(item)}>{busyAsset === item.id ? "Saving…" : "Save"}</button></td>
              </tr>
            ))}</tbody>
          </table>
        </div>
        <p className="format-boundary">Parent choices only include a unique asset exactly one hierarchy level above. If the list is empty, import the facility/structure/system parent rows first from Data intake. Duplicate asset tags cannot safely identify a parent; changes are recorded in the audit history.</p>
      </section>
      <section className="workflow-card">
        <WorkflowHeader eyebrow="REGISTER SEARCH" title="Find an asset or identifier" description="Filter by tag, description, level, parent or SAP ID to review source coverage before reconciliation." />
        <AssetRegister assets={assets} compact />
      </section>
    </div>
  );
}

function AssetRegisterWorkspace({ assets }: Pick<Props, "assets">) {
  return (
    <section className="workflow-card">
      <WorkflowHeader eyebrow="ASSET FOUNDATION" title="Asset register" description="Search imported asset, equipment, hierarchy and location values. Use the hierarchy workspace to review parent links and quality findings for detailed issue disposition." />
      <AssetRegister assets={assets} />
    </section>
  );
}

function AssetRegister({ assets, compact = false }: { assets: Asset[]; compact?: boolean }) {
  const [query, setQuery] = useState("");
  const [level, setLevel] = useState("All");
  const filteredAssets = useMemo(() => assets.filter((asset) =>
    (level === "All" || asset.hierarchy_level === level) &&
    `${asset.asset_tag} ${asset.name} ${asset.sap_id ?? ""} ${asset.parent_asset_tag ?? ""} ${asset.asset_class ?? ""}`.toLowerCase().includes(query.toLowerCase()),
  ), [assets, level, query]);
  return (
    <>
      <div className="filter-toolbar">
        <label className="search-field">Search<input type="search" value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Tag, name, SAP ID, parent…" /></label>
        <label>Level<select value={level} onChange={(event) => setLevel(event.target.value)}>{["All", "Facility", "Structure", "System", "Equipment", "Component"].map((item) => <option key={item}>{item}</option>)}</select></label>
        <span>{filteredAssets.length} of {assets.length} records</span>
      </div>
      <div className="table-scroll">
        <table><thead><tr><th>ASSET TAG</th><th>NAME / CLASS</th><th>LEVEL</th><th>PARENT</th><th>SAP / SOURCE ID</th>{!compact && <><th>LOCATION</th><th>SOURCE</th><th>STATUS</th></>}</tr></thead>
          <tbody>{filteredAssets.map((asset) => <tr key={asset.id}><td className="table-primary">{asset.asset_tag}</td><td>{asset.name}<small className="table-subtext">{asset.asset_class ?? "Unclassified"}</small></td><td>{asset.hierarchy_level}</td><td>{asset.parent_asset_tag || "—"}</td><td>{asset.sap_id || "—"}</td>{!compact && <><td>{asset.latitude != null && asset.longitude != null ? `${asset.latitude.toFixed(5)}, ${asset.longitude.toFixed(5)}` : "Not placed"}</td><td>{asset.source_package || "—"}</td><td><Status value={asset.status} /></td></>}</tr>)}
          {!filteredAssets.length && <tr><td colSpan={compact ? 5 : 8} className="empty-table">No assets match this search.</td></tr>}</tbody>
        </table>
      </div>
    </>
  );
}

type DxfBatch = { id: string; status: string; line_count: number; polyline_count: number; text_count: number; unsupported_count: number; limitations: string };
type DxfDetail = DxfBatch & { file_name: string; entities: DxfEntity[]; truncated: boolean };
type ModelPlacement = {
  coordinate_system: string;
  survey_origin_latitude: number;
  survey_origin_longitude: number;
  model_origin_x: number;
  model_origin_y: number;
  model_origin_z: number;
  rotation_degrees: number;
  meters_per_model_unit: number;
};
type ModelComponent = { id: string; component_tag: string; component_name: string; mapping_status: string; asset_id: string | null; qa_status: string };
type ModelTask = { id: string; task_type: string; title: string; assigned_to: string; role: string; due_date: string | null; status: string; scope: string; acceptance_criteria: string; review_notes: string };
type ModelSummary = {
  model: { id: string; name: string; file_name: string | null; format: string; status: string; specialist_status: string; customer_review_status: string };
  components: ModelComponent[];
  placement: ModelPlacement | null;
  positioned_assets: Array<{ id: string; asset_tag: string; name: string; coordinate_system: string; model_position: [number, number, number] }>;
  tasks: ModelTask[];
  limitations: string;
};
type SurveyImportResult = { status: string; accepted_count: number; rejected_count: number; imported_count: number; message?: string; rows: Array<{ source_row: string; asset_tag: string; latitude: number | null; longitude: number | null; coordinate_system: string; errors: string[] }> };

function SpatialWorkspace({ projectId, assets, coordinates, onRefresh, readOnly }: Pick<Props, "projectId" | "assets" | "coordinates" | "onRefresh" | "readOnly">) {
  const [selectedAssetId, setSelectedAssetId] = useState(assets[0]?.id ?? "");
  const [latitude, setLatitude] = useState("");
  const [longitude, setLongitude] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  const [dxfBatches, setDxfBatches] = useState<DxfBatch[]>([]);
  const [dxfDetail, setDxfDetail] = useState<DxfDetail | null>(null);
  const [dxfFile, setDxfFile] = useState<File | null>(null);
  const [model, setModel] = useState<ModelSummary | null>(null);
  const [modelFile, setModelFile] = useState<File | null>(null);
  const [selectedDxfEntity, setSelectedDxfEntity] = useState<string | null>(null);
  const [surveyFile, setSurveyFile] = useState<File | null>(null);
  const [coordinateSystem, setCoordinateSystem] = useState("EPSG:4326");
  const [surveyPreview, setSurveyPreview] = useState<SurveyImportResult | null>(null);
  const [placementDraft, setPlacementDraft] = useState<ModelPlacement>({
    coordinate_system: "EPSG:4326",
    survey_origin_latitude: -10.123,
    survey_origin_longitude: -25.456,
    model_origin_x: 0,
    model_origin_y: 0,
    model_origin_z: 0,
    rotation_degrees: 0,
    meters_per_model_unit: 1,
  });
  const [componentDrafts, setComponentDrafts] = useState<Record<string, { component_tag: string; component_name: string; qa_status: string; asset_tag: string }>>({});
  const [taskDrafts, setTaskDrafts] = useState<Record<string, { assigned_to: string; role: string; due_date: string; status: string; scope: string; acceptance_criteria: string; review_notes: string }>>({});
  const [newTask, setNewTask] = useState({ task_type: "Scope", title: "", assigned_to: "", role: "3D Specialist", scope: "", acceptance_criteria: "" });
  const [selectedDxfAssetTag, setSelectedDxfAssetTag] = useState("");

  async function loadSpatial() {
    setError("");
    try {
      const [batches, modelData] = await Promise.all([
        api<DxfBatch[]>(`/projects/${projectId}/dxf`),
        api<ModelSummary>(`/projects/${projectId}/model`),
      ]);
      setDxfBatches(batches);
      if (batches.length) {
        await loadDxf(batches[0].id);
      } else {
        const sample = await api<DxfDetail>(`/projects/${projectId}/dxf/sample`);
        setDxfDetail(sample);
      }
      setModel(modelData);
      setPlacementDraft(modelData.placement ?? {
        coordinate_system: coordinateSystem || "EPSG:4326",
        survey_origin_latitude: -10.123,
        survey_origin_longitude: -25.456,
        model_origin_x: 0,
        model_origin_y: 0,
        model_origin_z: 0,
        rotation_degrees: 0,
        meters_per_model_unit: 1,
      });
      setComponentDrafts(Object.fromEntries(modelData.components.map((component) => [component.id, {
        component_tag: component.component_tag,
        component_name: component.component_name,
        qa_status: component.qa_status,
        asset_tag: assets.find((asset) => asset.id === component.asset_id)?.asset_tag ?? "",
      }])));
      setTaskDrafts(Object.fromEntries(modelData.tasks.map((task) => [task.id, {
        assigned_to: task.assigned_to,
        role: task.role,
        due_date: task.due_date ?? "",
        status: task.status,
        scope: task.scope,
        acceptance_criteria: task.acceptance_criteria,
        review_notes: task.review_notes,
      }])));
    } catch (reason) {
      setError(requestError(reason));
    }
  }
  useEffect(() => { void loadSpatial(); }, [projectId]);
  useEffect(() => {
    if (!assets.length) {
      setSelectedAssetId("");
    } else if (!assets.some((asset) => asset.id === selectedAssetId)) {
      setSelectedAssetId(assets[0].id);
    }
  }, [assets, selectedAssetId]);

  const assetTagCounts = useMemo(() => {
    const counts = new Map<string, number>();
    for (const asset of assets) counts.set(asset.asset_tag, (counts.get(asset.asset_tag) ?? 0) + 1);
    return counts;
  }, [assets]);
  const selectedAsset = assets.find((asset) => asset.id === selectedAssetId);
  const selectedAssetIsAmbiguous = selectedAsset && (assetTagCounts.get(selectedAsset.asset_tag) ?? 0) > 1;
  const mapRecords = useMemo<CoordinateResponse["records"]>(() => {
    const records = coordinates?.records ?? [];
    const tagsWithCoordinates = new Set(records.map((record) => record.asset_tag));
    const assetFallbacks = assets
      .filter((asset) => asset.latitude != null && asset.longitude != null && !tagsWithCoordinates.has(asset.asset_tag))
      .map((asset) => ({
        asset_tag: asset.asset_tag,
        latitude: asset.latitude ?? null,
        longitude: asset.longitude ?? null,
        status: "Unreviewed",
        qa_note: "Asset register coordinates; confirm coordinate source and reference system.",
      }));
    return [...records, ...assetFallbacks];
  }, [assets, coordinates]);

  useEffect(() => {
    const record = selectedAsset && mapRecords.find((item) => item.asset_tag === selectedAsset.asset_tag);
    setLatitude(record?.latitude == null ? "" : String(record.latitude));
    setLongitude(record?.longitude == null ? "" : String(record.longitude));
  }, [selectedAsset, mapRecords]);

  function chooseOnMap(lat: number, lon: number) {
    setLatitude(lat.toFixed(6));
    setLongitude(lon.toFixed(6));
    setNotice("Map point selected. Confirm the asset and coordinate reference before saving.");
    setError("");
  }

  function selectMapTag(assetTag: string) {
    const matches = assets.filter((asset) => asset.asset_tag === assetTag);
    if (matches.length !== 1) {
      setError(`Cannot select ${assetTag}: the asset tag is missing or duplicated. Resolve tag duplicates before location assignment.`);
      return;
    }
    setSelectedAssetId(matches[0].id);
    setNotice(`${assetTag} selected. Drag the map or enter a reviewed coordinate before saving.`);
    setError("");
  }

  async function saveLocation(event: FormEvent) {
    event.preventDefault();
    if (!selectedAsset) return;
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const result = await api<{ status: string; qa_note: string }>(`/projects/${projectId}/coordinates`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          asset_tag: selectedAsset.asset_tag,
          latitude: Number(latitude),
          longitude: Number(longitude),
          coordinate_system: coordinateSystem || "EPSG:4326",
        }),
      });
      setNotice(`${selectedAsset.asset_tag} location saved (${result.status}). ${result.qa_note}`);
      onRefresh();
    } catch (reason) {
      setError(requestError(reason));
    } finally {
      setBusy(false);
    }
  }

  async function acceptCoordinates() {
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const result = await api<{ accepted_records: number; rejected_records: number }>(
        `/projects/${projectId}/coordinates/review`,
        { method: "POST" },
      );
      setNotice(`${result.accepted_records} coordinate records accepted; ${result.rejected_records} unmatched, ambiguous or invalid records remain in QA.`);
      onRefresh();
      await loadSpatial();
    } catch (reason) {
      setError(requestError(reason));
    } finally {
      setBusy(false);
    }
  }

  async function sendSurveyFile(commit: boolean) {
    if (!surveyFile) return;
    const data = new FormData();
    data.append("file", surveyFile);
    data.append("coordinate_system", coordinateSystem);
    const result = await api<SurveyImportResult>(
      `/projects/${projectId}/coordinates/import?commit=${commit}`,
      { method: "POST", body: data },
    );
    setSurveyPreview(result);
    if (result.status === "Blocked") {
      setError(result.message ?? "Survey import is blocked by coordinate validation findings.");
      return;
    }
    if (commit) {
      setNotice(`${result.imported_count} survey coordinates imported. Review coordinate QA and configure the model alignment before relying on 3D positions.`);
      await loadSpatial();
      onRefresh();
    } else {
      setNotice(`Survey preview: ${result.accepted_count} rows ready, ${result.rejected_count} need correction. No data has been changed.`);
    }
  }

  async function previewSurvey(event: FormEvent) {
    event.preventDefault();
    if (!surveyFile) return;
    setBusy(true);
    setError("");
    setNotice("");
    try {
      await sendSurveyFile(false);
    } catch (reason) {
      setError(requestError(reason));
    } finally {
      setBusy(false);
    }
  }

  async function commitSurvey() {
    if (!surveyFile || !surveyPreview || surveyPreview.rejected_count) return;
    setBusy(true);
    setError("");
    setNotice("");
    try {
      await sendSurveyFile(true);
    } catch (reason) {
      setError(requestError(reason));
    } finally {
      setBusy(false);
    }
  }

  async function savePlacement(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const result = await api<{ status: string }>(`/projects/${projectId}/model/placement`, {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(placementDraft),
      });
      setNotice(`Survey-to-model placement ${result.status.toLowerCase()}. Only coordinates using ${placementDraft.coordinate_system} will be shown in the 3D model.`);
      await loadSpatial();
    } catch (reason) {
      setError(requestError(reason));
    } finally {
      setBusy(false);
    }
  }

  async function mapDxfLabel(event: FormEvent) {
    event.preventDefault();
    if (!dxfDetail || !selectedDxfEntity || !selectedDxfAssetTag) return;
    setBusy(true);
    setError("");
    setNotice("");
    try {
      await api(`/projects/${projectId}/dxf/${dxfDetail.id}/entities/${encodeURIComponent(selectedDxfEntity)}/map`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ asset_tag: selectedDxfAssetTag, reviewer: "Demo Implementation Engineer" }),
      });
      setNotice(`Drawing label linked to ${selectedDxfAssetTag}. Confirm its geometry and identifier against the source drawing.`);
      await loadDxf(dxfDetail.id);
    } catch (reason) {
      setError(requestError(reason));
    } finally {
      setBusy(false);
    }
  }

  async function saveComponent(component: ModelComponent) {
    const draft = componentDrafts[component.id];
    if (!draft) return;
    setBusy(true);
    setError("");
    setNotice("");
    try {
      await api(`/model/components/${component.id}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          component_tag: draft.component_tag,
          component_name: draft.component_name,
          qa_status: draft.qa_status,
        }),
      });
      if (draft.asset_tag) {
        await api(`/model/components/${component.id}/map`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ asset_tag: draft.asset_tag, reviewer: "Demo 3D Specialist" }),
        });
      } else if (component.asset_id) {
        await api(`/model/components/${component.id}/unmap`, { method: "POST" });
      }
      setNotice(`${draft.component_tag} component details saved.`);
      await loadSpatial();
    } catch (reason) {
      setError(requestError(reason));
    } finally {
      setBusy(false);
    }
  }

  async function saveModelTask(task: ModelTask) {
    const draft = taskDrafts[task.id];
    if (!draft) return;
    setBusy(true);
    setError("");
    setNotice("");
    try {
      await api(`/model/tasks/${task.id}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ ...draft, due_date: draft.due_date || null }),
      });
      setNotice(`${task.title} updated.`);
      await loadSpatial();
    } catch (reason) {
      setError(requestError(reason));
    } finally {
      setBusy(false);
    }
  }

  async function createModelTask(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError("");
    setNotice("");
    try {
      await api(`/projects/${projectId}/model/tasks`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(newTask),
      });
      setNewTask({ task_type: "Scope", title: "", assigned_to: "", role: "3D Specialist", scope: "", acceptance_criteria: "" });
      setNotice("Model work item created.");
      await loadSpatial();
    } catch (reason) {
      setError(requestError(reason));
    } finally {
      setBusy(false);
    }
  }

  async function importDxfFile(file: File) {
    const data = new FormData();
    data.append("file", file);
    const result = await api<{ batch_id: string; status: string }>(`/projects/${projectId}/dxf/import`, { method: "POST", body: data });
    setNotice(`DXF imported as extraction batch ${result.batch_id.slice(0, 8)} (${result.status}). Only supported entities are previewed.`);
    setDxfFile(null);
    await loadSpatial();
    await loadDxf(result.batch_id);
  }

  async function uploadDxf(event: FormEvent) {
    event.preventDefault();
    if (!dxfFile) return;
    setBusy(true);
    setError("");
    setNotice("");
    try {
      await importDxfFile(dxfFile);
    } catch (reason) {
      setError(requestError(reason));
    } finally {
      setBusy(false);
    }
  }

  async function loadSyntheticDxf(sampleName = "naoo_demo_platform_layout.dxf") {
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const response = await fetch(`${API_BASE}/samples/${sampleName}`);
      if (!response.ok) throw new Error(`Synthetic DXF sample request failed (${response.status}).`);
      const sample = await response.blob();
      await importDxfFile(new File([sample], sampleName, { type: "application/dxf" }));
    } catch (reason) {
      setError(requestError(reason));
    } finally {
      setBusy(false);
    }
  }

  async function loadDxf(batchId: string) {
    setError("");
    try {
      const detail = await api<DxfDetail>(`/projects/${projectId}/dxf/${batchId}`);
      setDxfDetail(detail);
      setSelectedDxfEntity(null);
      setSelectedDxfAssetTag("");
    } catch (reason) {
      setError(requestError(reason));
    }
  }

  async function uploadModel(event: FormEvent) {
    event.preventDefault();
    if (!modelFile) return;
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const data = new FormData();
      data.append("file", modelFile);
      const result = await api<{ format: string; status: string; component_count: number; matched_count: number }>(`/projects/${projectId}/model/upload`, { method: "POST", body: data });
      setNotice(`${result.format} ${result.status.toLowerCase()}: broke down ${result.component_count} mesh nodes; ${result.matched_count} exact asset tags matched. Review mappings and QA before acceptance.`);
      setModelFile(null);
      await loadSpatial();
    } catch (reason) {
      setError(requestError(reason));
    } finally {
      setBusy(false);
    }
  }

  const modelAssets = model?.positioned_assets ?? [];
  const uniqueAssets = assets.filter((asset) => assetTagCounts.get(asset.asset_tag) === 1);
  const recordTags = new Set(mapRecords.map((record) => record.asset_tag));
  const missingAssets = assets.filter((asset) =>
    asset.latitude == null && asset.longitude == null && !recordTags.has(asset.asset_tag),
  );
  const coordinateReviewRows = [
    ...mapRecords.map((record, index) => {
      const matchingAssetCount = assetTagCounts.get(record.asset_tag) ?? 0;
      return {
        key: record.id ?? `${record.asset_tag}-${index}`,
        assetTag: record.asset_tag,
        latitude: record.latitude,
        longitude: record.longitude,
        coordinateSystem: record.coordinate_system ?? "—",
        source: record.source_package ?? "—",
        sourceRow: record.source_row ?? "—",
        status: matchingAssetCount === 0 ? "Unmatched" : matchingAssetCount > 1 ? "Ambiguous" : record.status,
        note: matchingAssetCount > 1 ? "Duplicate asset tag; location cannot be assigned uniquely." : record.qa_note,
      };
    }),
    ...missingAssets.map((asset) => ({
      key: `missing-${asset.id}`,
      assetTag: asset.asset_tag,
      latitude: null,
      longitude: null,
      coordinateSystem: "—",
      source: "—",
      sourceRow: "—",
      status: "Missing",
      note: "No coordinate record or asset-register location is available.",
    })),
  ];
  const coordinateExceptions = coordinateReviewRows.filter((record) =>
    ["Exception", "Missing", "Unmatched", "Ambiguous"].includes(record.status),
  ).length;
  const duplicateTags = assets.length - new Set(assets.map((asset) => asset.asset_tag)).size;
  const selectedDxfItem = dxfDetail?.entities.find((entity) => entity.handle === selectedDxfEntity);
  const referenceModel = Boolean(model && isDefaultDemoModel(model.model.file_name, model.model.name));
  const modelUrl = model?.model.file_name && !referenceModel && ["GLB", "glTF"].includes(model.model.format)
    ? `${API_BASE}/projects/${projectId}/model/file`
    : undefined;

  return (
    <div className="workflow-stack">
      <section className="workflow-card">
        <WorkflowHeader eyebrow="SPATIAL WORKSPACE" title="Site location, survey coordinates and model" description="The site overview, imported asset coordinates, 3D model and 2D AutoCAD drawing are separate views. Site pin is illustrative; asset locations come from survey data." />
        <Alert message={error} />
        <Alert message={notice} kind="success" />
        <div className="spatial-summary"><span><strong>{mapRecords.filter((record) => record.latitude != null && record.longitude != null).length}</strong> coordinate records</span><span><strong>{coordinateExceptions}</strong> coordinate exceptions</span><span><strong>{missingAssets.length}</strong> assets missing coordinates</span><span><strong>{duplicateTags}</strong> duplicate tags</span><span className="synthetic-tag">SYNTHETIC FACILITY EXTENT</span></div>
        <div className="site-location-panel">
          <div className="spatial-panel-heading"><div><strong>Plant site · St. John&apos;s, Newfoundland and Labrador</strong><small>{DEMO_SITE_LOCATION.note} · illustrative marker, not survey positioning</small></div><span className="synthetic-tag">WORLD MAP</span></div>
          <Suspense fallback={<div className="preview-loading site-map-loading">Loading site map…</div>}>
            <LocationMap records={[]} siteLocation={DEMO_SITE_LOCATION} height={280} />
          </Suspense>
        </div>
        <div className="spatial-grid">
          <div className="spatial-map-panel">
            <div className="spatial-panel-heading"><div><strong>Asset survey coordinate map</strong><small>Separate from the site pin · click to propose a coordinate</small></div><Status value={coordinates?.coordinate_system ?? "Synthetic local grid"} /></div>
            <Suspense fallback={<div className="preview-loading">Loading map…</div>}>
              <LocationMap records={mapRecords.filter((record) => assetTagCounts.get(record.asset_tag) === 1)} height={365} onPick={chooseOnMap} onSelect={selectMapTag} />
            </Suspense>
            <form className="coordinate-form" onSubmit={(event) => void saveLocation(event)}>
              <label>Asset<select required value={selectedAssetId} onChange={(event) => setSelectedAssetId(event.target.value)}><option value="">Select asset</option>{assets.map((asset) => <option value={asset.id} key={asset.id}>{asset.asset_tag} · {asset.name}</option>)}</select></label>
              <div className="coordinate-inputs"><label>Latitude<input required type="number" step="any" min="-90" max="90" value={latitude} onChange={(event) => setLatitude(event.target.value)} /></label><label>Longitude<input required type="number" step="any" min="-180" max="180" value={longitude} onChange={(event) => setLongitude(event.target.value)} /></label></div>
              {selectedAssetIsAmbiguous && <p className="validation-errors">This asset tag is duplicated. Resolve the duplicate before assigning a location.</p>}
              {coordinateSystem === "Synthetic Local Grid DEMO-01" && latitude && longitude && (Number(latitude) < -11 || Number(latitude) > -9 || Number(longitude) < -26 || Number(longitude) > -24) && <p className="validation-errors">Outside configured demo bounds (lat -11 to -9, lon -26 to -24). Saving records an exception for review.</p>}
              <button className="button button-primary" disabled={busy || !selectedAsset || Boolean(selectedAssetIsAmbiguous)}>{busy ? "Saving…" : "Save reviewed location"}</button>
            </form>
            <form className="survey-import-form" onSubmit={(event) => void previewSurvey(event)}>
              <strong>Import survey coordinates</strong>
              <p className="workflow-muted">CSV columns: asset_tag, latitude, longitude; optional coordinate_system column.</p>
              <label>Coordinate reference / datum<input value={coordinateSystem} onChange={(event) => { setCoordinateSystem(event.target.value); setSurveyPreview(null); }} required maxLength={100} /></label>
              <label>Survey CSV<input type="file" accept=".csv,text/csv" onChange={(event) => { setSurveyFile(event.target.files?.[0] ?? null); setSurveyPreview(null); }} /></label>
              <button className="button button-secondary" disabled={busy || !surveyFile}>{busy ? "Checking…" : "Preview survey import"}</button>
              {surveyPreview && <div className="survey-preview-summary" role="status">
                <strong>{surveyPreview.accepted_count} ready · {surveyPreview.rejected_count} need correction</strong>
                <div className="survey-preview-rows">{surveyPreview.rows.slice(0, 8).map((row) => <p key={`${row.source_row}-${row.asset_tag}`}><strong>Row {row.source_row} · {row.asset_tag || "No tag"}</strong>{row.errors.length ? ` — ${row.errors.join(" ")}` : ` — ${row.latitude}, ${row.longitude} (${row.coordinate_system})`}</p>)}</div>
                {surveyPreview.rows.length > 8 && <small>Showing first 8 of {surveyPreview.rows.length} rows.</small>}
                <button type="button" className="button button-primary" disabled={busy || surveyPreview.rejected_count > 0 || !surveyPreview.accepted_count} onClick={() => void commitSurvey()}>{busy ? "Importing…" : "Confirm and import survey coordinates"}</button>
              </div>}
            </form>
          </div>
          <div className="spatial-model-panel">
            <div className="spatial-panel-heading"><div><strong>{referenceModel ? "Offshore platform visual reference" : modelUrl ? "3D platform model" : "3D asset schematic"}</strong><small>{referenceModel ? "Orbit, pan and zoom in Sketchfab · visual reference only" : "Orbit, pan and zoom · asset markers use configured survey alignment"}</small></div><span className="synthetic-tag">{referenceModel ? "ONLINE REFERENCE" : modelUrl ? "GLB MODEL PREVIEW" : "SCHEMATIC"}</span></div>
            <div className="spatial-model-view">
              <Suspense fallback={<div className="preview-loading">Loading 3D schematic…</div>}>
                <ModelPreview assets={referenceModel ? [] : modelAssets} modelUrl={modelUrl} referenceModel={referenceModel} onSelect={(asset) => {
                  const match = assets.find((item) => item.id === asset.id);
                  if (match) setSelectedAssetId(match.id);
                }} />
              </Suspense>
            </div>
            {referenceModel ? (
              <>
                <p className="model-source-attribution">
                  <a href={REFERENCE_MODEL.modelUrl} target="_blank" rel="noopener noreferrer">{REFERENCE_MODEL.title}</a>
                  {" by "}
                  <a href={REFERENCE_MODEL.authorUrl} target="_blank" rel="noopener noreferrer">{REFERENCE_MODEL.author}</a>
                  {" · "}
                  <a href={REFERENCE_MODEL.licenseUrl} target="_blank" rel="noopener noreferrer">{REFERENCE_MODEL.licenseLabel}</a>
                  {" · hosted by Sketchfab"}
                </p>
                <p className="model-limitations">Low-detail visual reference only; not a project model, not survey-aligned, and not suitable for engineering measurements. The external viewer requires internet access. Upload a customer GLB/glTF to map project assets onto its geometry.</p>
                <p className="model-limitations">Alignment controls are disabled for this generic external reference. Upload a customer GLB/glTF to enable project-specific alignment and asset markers.</p>
              </>
            ) : (
              <>
                <div className="model-selection">{selectedAsset ? <><strong>{selectedAsset.asset_tag}</strong><span>{selectedAsset.name}</span></> : <span>Survey markers appear after a coordinate-to-model alignment is saved.</span>}</div>
                <p className="model-limitations">{modelUrl ? "Survey points are projected to local east/north metres from the configured geographic origin, then rotated and scaled into model units. Set a known tie point before relying on alignment. This viewer does not convert DWG or certify placement." : "The schematic is for spatial review and is not survey-accurate."}</p>
                <form className="placement-form" onSubmit={(event) => void savePlacement(event)}>
                  <strong>Survey-to-model alignment</strong>
                  <p className="workflow-muted">Set a known survey point and its corresponding model XYZ. The reference label must match imported coordinate records.</p>
                  <label>Survey coordinate reference<input required maxLength={100} value={placementDraft.coordinate_system} onChange={(event) => setPlacementDraft((current) => ({ ...current, coordinate_system: event.target.value }))} /></label>
                  <div className="coordinate-inputs">
                    <label>Origin latitude<input required type="number" step="any" min="-90" max="90" value={placementDraft.survey_origin_latitude} onChange={(event) => setPlacementDraft((current) => ({ ...current, survey_origin_latitude: Number(event.target.value) }))} /></label>
                    <label>Origin longitude<input required type="number" step="any" min="-180" max="180" value={placementDraft.survey_origin_longitude} onChange={(event) => setPlacementDraft((current) => ({ ...current, survey_origin_longitude: Number(event.target.value) }))} /></label>
                  </div>
                  <div className="coordinate-inputs">
                    <label>Model origin X<input required type="number" step="any" value={placementDraft.model_origin_x} onChange={(event) => setPlacementDraft((current) => ({ ...current, model_origin_x: Number(event.target.value) }))} /></label>
                    <label>Model origin Y<input required type="number" step="any" value={placementDraft.model_origin_y} onChange={(event) => setPlacementDraft((current) => ({ ...current, model_origin_y: Number(event.target.value) }))} /></label>
                    <label>Model origin Z<input required type="number" step="any" value={placementDraft.model_origin_z} onChange={(event) => setPlacementDraft((current) => ({ ...current, model_origin_z: Number(event.target.value) }))} /></label>
                  </div>
                  <div className="coordinate-inputs">
                    <label>Rotation °<input required type="number" step="any" min="-360" max="360" value={placementDraft.rotation_degrees} onChange={(event) => setPlacementDraft((current) => ({ ...current, rotation_degrees: Number(event.target.value) }))} /></label>
                    <label>Metres / model unit<input required type="number" step="any" min="0.000001" value={placementDraft.meters_per_model_unit} onChange={(event) => setPlacementDraft((current) => ({ ...current, meters_per_model_unit: Number(event.target.value) }))} /></label>
                  </div>
                  <button className="button button-secondary" disabled={busy}>{busy ? "Saving…" : "Save alignment"}</button>
                </form>
              </>
            )}
          </div>
        </div>
        <div className="coordinate-review">
          <div className="spatial-panel-heading"><div><strong>Coordinate and coverage QA</strong><small>Missing, unmatched, duplicate-tag, or out-of-bounds records need explicit review.</small></div><span>{coordinateReviewRows.length} rows</span><button className="button button-secondary" disabled={busy || !coordinates?.records.length} onClick={() => void acceptCoordinates()}>{busy ? "Reviewing…" : "Accept reviewable coordinates"}</button></div>
          <div className="table-scroll"><table><thead><tr><th>ASSET TAG</th><th>LATITUDE</th><th>LONGITUDE</th><th>COORDINATE SYSTEM</th><th>SOURCE / ROW</th><th>STATUS</th><th>REVIEW NOTE</th></tr></thead>
            <tbody>{coordinateReviewRows.map((record) => <tr key={record.key}><td className="table-primary">{record.assetTag}</td><td>{record.latitude ?? "—"}</td><td>{record.longitude ?? "—"}</td><td>{record.coordinateSystem}</td><td>{record.source}{record.sourceRow !== "—" ? ` · ${record.sourceRow}` : ""}</td><td><Status value={record.status} /></td><td>{record.note}</td></tr>)}
            {!coordinateReviewRows.length && <tr><td colSpan={7} className="empty-table">No coordinate records or assets to review.</td></tr>}</tbody>
          </table></div>
        </div>
      </section>

      <section className="workflow-card">
        <WorkflowHeader eyebrow="2D AUTOCAD DRAWING" title="Separate 2D drawing viewer" description="This view displays extracted DXF linework and text—not the geographic map. The SVG preview is for triage, not a certified or editable engineering drawing." action={dxfDetail && <button className="button button-secondary" onClick={() => setDxfDetail(null)}>Close preview</button>} />
        <Alert message={error} />
        <div className="drawing-layout">
          <div className="drawing-upload">
            {!readOnly && (
              <>
                <form className="upload-drawing-form" onSubmit={(event) => void uploadDxf(event)}>
                  <label>AutoCAD DXF file<input type="file" accept=".dxf,application/dxf" onChange={(event) => setDxfFile(event.target.files?.[0] ?? null)} /></label>
                  <button className="button button-primary" disabled={busy || !dxfFile}>{busy ? "Processing…" : "Upload and extract"}</button>
                </form>
                <button type="button" className="button button-secondary" disabled={busy} onClick={() => void loadSyntheticDxf()}>{busy ? "Processing…" : "Import synthetic DXF sample"}</button>
                <button type="button" className="button button-secondary" disabled={busy} onClick={() => void loadSyntheticDxf("naoo_demo_seawater_pid.dxf")}>{busy ? "Processing…" : "Import synthetic P&ID sample"}</button>
              </>
            )}
            {readOnly && <p className="workflow-muted">Read-only view: synthetic drawing preview is available; importing and mapping are disabled.</p>}
            <div className="format-boundary"><strong>Supported extraction:</strong> LINE, POLYLINE/LWPOLYLINE, TEXT, and MTEXT. Text labels can be reviewed and linked to unique asset tags. The synthetic P&ID is a visual schematic only; symbols and process relationships are not interpreted. Blocks, dimensions, layer semantics, xrefs and other entities are not fully interpreted. DWG, Revit, IFC and automatic CAD-to-3D conversion are not supported. Samples are fictional and not for engineering use.</div>
            <div className="dxf-batch-list">
              {(dxfBatches ?? []).map((batch) => <button className={dxfDetail?.id === batch.id ? "dxf-batch dxf-batch-active" : "dxf-batch"} key={batch.id} onClick={() => void loadDxf(batch.id)}><span><strong>{batch.id.slice(0, 8)}</strong><small>{batch.line_count} lines · {batch.polyline_count} polylines · {batch.text_count} labels · {batch.unsupported_count} unsupported</small></span><Status value={batch.status} /></button>)}
              {!dxfBatches.length && <p className="workflow-muted">{dxfDetail?.id === "synthetic-demo-sample" ? "Viewing the shared synthetic drawing sample." : "No DXF extraction batches yet."}</p>}
            </div>
          </div>
          <div className="dxf-view-panel">
            {dxfDetail ? (
              <>
                <div className="dxf-detail-heading"><strong>{dxfDetail.file_name}</strong><span>{dxfDetail.entities.length} extracted entities{dxfDetail.truncated ? " · display capped at 5,000" : ""}</span></div>
                <DxfPreview entities={dxfDetail.entities} />
                <div className="dxf-limitations">{dxfDetail.limitations}</div>
                <div className="dxf-tag-matches"><strong>Drawing labels and tag review</strong><div>{dxfDetail.entities.filter((entity) => entity.label.trim()).slice(0, 30).map((entity) => <button key={entity.handle} className={selectedDxfEntity === entity.handle ? "tag-candidate tag-candidate-active" : "tag-candidate"} onClick={() => { setSelectedDxfEntity(entity.handle); setSelectedDxfAssetTag(entity.asset_tag ?? (uniqueAssets.some((asset) => asset.asset_tag === entity.label.trim()) ? entity.label.trim() : "")); }}>{entity.label}{entity.review_status === "Mapped" ? ` · ${entity.asset_tag}` : ""}</button>)}{!dxfDetail.entities.some((entity) => entity.label.trim()) && <span className="workflow-muted">No supported text entities in this extraction.</span>}</div></div>
                {!readOnly && selectedDxfEntity && selectedDxfItem && <form className="dxf-map-form" onSubmit={(event) => void mapDxfLabel(event)}>
                  <span><strong>Selected label:</strong> {selectedDxfItem.label} · {selectedDxfItem.layer}</span>
                  <label>Link to unique asset<select required value={selectedDxfAssetTag} onChange={(event) => setSelectedDxfAssetTag(event.target.value)}><option value="">Select asset tag</option>{uniqueAssets.map((asset) => <option key={asset.id} value={asset.asset_tag}>{asset.asset_tag} · {asset.name}</option>)}</select></label>
                  <Status value={selectedDxfItem.review_status ?? "Unreviewed"} />
                  <button className="button button-secondary" disabled={busy || !selectedDxfAssetTag}>{busy ? "Saving…" : "Review and link label"}</button>
                </form>}
              </>
            ) : <div className="drawing-empty"><strong>2D AutoCAD drawing viewer</strong><span>Upload a DXF or import the synthetic general-arrangement sample to display its linework and labels here.</span></div>}
          </div>
        </div>
      </section>

      <section className="workflow-card">
        <WorkflowHeader eyebrow="3D MODEL DELIVERY" title="Break down, tag, scope and QA models" description="Model upload extracts named mesh nodes into component rows. Review component tags and exact asset mappings, then assign 3D Specialist and modeller scope/QA work items with acceptance criteria." />
        {referenceModel && <p className="format-boundary">The online reference above is separate from this local model workflow. Component extraction, tag mapping and survey alignment apply to the stored GLB/glTF—not the Sketchfab reference. Upload a customer model to preview and map that project geometry.</p>}
        <div className="model-upload-layout">
          <div className="model-upload-status"><Status value={model?.model.status ?? "No model"} /><strong>{model?.model.name ?? "No project model metadata"}</strong><span>{model?.model.file_name ?? "No GLB/glTF file registered"}</span><small>Specialist: {model?.model.specialist_status ?? "—"} · Customer: {model?.model.customer_review_status ?? "—"}</small></div>
          <form className="upload-drawing-form" onSubmit={(event) => void uploadModel(event)}>
            <label>Prepared GLB / glTF file<input type="file" accept=".glb,.gltf,model/gltf-binary,model/gltf+json" onChange={(event) => setModelFile(event.target.files?.[0] ?? null)} /></label>
            <button className="button button-primary" disabled={busy || !modelFile}>{busy ? "Uploading…" : "Upload, break down and preview"}</button>
          </form>
        </div>
        <div className="model-component-register">
          <div className="spatial-panel-heading"><div><strong>Model component breakdown and tag mapping</strong><small>{model?.components.length ?? 0} component records · exact tag mapping only; ambiguous tags must be resolved first</small></div></div>
          <div className="table-scroll"><table><thead><tr><th>COMPONENT TAG</th><th>MODEL NODE / DESCRIPTION</th><th>ASSET REGISTER LINK</th><th>QA STATUS</th><th></th></tr></thead>
            <tbody>{(model?.components ?? []).map((component) => {
              const draft = componentDrafts[component.id] ?? { component_tag: component.component_tag, component_name: component.component_name, qa_status: component.qa_status, asset_tag: "" };
              return <tr key={component.id}>
                <td><input aria-label={`Component tag ${component.component_tag}`} value={draft.component_tag} onChange={(event) => setComponentDrafts((current) => ({ ...current, [component.id]: { ...draft, component_tag: event.target.value } }))} /></td>
                <td><input aria-label={`Component name ${component.component_name}`} value={draft.component_name} onChange={(event) => setComponentDrafts((current) => ({ ...current, [component.id]: { ...draft, component_name: event.target.value } }))} /></td>
                <td><select aria-label={`Asset mapping ${component.component_tag}`} value={draft.asset_tag} onChange={(event) => setComponentDrafts((current) => ({ ...current, [component.id]: { ...draft, asset_tag: event.target.value } }))}><option value="">Unmapped</option>{uniqueAssets.map((asset) => <option key={asset.id} value={asset.asset_tag}>{asset.asset_tag}</option>)}</select></td>
                <td><select aria-label={`Component QA ${component.component_tag}`} value={draft.qa_status} onChange={(event) => setComponentDrafts((current) => ({ ...current, [component.id]: { ...draft, qa_status: event.target.value } }))}>{["Open", "Review", "Accepted", "Changes Requested", "Blocked"].map((status) => <option key={status}>{status}</option>)}</select></td>
                <td><button className="button button-mini" disabled={busy} onClick={() => void saveComponent(component)}>Save</button></td>
              </tr>;
            })}</tbody>
          </table></div>
        </div>
        <div className="model-task-board">
          <div className="spatial-panel-heading"><div><strong>Specialist and freelance modelling work</strong><small>Scope, assignee, schedule, acceptance criteria, QA status and review notes are persisted per project.</small></div></div>
          {(model?.tasks ?? []).map((task) => {
            const draft = taskDrafts[task.id] ?? { assigned_to: task.assigned_to, role: task.role, due_date: task.due_date ?? "", status: task.status, scope: task.scope, acceptance_criteria: task.acceptance_criteria, review_notes: task.review_notes };
            return <form className="model-task-card" key={task.id} onSubmit={(event) => { event.preventDefault(); void saveModelTask(task); }}>
              <div className="model-task-heading"><span className="synthetic-tag">{task.task_type}</span><strong>{task.title}</strong><Status value={draft.status} /></div>
              <div className="coordinate-inputs">
                <label>Assigned specialist / modeller<input required value={draft.assigned_to} onChange={(event) => setTaskDrafts((current) => ({ ...current, [task.id]: { ...draft, assigned_to: event.target.value } }))} /></label>
                <label>Role / supplier<input value={draft.role} onChange={(event) => setTaskDrafts((current) => ({ ...current, [task.id]: { ...draft, role: event.target.value } }))} /></label>
                <label>Due date<input type="date" value={draft.due_date} onChange={(event) => setTaskDrafts((current) => ({ ...current, [task.id]: { ...draft, due_date: event.target.value } }))} /></label>
                <label>Status<select value={draft.status} onChange={(event) => setTaskDrafts((current) => ({ ...current, [task.id]: { ...draft, status: event.target.value } }))}>{["Not Started", "Ready", "In Progress", "In Review", "Accepted", "Changes Requested", "Blocked"].map((status) => <option key={status}>{status}</option>)}</select></label>
              </div>
              <label>Scope of work<textarea rows={2} value={draft.scope} onChange={(event) => setTaskDrafts((current) => ({ ...current, [task.id]: { ...draft, scope: event.target.value } }))} /></label>
              <label>Acceptance criteria<textarea rows={2} value={draft.acceptance_criteria} onChange={(event) => setTaskDrafts((current) => ({ ...current, [task.id]: { ...draft, acceptance_criteria: event.target.value } }))} /></label>
              <label>QA review notes / corrective actions<textarea rows={2} value={draft.review_notes} onChange={(event) => setTaskDrafts((current) => ({ ...current, [task.id]: { ...draft, review_notes: event.target.value } }))} /></label>
              <button className="button button-secondary" disabled={busy}>{busy ? "Saving…" : "Save work item"}</button>
            </form>;
          })}
          <form className="model-task-card model-task-create" onSubmit={(event) => void createModelTask(event)}>
            <strong>Add specialist/modeller work item</strong>
            <div className="coordinate-inputs">
              <label>Work type<select value={newTask.task_type} onChange={(event) => setNewTask((current) => ({ ...current, task_type: event.target.value }))}>{["Scope", "Modelling", "QA"].map((type) => <option key={type}>{type}</option>)}</select></label>
              <label>Title<input required value={newTask.title} onChange={(event) => setNewTask((current) => ({ ...current, title: event.target.value }))} /></label>
              <label>Assigned to<input required value={newTask.assigned_to} onChange={(event) => setNewTask((current) => ({ ...current, assigned_to: event.target.value }))} /></label>
              <label>Role / supplier<input value={newTask.role} onChange={(event) => setNewTask((current) => ({ ...current, role: event.target.value }))} /></label>
            </div>
            <label>Scope<input value={newTask.scope} onChange={(event) => setNewTask((current) => ({ ...current, scope: event.target.value }))} /></label>
            <label>Acceptance criteria<input value={newTask.acceptance_criteria} onChange={(event) => setNewTask((current) => ({ ...current, acceptance_criteria: event.target.value }))} /></label>
            <button className="button button-primary" disabled={busy}>{busy ? "Creating…" : "Create work item"}</button>
          </form>
        </div>
      </section>
    </div>
  );
}

function MiniRegister({ title, headers, rows }: { title: string; headers: string[]; rows: string[][] }) {
  return (
    <div className="mini-register"><h3>{title}<span>{rows.length}</span></h3>
      {rows.length ? <div className="table-scroll"><table><thead><tr>{headers.map((header) => <th key={header}>{header}</th>)}</tr></thead><tbody>{rows.slice(0, 8).map((row, index) => <tr key={`${title}-${index}`}>{row.map((cell, cellIndex) => <td className={cellIndex === 0 ? "table-primary" : ""} key={`${index}-${cellIndex}`}>{cell || "—"}</td>)}</tr>)}</tbody></table></div> : <p className="workflow-muted">No {title.toLowerCase()} are currently recorded.</p>}
    </div>
  );
}

function EngineeringWorkspace({ projectId }: Pick<Props, "projectId">) {
  const [data, setData] = useState<EngineeringData | null>(null);
  const [error, setError] = useState("");
  useEffect(() => {
    let active = true;
    api<EngineeringData>(`/projects/${projectId}/engineering`).then((result) => { if (active) setData(result); }).catch((reason: unknown) => { if (active) setError(requestError(reason)); });
    return () => { active = false; };
  }, [projectId]);
  return (
    <div className="workflow-stack">
      <section className="workflow-card">
        <WorkflowHeader eyebrow="ENGINEERING REGISTERS" title="Documents, drawings and operational context" description="Browse traceable source registers. PDF/image interpretation, OCR, document control integration and automatic engineering decisions are outside this prototype." />
        <Alert message={error} />
        {data && <div className="engineering-register-grid">
          <MiniRegister title="Documents" headers={["DOCUMENT", "TITLE", "TYPE", "REVISION", "STATUS"]} rows={data.documents.map((item) => [item.document_id, item.title, item.document_type, item.revision, item.status])} />
          <MiniRegister title="P&ID drawing tags" headers={["TAG", "ASSET LINK", "REVIEW"]} rows={data.drawing_tags.map((item) => [item.tag, item.asset_id ? "Linked" : "Unlinked", item.review_status])} />
          <MiniRegister title="Valves" headers={["VALVE TAG", "TYPE", "STATUS"]} rows={data.valves.map((item) => [item.valve_tag, item.valve_type, item.status])} />
          <MiniRegister title="Inspections" headers={["INSPECTION", "TYPE", "STATUS"]} rows={data.inspections.map((item) => [item.inspection_id, item.inspection_type, item.status])} />
          <MiniRegister title="Work packs" headers={["WORK PACK", "TITLE", "OWNER", "STATUS"]} rows={data.work_packs.map((item) => [item.work_pack_id, item.title, item.owner, item.status])} />
          <MiniRegister title="Anomalies" headers={["ANOMALY", "CATEGORY", "SEVERITY", "STATUS"]} rows={data.anomalies.map((item) => [item.anomaly_id, item.category, item.severity, item.status])} />
          <MiniRegister title="Risks" headers={["RISK", "LIKELIHOOD", "CONSEQUENCE", "STATUS"]} rows={data.risks.map((item) => [item.risk_id, item.likelihood, item.consequence, item.status])} />
          <MiniRegister title="Media" headers={["MEDIA", "TYPE", "FILE NAME"]} rows={data.media.map((item) => [item.media_id, item.media_type, item.file_name])} />
        </div>}
      </section>
    </div>
  );
}

function SupportWorkspace({ projectId }: Pick<Props, "projectId">) {
  const [data, setData] = useState<{
    support: Array<{ request_id: string; classification: string; severity: string; status: string; assigned_owner: string }>;
    sops: Array<{ sop_id: string; title: string; version: string; status: string }>;
    training: Array<{ title: string; completion_status: string; audience: string }>;
    mentoring: Array<{ title: string; status: string; assigned_trainee: string }>;
    lessons: Array<{ title: string; recommendation: string; status: string }>;
    feedback: Array<{ feedback_id: string; source: string; priority: string; status: string }>;
  } | null>(null);
  const [error, setError] = useState("");
  useEffect(() => {
    let active = true;
    api<typeof data>(`/projects/${projectId}/knowledge`).then((result) => { if (active) setData(result); }).catch((reason: unknown) => { if (active) setError(requestError(reason)); });
    return () => { active = false; };
  }, [projectId]);
  return (
    <section className="workflow-card">
      <WorkflowHeader eyebrow="ENABLEMENT & OPERATIONS" title="Support, training and knowledge" description="Synthetic support and adoption registers. This workspace is not an external ticketing, LMS, or knowledge-base integration." />
      <Alert message={error} />
      {data && <div className="engineering-register-grid">
        <MiniRegister title="Support requests" headers={["REQUEST", "CLASSIFICATION", "SEVERITY", "STATUS", "OWNER"]} rows={data.support.map((item) => [item.request_id, item.classification, item.severity, item.status, item.assigned_owner])} />
        <MiniRegister title="Standard procedures" headers={["SOP", "TITLE", "VERSION", "STATUS"]} rows={data.sops.map((item) => [item.sop_id, item.title, item.version, item.status])} />
        <MiniRegister title="Training sessions" headers={["SESSION", "AUDIENCE", "COMPLETION"]} rows={data.training.map((item) => [item.title, item.audience, item.completion_status])} />
        <MiniRegister title="Mentoring tasks" headers={["TITLE", "TRAINEE", "STATUS"]} rows={data.mentoring.map((item) => [item.title, item.assigned_trainee, item.status])} />
        <MiniRegister title="Lessons learned" headers={["TITLE", "RECOMMENDATION", "STATUS"]} rows={data.lessons.map((item) => [item.title, item.recommendation, item.status])} />
        <MiniRegister title="Product feedback" headers={["FEEDBACK", "SOURCE", "PRIORITY", "STATUS"]} rows={data.feedback.map((item) => [item.feedback_id, item.source, item.priority, item.status])} />
      </div>}
    </section>
  );
}

function ReportsWorkspace({ projectId }: Pick<Props, "projectId">) {
  const reports = [
    ["project-summary.csv", "Project summary", "Scope, status, milestones and package readiness", "CSV"],
    ["quality.csv", "Data quality register", "Issue evidence, dispositions and score methodology", "CSV"],
    ["support.csv", "Support register", "Classification, ownership and status", "CSV"],
    ["management.csv", "Management report", "Reviews, changes and go-live readiness", "CSV"],
    ["assets.xlsx", "Asset register", "Synthetic asset and hierarchy records", "XLS"],
  ];
  return (
    <section className="workflow-card">
      <WorkflowHeader eyebrow="PROJECT OUTPUTS" title="Reports and controlled exports" description="Downloads are generated from persisted project records. Exported data remains synthetic in this demo environment." />
      <div className="workflow-report-grid">
        {reports.map(([path, title, description, kind]) => <a key={path} href={`${API_BASE}/projects/${projectId}/reports/${path}`}><span className="report-file-icon">{kind}</span><span><strong>{title}</strong><small>{description}</small></span><span className="report-download">↓</span></a>)}
      </div>
      <div className="format-boundary">Reports are point-in-time exports. They do not provide automated customer delivery, scheduling, e-signature, or regulatory certification.</div>
    </section>
  );
}

export default function WorkflowWorkspace(props: Props) {
  const { active, projectId, projectName, assets, coordinates, onRefresh, onNavigate, onProjectSelected } = props;
  const pageTitles: Record<string, string> = {
    implementation: "Customer onboarding",
    data: "Data intake",
    quality: "Data quality",
    hierarchy: "Hierarchy review",
    assets: "Asset register",
    engineering: "Engineering",
    location: "Map & model",
    support: "Support & knowledge",
    reports: "Reports & exports",
  };
  const page = (() => {
    switch (active) {
      case "implementation": return <OnboardingWorkspace projectId={projectId} onNavigate={onNavigate} onProjectSelected={onProjectSelected} />;
      case "data": return <AssetImportWorkspace projectId={projectId} onRefresh={onRefresh} />;
      case "quality": return <QualityWorkspace projectId={projectId} onRefresh={onRefresh} />;
      case "hierarchy": return <HierarchyWorkspace projectId={projectId} assets={assets} onRefresh={onRefresh} />;
      case "assets": return <AssetRegisterWorkspace assets={assets} />;
      case "engineering": return <EngineeringWorkspace projectId={projectId} />;
      case "location": return <SpatialWorkspace projectId={projectId} assets={assets} coordinates={coordinates} onRefresh={onRefresh} readOnly={props.readOnly} />;
      case "support": return <SupportWorkspace projectId={projectId} />;
      case "reports": return <ReportsWorkspace projectId={projectId} />;
      default: return <OnboardingWorkspace projectId={projectId} onNavigate={onNavigate} onProjectSelected={onProjectSelected} />;
    }
  })();
  return (
    <div className="workflow-page">
      <div className="page-title-row">
        <div><div className="eyebrow">PROJECT WORKSPACE <span className="eyebrow-divider">/</span> {projectName}</div><h1>{pageTitles[active] ?? "Project workspace"}</h1><p className="page-subtitle">Customer delivery workflow <span className="dot-separator">·</span> Synthetic demonstration data</p></div>
        <div className="page-actions"><span className="synthetic-tag">DEMO ENVIRONMENT</span></div>
      </div>
      {page}
    </div>
  );
}
