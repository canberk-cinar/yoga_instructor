import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { fakeApi, ME, PREMIUM_PLAN, TODAY_EMPTY } from "../../test/fake-api";
import { renderRoute } from "../../test/render";

const item = (index: number, exercise: string, name: string, extra: Record<string, unknown> = {}) => ({
  index, exercise, name, kind: "strength", sets: 2, reps: 10, seconds: null, minutes: null, zone: null, rest_s: 0,
  loadable: true, suggested_load_kg: null, cues: [`${name} ipucu`], ...extra,
}); // prettier-ignore
const TODAY_ISO = new Date().toISOString().slice(0, 10);
const SESSION = {
  session_id: "s1", scheduled_on: TODAY_ISO, day_type: "lower", title: "Alt Vücut", minutes: 45,
  note: "Dizler ayak uçlarının yönünde kalsın.", done: false,
  items: [item(0, "goblet_squat", "Goblet squat", { suggested_load_kg: 22.5 }), item(1, "plank", "Plank", { reps: null, seconds: 40, loadable: false })],
}; // prettier-ignore
const PROGRAM = {
  program_id: "p1", coach: "atlas", title: "Aralık programı", starts_on: TODAY_ISO, ends_on: TODAY_ISO,
  created_at: "2026-12-10T10:00:00Z", params: {}, sessions: [SESSION],
}; // prettier-ignore
const TODAY = {
  ...TODAY_EMPTY, date: TODAY_ISO, has_program: true, session: SESSION, week_done: 1, week_planned: 4,
  program_day: 3, program_total: 16, streak_days: 2,
  week: TODAY_EMPTY.week.map((d, i) => (i === 0 ? { ...d, date: TODAY_ISO, day_type: "lower", title: "Alt Vücut", status: "today", session_id: "s1" } : d)),
}; // prettier-ignore

afterEach(() => vi.restoreAllMocks());
const bodyOf = async (req: Request) => JSON.parse(await req.clone().text());

