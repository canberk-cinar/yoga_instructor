/**
 * A tiny fake backend for screen tests: routes are "METHOD /path" → handler(body) → [status, json].
 * openapi-fetch hands fetch a Request; the session's refresh call passes a URL string.
 * A multipart upload arrives as `{ field: value }`.
 */
export type Handler = (body: unknown) => [number, unknown?];

export interface Call {
  method: string;
  path: string;
  body: unknown;
}

/** The text of a multipart body as `{ field: value }`; a file shows up as "[object Object]". */
function multipart(raw: string): Record<string, string> {
  const fields: Record<string, string> = {};
  for (const [, name, value] of raw.matchAll(/name="([^"]+)"[^\n]*\r?\n\r?\n(.*?)\r?\n--/gs))
    fields[name!] = value!;
  return fields;
}

export function fakeApi(routes: Record<string, Handler>) {
  const calls: Call[] = [];
  globalThis.fetch = jest.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const req = typeof input === "object" && "url" in input ? (input as Request) : null;
    const url = req ? req.url : String(input);
    const method = req ? req.method : (init?.method ?? "GET");
    const raw = req ? await req.text() : ((init?.body as string | undefined) ?? "");
    const path = url.replace(/^[a-z]+:\/\/[^/]+/i, "").split("?")[0]!;
    const body = !raw ? null : raw.startsWith("--") ? multipart(raw) : JSON.parse(raw);
    calls.push({ method, path, body });
    const handler = routes[`${method} ${path}`];
    const [status, json] = handler ? handler(body) : [404, { detail: "Not Found" }];
    return new Response(json === undefined ? null : JSON.stringify(json), {
      status,
      headers: { "Content-Type": "application/json" },
    });
  }) as typeof fetch;
  return calls;
}

export const PAIR = { access_token: "a1", refresh_token: "r1", expires_in: 900 };

export function makeMe(
  over: { verified?: boolean; onboarded?: boolean; trainer?: string; theme?: string } = {},
) {
  return {
    user: {
      user_id: "u1",
      email: "deniz@example.com",
      display_name: "Deniz Ak",
      role: "member",
      email_verified: over.verified ?? true,
      created_at: "2026-01-01T00:00:00Z",
    },
    profile: {
      theme: over.theme ?? "system",
      locale: "tr",
      units: "metric",
      goals: [] as string[],
      sports: [] as string[],
      pain_areas: [] as string[],
      equipment: {},
      level: null,
      place: null,
      coach: null,
      days_per_week: null,
      session_minutes: null,
      notifications: {},
      marketing_opt_in: false,
      phone: null,
      city: null,
      onboarding_completed_at: over.onboarded === false ? null : "2026-01-02T00:00:00Z",
    },
    trainer: { status: over.trainer ?? "none", published: false },
    plan: {
      name: "Ücretsiz",
      plan: "free",
      paid: false,
      features: [] as string[],
      ai_daily: 5,
      status: "none",
    },
    health_processing_allowed: false,
  };
}
