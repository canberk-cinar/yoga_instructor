import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { fakeApi, json, ME } from "../test/fake-api";
import { renderRoute } from "../test/render";

const COACHES = [
  {
    slug: "lina",
    name: "Lina",
    focus: { tr: "Yoga & mobilite", en: "" },
    description: { tr: "Sakin.", en: "" },
    ready: true,
    personal_health: true,
    lesson_plans: true,
  },
  {
    slug: "atlas",
    name: "Atlas",
    focus: { tr: "Kuvvet & hipertrofi", en: "" },
    description: { tr: "Net.", en: "" },
    ready: false,
    personal_health: false,
    lesson_plans: false,
  },
];

afterEach(() => vi.restoreAllMocks());

describe("routes", () => {
  it("member nav marks the current page and links to trainer mode", async () => {
    fakeApi();
    renderRoute("/program");
    const nav = await screen.findByRole("navigation", { name: "Ana menü" });
    expect(within(nav).getByRole("link", { name: "Program" })).toHaveAttribute("aria-current", "page");
    expect(screen.getByRole("link", { name: "Eğitmen modu" })).toHaveAttribute("href", "/trainer");
    expect(screen.getByRole("link", { name: "Profil ve ayarlar" })).toHaveTextContent("D");
  });

  it("trainer routes show the trainer menu to approved trainers", async () => {
    fakeApi(
      {},
      { me: { ...ME, trainer: { status: "approved", reason: null, submitted_at: null, published: true } } },
    );
    renderRoute("/trainer/income");
    const nav = await screen.findByRole("navigation", { name: "Ana menü" });
    expect(within(nav).getByRole("link", { name: "Kazanç" })).toHaveAttribute("aria-current", "page");
    expect(within(nav).queryByRole("link", { name: "Program" })).toBeNull();
  });

  it("applicants keep the member menu in the trainer area", async () => {
    fakeApi();
    renderRoute("/trainer");
    const nav = await screen.findByRole("navigation", { name: "Ana menü" });
    expect(within(nav).getByRole("link", { name: "Program" })).toBeInTheDocument();
    expect(await screen.findByRole("link", { name: "Başvuruya başla" })).toHaveAttribute(
      "href",
      "/trainer/apply",
    );
  });

  it("coaches come from the API; a coach without sources is marked as coming soon", async () => {
    fakeApi({
      "GET /api/v1/coaches": () => COACHES,
      "PATCH /api/v1/me/profile": () => ({ ...ME, profile: { ...ME.profile, coach: "lina" } }),
    });
    renderRoute("/coaches");
    const atlas = (await screen.findByRole("heading", { name: "Atlas" })).closest("article")!;
    expect(within(atlas).getByText("Yakında")).toBeInTheDocument();
    const lina = screen.getByRole("heading", { name: "Lina" }).closest("article")!;
    expect(within(lina).queryByText("Yakında")).toBeNull();
    await userEvent.click(within(lina).getByRole("button", { name: "Bu koçu seç" }));
    expect(within(lina).getByRole("button", { name: "Seçili koçun" })).toHaveAttribute(
      "aria-pressed",
      "true",
    );
  });

  it("a failed load shows the error state with the request id and retries", async () => {
    let fail = true;
    fakeApi({
      "GET /api/v1/coaches": () =>
        fail ? json({ detail: "Database unavailable" }, 503, { "X-Request-ID": "rid-7" }) : COACHES,
    });
    renderRoute("/coaches");
    expect(await screen.findByRole("alert")).toHaveTextContent("rid-7");
    fail = false;
    await userEvent.click(screen.getByRole("button", { name: "Tekrar dene" }));
    expect(await screen.findByRole("heading", { name: "Lina" })).toBeInTheDocument();
  });

  it("unknown paths show the not-found state", async () => {
    fakeApi();
    renderRoute("/nope");
    expect(await screen.findByRole("heading", { level: 2, name: "Sayfa bulunamadı" })).toBeInTheDocument();
  });
});

describe("account gates", () => {
  it("anonymous visitors go to the login page, keeping where they were going", async () => {
    fakeApi({}, { signedIn: false });
    renderRoute("/settings/security");
    expect(await screen.findByRole("heading", { level: 1, name: "Tekrar hoş geldin" })).toBeInTheDocument();
  });

  it("an unverified account is sent to verification", async () => {
    fakeApi({}, { me: { ...ME, user: { ...ME.user, email_verified: false, email_verified_at: null } } });
    renderRoute("/coaches");
    expect(await screen.findByRole("heading", { level: 1, name: "E-postanı doğrula" })).toBeInTheDocument();
    expect(screen.getByText(/deniz@example.com/)).toBeInTheDocument();
  });

  it("a verified account without onboarding is sent to onboarding", async () => {
    fakeApi(
      { "GET /api/v1/catalog": () => CATALOG, "GET /api/v1/coaches": () => COACHES },
      { me: { ...ME, profile: { ...ME.profile, onboarding_completed_at: null } } },
    );
    renderRoute("/");
    expect(await screen.findByRole("heading", { level: 1, name: "Hedefin ne?" })).toBeInTheDocument();
  });

  it("signed-in accounts skip the login page", async () => {
    fakeApi();
    renderRoute("/login");
    expect(await screen.findByRole("heading", { level: 1, name: /Deniz/ })).toBeInTheDocument();
  });
});

export const CATALOG = {
  goals: {
    muscle: { tr: "Kas kazanmak", hint: "Hipertrofi" },
    fat: { tr: "Yağ yakmak" },
    cardio: { tr: "Kondisyon" },
    mobility: { tr: "Esnemek" },
  },
  max_goals: 2,
  levels: { new: { tr: "Yeni başlıyorum" }, mid: { tr: "Orta seviye" } },
  places: { home: { tr: "Evde" }, gym: { tr: "Salonda" } },
  pain_areas: { knee: { tr: "Diz" }, back: { tr: "Bel" } },
  days_per_week: [1, 7],
  session_minutes: [15, 120],
  sports: {
    kuvvet: {
      tr: "Kuvvet ve hipertrofi",
      groups: [{ tr: "Ağırlıklar", items: ["dumbbell"] }],
      basic: ["dumbbell"],
    },
    yoga: { tr: "Yoga ve mobilite", groups: [{ tr: "Zemin", items: ["mat"] }], basic: ["mat"] },
  },
  equipment: {
    dumbbell: { tr: "Dambıl", hint: "", details: ["Hafif 1–5 kg", "Orta 6–15 kg"] },
    mat: { tr: "Yoga matı", hint: "", details: null },
  },
  branch_categories: {},
  branches: [],
  notification_topics: {
    coach: { tr: "AI koç ve program", hint: "Haftalık" },
    pay: { tr: "Ödeme ve abonelik", hint: "Kapatılamaz" },
  },
  notification_channels: ["push", "mail", "sms"],
  locked_notifications: ["pay|mail", "pay|push"],
};