describe("today and program", () => {
  it("without a program, Today offers to write one", async () => {
    let written = false;
    fakeApi({
      "GET /api/v1/today": () => (written ? TODAY : TODAY_EMPTY),
      "POST /api/v1/program": () => ((written = true), PROGRAM),
    });
    renderRoute("/");
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Programımı yaz" }));
    expect(await screen.findByText("Bugünün antrenmanı", { exact: false })).toBeInTheDocument();
  });

  it("Today shows the session, the week strip and the stats", async () => {
    fakeApi({ "GET /api/v1/today": () => TODAY });
    renderRoute("/");
    expect(await screen.findByText("Alt Vücut", { selector: "strong" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Antrenmanı başlat" })).toHaveAttribute("href", "/workout/s1");
    expect(screen.getByText("3 / 16")).toBeInTheDocument();
    expect(screen.getByText("Goblet squat").closest("li")).toHaveTextContent("22.5 kg");
    expect(document.querySelector('[aria-current="date"]')).toHaveTextContent("Alt Vücut");
  });

  it("the program calendar opens a day; a day can be moved", async () => {
    const tomorrow = new Date(Date.now() + 86_400_000).toISOString().slice(0, 10);
    const program = { ...PROGRAM, ends_on: tomorrow };
    const moves: unknown[] = [];
    fakeApi({
      "GET /api/v1/program": () => program,
      "PATCH /api/v1/program/sessions/s1": async (req) => (
        moves.push(await bodyOf(req)),
        { ...SESSION, scheduled_on: tomorrow }
      ),
    });
    renderRoute("/program");
    const user = userEvent.setup();
    expect(await screen.findByRole("heading", { level: 2, name: "Alt Vücut" })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Başka güne taşı" }));
    await user.click(
      screen.getByRole("button", {
        name: new RegExp(`Hangi güne taşınsın\\? ${new Date(tomorrow).getDate()} ·`),
      }),
    );
    await waitFor(() => expect(moves).toEqual([{ scheduled_on: tomorrow }]));
  });
});

describe("workout", () => {
  it("logs sets with the suggested load and saves the workout", async () => {
    const posted: unknown[] = [];
    fakeApi({
      "GET /api/v1/program": () => PROGRAM,
      "POST /api/v1/workouts": async (req) => {
        posted.push(await bodyOf(req));
        return { log_id: "w1" };
      },
      "GET /api/v1/workouts/w1": () => ({
        log_id: "w1", session_id: "s1", started_at: "x", finished_at: "x", duration_min: 30, volume_kg: 450,
        sets_done: 4, sets_planned: 4, records: [], sets: [], rpe: null, mood: null, pain_areas: [],
      }), // prettier-ignore
    });
    renderRoute("/workout/s1");
    const user = userEvent.setup();
    expect(await screen.findByRole("heading", { level: 2, name: "Goblet squat" })).toBeInTheDocument();
    expect(screen.getByRole("group", { name: "Ağırlık (kg)" })).toHaveTextContent("22.5");
    await user.click(screen.getByRole("button", { name: "Tekrar: Azalt" }));
    await user.click(screen.getByRole("button", { name: "Seti tamamla" }));
    await user.click(screen.getByRole("button", { name: "Seti tamamla" }));
    await user.click(screen.getByRole("button", { name: "Sonraki hareket: Plank" }));
    await user.click(screen.getByRole("button", { name: "Seti tamamla" }));
    await user.click(screen.getByRole("button", { name: "Seti tamamla" }));
    await user.click(screen.getAllByRole("button", { name: "Antrenmanı bitir" }).at(-1)!);
    await screen.findByRole("heading", { level: 1, name: "Antrenman tamamlandı" });
    expect(posted[0]).toMatchObject({
      session_id: "s1",
      sets: [
        { exercise: "goblet_squat", set_no: 1, reps: 9, load_kg: 22.5 },
        { exercise: "goblet_squat", set_no: 2, reps: 9, load_kg: 22.5 },
        { exercise: "plank", set_no: 1, seconds: 40 },
        { exercise: "plank", set_no: 2, seconds: 40 },
      ],
    });
  });

  it("the review sends RPE and mood; without consent pain is not asked", async () => {
    const reviews: unknown[] = [];
    fakeApi({
      "GET /api/v1/program": () => PROGRAM,
      "GET /api/v1/catalog": () => ({ pain_areas: { knee: { tr: "Diz" } } }),
      "GET /api/v1/workouts/w1": () => ({
        log_id: "w1", session_id: "s1", started_at: "x", finished_at: "x", duration_min: 52, volume_kg: 6420,
        sets_done: 20, sets_planned: 20, records: [{ exercise: "goblet_squat", name: "Goblet squat", load_kg: 25, reps: 8 }],
        sets: [{ exercise: "goblet_squat", set_no: 1, reps: 8, load_kg: 25 }], rpe: null, mood: null, pain_areas: [],
      }), // prettier-ignore
      "POST /api/v1/workouts/w1/review": async (req) => (
        reviews.push(await bodyOf(req)),
        {
          workout: {},
          feedback: "Tam hedeflenen zorlukta çalıştın.",
          adjustment: "Aynı yük, +1 tekrar",
          pain_needs_consent: false,
        }
      ),
    });
    renderRoute("/workouts/w1");
    const user = userEvent.setup();
    expect(await screen.findByText("Yeni rekor")).toBeInTheDocument();
    expect(screen.getByText(/sağlık verisi rızası ver/)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "8 · Çok zor" }));
    await user.click(screen.getByRole("button", { name: "Yorgun" }));
    await user.click(screen.getByRole("button", { name: "Gönder" }));
    expect(await screen.findByText("Tam hedeflenen zorlukta çalıştın.")).toHaveAttribute("role", "status");
    expect(screen.getByText("Program ayarı: Aynı yük, +1 tekrar")).toBeInTheDocument();
    expect(reviews).toEqual([{ rpe: 8, mood: "tired", pain_areas: [] }]);
  });

  it("with consent, pain areas can be reported", async () => {
    fakeApi(
      {
        "GET /api/v1/program": () => PROGRAM,
        "GET /api/v1/catalog": () => ({ pain_areas: { knee: { tr: "Diz" } } }),
        "GET /api/v1/workouts/w1": () => ({
          log_id: "w1", session_id: "s1", started_at: "x", finished_at: "x", duration_min: 5, volume_kg: 0,
          sets_done: 0, sets_planned: 4, records: [], sets: [], rpe: null, mood: null, pain_areas: [],
        }), // prettier-ignore
      },
      { me: { ...ME, health_processing_allowed: true } },
    );
    renderRoute("/workouts/w1");
    expect(await screen.findByRole("button", { name: "Diz" })).toBeInTheDocument();
  });
});

describe("program edit", () => {
  it("asks for alternatives and swaps one in", async () => {
    const swaps: unknown[] = [];
    fakeApi(
      {
        "GET /api/v1/program": () => PROGRAM,
        "GET /api/v1/program/sessions/s1/alternatives": () => [
          { exercise: "box_squat", name: "Sandık squat", needs: ["box"], cues: ["Sandığa kontrollü otur."] },
        ],
        "POST /api/v1/program/sessions/s1/swap": async (req) => (swaps.push(await bodyOf(req)), SESSION),
      },
      { me: { ...ME, plan: PREMIUM_PLAN } },
    );
    renderRoute("/program/edit");
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Goblet squat yerine ne koyabilirim?" }));
    const card = (await screen.findByText("Sandık squat")).closest("div")!;
    await user.click(within(card).getByRole("button", { name: "Bunu koy" }));
    expect(
      await screen.findByText("Goblet squat yerine Sandık squat koydum. Set ve tekrar aynı kaldı."),
    ).toBeInTheDocument();
    expect(swaps).toEqual([{ index: 0, exercise: "box_squat" }]);
  });
});

describe("premium features", () => {
  it("on the Free plan, program edit and equipment show the locked card", async () => {
    fakeApi({ "GET /api/v1/program": () => PROGRAM });
    renderRoute("/program/edit");
    expect(await screen.findByRole("heading", { name: "Programını sohbetle düzenle" })).toBeInTheDocument();
    expect(screen.getByText("Premium'da açık")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "7 gün ücretsiz dene" })).toHaveAttribute("href", "/premium");
  });
});
