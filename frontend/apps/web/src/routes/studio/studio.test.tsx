import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { fakeApi, ME } from "../../test/fake-api";
import { renderRoute } from "../../test/render";

const TRAINER = {
  ...ME,
  trainer: { status: "approved" as const, reason: null, submitted_at: null, published: true },
};
const CATALOG = {
  goals: {},
  max_goals: 3,
  levels: {},
  places: {},
  pain_areas: {},
  days_per_week: [2, 6],
  session_minutes: [20, 90],
  sports: {},
  equipment: {},
  branch_categories: {},
  notification_topics: {},
  notification_channels: [],
  locked_notifications: [],
  branches: [
    { slug: "yoga", category: "mind", tr: "Yoga", variants: [] },
    { slug: "kuvvet", category: "str", tr: "Kuvvet", variants: [] },
  ],
};
const lesson = (over: Record<string, unknown> = {}) => ({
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
  updated_at: "2026-12-11T10:00:00Z",
  blocks: [
    { name: "Isınma", minutes: 6, moves: [{ name: "Kedi-inek", dose: "6 tekrar" }] },
    { name: "Ana bölüm", minutes: 19, moves: [{ name: "Warrior II", dose: "30 sn" }] },
    { name: "Soğuma", minutes: 5, moves: [{ name: "Şavasana", dose: "3 dk" }] },
  ],
  ...over,
});

afterEach(() => vi.restoreAllMocks());

describe("lesson library", () => {
  it("browses by branch, opens a lesson and converts it into an own lesson", async () => {
    const queries: string[] = [];
    fakeApi(
      {
        "GET /api/v1/catalog": () => CATALOG,
        "GET /api/v1/lessons/library": (req) => (
          queries.push(new URL(req.url).search),
          { total: 12, counts: { yoga: 12, kuvvet: 12 }, items: [lesson()] }
        ),
        "GET /api/v1/lessons/l1": () => lesson(),
        "GET /api/v1/lessons/l2": () =>
          lesson({ lesson_id: "l2", library: false, owned: true, status: "private", based_on: "l1" }),
        "POST /api/v1/lessons/l1/copy": () =>
          lesson({ lesson_id: "l2", library: false, owned: true, status: "private", based_on: "l1" }),
      },
      { me: TRAINER },
    );
    renderRoute("/trainer/library");
    const user = userEvent.setup();
    expect(await screen.findByText("2 spor dalı · 24 hazır ders")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /Kuvvet/ }));
    await waitFor(() => expect(queries.some((q) => q.includes("branch=kuvvet"))).toBe(true));
    expect(screen.getAllByText("Taslak · içerik ekibi inceliyor").length).toBeGreaterThan(0);
    await user.click(screen.getByRole("link", { name: "Planı gör →" }));
    expect(await screen.findByRole("heading", { level: 1, name: "Hatha · Başlangıç" })).toBeInTheDocument();
    expect(screen.getByRole("region", { name: "Ana bölüm" })).toHaveTextContent("Warrior II");
    await user.click(screen.getByRole("button", { name: "Derse dönüştür" }));
    expect(await screen.findByRole("button", { name: "Düzenle" })).toBeInTheDocument();
  });

  it("an own lesson is edited: a move is added and saved", async () => {
    let saved: unknown = null;
    fakeApi(
      {
        "GET /api/v1/lessons/l2": () =>
          lesson({ lesson_id: "l2", library: false, owned: true, status: "private" }),
        "PATCH /api/v1/trainer/lessons/l2": async (req) => {
          saved = await req.json();
          return lesson({
            lesson_id: "l2",
            library: false,
            owned: true,
            status: "private",
            ...(saved as object),
          });
        },
      },
      { me: TRAINER },
    );
    renderRoute("/trainer/library/l2");
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Düzenle" }));
    const main = screen.getByRole("region", { name: "Ana bölüm" });
    await user.type(within(main).getByLabelText("Hareket"), "Pigeon");
    await user.type(within(main).getByLabelText("Doz"), "60 sn");
    await user.click(within(main).getByRole("button", { name: "Hareket ekle" }));
    await user.click(screen.getByRole("button", { name: "Kaydet" }));
    await waitFor(() =>
      expect(
        (saved as { blocks: { moves: { name: string }[] }[] }).blocks[1]!.moves.map((m) => m.name),
      ).toEqual(["Warrior II", "Pigeon"]),
    );
  });
});

