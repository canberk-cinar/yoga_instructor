import { describe, expect, it, vi } from "vitest";

import { createApi, unwrap } from "../api";
import { cookieStore, Session } from "./index";

const json = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

describe("Session", () => {
  it("refreshes once on a 401 and retries the request with the new token", async () => {
    let calls = 0;
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input instanceof Request ? input.url : input);
      if (url.endsWith("/api/v1/auth/refresh")) {
        calls++;
        expect(new Headers(init?.headers).get("X-Auth-Transport")).toBe("cookie");
        expect(init?.credentials).toBe("include");
        return json({ access_token: "new", refresh_token: null, expires_in: 900 });
      }
      const auth = (input as Request).headers.get("Authorization");
      return auth === "Bearer new" ? json([{ slug: "lina" }]) : json({ detail: "Not authenticated" }, 401);
    });
    const session = new Session({
      baseUrl: "http://api",
      store: cookieStore,
      transport: "cookie",
      fetch: fetchMock as typeof fetch,
    });
    await session.accept({ access_token: "old", expires_in: 900 });
    const api = createApi({
      baseUrl: "http://api",
      middleware: session.middleware(),
      fetch: fetchMock as typeof fetch,
    });
    const [a, b] = await Promise.all([
      unwrap(api.GET("/api/v1/coaches")),
      unwrap(api.GET("/api/v1/coaches")),
    ]);
    expect(a[0]?.slug).toBe("lina");
    expect(b[0]?.slug).toBe("lina");
    expect(calls).toBe(1); // concurrent 401s share one refresh
    expect(session.accessToken).toBe("new");
  });

  it("retries a request with a body after the first send consumed it", async () => {
    const bodies: string[] = [];
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      if (!(input instanceof Request)) return json({ access_token: "new", expires_in: 900 });
      bodies.push(await input.text());
      return input.headers.get("Authorization") === "Bearer new"
        ? json({ user_id: "u1" })
        : json({ detail: "Not authenticated" }, 401);
    });
    const session = new Session({
      baseUrl: "http://api",
      store: cookieStore,
      transport: "cookie",
      fetch: fetchMock as typeof fetch,
    });
    await session.accept({ access_token: "old", expires_in: 900 });
    const api = createApi({
      baseUrl: "http://api",
      middleware: session.middleware(),
      fetch: fetchMock as typeof fetch,
    });
    await unwrap(api.PATCH("/api/v1/me/profile", { body: { city: "Ankara" } }));
    expect(bodies).toEqual(['{"city":"Ankara"}', '{"city":"Ankara"}']);
  });

  it("a failed refresh signs out locally", async () => {
    const onSignedOut = vi.fn();
    const fetchMock = vi.fn(async () => json({ detail: "Invalid or expired token" }, 401));
    const session = new Session({
      baseUrl: "http://api",
      store: cookieStore,
      transport: "cookie",
      fetch: fetchMock as typeof fetch,
      onSignedOut,
    });
    await session.accept({ access_token: "old", expires_in: 900 });
    expect(await session.refresh()).toBe(false);
    expect(session.accessToken).toBeNull();
    expect(onSignedOut).toHaveBeenCalledOnce();
  });

  it("a server fault or no network keeps the refresh token", async () => {
    for (const answer of [
      () => new Response(null, { status: 502 }),
      () => Promise.reject(new Error("net")),
    ]) {
      let kept: string | null = "r1";
      const session = new Session({
        baseUrl: "http://api",
        transport: "body",
        store: { load: async () => kept, save: async () => {}, clear: async () => void (kept = null) },
        fetch: (async () => answer()) as typeof fetch,
      });
      expect(await session.refresh()).toBe(false);
      expect(kept).toBe("r1");
    }
  });

  it("body transport keeps the refresh token in the store (mobile)", async () => {
    const saved: Array<string | null | undefined> = [];
    const store = {
      load: async () => "r1",
      save: async (t: string | null | undefined) => void saved.push(t),
      clear: async () => {},
    };
    const fetchMock = vi.fn(async (_: RequestInfo | URL, init?: RequestInit) => {
      expect(JSON.parse(String(init?.body))).toEqual({ refresh_token: "r1" });
      return json({ access_token: "a2", refresh_token: "r2", expires_in: 900 });
    });
    const session = new Session({
      baseUrl: "http://api",
      store,
      transport: "body",
      fetch: fetchMock as typeof fetch,
    });
    expect(await session.refresh()).toBe(true);
    expect(saved).toEqual(["r2"]);
  });
});
