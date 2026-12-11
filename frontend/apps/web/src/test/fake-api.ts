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
  plan: {
    audience: "member",
    plan: "free",
    name: "Ücretsiz",
    paid: false,
    status: "free",
    access_until: null as string | null,
    features: [] as string[],
    ai_daily: 10,
    trial_available: true,
  },
  admin: null as { role: string; perms: string[] } | null,
  trainer: {
    status: "none" as "none" | "pending" | "approved" | "rejected",
    reason: null as string | null,
    submitted_at: null as string | null,
    published: false,
  },
};

export type MeFixture = typeof ME;

export const PREMIUM_PLAN = {
  audience: "member",
  plan: "premium",
  name: "Premium",
  paid: true,
  status: "trialing",
  access_until: "2026-12-17T10:00:00Z",
  features: ["equipment_program", "program_chat"],
  ai_daily: 100,
  trial_available: false,
};

export const TODAY_EMPTY = {
  date: "2026-12-14",
  coach: "atlas",
  has_program: false,
  session: null,
  week: Array.from({ length: 7 }, (_, i) => ({
    date: `2026-12-${14 + i}`,
    day_type: "rest",
    title: "",
    status: "rest",
    session_id: null,
  })),
  week_done: 0,
  week_planned: 0,
  program_day: 0,
  program_total: 0,
  streak_days: 0,
};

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
    "GET /api/v1/today": () => TODAY_EMPTY,
    "GET /api/v1/notifications/unread-count": () => ({ unread: 0 }),
    "GET /api/v1/conversations/unread-count": () => ({ unread: 0 }),
    "GET /api/v1/conversations": () => [],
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
