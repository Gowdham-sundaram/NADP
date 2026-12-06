import { afterEach, describe, expect, it, vi } from "vitest";
import { onRequest } from "../../functions/api/[[path]].js";

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("Cloudflare API proxy", () => {
  it("forwards the API path, query, method, headers, and body to Render", async () => {
    const fetchMock = vi.fn(async () => new Response("ok"));
    vi.stubGlobal("fetch", fetchMock);
    const request = new Request("https://ofi-aip-nadp.pages.dev/api/v1/auth/login?source=demo", {
      method: "POST",
      headers: { cookie: "ofi_aip_session=token", "content-type": "application/json" },
      body: JSON.stringify({ email: "demo@example.test" }),
    });

    const response = await onRequest({
      request,
      env: { API_ORIGIN: "https://ofi-aip-api.onrender.com" },
    });

    const upstream = fetchMock.mock.calls[0][0];
    expect(response.status).toBe(200);
    expect(upstream.url).toBe("https://ofi-aip-api.onrender.com/api/v1/auth/login?source=demo");
    expect(upstream.method).toBe("POST");
    expect(upstream.headers.get("cookie")).toBe("ofi_aip_session=token");
    expect(await upstream.text()).toContain("demo@example.test");
  });

  it("reports a missing API origin instead of hiding the configuration error", async () => {
    const fetchMock = vi.fn();
    vi.stubGlobal("fetch", fetchMock);

    const response = await onRequest({
      request: new Request("https://ofi-aip-nadp.pages.dev/api/v1/health"),
      env: {},
    });

    expect(response.status).toBe(500);
    expect(await response.text()).toBe("API_ORIGIN is not configured.");
    expect(fetchMock).not.toHaveBeenCalled();
  });
});
