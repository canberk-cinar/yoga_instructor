import { readFileSync } from "node:fs";

import AxeBuilder from "@axe-core/playwright";
import { expect, type Page, test } from "@playwright/test";

/**
 * W11 audit: every screen, light and dark, phone and desktop width, against a mocked API.
 * Fails on horizontal overflow and on serious / critical axe violations.
 */
const CATALOG = JSON.parse(readFileSync(new URL("./fixtures-catalog.json", import.meta.url), "utf8"));
const PLANS = JSON.parse(readFileSync(new URL("./fixtures-plans.json", import.meta.url), "utf8"));
const ALL_PERMS = [
  "overview",
  "users_view",
  "log_view",
  "export",
  "features_edit",
  "override",
  "plan_change",
  "suspend",
  "trainer_approve",
  "library_manage",
  "portfolio_mod",
  "admin_manage",
];
const NOW = Date.now();
const iso = (h: number) => new Date(NOW + h * 3600e3).toISOString();

const ME = {
  user: {
    user_id: "u1",
    email: "deniz@example.com",
    display_name: "Deniz Yılmaz",
    role: "admin",
    expertise: null,
    email_verified_at: iso(-200),
    email_verified: true,
    created_at: iso(-300),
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
    city: "İstanbul",
    phone: null,
    locale: "tr",
    units: "metric",
    theme: "system",
    notifications: {},
    marketing_opt_in: false,
    onboarding_completed_at: iso(-200),
  },
  health_processing_allowed: true,
  plan: {
    audience: "member",
    plan: "premium",
    name: "Premium",
    paid: true,
    status: "active",
    access_until: iso(500),
    features: ["program_chat", "equipment_program"],
    ai_daily: 100,
    trial_available: false,
  },
  trainer: { status: "approved", reason: null, submitted_at: null, published: true },
  admin: { role: "super", perms: ALL_PERMS },
};
const PROFILE = {
  user_id: "t1",
  display_name: "Elif Kaya",
  headline: "Fonksiyonel antrenman · yoga",
  bio: "Altı yıldır ders veriyorum.",
  branches: ["yoga:vinyasa", "kuvvet"],
  experience_years: 6,
  place: "both",
  city: "İstanbul",
  has_photo: false,
  published: true,
  certificates: ["NASM CPT"],
  price_online: 650,
  price_in_person: 800,
  rating_avg: 4.9,
  rating_count: 31,
  lessons: 312,
  gyms: [{ gym_id: "g1", name: "Demir Salon Moda", district: "Moda" }],
};
const ITEM = {
  exercise: "goblet_squat",
  name: "Goblet squat",
  sets: 3,
  reps: "10",
  load_kg: 12,
  rest_s: 90,
  pattern: "squat",
  category: "strength",
  note: null,
  last_load: null,
  next_load: 12,
  index: 0,
  kind: "strength",
  loadable: true,
  cues: ["Sırtını dik tut."],
  suggested_load_kg: 12,
};
const SESSION = {
  session_id: "s1",
  scheduled_on: iso(0).slice(0, 10),
  day_type: "strength",
  title: "Alt vücut gücü",
  minutes: 45,
  note: null,
  items: [ITEM],
  done: false,
};
const PROGRAM = {
  program_id: "p1",
  coach: "atlas",
  title: "Atlas · Kuvvet temeli",
  starts_on: iso(-24).slice(0, 10),
  ends_on: iso(600).slice(0, 10),
  params: {},
  sessions: [SESSION],
};
const BOOKING = {
  booking_id: "b1",
  role: "member",
  other_id: "t1",
  other_name: "Elif Kaya",
  mode: "online",
  gym: null,
  starts_at: iso(30),
  minutes: 50,
  price: 650,
  status: "confirmed",
  note: "Diz hassas",
  shared_summary: null,
  canceled_by: null,
  free_cancel: true,
  ended: false,
  can_review: false,
  paid: false,
};
const CLASS = {
  class_id: "c1",
  trainer_id: "t1",
  trainer_name: "Elif Kaya",
  title: "Pazar Yoga Akışı",
  branch: "yoga",
  level: "all",
  description: "",
  mode: "online",
  gym: null,
  starts_at: iso(50),
  minutes: 60,
  capacity: 8,
  min_participants: 3,
  price: 250,
  status: "scheduled",
  cancel_reason: null,
  enrolled: 5,
  waitlisted: 0,
  my_status: "enrolled",
  room_open: false,
  my_paid: false,
};
const GYM = {
  gym_id: "g1",
  name: "Demir Salon Moda",
  kind: "fitness_centre",
  address: "Moda Caddesi 41, Moda",
  district: "Moda",
  city: "İstanbul",
  lat: 40.99,
  lon: 29.03,
  tags: { opening_hours: "Mo-Su 06:00-23:00" },
  trainers: 1,
};
const ORDER = {
  order_id: "o1",
  purpose: "booking",
  description: "Bire bir ders",
  amount: 65000,
  currency: "TRY",
  status: "paid",
  refunded_amount: 0,
  failure: null,
  created_at: iso(-5),
  paid_at: iso(-5),
  refunds: [],
  return_to: "/bookings",
};

