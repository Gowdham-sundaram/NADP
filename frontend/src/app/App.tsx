import { lazy, Suspense, useEffect, useRef, useState, type CSSProperties, type ReactNode } from "react";
import type { CoordinateResponse } from "./LocationMap";
import { DEMO_SITE_LOCATION } from "./siteLocation";
import { isDefaultDemoModel, REFERENCE_MODEL } from "./referenceModel";
import DxfPreview, { type DxfEntity } from "./DxfPreview";
import LoginScreen from "./LoginScreen";
import WorkflowWorkspace from "./WorkflowWorkspace";

const API_BASE = import.meta.env.VITE_API_BASE_URL ?? "/api/v1";
const LocationMap = lazy(() => import("./LocationMap"));
const ModelPreview = lazy(() => import("./ModelPreview"));

type Health = { status: string; database: string; environment: string };
type AuthUser = { id: string; email: string; role: "editor" | "read_only"; is_guest?: boolean };
type AuthResponse = { user: AuthUser };
type Project = { id: string; name: string; code: string; phase: string; status: string; target_go_live?: string | null };
type DataPackage = { name: string; type: string; status: string; due_date: string | null };
type Finding = { id: string; title: string; asset: string; severity: string; status: string; action: string };
type Dashboard = {
  project: Project;
  facility: { name: string; code: string } | null;
  contracted_asset_limit: number;
  takeoff_asset_count: number;
  takeoff_over_limit: boolean;
  asset_record_count: number;
  validated_asset_count: number;
  data_packages: { required: number; received: number; outstanding: number; requests: DataPackage[] };
  modules: { total: number; complete: number; items: Array<{ name: string; status: string; owner: string }> };
  milestones: Array<{ name: string; target_date: string | null; status: string }>;
  quality: { score: number; open_issue_count: number; issue_counts: Record<string, number> };
  open_findings: Finding[];
  next_recommended_action: string;
};
type Quality = Dashboard["quality"] & {
  issues: Array<{
    id: string;
    rule_id: string;
    rule_name: string;
    entity_type: string;
    entity_id: string;
    severity: string;
    status: string;
  }>;
};
type ModelComponent = { component_tag: string; component_name: string; mapping_status: string; qa_status: string };
type ModelResponse = {
  model: { name: string; file_name: string | null; format: string; status: string; customer_review_status: string; specialist_status: string };
  components: ModelComponent[];
  positioned_assets: Array<{ id: string; asset_tag: string; name: string; model_position: [number, number, number] }>;
  limitations: string;
};
type DxfBatch = { id: string };
type DxfDetail = { id: string; file_name: string; entities: DxfEntity[]; truncated: boolean; limitations: string };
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
type Engineering = {
  documents: Array<{ document_id: string; title: string; document_type: string; revision: string; status: string }>;
  valves: Array<{ valve_tag: string; valve_type: string; status: string }>;
  inspections: Array<{ inspection_id: string; inspection_type: string; status: string }>;
  work_packs: Array<{ work_pack_id: string; title: string; status: string; owner: string }>;
  anomalies: Array<{ anomaly_id: string; category: string; severity: string; status: string }>;
  risks: Array<{ risk_id: string; likelihood: string; consequence: string; status: string }>;
  drawing_tags: Array<{ tag: string; review_status: string }>;
  media: Array<{ media_id: string; media_type: string; file_name: string }>;
};
type Management = {
  readiness: string;
  blocking_items: number;
  accepted_exceptions: number;
  actions: Array<{ description: string; owner: string; status: string; due_date: string | null }>;
  changes: Array<{ request_id: string; decision: string; asset_limit_impact: number; schedule_impact_days: number }>;
  reviews: Array<{ title: string; decision: string }>;
  go_live: Array<{ criterion: string; owner: string; status: string }>;
};
type Knowledge = {
  support: Array<{ request_id: string; classification: string; status: string; severity: string }>;
  sops: Array<{ sop_id: string; title: string; status: string }>;
  training: Array<{ title: string; completion_status: string }>;
  mentoring: Array<{ title: string; status: string }>;
  lessons: Array<{ title: string; status: string }>;
  feedback: Array<{ feedback_id: string; priority: string; status: string }>;
};

