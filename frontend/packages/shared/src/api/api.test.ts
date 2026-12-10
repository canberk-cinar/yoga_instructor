import { describe, expect, it, vi } from "vitest";

import { ApiError, createApi, unwrap } from "./index";

describe("api client", () => {
  it("sends the bearer token and returns typed data", async () => {
    const fetchMock = vi.fn(async (req: Request) => {
      expect(req.headers.get("Authorization")).toBe("Bearer t0k");
      return new Response(JSON.stringify([{ slug: "lina" }]), {
        headers: { "Content-Type": "application/json" },
      });
    });
    const api = createApi({
      baseUrl: "http://api",
      getAccessToken: () => "t0k",
      fetch: fetchMock as typeof fetch,
    });
    const data = await unwrap(api.GET("/api/v1/coaches"));
    expect(data[0]?.slug).toBe("lina");
  });

  it("a 2xx without a body resolves to undefined", async () => {
    const fetchMock = vi.fn(async () => new Response(null, { status: 202 }));
    const api = createApi({ baseUrl: "http://api", fetch: fetchMock as typeof fetch });
    await expect(
      unwrap(api.POST("/api/v1/auth/password/forgot", { body: { email: "a@b.co" } })),
    ).resolves.toBeUndefined();
  });

  it("turns {detail} error bodies into ApiError with the request id", async () => {
    const fetchMock = vi.fn(
      async () =>
        new Response(JSON.stringify({ detail: "Too many requests" }), {
          status: 429,
          headers: { "Content-Type": "application/json", "X-Request-ID": "rid-1" },
        }),
    );
    const api = createApi({ baseUrl: "http://api", fetch: fetchMock as typeof fetch });
    const err = await unwrap(api.GET("/api/v1/coaches")).catch((e: unknown) => e);
    expect(err).toBeInstanceOf(ApiError);
    expect(err).toMatchObject({ status: 429, detail: "Too many requests", requestId: "rid-1" });
  });
});