const LESSON = {
  lesson_id: "l1",
  status: "draft",
  owned: false,
  library: true,
  branch: "yoga",
  variant: "hatha",
  level: "beginner",
  minutes: 30,
  place: "both",
  title: "Hatha · Başlangıç",
  blurb: "30 dakikalık başlangıç Hatha dersi.",
  notice: false,
  based_on: null,
  updated_at: iso(-5),
  blocks: [
    { name: "Isınma", minutes: 6, moves: [{ name: "Kedi-inek", dose: "6 tekrar" }] },
    { name: "Ana bölüm", minutes: 19, moves: [{ name: "Warrior II", dose: "30 sn" }] },
    { name: "Soğuma", minutes: 5, moves: [{ name: "Şavasana", dose: "3 dk" }] },
  ],
};

const SHORTS_SOURCE = {
  source_id: "s1",
  title: "Vinyasa",
  status: "ready",
  size_bytes: 5_000_000,
  duration_s: 120,
  error: null,
  created_at: iso(-1),
  raw_expires_at: iso(29),
  preview_url: null,
  highlights: [{ start: 30, end: 60, score: 92, reason: "energetic" }],
};
const SHORTS_CLIP = {
  clip_id: "c1",
  source_id: "s1",
  title: "Vinyasa · 1",
  start_s: 30,
  end_s: 60,
  hook: "",
  caption: "",
  style: "bold",
  audio: "original",
  solo: false,
  consents_requested: 1,
  portfolio: false,
  status: "ready",
  error: null,
  created_at: iso(-1),
  consents: { pending: 1, approved: 0, declined: 0 },
  publishable: false,
  video_url: null,
  download_url: null,
};

const WORKOUT = {
  log_id: "w1",
  session_id: "s1",
  started_at: iso(-2),
  finished_at: iso(-1),
  duration_min: 44,
  sets_done: 3,
  sets_planned: 3,
  volume_kg: 360,
  rpe: null,
  mood: null,
  pain_areas: [],
  records: [],
  sets: [1, 2, 3].map((n) => ({ exercise: "goblet_squat", set_no: n, reps: 10, load_kg: 12 })),
};

