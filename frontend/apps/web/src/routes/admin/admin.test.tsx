import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { fakeApi, ME } from "../../test/fake-api";
import { renderRoute } from "../../test/render";

const ALL = [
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
const SUPER = { ...ME, user: { ...ME.user, role: "admin" }, admin: { role: "super", perms: ALL } };
const CATALOG = {
  roles: [
    { id: "super", name: "Süper yönetici", desc: "" },
    { id: "support", name: "Destek", desc: "" },
  ],
  groups: [
    {
      name: "Görüntüleme",
      perms: [
        { id: "overview", name: "Genel bakışı görme" },
        { id: "users_view", name: "Üyeleri ve hocaları görme" },
      ],
    },
    { name: "Özellikler", perms: [{ id: "features_edit", name: "Plan özelliklerini düzenleme" }] },
  ],
  grants: { support: ["overview", "users_view", "suspend"] },
  plans: [
    { id: "free", name: "Ücretsiz", audience: "member" },
    { id: "premium", name: "Premium", audience: "member" },
  ],
  features: [
    { id: "program_chat", audience: "member", label: "Programı sohbetle düzenleme", enforced: true },
  ],
};
const OVERVIEW = {
  members: 200,
  new_members: 12,
  trainers: 9,
  pending_applications: 3,
  lessons_week: 40,
  class_fill_pct: 78,
  premium: 50,
  usage: { ai_coach: 100, workouts: 80, programs: 120, bookings: 20, classes: 10 },
};

afterEach(() => vi.restoreAllMocks());

describe("admin panel", () => {
  it("is closed to members", async () => {
    fakeApi();
    renderRoute("/admin");
    expect(await screen.findByRole("heading", { name: /yetki|erişim/i })).toBeInTheDocument();
  });

  it("overview shows the numbers and recent activity", async () => {
    fakeApi(
      {
        "GET /api/v1/admin/catalog": () => CATALOG,
        "GET /api/v1/admin/overview": () => OVERVIEW,
        "GET /api/v1/admin/audit": () => [
          {
            action: "user.plan",
            target: "abc",
            detail: {},
            admin: "ops@forma.app",
            created_at: "2026-12-11T10:00:00Z",
          },
        ],
      },
      { me: SUPER },
    );
    renderRoute("/admin");
    expect(await screen.findByRole("region", { name: "Toplam üye" })).toHaveTextContent("200");
    expect(screen.getByRole("region", { name: "Premium oranı" })).toHaveTextContent("%25");
    expect(screen.getByText("3 onay bekliyor")).toBeInTheDocument();
    expect(await screen.findByText(/ops@forma.app/)).toBeInTheDocument();
  });

  it("plan features are edited and saved; previewing a role makes it read-only", async () => {
    let matrix = { free: { program_chat: false }, premium: { program_chat: true } };
    let sent: unknown = null;
    fakeApi(
      {
        "GET /api/v1/admin/catalog": () => CATALOG,
        "GET /api/v1/admin/features": () => matrix,
        "PUT /api/v1/admin/features": async (req) => {
          sent = await req.json();
          matrix = { ...matrix, free: { program_chat: true } };
          return matrix;
        },
      },
      { me: SUPER },
    );
    renderRoute("/admin/features");
    const user = userEvent.setup();
    const box = await screen.findByRole("checkbox", { name: "Programı sohbetle düzenleme · Ücretsiz" });
    await user.click(box);
    expect(screen.getByText("1 kaydedilmemiş değişiklik")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Değişiklikleri kaydet" }));
    await waitFor(() =>
      expect(sent).toEqual({ changes: [{ plan: "free", feature: "program_chat", enabled: true }] }),
    );

    await user.selectOptions(screen.getByLabelText("Rol olarak görüntüle"), "support");
    expect(screen.getByText(/Destek rolüyle görüntülüyorsun/)).toBeInTheDocument();
    expect(screen.getByRole("checkbox", { name: "Programı sohbetle düzenleme · Ücretsiz" })).toBeDisabled();
    expect(screen.queryByRole("button", { name: "Değişiklikleri kaydet" })).toBeNull();
  });

  it("an account is found, suspended and given a feature", async () => {
    let detail = {
      user_id: "u1",
      email: "ayse@example.com",
      name: "Ayşe K.",
      kind: "member",
      plan: "free",
      is_active: true,
      created_at: "2026-12-01T10:00:00Z",
      member_plan: "free",
      trainer_plan: null,
      trainer_published: null,
      features: [] as string[],
      overrides: {} as Record<string, boolean>,
      admin_role: null,
    };
    const calls: string[] = [];
    fakeApi(
      {
        "GET /api/v1/admin/catalog": () => CATALOG,
        "GET /api/v1/admin/accounts": () => [detail],
        "GET /api/v1/admin/accounts/u1": () => detail,
        "POST /api/v1/admin/accounts/u1/active": async (req) => {
          calls.push(JSON.stringify(await req.json()));
          detail = { ...detail, is_active: false };
          return detail;
        },
        "PUT /api/v1/admin/accounts/u1/overrides": async (req) => {
          calls.push(JSON.stringify(await req.json()));
          detail = { ...detail, features: ["program_chat"], overrides: { program_chat: true } };
          return detail;
        },
      },
      { me: SUPER },
    );
    renderRoute("/admin/accounts");
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: /Ayşe K\./ }));
    const panel = await screen.findByRole("region", { name: "Ayşe K." });
    await user.type(within(panel).getByLabelText("Neden (kayıtta tutulur)"), "spam");
    await user.click(within(panel).getByRole("button", { name: "Askıya al" }));
    expect(await within(panel).findByRole("button", { name: "Yeniden aç" })).toBeInTheDocument();
    await user.click(within(panel).getByRole("button", { name: "Aç" }));
    expect(await within(panel).findByText("özel olarak açık")).toBeInTheDocument();
    expect(calls).toEqual(['{"active":false,"reason":"spam"}', '{"feature":"program_chat","enabled":true}']);
  });

  it("roles: a grant is toggled and an admin is added", async () => {
    const puts: unknown[] = [];
    const invites: unknown[] = [];
    fakeApi(
      {
        "GET /api/v1/admin/catalog": () => CATALOG,
        "GET /api/v1/admin/admins": () => [
          {
            user_id: "a1",
            email: "ops@forma.app",
            name: "Ops",
            role: "super",
            is_active: true,
            last_login_at: null,
          },
        ],
        "PUT /api/v1/admin/roles/support/perms": async (req) => (puts.push(await req.json()), CATALOG.grants),
        "POST /api/v1/admin/admins": async (req) => (
          invites.push(await req.json()),
          {
            user_id: "a2",
            email: "x@forma.app",
            name: "X",
            role: "support",
            is_active: true,
            last_login_at: null,
          }
        ),
      },
      { me: SUPER },
    );
    renderRoute("/admin/roles");
    const user = userEvent.setup();
    expect(
      await screen.findByRole("checkbox", { name: "Genel bakışı görme · Süper yönetici" }),
    ).toBeDisabled();
    await user.click(screen.getByRole("checkbox", { name: "Plan özelliklerini düzenleme · Destek" }));
    await waitFor(() =>
      expect(puts).toEqual([{ perms: ["overview", "users_view", "suspend", "features_edit"] }]),
    );
    await user.type(screen.getByLabelText("E-posta"), "x@forma.app");
    await user.click(screen.getByRole("button", { name: "Ekle" }));
    await waitFor(() => expect(invites).toEqual([{ email: "x@forma.app", role: "support" }]));
  });
});
