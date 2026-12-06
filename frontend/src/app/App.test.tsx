import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import App from "./App";
import WorkflowWorkspace from "./WorkflowWorkspace";

afterEach(cleanup);

vi.mock("@react-three/fiber", () => ({
  Canvas: () => <div data-testid="synthetic-3d-canvas" />,
}));

vi.mock("react-leaflet", () => ({
  MapContainer: ({ children }: { children: ReactNode }) => <div>{children}</div>,
  Marker: ({ children }: { children: ReactNode }) => <div>{children}</div>,
  Popup: ({ children }: { children: ReactNode }) => <div>{children}</div>,
  TileLayer: () => <div data-testid="map-tiles" />,
  useMapEvents: vi.fn(),
}));

vi.mock("leaflet", () => ({
  default: { divIcon: vi.fn() },
}));

describe("App", () => {
  it("loads the seeded project before requesting its dashboard and records", async () => {
    const requestOrder: string[] = [];
    const project = {
      id: "demo-project",
      code: "NAOO-NADP-01",
      name: "NADP-01 Asset Intelligence Implementation",
      phase: "Phase 2 - Project and Scope",
      status: "In Implementation",
      target_go_live: "2027-07-03",
    };
    const dashboard = {
      project,
      facility: { name: "North Atlantic Demonstration Platform", code: "NADP-01" },
      contracted_asset_limit: 250,
      takeoff_asset_count: 250,
      takeoff_over_limit: false,
      asset_record_count: 3,
      validated_asset_count: 0,
      data_packages: { required: 14, received: 8, outstanding: 6, requests: [] },
      modules: { total: 8, complete: 0, items: [] },
      milestones: [],
      quality: { score: 0, open_issue_count: 0, issue_counts: {} },
      open_findings: [],
      next_recommended_action: "Follow up on 6 outstanding data packages",
    };
    const quality = { ...dashboard.quality, issues: [] };
    const loggedInUser = { id: "user-1", email: "engineer@example.test", role: "editor" };
    const emptyEngineering = {
      documents: [], valves: [], inspections: [], work_packs: [],
      anomalies: [], risks: [], drawing_tags: [], media: [],
    };

    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const path = String(input);
      requestOrder.push(path);
      if (path.endsWith("/auth/session")) {
        return { ok: false, status: 401, text: async () => "Not authenticated." } as Response;
      }
      if (path.endsWith("/auth/login")) {
        return { ok: true, json: async () => ({ user: loggedInUser }), text: async () => "" } as Response;
      }
      let payload: unknown = {};
      if (path.endsWith("/health")) payload = { status: "healthy", database: "SQLite", environment: "test" };
      else if (path.endsWith("/projects")) payload = [project];
      else if (path.endsWith("/dashboard")) payload = dashboard;
      else if (path.endsWith("/quality")) payload = quality;
      else if (path.endsWith("/coordinates")) payload = { coordinate_system: "Synthetic Local Grid", records: [] };
      else if (path.endsWith("/model")) payload = { model: { name: "NAOO Synthetic Platform", file_name: "e1384e1c49f54839be95de1ffb39bf00.glb", format: "GLB", status: "Uploaded", customer_review_status: "Pending", specialist_status: "Handoff Required" }, components: [], positioned_assets: [], placement: null, tasks: [], limitations: "Synthetic model only." };
      else if (path.endsWith("/dxf")) payload = [{ id: "batch-1" }];
      else if (path.endsWith("/dxf/batch-1")) payload = {
        id: "batch-1",
        file_name: "naoo_demo_platform_layout.dxf",
        entities: [{ type: "LINE", handle: "1", layer: "LAYOUT", geometry: { start: [0, 0], end: [10, 10] }, label: "" }],
        truncated: false,
        limitations: "Synthetic test fixture.",
      };
      else if (path.endsWith("/assets")) payload = [];
      else if (path.endsWith("/engineering")) payload = emptyEngineering;
      else if (path.endsWith("/management")) payload = { readiness: "Not ready", blocking_items: 0, accepted_exceptions: 0, actions: [], changes: [], reviews: [], go_live: [] };
      else if (path.endsWith("/knowledge")) payload = { support: [], sops: [], training: [], mentoring: [], lessons: [], feedback: [] };
      return {
        ok: true,
        json: async () => payload,
        text: async () => "",
      } as Response;
    });
    vi.stubGlobal("fetch", fetchMock);

    render(<App />);
    expect(await screen.findByRole("heading", { name: "Sign in" })).not.toBeNull();
    fireEvent.change(screen.getByLabelText("Email address"), { target: { value: loggedInUser.email } });
    fireEvent.change(screen.getByLabelText("Password"), { target: { value: "correct horse battery staple" } });
    fireEvent.click(screen.getByRole("button", { name: "Sign in" }));
    await waitFor(() => expect(screen.getByRole("heading", { name: project.name })).not.toBeNull());
    expect(screen.getByText(/Demonstration workspace/)).not.toBeNull();
    expect(await screen.findByTitle("Oil Platform Troll A 3D reference")).not.toBeNull();
    expect(await screen.findByText("naoo_demo_platform_layout.dxf")).not.toBeNull();
    expect(screen.getByRole("img", { name: "Limited DXF line and label preview" })).not.toBeNull();
    await waitFor(() => expect(screen.getByText("6 outstanding")).not.toBeNull());

    const seedIndex = requestOrder.findIndex((path) => path.endsWith("/demo/seed"));
    const projectsIndex = requestOrder.findIndex((path) => path.endsWith("/projects"));
    expect(seedIndex).toBeGreaterThanOrEqual(0);
    expect(projectsIndex).toBeGreaterThan(seedIndex);
    expect(screen.getByRole("heading", { name: "Data package readiness" })).not.toBeNull();
    expect(screen.getByRole("heading", { name: "Asset register" })).not.toBeNull();
    vi.unstubAllGlobals();
  });

  it("does not run demo writes for a read-only account", async () => {
    const requests: Array<{ path: string; method: string }> = [];
    const viewer = { id: "viewer-1", email: "demo.viewer@example.test", role: "read_only" };
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const path = String(input);
      requests.push({ path, method: (init?.method ?? "GET").toUpperCase() });
      if (path.endsWith("/auth/session")) {
        return { ok: false, status: 401, text: async () => "Not authenticated." } as Response;
      }
      if (path.endsWith("/auth/login")) {
        return { ok: true, json: async () => ({ user: viewer }), text: async () => "" } as Response;
      }
      const payload = path.endsWith("/health")
        ? { status: "healthy", database: "SQLite", environment: "test" }
        : path.endsWith("/projects") ? [] : {};
      return { ok: true, json: async () => payload, text: async () => "" } as Response;
    });
    vi.stubGlobal("fetch", fetchMock);

    render(<App />);
    fireEvent.change(await screen.findByLabelText("Email address"), { target: { value: viewer.email } });
    fireEvent.change(screen.getByLabelText("Password"), { target: { value: "read-only viewer password" } });
    fireEvent.click(screen.getByRole("button", { name: "Sign in" }));

    expect(await screen.findByText("READ ONLY")).not.toBeNull();
    expect(await screen.findByText("Read-only account: you can view and export records, but changes are disabled.")).not.toBeNull();
    expect(requests.some(({ path }) => path.endsWith("/demo/seed"))).toBe(false);
    expect(requests.some(({ path }) => path.endsWith("/quality/audit"))).toBe(false);
    vi.unstubAllGlobals();
  });

  it("opens the public demo as a read-only guest without making writes", async () => {
    const requests: Array<{ path: string; method: string }> = [];
    const guest = { id: "public-demo", email: "Public demo", role: "read_only", is_guest: true };
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const path = String(input);
      requests.push({ path, method: (init?.method ?? "GET").toUpperCase() });
      if (path.endsWith("/auth/session")) {
        return { ok: true, json: async () => ({ user: guest }), text: async () => "" } as Response;
      }
      const payload = path.endsWith("/health")
        ? { status: "healthy", database: "PostgreSQL", environment: "production" }
        : path.endsWith("/projects") ? [] : {};
      return { ok: true, json: async () => payload, text: async () => "" } as Response;
    });
    vi.stubGlobal("fetch", fetchMock);

    render(<App />);
    expect(await screen.findByText("Public demo access: you can view and export synthetic records; changes are disabled.")).not.toBeNull();
    expect(screen.getByText("READ ONLY")).not.toBeNull();
    expect(requests.some(({ method }) => method === "POST")).toBe(false);
    fireEvent.click(screen.getByRole("button", { name: "Admin sign in" }));
    expect(await screen.findByRole("heading", { name: "Sign in" })).not.toBeNull();
    vi.unstubAllGlobals();
  });

  it("shows a synthetic AutoCAD preview to read-only users without importing it", async () => {
    const requests: Array<{ path: string; method: string }> = [];
    const samplePreview = {
      id: "synthetic-demo-sample",
      status: "Extracted",
      file_name: "naoo_demo_platform_layout.dxf",
      line_count: 1,
      polyline_count: 0,
      text_count: 0,
      unsupported_count: 0,
      limitations: "Synthetic read-only sample.",
      entities: [{
        type: "LINE",
        handle: "1",
        layer: "LAYOUT",
        geometry: { start: [0, 0], end: [10, 10] },
        label: "",
      }],
      truncated: false,
    };
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const path = String(input);
      requests.push({ path, method: (init?.method ?? "GET").toUpperCase() });
      const payload = path.endsWith("/dxf")
        ? []
        : path.endsWith("/dxf/sample") ? samplePreview
          : path.endsWith("/model") ? {
            model: { id: "model-1", name: "Synthetic platform", file_name: null, format: "GLB", status: "Ready", specialist_status: "Pending", customer_review_status: "Pending" },
            components: [], placement: null, positioned_assets: [], tasks: [], limitations: "Synthetic sample only.",
          }
            : {};
      return { ok: true, json: async () => payload, text: async () => "" } as Response;
    });
    vi.stubGlobal("fetch", fetchMock);

    render(
      <WorkflowWorkspace
        active="location"
        projectId="demo-project"
        projectName="Synthetic demo project"
        assets={[]}
        coordinates={null}
        onRefresh={vi.fn()}
        onNavigate={vi.fn()}
        onProjectSelected={vi.fn()}
        readOnly
      />,
    );

    expect(await screen.findByText("naoo_demo_platform_layout.dxf")).not.toBeNull();
    expect(screen.getByRole("img", { name: "Limited DXF line and label preview" })).not.toBeNull();
    expect(screen.getByText("Read-only view: synthetic drawing preview is available; importing and mapping are disabled.")).not.toBeNull();
    expect(screen.queryByRole("button", { name: "Import synthetic DXF sample" })).toBeNull();
    expect(requests.some(({ path }) => path.endsWith("/dxf/sample"))).toBe(true);
    expect(requests.every(({ method }) => method === "GET")).toBe(true);
    vi.unstubAllGlobals();
  });

  it("navigates into onboarding and the mapped CSV intake workflow", async () => {
    const project = {
      id: "workflow-project",
      code: "TEST-01",
      name: "Synthetic Workflow Project",
      phase: "Project kickoff",
      status: "Planning",
      target_go_live: "2027-07-03",
    };
    const dashboard = {
      project,
      facility: null,
      contracted_asset_limit: 250,
      takeoff_asset_count: 0,
      takeoff_over_limit: false,
      asset_record_count: 0,
      validated_asset_count: 0,
      data_packages: { required: 0, received: 0, outstanding: 0, requests: [] },
      modules: { total: 0, complete: 0, items: [] },
      milestones: [],
      quality: { score: 100, open_issue_count: 0, issue_counts: {} },
      open_findings: [],
      next_recommended_action: "Complete project kickoff",
    };
    const setup = {
      customer: { id: "customer-1", display_name: "Synthetic Customer", synthetic: true },
      project: { ...project, project_manager: "", implementation_lead: "", contracted_asset_limit: 250 },
      facilities: [],
      structures: [],
      kickoff_checklist: [{ item: "Confirm scope", status: "Action required" }],
      synthetic_data_sources: [{ source: "CMMS / EAM export", examples: "Asset tags and SAP IDs", formats: "CSV / XLSX" }],
    };
    const quality = { score: 100, open_issue_count: 0, issue_counts: {}, issues: [] };
    const asset = {
      id: "asset-1",
      asset_tag: "EQ-PMP-010",
      name: "Synthetic pump",
      hierarchy_level: "Equipment",
      latitude: -10.123,
      longitude: -25.456,
      status: "Active",
    };
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const path = String(input);
      if (path.endsWith("/samples/naoo_demo_platform_layout.dxf") || path.endsWith("/samples/naoo_demo_seawater_pid.dxf")) {
        return { ok: true, blob: async () => new Blob(["synthetic dxf"]), text: async () => "" } as Response;
      }
      let payload: unknown = {};
      if (path.endsWith("/auth/session")) payload = { user: { id: "user-2", email: "engineer@example.test", role: "editor" } };
      else if (path.endsWith("/auth/login")) payload = { user: { id: "user-2", email: "engineer@example.test", role: "editor" } };
      else if (path.endsWith("/health")) payload = { status: "healthy", database: "SQLite", environment: "test" };
      else if (path.endsWith("/projects")) payload = [project];
      else if (path.endsWith("/dashboard")) payload = dashboard;
      else if (path.endsWith("/quality")) payload = quality;
      else if (path.endsWith("/coordinates")) payload = { coordinate_system: "Synthetic Local Grid", records: [] };
      else if (path.endsWith("/model")) payload = { model: { name: "Synthetic assembly", file_name: "naoo_demo_platform.glb", format: "GLB", status: "Ready", customer_review_status: "Pending", specialist_status: "Pending" }, components: [], positioned_assets: [], placement: null, tasks: [], limitations: "Synthetic model only." };
      else if (path.endsWith("/assets")) payload = [asset];
      else if (path.endsWith("/engineering")) payload = { documents: [], valves: [], inspections: [], work_packs: [], anomalies: [], risks: [], drawing_tags: [], media: [] };
      else if (path.endsWith("/management")) payload = { readiness: "Not ready", blocking_items: 0, accepted_exceptions: 0, actions: [], changes: [], reviews: [], go_live: [] };
      else if (path.endsWith("/knowledge")) payload = { support: [], sops: [], training: [], mentoring: [], lessons: [], feedback: [] };
      else if (path.endsWith("/onboarding")) payload = setup;
      else if (path.endsWith("/data-requests")) payload = [];
      else if (path.endsWith("/files")) payload = [];
      else if (path.endsWith("/customers")) payload = [{ id: "customer-1", display_name: "Synthetic Customer" }];
      else if (path.endsWith("/dxf/import")) payload = { batch_id: "batch-1", status: "Extracted" };
      else if (path.endsWith("/dxf")) payload = [{
        id: "batch-1",
        status: "Extracted",
        line_count: 1,
        polyline_count: 1,
        text_count: 1,
        unsupported_count: 0,
        limitations: "Synthetic test fixture.",
      }];
      else if (path.endsWith("/dxf/batch-1")) payload = {
        id: "batch-1",
        status: "Extracted",
        file_name: "naoo_demo_platform_layout.dxf",
        line_count: 1,
        polyline_count: 1,
        text_count: 1,
        unsupported_count: 0,
        limitations: "Synthetic test fixture.",
        entities: [{ type: "TEXT", handle: "1", layer: "LABELS", geometry: { insert: [0, 0] }, label: "EQ-PMP-010", review_status: "Unreviewed" }],
        truncated: false,
      };
      return { ok: true, json: async () => payload, text: async () => "" } as Response;
    });
    vi.stubGlobal("fetch", fetchMock);

    render(<App />);
    await waitFor(() => expect(screen.getByRole("heading", { name: project.name })).not.toBeNull());
    fireEvent.click(screen.getByRole("link", { name: /Implementation/ }));
    await waitFor(() => expect(screen.getByRole("heading", { name: "Onboarding & implementation setup" })).not.toBeNull());
    expect(screen.getByText("Recommended next steps")).not.toBeNull();
    expect(screen.getByText("CMMS / EAM export")).not.toBeNull();

    fireEvent.click(screen.getByRole("link", { name: /Data intake/ }));
    await waitFor(() => expect(screen.getByRole("heading", { name: "Upload, map and preview a source register" })).not.toBeNull());
    expect(screen.getByText(/nothing is imported until you confirm/)).not.toBeNull();
    expect(screen.getByRole("heading", { name: "Receive files in any format" })).not.toBeNull();

    fireEvent.click(screen.getByRole("link", { name: /Map & model/ }));
    await waitFor(() => expect(screen.getByRole("heading", { name: "Site location, survey coordinates and model" })).not.toBeNull());
    expect(screen.getByText(/Plant site · St\. John's, Newfoundland and Labrador/)).not.toBeNull();
    expect(await screen.findByTitle("Oil Platform Troll A 3D reference")).not.toBeNull();
    expect(screen.getByText(/Alignment controls are disabled for this generic external reference/)).not.toBeNull();
    expect(screen.queryByRole("button", { name: "Save alignment" })).toBeNull();
    expect(screen.getByText(/The online reference above is separate from this local model workflow/)).not.toBeNull();
    expect(screen.getByText("Separate 2D drawing viewer")).not.toBeNull();
    expect(await screen.findByText("naoo_demo_platform_layout.dxf")).not.toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Import synthetic DXF sample" }));
    await waitFor(() => expect(screen.getByText(/DXF imported as extraction batch batch-1/)).not.toBeNull());
    expect(screen.getByText("naoo_demo_platform_layout.dxf")).not.toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "EQ-PMP-010" }));
    fireEvent.click(screen.getByRole("button", { name: "Review and link label" }));
    await waitFor(() => expect(screen.getByText(/Drawing label linked to EQ-PMP-010/)).not.toBeNull());
    expect(fetchMock).toHaveBeenCalledWith(
      expect.stringContaining("/samples/naoo_demo_platform_layout.dxf"),
    );
    fireEvent.click(screen.getByRole("button", { name: "Import synthetic P&ID sample" }));
    await waitFor(() => expect(fetchMock).toHaveBeenCalledWith(
      expect.stringContaining("/samples/naoo_demo_seawater_pid.dxf"),
    ));
    expect(fetchMock).toHaveBeenCalledWith(
      expect.stringContaining("/dxf/batch-1/entities/1/map"),
      expect.objectContaining({ method: "POST" }),
    );
    vi.unstubAllGlobals();
  });
});