// Most specific first; the first matching pattern answers.
const FIXTURES: [RegExp, unknown][] = [
  [/\/auth\/refresh$/, { access_token: "t", refresh_token: null, expires_in: 900 }],
  [/\/me$/, ME],
  [/\/api\/v1\/catalog$/, CATALOG],
  [/\/plans$/, PLANS],
  [
    /\/coaches$/,
    [
      {
        slug: "atlas",
        name: "Atlas",
        focus: { tr: "Kuvvet", en: "" },
        description: { tr: "Net.", en: "" },
        ready: true,
        personal_health: false,
        lesson_plans: false,
      },
    ],
  ],
  [/unread-count$/, { unread: 2 }],
  [/\/me\/quota$/, { used: 3, limit: 100, resets_at: iso(10) }],
  [/\/chat\/threads$/, []],
  [
    /\/today/,
    {
      date: iso(0).slice(0, 10),
      coach: "atlas",
      has_program: true,
      session: SESSION,
      week: [],
      week_done: 1,
      week_planned: 3,
      program_day: 2,
      program_total: 12,
      streak_days: 2,
    },
  ],
  [/\/program$/, PROGRAM],
  [/\/workouts\/w1$/, WORKOUT],
  [
    /\/progress\/weeks/,
    [
      {
        start: iso(-24).slice(0, 10),
        done: 2,
        planned: 3,
        volume_kg: 5400,
        avg_rpe: 7.5,
        adherence: 67,
        comment: "İyi gidiyorsun.",
        goal: "Haftada 3 antrenman",
      },
    ],
  ],
  [/\/progress\/records/, []],
  [/\/progress\/body/, []],
  [/\/progress\/photos/, []],
  [
    /\/notifications$/,
    [
      {
        notification_id: "n1",
        type: "booking",
        title: "Randevun onaylandı",
        body: "Cuma 19:30 · Elif Kaya.",
        link: "/bookings",
        action: "Randevularım",
        read_at: null,
        created_at: iso(-1),
      },
    ],
  ],
  [/\/conversations$/, []],
  [/\/gyms\/g1$/, { ...GYM, trainer_ids: ["t1"], attribution: "© OpenStreetMap katkıcıları (ODbL)" }],
  [/\/gyms/, [GYM]],
  [
    /\/trainers\/t1\/slots/,
    {
      modes: { online: 650, in_person: 800 },
      minutes: 50,
      gyms: PROFILE.gyms,
      slots: [
        { starts_at: iso(30), taken: false },
        { starts_at: iso(31), taken: true },
      ],
    },
  ],
  [
    /\/trainers\/t1\/reviews/,
    {
      average: 4.9,
      count: 1,
      lessons: 12,
      items: [{ review_id: "r1", rating: 5, comment: "Harika", author: "Ayşe K.", created_at: iso(-50) }],
    },
  ],
  [/\/trainers\/t1$/, PROFILE],
  [/\/trainers/, [PROFILE]],
  [/\/bookings/, [BOOKING]],
  [/\/classes\/mine/, [CLASS]],
  [/\/classes\/c1$/, { ...CLASS, participants: [] }],
  [/\/classes/, [CLASS]],
  [/\/trainer\/classes/, [CLASS]],
  [/\/trainer\/profile$/, PROFILE],
  [/\/trainer\/availability$/, { slots: [{ weekday: 0, minute: 540 }] }],
  [
    /\/trainer\/earnings$/,
    { account: null, commission_pct: 15, pending: 55250, released: 0, month_net: 55250, items: [] },
  ],
  [/\/payments\/orders\/o1$/, ORDER],
  [/\/payments\/orders$/, [ORDER]],
  [
    /\/admin\/catalog$/,
    {
      roles: [
        { id: "super", name: "Süper yönetici", desc: "" },
        { id: "support", name: "Destek", desc: "" },
      ],
      groups: [{ name: "Görüntüleme", perms: [{ id: "overview", name: "Genel bakışı görme" }] }],
      grants: { support: ["overview"] },
      plans: [
        { id: "free", name: "Ücretsiz", audience: "member" },
        { id: "premium", name: "Premium", audience: "member" },
      ],
      features: [
        { id: "program_chat", audience: "member", label: "Programı sohbetle düzenleme", enforced: true },
      ],
    },
  ],
  [
    /\/admin\/overview$/,
    {
      members: 200,
      new_members: 12,
      trainers: 9,
      pending_applications: 3,
      lessons_week: 40,
      class_fill_pct: 78,
      premium: 50,
      usage: { ai_coach: 100, workouts: 80, programs: 120, bookings: 20, classes: 10 },
    },
  ],
  [/\/admin\/audit$/, []],
  [/\/admin\/features$/, { free: { program_chat: false }, premium: { program_chat: true } }],
  [/\/admin\/accounts$/, []],
  [/\/admin\/admins$/, []],
  [/\/admin\/trainer-applications/, { items: [], total: 0, limit: 50, offset: 0 }],
  [/\/lessons\/library/, { total: 1, counts: { yoga: 12 }, items: [LESSON] }],
  [/\/lessons\/l1$/, LESSON],
  [/\/trainer\/lessons$/, [{ ...LESSON, lesson_id: "l2", library: false, owned: true, status: "private" }]],
  [/\/trainer\/animations$/, []],
  [/\/trainer\/shorts\/sources$/, [SHORTS_SOURCE]],
  [/\/trainer\/shorts\/clips$/, [SHORTS_CLIP]],
  [/\/trainer\/shorts\/students$/, [{ user_id: "m1", name: "Ayşe" }]],
  [
    /\/shorts\/consents$/,
    [
      {
        consent_id: "k1",
        clip_id: "c1",
        clip_title: "Geçiş",
        trainer_name: "Deniz Hoca",
        status: "pending",
        created_at: iso(-1),
        video_url: null,
      },
    ],
  ],
  [/\/consent-texts$/, []],
  [/\/me\/consents\/history$/, []],
  [/\/me\/consents$/, { health_processing_allowed: true, scopes: {} }],
  [/\/me\/sessions$/, []],
];

const missing = new Set<string>();

async function mock(page: Page) {
  await page.route("**/tile.openstreetmap.org/**", (r) => r.fulfill({ status: 204 }));
  await page.route("**/api/v1/auth/refresh", (r) =>
    r.fulfill({ json: { access_token: "t", refresh_token: null, expires_in: 900 } }),
  );
  await page.route("**/api/v1/**", (r) => {
    const path = new URL(r.request().url()).pathname;
    const hit = FIXTURES.find(([re]) => re.test(path));
    if (hit) return r.fulfill({ json: hit[1] });
    missing.add(path);
    return r.fulfill({ status: 404, json: { detail: `no fixture for ${path}` } });
  });
}

