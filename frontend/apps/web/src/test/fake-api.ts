import { vi } from "vitest";

type Handler = (req: Request) => unknown | Response | Promise<unknown | Response>;

export const ME = {
  user: {
    user_id: "00000000-0000-0000-0000-000000000001",
    email: "deniz@example.com",
    display_name: "Deniz Yılmaz",
    role: "member",
    expertise: null,
    email_verified_at: "2026-12-10T10:00:00Z",
    email_verified: true,
    created_at: "2026-12-01T10:00:00Z",
  },
  profile: {
    signup_intent: "member",
    goals: ["muscle"],
    level: "new",
    days_per_week: 3,
    session_minutes: 45,
    pain_areas: [],
    sports: ["kuvvet"],
    place: "home",
    equipment: {},
    coach: "atlas",
    city: null,
    phone: null,
    locale: "tr",
    units: "metric",
    theme: "system",
    notifications: {},
    marketing_opt_in: false,
    onboarding_completed_at: "2026-12-10T10:05:00Z",
  },
  health_processing_allowed: false,
};

export type MeFixture = typeof ME;

export const json = (body: unknown, status = 200, headers: Record<string, string> = {}) =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json", ...headers } });

/**
 * Stubs globalThis.fetch with a route table "METHOD /path" -> handler. Defaults: a signed-in,
 * verified, onboarded account (refresh + /me). Pass `signedIn: false` for an anonymous visitor.
 */
export function fakeApi(
  routes: Record<string, Handler> = {},
  opts: { signedIn?: boolean; me?: unknown } = {},
) {
  const signedIn = opts.signedIn ?? true;
  const table: Record<string, Handler> = {
    "POST /api/v1/auth/refresh": () =>
      signedIn
        ? { access_token: "tok", refresh_token: null, expires_in: 900 }
        : json({ detail: "Invalid or expired token" }, 401),
    "GET /api/v1/me": () => opts.me ?? ME,
    ...routes,
  };
  const calls: Request[] = [];
  const spy = vi
    .spyOn(globalThis, "fetch")
    .mockImplementation(async (input: RequestInfo | URL, init?: RequestInit) => {
      const req = input instanceof Request ? input : new Request(String(input), init);
      calls.push(req.clone());
      const key = `${req.method} ${new URL(req.url).pathname}`;
      const handler = table[key];
      if (!handler) return json({ detail: `no fake for ${key}` }, 404);
      const out = await handler(req);
      return out instanceof Response ? out : json(out);
    });
  return { spy, calls };
}