async function api<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`, { credentials: "include", ...init });
  if (!response.ok) {
    const detail = await response.text();
    throw new ApiError(detail || `Request failed (${response.status})`, response.status);
  }
  return response.json() as Promise<T>;
}

class ApiError extends Error {
  constructor(message: string, readonly status: number) {
    super(message);
  }
}

function formatDate(value?: string | null) {
  if (!value) return "Not scheduled";
  return new Intl.DateTimeFormat("en", { day: "numeric", month: "short", year: "numeric" }).format(new Date(value));
}

function statusClass(value?: string) {
  const status = (value ?? "").toLowerCase();
  if (["complete", "received", "validated", "approved", "resolved", "accepted"].some((word) => status.includes(word))) return "status-good";
  if (["critical", "rejected", "overdue", "not ready"].some((word) => status.includes(word))) return "status-danger";
  if (["in progress", "review", "pending", "requested", "partial", "submitted"].some((word) => status.includes(word))) return "status-warn";
  return "status-neutral";
}

function StatusPill({ value }: { value?: string }) {
  return <span className={`status-pill ${statusClass(value)}`}>{value || "Not set"}</span>;
}

function DeferredContent({ children, minHeight }: { children: ReactNode; minHeight: number }) {
  const containerRef = useRef<HTMLDivElement>(null);
  const [visible, setVisible] = useState(false);

  useEffect(() => {
    const container = containerRef.current;
    if (!container) return;
    if (typeof IntersectionObserver === "undefined") {
      setVisible(true);
      return;
    }

    const observer = new IntersectionObserver(([entry]) => {
      if (entry.isIntersecting) {
        setVisible(true);
        observer.disconnect();
      }
    }, { rootMargin: "200px" });
    observer.observe(container);
    return () => observer.disconnect();
  }, []);

  return (
    <div className="deferred-content" ref={containerRef} style={{ minHeight }}>
      {visible ? children : <span className="deferred-placeholder">Preview loads when in view</span>}
    </div>
  );
}

const navigation = [
  { id: "dashboard", label: "Overview", glyph: "OV" },
  { id: "implementation", label: "Implementation", glyph: "IM" },
  { id: "data", label: "Data intake", glyph: "DI" },
  { id: "quality", label: "Data quality", glyph: "DQ" },
  { id: "hierarchy", label: "Hierarchy", glyph: "HY" },
  { id: "assets", label: "Asset register", glyph: "AR" },
  { id: "engineering", label: "Engineering", glyph: "EN" },
  { id: "location", label: "Map & model", glyph: "MM" },
  { id: "support", label: "Support & knowledge", glyph: "SK" },
  { id: "reports", label: "Reports", glyph: "RP" },
];

export default function App() {
  const [authUser, setAuthUser] = useState<AuthUser | null>(null);
  const [authChecked, setAuthChecked] = useState(false);
  const [authBusy, setAuthBusy] = useState(false);
  const [authError, setAuthError] = useState("");
  const [authActionError, setAuthActionError] = useState("");
  const [health, setHealth] = useState<Health | null>(null);
  const [dashboard, setDashboard] = useState<Dashboard | null>(null);
  const [quality, setQuality] = useState<Quality | null>(null);
  const [coordinates, setCoordinates] = useState<CoordinateResponse | null>(null);
  const [model, setModel] = useState<ModelResponse | null>(null);
  const [dxfPreview, setDxfPreview] = useState<DxfDetail | null>(null);
  const [dxfPreviewError, setDxfPreviewError] = useState("");
  const [assets, setAssets] = useState<Asset[]>([]);
  const [engineering, setEngineering] = useState<Engineering | null>(null);
  const [management, setManagement] = useState<Management | null>(null);
  const [knowledge, setKnowledge] = useState<Knowledge | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [refreshKey, setRefreshKey] = useState(0);
  const [activeSection, setActiveSection] = useState("dashboard");
  const [projects, setProjects] = useState<Project[]>([]);
  const [selectedProjectId, setSelectedProjectId] = useState("");

  useEffect(() => {
    let active = true;
    async function restoreSession() {
      try {
        const session = await api<AuthResponse>("/auth/session");
        if (active) setAuthUser(session.user);
      } catch (reason) {
        if (!active) return;
        if (reason instanceof ApiError && reason.status === 401) {
          setAuthUser(null);
          setAuthError("");
        } else {
          setAuthError(reason instanceof Error ? reason.message : "Unable to verify your sign-in session.");
        }
      } finally {
        if (active) setAuthChecked(true);
      }
    }
    void restoreSession();
    return () => { active = false; };
  }, []);

  useEffect(() => {
    if (!authChecked || !authUser) return;
    const isReadOnly = authUser.role === "read_only";
    let active = true;
    async function loadProject() {
      setLoading(true);
      setError("");
      setDxfPreview(null);
      setDxfPreviewError("");
      try {
        const apiHealth = await api<Health>("/health");
        if (!isReadOnly) {
          await api("/demo/seed", { method: "POST" });
        }
        const projects = await api<Project[]>("/projects");
        setProjects(projects);
        const project = projects.find((item) => item.id === selectedProjectId) ??
          projects.find((item) => item.code === "NAOO-NADP-01") ??
          projects[0];
        if (!project) throw new Error("No project is available. Seed the synthetic demo project and retry.");
        if (!selectedProjectId) setSelectedProjectId(project.id);

        if (!isReadOnly) {
          await api(`/projects/${project.id}/quality/audit`, { method: "POST" });
        }
        const [projectDashboard, qualitySummary, coordinateData, modelData, assetRows, engineeringData, managementData, knowledgeData] =
          await Promise.all([
            api<Dashboard>(`/projects/${project.id}/dashboard`),
            api<Quality>(`/projects/${project.id}/quality`),
            api<CoordinateResponse>(`/projects/${project.id}/coordinates`),
            api<ModelResponse>(`/projects/${project.id}/model`),
            api<Asset[]>(`/projects/${project.id}/assets`),
            api<Engineering>(`/projects/${project.id}/engineering`),
            api<Management>(`/projects/${project.id}/management`),
            api<Knowledge>(`/projects/${project.id}/knowledge`),
          ]);
        if (!active) return;
        setHealth(apiHealth);
        setDashboard(projectDashboard);
        setQuality(qualitySummary);
        setCoordinates(coordinateData);
        setModel(modelData);
        setAssets(assetRows);
        setEngineering(engineeringData);
        setManagement(managementData);
        setKnowledge(knowledgeData);

        try {
          const dxfBatches = await api<DxfBatch[]>(`/projects/${project.id}/dxf`);
          if (!active) return;
          if (dxfBatches.length) {
            const preview = await api<DxfDetail>(`/projects/${project.id}/dxf/${dxfBatches[0].id}`);
            if (active) setDxfPreview(preview);
          } else {
            const preview = await api<DxfDetail>(`/projects/${project.id}/dxf/sample`);
            if (active) setDxfPreview(preview);
          }
        } catch (reason) {
          if (active) setDxfPreviewError(reason instanceof Error ? reason.message : "Unable to load the 2D drawing preview.");
        }
      } catch (reason) {
        if (active) setError(reason instanceof Error ? reason.message : "Unable to load project data.");
      } finally {
        if (active) setLoading(false);
      }
    }
    void loadProject();
    return () => { active = false; };
  }, [authChecked, authUser?.id, authUser?.role, refreshKey, selectedProjectId]);

  async function signIn(email: string, password: string) {
    setAuthBusy(true);
    setAuthError("");
    try {
      const session = await api<AuthResponse>("/auth/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email, password }),
      });
      setAuthUser(session.user);
    } catch (reason) {
      setAuthError(
        reason instanceof ApiError && reason.status === 401
          ? "Invalid email or password."
          : reason instanceof Error ? reason.message : "Unable to sign in.",
      );
    } finally {
      setAuthBusy(false);
    }
  }

  async function signOut() {
    setAuthBusy(true);
    setAuthActionError("");
    try {
      await api<{ status: string }>("/auth/logout", { method: "POST" });
      setAuthUser(null);
      setAuthChecked(true);
      setDashboard(null);
      setQuality(null);
      setCoordinates(null);
      setModel(null);
      setDxfPreview(null);
      setAssets([]);
      setEngineering(null);
      setManagement(null);
      setKnowledge(null);
      setProjects([]);
      setSelectedProjectId("");
    } catch (reason) {
      setAuthActionError(reason instanceof Error ? reason.message : "Unable to sign out.");
    } finally {
      setAuthBusy(false);
    }
  }

  const projectId = dashboard?.project.id;
  const referenceModel = Boolean(model && isDefaultDemoModel(model.model.file_name, model.model.name));
  const modelUrl = projectId && model?.model.file_name && !referenceModel && ["GLB", "glTF"].includes(model.model.format)
    ? `${API_BASE}/projects/${projectId}/model/file`
    : undefined;
  const reportUrl = (name: string) => projectId ? `${API_BASE}/projects/${projectId}/reports/${name}` : "#";
  const moduleProgress = dashboard && dashboard.modules.total
    ? Math.round((dashboard.modules.complete / dashboard.modules.total) * 100)
    : 0;
  const assetProgress = dashboard && dashboard.takeoff_asset_count
    ? Math.round((dashboard.validated_asset_count / dashboard.takeoff_asset_count) * 100)
    : 0;
  if (!authChecked) {
    return <main className="auth-screen"><p role="status">Checking your sign-in…</p></main>;
  }
  if (!authUser) {
    return <LoginScreen busy={authBusy} error={authError} onLogin={signIn} />;
  }
  return (
    <main className="app-shell">
      <aside className="sidebar">
        <a className="brand" href="#dashboard" aria-label="OFI-AIP home">
          <span className="brand-mark">O</span>
          <span>OFI<span className="brand-accent">·</span>AIP</span>
        </a>
        <div className="workspace-label">PROJECT WORKSPACE</div>
        <label className="project-switcher">
          <span className="project-avatar">{dashboard?.project.code?.[0] ?? "P"}</span>
          <span className="switcher-copy"><strong>{dashboard?.project.name ?? "Project workspace"}</strong><small>{dashboard?.project.code ?? "Project loading"}</small></span>
          <select aria-label="Select project" value={selectedProjectId} onChange={(event) => { setSelectedProjectId(event.target.value); setActiveSection("dashboard"); }}>
            {projects.map((project) => <option value={project.id} key={project.id}>{project.name} · {project.code}</option>)}
          </select>
        </label>
        <nav className="primary-nav" aria-label="Primary navigation">
          <span className="nav-section-label">PROJECT</span>
          {navigation.map((item) => (
            <a className={activeSection === item.id ? "nav-link nav-active" : "nav-link"} href={`#${item.id}`} key={item.id} onClick={() => setActiveSection(item.id)}>
              <span className="nav-glyph">{item.glyph}</span><span>{item.label}</span>
              {item.id === "assets" && dashboard && <span className="nav-count">{dashboard.asset_record_count}</span>}
              {item.id === "data" && dashboard && <span className="nav-count">{dashboard.data_packages.outstanding}</span>}
            </a>
          ))}
        </nav>
        <div className="sidebar-footer">
          <span className="environment-dot" />
          <span><strong>Demo environment</strong><small>Synthetic data only</small></span>
        </div>
      </aside>

      <section className="workspace">
        <header className="topbar">
          <div className="breadcrumbs"><span>Projects</span><span className="breadcrumb-separator">/</span><strong>{dashboard?.project.code ?? "Loading project"}</strong></div>
          <div className="topbar-actions">
            <span className="connection-indicator"><i />{health ? "Connected" : loading ? "Connecting" : "Offline"}</span>
            {authUser.role === "read_only" && <span className="access-mode-badge">READ ONLY</span>}
            <span className="user-avatar">{(authUser.is_guest ? "PD" : authUser.email.slice(0, 2)).toUpperCase()}</span>
            <span className="user-label"><strong>{authUser.is_guest ? "Public demo" : authUser.email}</strong><small>{authUser.role === "read_only" ? "Read-only access" : "Signed in"}</small></span>
            {authUser.is_guest ? (
              <button className="auth-signout" type="button" onClick={() => { setAuthUser(null); setAuthError(""); }}>
                Admin sign in
              </button>
            ) : (
              <button className="auth-signout" type="button" onClick={() => void signOut()} disabled={authBusy}>
                {authBusy ? "Signing out…" : "Sign out"}
              </button>
            )}
            {authActionError && <span className="auth-inline-error" role="alert">{authActionError}</span>}
          </div>
        </header>

        <div className="content" id="dashboard">
          {activeSection === "dashboard" ? <>
          <div className="page-title-row">
            <div>
              <div className="eyebrow">PROJECT OVERVIEW <span className="eyebrow-divider">/</span> {dashboard?.project.phase ?? "Implementation"}</div>
              <h1>{dashboard?.project.name ?? "Implementation dashboard"}</h1>
              <p className="page-subtitle">{dashboard?.facility?.name ?? "Synthetic offshore implementation portfolio"} <span className="dot-separator">·</span> Project status <StatusPill value={dashboard?.project.status} /></p>
            </div>
            <div className="page-actions">
              <button className="button button-secondary" onClick={() => setRefreshKey((key) => key + 1)} disabled={loading}>
                <span aria-hidden="true">↻</span> {loading ? "Refreshing…" : "Refresh"}
              </button>
              {projectId && <a className="button button-primary" href={reportUrl("project-summary.csv")}>Export summary <span aria-hidden="true">↓</span></a>}
            </div>
          </div>

          <div className="demo-banner">
            <span className="demo-icon">i</span>
            <span><strong>Demonstration workspace</strong> All project, asset, coordinate and engineering records shown here are synthetic.</span>
            <span className="demo-banner-status">API {health?.status ?? (loading ? "connecting" : "unavailable")}</span>
          </div>
          {authUser.role === "read_only" && (
            <div className="read-only-notice" role="status">
              {authUser.is_guest
                ? "Public demo access: you can view and export synthetic records; changes are disabled."
                : "Read-only account: you can view and export records, but changes are disabled."}
            </div>
          )}

          {error && (
            <div className="alert error" role="alert">
              <strong>Project data could not be loaded.</strong><span>{error}</span>
              <button className="button button-secondary" onClick={() => setRefreshKey((key) => key + 1)}>Retry</button>
            </div>
          )}

          {loading && !dashboard && <div className="loading-panel"><span className="loading-spinner" /> Loading project records…</div>}

          <section className="kpi-grid" aria-label="Project key metrics">
            <article className="kpi-card">
              <div className="kpi-heading"><span>ASSET SCOPE</span><span className="kpi-icon icon-blue">AS</span></div>
              <div className="kpi-value">{dashboard?.takeoff_asset_count ?? "—"}<span className="kpi-unit"> / {dashboard?.contracted_asset_limit ?? "—"}</span></div>
              <div className="kpi-foot"><span>Structure take-off vs contracted</span><span className={dashboard?.takeoff_over_limit ? "text-danger" : "text-good"}>{dashboard?.takeoff_over_limit ? "Over scope" : "On scope"}</span></div>
              <div className="kpi-progress"><i className={dashboard?.takeoff_over_limit ? "progress-danger" : ""} style={{ width: `${Math.min(100, dashboard ? (dashboard.takeoff_asset_count / Math.max(dashboard.contracted_asset_limit, 1)) * 100 : 0)}%` }} /></div>
            </article>
            <article className="kpi-card">
              <div className="kpi-heading"><span>ASSET REGISTER</span><span className="kpi-icon icon-violet">AR</span></div>
              <div className="kpi-value">{dashboard?.asset_record_count ?? "—"}<span className="kpi-unit"> records</span></div>
              <div className="kpi-foot"><span>{dashboard?.validated_asset_count ?? 0} validated of {dashboard?.takeoff_asset_count ?? 0} expected</span><span>{assetProgress}%</span></div>
              <div className="kpi-progress"><i className="progress-violet" style={{ width: `${assetProgress}%` }} /></div>
            </article>
            <article className="kpi-card">
              <div className="kpi-heading"><span>DATA PACKAGES</span><span className="kpi-icon icon-teal">DP</span></div>
              <div className="kpi-value">{dashboard?.data_packages.received ?? "—"}<span className="kpi-unit"> / {dashboard?.data_packages.required ?? "—"}</span></div>
              <div className="kpi-foot"><span>Received or under review</span><span className="text-warn">{dashboard?.data_packages.outstanding ?? 0} outstanding</span></div>
              <div className="kpi-progress"><i className="progress-teal" style={{ width: `${dashboard?.data_packages.required ? (dashboard.data_packages.received / dashboard.data_packages.required) * 100 : 0}%` }} /></div>
            </article>
            <article className="kpi-card">
              <div className="kpi-heading"><span>OPEN FINDINGS</span><span className="kpi-icon icon-amber">DQ</span></div>
              <div className="kpi-value">{quality?.open_issue_count ?? "—"}<span className="kpi-unit"> issues</span></div>
              <div className="kpi-foot"><span>Data quality score</span><span className={quality && quality.score < 70 ? "text-danger" : "text-good"}>{quality?.score ?? "—"} / 100</span></div>
              <div className="kpi-progress"><i className="progress-amber" style={{ width: `${quality?.score ?? 0}%` }} /></div>
            </article>
          </section>

          <div className="dashboard-grid">
            <section className="card project-health-card" id="implementation">
              <div className="card-heading">
                <div><p className="section-kicker">DELIVERY</p><h2>Implementation health</h2></div>
                <StatusPill value={management?.readiness ?? "Loading"} />
              </div>
              <div className="health-summary">
                <div className="progress-ring" style={{ "--progress": `${moduleProgress * 3.6}deg` } as CSSProperties}>
                  <div><strong>{moduleProgress}%</strong><small>complete</small></div>
                </div>
                <div className="health-copy">
                  <strong>{dashboard?.modules.complete ?? 0} of {dashboard?.modules.total ?? 0} modules completed</strong>
                  <p>{management?.blocking_items ?? 0} go-live blockers require attention. Track delivery against the scope baseline.</p>
                </div>
              </div>
              <div className="milestone-list">
                {(dashboard?.milestones ?? []).slice(0, 3).map((milestone) => (
                  <div className="milestone-row" key={milestone.name}>
                    <span className={`milestone-mark ${milestone.status === "Complete" ? "milestone-done" : ""}`} />
                    <span className="milestone-name">{milestone.name}</span>
                    <span className="milestone-date">{formatDate(milestone.target_date)}</span>
                    <StatusPill value={milestone.status} />
                  </div>
                ))}
                {!dashboard?.milestones.length && <p className="empty-note">Milestones will appear here when the project plan is configured.</p>}
              </div>
            </section>

            <section className="card action-card">
              <div className="card-heading">
                <div><p className="section-kicker">PRIORITIES</p><h2>Recommended next action</h2></div>
                <span className="card-heading-icon">→</span>
              </div>
              <div className="recommended-action">
                <span className="action-priority">FOCUS NOW</span>
                <strong>{dashboard?.next_recommended_action ?? "Loading project priorities…"}</strong>
                <p>Resolve blockers to protect the implementation schedule and data acceptance.</p>
              </div>
              <div className="action-divider" />
              <div className="action-list-heading"><strong>Items needing attention</strong><a href="#data">View work queue <span>→</span></a></div>
              {(dashboard?.open_findings ?? []).slice(0, 2).map((finding) => (
                <div className="attention-row" key={finding.id}>
                  <span className={`severity-dot severity-${finding.severity.toLowerCase()}`} />
                  <span className="attention-copy"><strong>{finding.title}</strong><small>{finding.asset} · {finding.status}</small></span>
                  <span className="attention-severity">{finding.severity}</span>
                </div>
              ))}
              {dashboard && dashboard.open_findings.length === 0 && <p className="empty-note">No open quality findings.</p>}
            </section>

            <section className="card data-card" id="data">
              <div className="card-heading">
                <div><p className="section-kicker">CUSTOMER DELIVERABLES</p><h2>Data package readiness</h2></div>
                <a className="text-link" href="#reports">Export data <span>↓</span></a>
              </div>
              <div className="table-scroll">
                <table>
                  <thead><tr><th>PACKAGE</th><th>TYPE</th><th>DUE DATE</th><th>STATUS</th></tr></thead>
                  <tbody>
                    {(dashboard?.data_packages.requests ?? []).slice(0, 7).map((item) => (
                      <tr key={item.name}><td className="table-primary">{item.name}</td><td>{item.type}</td><td>{formatDate(item.due_date)}</td><td><StatusPill value={item.status} /></td></tr>
                    ))}
                    {!dashboard?.data_packages.requests.length && <tr><td colSpan={4} className="empty-table">Package requirements will appear when the project is seeded.</td></tr>}
                  </tbody>
                </table>
              </div>
              <a className="card-bottom-link" href="#data">View all {dashboard?.data_packages.required ?? 0} package requirements <span>→</span></a>
            </section>

            <section className="card quality-card">
              <div className="card-heading">
                <div><p className="section-kicker">DATA GOVERNANCE</p><h2>Quality overview</h2></div>
                <a className="text-link" href={reportUrl("quality.csv")}>Download report <span>↓</span></a>
              </div>
              <div className="quality-score-row">
                <div className={`quality-score ${quality && quality.score < 70 ? "score-low" : ""}`}><strong>{quality?.score ?? "—"}</strong><span>/ 100</span></div>
                <div><strong>{quality?.open_issue_count ?? 0} open findings</strong><small>Deterministic checks · traceable to source records</small></div>
              </div>
              <div className="severity-breakdown">
                {["Critical", "High", "Medium", "Low"].map((severity) => (
                  <div className="severity-row" key={severity}>
                    <span>{severity}</span><span className="severity-track"><i className={`severity-fill fill-${severity.toLowerCase()}`} style={{ width: `${quality?.open_issue_count ? ((quality.issue_counts[severity] ?? 0) / quality.open_issue_count) * 100 : 0}%` }} /></span><strong>{quality?.issue_counts[severity] ?? 0}</strong>
                  </div>
                ))}
              </div>
              <p className="quality-footnote">Score uses the documented penalty formula. A low score reflects unresolved findings; it is not suppressed.</p>
            </section>

            <section className="card modules-card">
              <div className="card-heading">
                <div><p className="section-kicker">SCOPE DELIVERY</p><h2>Implementation modules</h2></div>
                <span className="subtle-count">{dashboard?.modules.complete ?? 0} / {dashboard?.modules.total ?? 0} complete</span>
              </div>
              <div className="module-list">
                {(dashboard?.modules.items ?? []).map((module, index) => (
                  <div className="module-row" key={module.name}>
                    <span className={`module-index ${module.status === "Complete" ? "module-index-done" : ""}`}>{module.status === "Complete" ? "✓" : String(index + 1).padStart(2, "0")}</span>
                    <span className="module-title">{module.name}</span>
                    <StatusPill value={module.status} />
                  </div>
                ))}
              </div>
            </section>

            <section className="card scope-card">
              <div className="card-heading">
                <div><p className="section-kicker">CONTRACT BASELINE</p><h2>Scope & change control</h2></div>
                <StatusPill value={management?.changes[0]?.decision ?? "No requests"} />
              </div>
              <div className="scope-stats">
                <div><span>CONTRACTED LIMIT</span><strong>{dashboard?.contracted_asset_limit ?? "—"}</strong></div>
                <div><span>STRUCTURE TAKE-OFF</span><strong>{dashboard?.takeoff_asset_count ?? "—"}</strong></div>
                <div><span>VARIANCE</span><strong className={dashboard?.takeoff_over_limit ? "text-danger" : ""}>{dashboard ? dashboard.takeoff_asset_count - dashboard.contracted_asset_limit : "—"}</strong></div>
              </div>
              {management?.changes[0] && <p className="scope-note"><strong>{management.changes[0].request_id}</strong> · {management.changes[0].asset_limit_impact} asset impact · {management.changes[0].schedule_impact_days} days schedule impact</p>}
              {!management?.changes[0] && <p className="scope-note">Contract changes require a recorded assessment and customer decision.</p>}
            </section>

            <section className="card asset-card" id="assets">
              <div className="card-heading">
                <div><p className="section-kicker">REGISTER</p><h2>Asset register</h2></div>
                <a className="text-link" href={reportUrl("assets.xlsx")}>Export XLSX <span>↓</span></a>
              </div>
              <div className="table-scroll">
                <table>
                  <thead><tr><th>ASSET TAG</th><th>ASSET NAME</th><th>LEVEL</th><th>SOURCE</th><th>STATUS</th></tr></thead>
                  <tbody>
                    {assets.slice(0, 6).map((asset) => (
                      <tr key={asset.id}><td className="table-primary">{asset.asset_tag}</td><td>{asset.name}</td><td>{asset.hierarchy_level}</td><td>{asset.source_package || "—"}</td><td><StatusPill value={asset.status} /></td></tr>
                    ))}
                    {!assets.length && <tr><td colSpan={5} className="empty-table">{loading ? "Loading asset records…" : "No imported asset records."}</td></tr>}
                  </tbody>
                </table>
              </div>
            </section>

            <section className="card engineering-card" id="engineering">
              <div className="card-heading">
                <div><p className="section-kicker">ENGINEERING DATA</p><h2>Engineering records</h2></div>
                <a className="text-link" href={reportUrl("project-summary.csv")}>Project report <span>↓</span></a>
              </div>
              <div className="record-count-grid">
                <div><strong>{engineering?.documents.length ?? 0}</strong><span>Documents</span></div>
                <div><strong>{engineering?.drawing_tags.length ?? 0}</strong><span>Drawing tags</span></div>
                <div><strong>{engineering?.valves.length ?? 0}</strong><span>Valves</span></div>
                <div><strong>{engineering?.inspections.length ?? 0}</strong><span>Inspections</span></div>
                <div><strong>{engineering?.work_packs.length ?? 0}</strong><span>Work packs</span></div>
                <div><strong>{engineering?.anomalies.length ?? 0}</strong><span>Anomalies</span></div>
                <div><strong>{engineering?.risks.length ?? 0}</strong><span>Risks</span></div>
                <div><strong>{engineering?.media.length ?? 0}</strong><span>Media records</span></div>
              </div>
              <div className="compact-record-list">
                {(engineering?.documents ?? []).slice(0, 3).map((document) => (
                  <div className="compact-record" key={document.document_id}><span><strong>{document.document_id}</strong><small>{document.title} · Rev {document.revision}</small></span><StatusPill value={document.status} /></div>
                ))}
                {!engineering?.documents.length && <p className="empty-note">Engineering documents will appear as customer packages are received.</p>}
              </div>
            </section>

            <section className="card location-card" id="location">
              <div className="card-heading">
                <div><p className="section-kicker">FACILITY LOCATION</p><h2>Demonstration site overview</h2></div>
                <span className="synthetic-tag">ILLUSTRATIVE SITE PIN</span>
              </div>
              <p className="card-description">{DEMO_SITE_LOCATION.note}. This pin is separate from survey coordinates and does not identify a real operating facility.</p>
              <DeferredContent minHeight={245}>
                <Suspense fallback={<div className="preview-loading">Loading site map…</div>}>
                  <LocationMap records={[]} siteLocation={DEMO_SITE_LOCATION} />
                </Suspense>
              </DeferredContent>
              <div className="map-footer"><span>Site pin: St. John's, NL, Canada</span><span>{coordinates?.records.length ?? 0} asset coordinate records tracked separately</span></div>
            </section>

            <div className="overview-spatial-grid">
            <section className="card model-card">
              <div className="card-heading">
                <div><p className="section-kicker">3D MODEL</p><h2>{referenceModel ? "Offshore platform reference" : "Interactive model preview"}</h2></div>
                {referenceModel ? <span className="synthetic-tag">ONLINE REFERENCE</span> : <StatusPill value={model?.model.status} />}
              </div>
              <div className="model-viewer">
                <DeferredContent minHeight={220}>
                  <Suspense fallback={<div className="preview-loading">Loading 3D model…</div>}>
                    <ModelPreview
                      modelUrl={modelUrl}
                      referenceModel={referenceModel}
                      assets={model?.positioned_assets ?? []}
                    />
                  </Suspense>
                </DeferredContent>
                {!referenceModel && <span className="model-watermark">{modelUrl ? "INTERACTIVE 3D PREVIEW" : "SYNTHETIC SCHEMATIC"}</span>}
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
                  <p className="model-limitations">Visual reference only; this low-detail model is not project-specific, survey-aligned, or suitable for engineering measurements. Upload a customer GLB/glTF to review project asset locations against their own model.</p>
                </>
              ) : (
                <>
                  <div className="model-meta"><span>{model?.model.name ?? "Synthetic equipment assembly"} · {model?.model.format ?? "Original geometry"}</span><span>Specialist: <strong>{model?.model.specialist_status ?? "—"}</strong></span><span>Customer review: <strong>{model?.model.customer_review_status ?? "—"}</strong></span></div>
                  <div className="component-tags">{(model?.components ?? []).slice(0, 4).map((component) => <span key={component.component_tag}>{component.component_tag} <small>{component.mapping_status}</small></span>)}</div>
                  <p className="model-limitations">{model?.limitations}</p>
                </>
              )}
            </section>
            <section className="card drawing-card">
              <div className="card-heading">
                <div><p className="section-kicker">2D AUTOCAD DRAWING</p><h2>Offshore platform layout</h2></div>
                <a className="text-link" href="#location" onClick={() => setActiveSection("location")}>Open full viewer <span>→</span></a>
              </div>
              {dxfPreviewError ? (
                <p className="empty-note" role="alert">Drawing preview could not load: {dxfPreviewError}</p>
              ) : dxfPreview ? (
                <>
                  <div className="dxf-detail-heading"><strong>{dxfPreview.file_name}</strong><span>{dxfPreview.entities.length} extracted entities{dxfPreview.truncated ? " · display capped at 5,000" : ""}</span></div>
                  <div className="overview-drawing-preview"><DxfPreview entities={dxfPreview.entities} /></div>
                  <p className="model-limitations">{dxfPreview.limitations}</p>
                </>
              ) : (
                <p className="empty-note">{loading ? "Loading drawing preview…" : "No DXF drawing has been imported for this project. Open the full viewer to import one."}</p>
              )}
            </section>
            </div>

            <section className="card support-card" id="support">
              <div className="card-heading">
                <div><p className="section-kicker">ENABLEMENT</p><h2>Support & knowledge</h2></div>
                <a className="text-link" href={reportUrl("support.csv")}>Support report <span>↓</span></a>
              </div>
              <div className="support-summary">
                <div><strong>{knowledge?.support.length ?? 0}</strong><span>Support requests</span></div>
                <div><strong>{knowledge?.sops.length ?? 0}</strong><span>Published SOPs</span></div>
                <div><strong>{knowledge?.training.length ?? 0}</strong><span>Training sessions</span></div>
                <div><strong>{knowledge?.mentoring.length ?? 0}</strong><span>Mentoring tasks</span></div>
                <div><strong>{knowledge?.lessons.length ?? 0}</strong><span>Lessons learned</span></div>
                <div><strong>{knowledge?.feedback.length ?? 0}</strong><span>Product feedback</span></div>
              </div>
              <div className="support-list">
                {(knowledge?.support ?? []).slice(0, 3).map((item) => (
                  <div className="compact-record" key={item.request_id}><span><strong>{item.request_id}</strong><small>{item.classification} · {item.severity}</small></span><StatusPill value={item.status} /></div>
                ))}
                {!knowledge?.support.length && <p className="empty-note">No support requests have been recorded for this demo project.</p>}
              </div>
            </section>

            <section className="card reports-card" id="reports">
              <div className="card-heading">
                <div><p className="section-kicker">PROJECT OUTPUTS</p><h2>Reports & exports</h2></div>
                <span className="subtle-count">Generated from persisted records</span>
              </div>
              <div className="report-grid">
                <a href={reportUrl("project-summary.csv")}><span className="report-file-icon">CSV</span><span><strong>Project summary</strong><small>Scope, status & project metrics</small></span><span className="report-download">↓</span></a>
                <a href={reportUrl("quality.csv")}><span className="report-file-icon">CSV</span><span><strong>Data quality</strong><small>Findings, evidence & score formula</small></span><span className="report-download">↓</span></a>
                <a href={reportUrl("support.csv")}><span className="report-file-icon">CSV</span><span><strong>Support register</strong><small>Classification & resolution status</small></span><span className="report-download">↓</span></a>
                <a href={reportUrl("management.csv")}><span className="report-file-icon">CSV</span><span><strong>Management report</strong><small>Reviews, changes & readiness</small></span><span className="report-download">↓</span></a>
                <a href={reportUrl("assets.xlsx")}><span className="report-file-icon file-xlsx">XLS</span><span><strong>Asset register</strong><small>Excel workbook · synthetic data</small></span><span className="report-download">↓</span></a>
              </div>
            </section>
          </div>

          <footer className="page-footer">
            <span>OFI-AIP <span className="footer-dot">·</span> Offshore Implementation & Asset Intelligence Platform</span>
            <span>{health ? `${health.database} database` : "Local demo"} <span className="footer-dot">·</span> Synthetic data only</span>
          </footer>
          </> : projectId ? <WorkflowWorkspace
            active={activeSection}
            projectId={projectId}
            projectName={dashboard?.project.name ?? "Project"}
            assets={assets}
            coordinates={coordinates}
            onRefresh={() => setRefreshKey((key) => key + 1)}
            onNavigate={setActiveSection}
            readOnly={authUser.role === "read_only"}
            onProjectSelected={(newProjectId) => {
              setSelectedProjectId(newProjectId);
              setActiveSection("implementation");
              setRefreshKey((key) => key + 1);
            }}
          /> : <div className="loading-panel"><span className="loading-spinner" /> Loading project workspace…</div>}
        </div>
      </section>
    </main>
  );
}