describe("lesson assistant", () => {
  it("shows the coverage, adds a suggested move to a lesson and saves a drafted plan", async () => {
    const patches: unknown[] = [];
    let created: unknown = null;
    fakeApi(
      {
        "GET /api/v1/trainer/lessons": () => [
          lesson({ lesson_id: "l2", library: false, owned: true, status: "private", title: "Benim akışım" }),
        ],
        "POST /api/v1/trainer/assistant": async (req) => {
          const { message } = (await req.json()) as { message: string };
          if (message.includes("analiz"))
            return {
              text: "1 dersine baktım.",
              intent: "analyze",
              coverage: { "Kalça açma": 0, Denge: 100 },
              suggestions: [],
              chips: ["Bana ne ekleyebilirim?"],
              plan: null,
              lessons_seen: 1,
            };
          if (message.includes("ekle"))
            return {
              text: "Şunları öneririm.",
              intent: "suggest",
              coverage: {},
              suggestions: [{ area: "Kalça açma", name: "Pigeon", dose: "60 sn" }],
              chips: [],
              plan: null,
              lessons_seen: 1,
            };
          return {
            text: "Plan hazır.",
            intent: "plan",
            coverage: {},
            suggestions: [],
            chips: [],
            plan: lesson({ title: "Yeni akış" }),
            lessons_seen: 1,
          };
        },
        "PATCH /api/v1/trainer/lessons/l2": async (req) => (
          patches.push(await req.json()),
          lesson({ lesson_id: "l2" })
        ),
        "POST /api/v1/trainer/lessons": async (req) => (
          (created = await req.json()),
          lesson({ lesson_id: "l9", owned: true, library: false })
        ),
        "GET /api/v1/lessons/l9": () => lesson({ lesson_id: "l9", owned: true, library: false }),
      },
      { me: TRAINER },
    );
    renderRoute("/trainer/assistant");
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Derslerimi analiz et" }));
    expect(await screen.findByText("%0")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Bana ne ekleyebilirim?" }));
    await user.selectOptions(await screen.findByLabelText("Hangi derse eklensin?"), "l2");
    await user.click(screen.getByRole("button", { name: "Derse ekle" }));
    await waitFor(() => expect(JSON.stringify(patches)).toContain("Pigeon"));
    await user.type(screen.getByRole("textbox", { name: "Asistana yaz" }), "yeni ders planı yaz");
    await user.click(screen.getByRole("button", { name: "Gönder" }));
    await user.click(await screen.findByRole("button", { name: "Derslerime kaydet" }));
    await waitFor(() => expect(created).toMatchObject({ title: "Yeni akış", branch: "yoga" }));
  });
});

describe("animation studio", () => {
  it("a description picks the move, commands change it, the animation is saved", async () => {
    let saved: Record<string, unknown> | null = null;
    fakeApi(
      {
        "GET /api/v1/trainer/lessons": () => [],
        "GET /api/v1/trainer/animations": () => [],
        "POST /api/v1/trainer/animations": async (req) => (
          (saved = (await req.json()) as Record<string, unknown>),
          { ...saved, animation_id: "a1", created_at: "x" }
        ),
      },
      { me: TRAINER },
    );
    renderRoute("/trainer/studio");
    const user = userEvent.setup();
    const input = await screen.findByRole("textbox", { name: "Hareketi anlat" });
    await user.type(input, "Squat tekniğini göster");
    await user.click(screen.getByRole("button", { name: "Gönder" }));
    expect(await screen.findByRole("heading", { name: "Önizleme · Squat" })).toBeInTheDocument();
    expect(screen.getByRole("img", { name: /^Squat · / })).toBeInTheDocument();
    await user.type(input, "yavaşlat ve renkli yap");
    await user.click(screen.getByRole("button", { name: "Gönder" }));
    expect(await screen.findByText("Güncelledim.")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Animasyonu kaydet" }));
    await waitFor(() =>
      expect(saved).toMatchObject({ move: "squat", speed: "slow", style: "color", mirror: false }),
    );
    await user.type(input, "uçan halı");
    await user.click(screen.getByRole("button", { name: "Gönder" }));
    expect(await screen.findByText(/Bu hareketi henüz tanımıyorum/)).toBeInTheDocument();
  });
});