const ROUTES = [
  "/",
  "/coaches",
  "/chat",
  "/program",
  "/progress",
  "/explore",
  "/explore?tab=trainers",
  "/trainers/t1",
  "/trainers/t1/book",
  "/bookings",
  "/live",
  "/premium",
  "/notifications",
  "/settings",
  "/pay/result/o1",
  "/pay/receipt/o1",
  "/trainer",
  "/trainer/groups",
  "/trainer/profile",
  "/trainer/income",
  "/trainer/library",
  "/trainer/library/l1",
  "/trainer/assistant",
  "/trainer/studio",
  "/trainer/studio?tab=shorts",
  "/consents/shorts",
  "/admin",
  "/admin/features",
  "/admin/roles",
  "/admin/accounts",
  "/admin/trainer-applications",
  "/settings/notifications",
  "/settings/privacy",
  "/settings/data",
  "/settings/security",
  "/program/edit",
  "/program/equipment",
  "/workout/s1",
  "/workouts/w1",
  "/trainer/apply",
  "/trainer/inbox",
];

const SIZES = [
  ["phone", 390, 844],
  ["tablet", 820, 1180],
  ["desktop", 1440, 900],
] as const;

/** Waits for the screen to settle, then records overflow and serious / critical axe violations. */
async function check(page: Page, label: string, problems: string[]) {
  await page.waitForLoadState("networkidle");
  await page.waitForTimeout(150);
  // a crashed or failed screen would pass every other check without being audited
  if (await page.getByText("Bir şeyler ters gitti").count()) problems.push(`${label}: shows the error state`);
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  if (overflow > 1) problems.push(`${label}: horizontal overflow ${overflow}px`);
  // Set AUDIT_SHOTS=<folder> to keep a full-page picture of every audited screen.
  const shots = process.env.AUDIT_SHOTS;
  if (shots) {
    const { width } = page.viewportSize()!;
    const scheme = await page.evaluate(() =>
      matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light",
    );
    const name = label.replace(/[^a-z0-9]+/gi, "_");
    await page.screenshot({ path: `${shots}/${scheme}-${width}-${name}.png`, fullPage: true });
  }
  const axe = await new AxeBuilder({ page }).disableRules(["region"]).analyze();
  for (const v of axe.violations.filter((v) => v.impact === "serious" || v.impact === "critical"))
    problems.push(`${label}: ${v.id} (${v.nodes.length}) ${v.nodes[0]?.target.join(" ")}`);
}

for (const scheme of ["light", "dark"] as const) {
  for (const [label, width, height] of SIZES) {
    test.describe(`${scheme} · ${label}`, () => {
      test.beforeEach(async ({ page }, info) => {
        test.skip(info.project.name !== "desktop", "viewports are set per check");
        missing.clear();
        await page.setViewportSize({ width, height });
        await page.emulateMedia({ colorScheme: scheme, reducedMotion: "reduce" });
        await mock(page);
      });

      test("signed-in screens: no overflow, no serious axe violations", async ({ page }) => {
        test.setTimeout(300_000);
        const problems: string[] = [];
        for (const route of ROUTES) {
          await page.goto(route);
          if (new URL(page.url()).pathname === "/login")
            problems.push(`${route}: redirected to /login (not audited)`);
          await check(page, route, problems);
        }
        // the open delete-account form (password field and three buttons)
        await page.goto("/settings/data");
        await page.getByRole("button", { name: "Hesabımı silmek istiyorum" }).click();
        await check(page, "/settings/data delete form", problems);
        // a page that fell back to an error state would pass the checks without being audited
        for (const m of missing) problems.push(`missing fixture: ${m}`);
        expect(problems, problems.join("\n")).toEqual([]);
      });

      test("sign-in and sign-up screens: no overflow, no serious axe violations", async ({ page }) => {
        const problems: string[] = [];
        const visit = async (route: string) => {
          await page.goto(route);
          if (new URL(page.url()).pathname !== route.split("?")[0])
            problems.push(`${route}: redirected to ${page.url()} (not audited)`);
          await check(page, route, problems);
        };

        await page.route("**/api/v1/auth/refresh", (r) => r.fulfill({ status: 401, json: { detail: "no" } }));
        for (const route of ["/login", "/signup", "/forgot-password", "/reset-password?token=abc"])
          await visit(route);

        await page.unroute("**/api/v1/auth/refresh");
        const unverified = { ...ME, user: { ...ME.user, email_verified: false, email_verified_at: null } };
        const fresh = { ...ME, profile: { ...ME.profile, onboarding_completed_at: null } };
        await page.route("**/api/v1/me", (r) => r.fulfill({ json: unverified }));
        await page.route("**/api/v1/auth/refresh", (r) =>
          r.fulfill({ json: { access_token: "t", refresh_token: null, expires_in: 900 } }),
        );
        await visit("/verify-email");
        await page.route("**/api/v1/me", (r) => r.fulfill({ json: fresh }));
        await visit("/onboarding");

        for (const m of missing) problems.push(`missing fixture: ${m}`);
        expect(problems, problems.join("\n")).toEqual([]);
      });
    });
  }
}
