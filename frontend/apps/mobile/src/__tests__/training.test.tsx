/**
 * M3 flows through the real router: Today (hero, write a program), Program (calendar, move a day),
 * Equipment (locked / save), the workout player (sets, rest, finish) and the summary review.
 */
import { act, fireEvent, screen, waitFor } from "@testing-library/react-native";
import * as SecureStore from "expo-secure-store";
import { renderRouter } from "expo-router/testing-library";

import { REFRESH_KEY } from "../lib/api";
import { isoDay } from "../lib/training";
import { type Call, fakeApi, type Handler, makeMe, PAIR } from "../test-api";

const store = SecureStore as unknown as { __reset: () => void };
const day = (offset: number) => {
  const d = new Date();
  d.setDate(d.getDate() + offset);
  return isoDay(d);
};

const SQUAT = {
  index: 0,
  exercise: "back_squat",
  name: "Squat",
  kind: "strength",
  sets: 2,
  reps: 6,
  rest_s: 90,
  loadable: true,
  suggested_load_kg: 60,
  cues: ["Göğüs dik."],
};
const SESSION = {
  session_id: "s1",
  scheduled_on: day(0),
  day_type: "lower",
  title: "Alt Vücut Kuvvet",
  minutes: 55,
  done: false,
  note: "Isınmaya glute bridge ekledim.",
  items: [SQUAT],
};
const LATER = { ...SESSION, session_id: "s2", scheduled_on: day(2), title: "Üst Vücut", day_type: "upper" };
const PROGRAM = {
  title: "Aralık programı",
  coach: "atlas",
  starts_on: day(0),
  ends_on: day(6),
  sessions: [SESSION, LATER],
};
const TODAY = {
  coach: "atlas",
  date: day(0),
  has_program: true,
  program_day: 7,
  program_total: 22,
  session: SESSION,
  streak_days: 12,
  week_done: 3,
  week_planned: 5,
  week: Array.from({ length: 7 }, (_, i) => ({
    date: day(i),
    day_type: i === 0 ? "lower" : "rest",
    title: i === 0 ? "Alt Vücut Kuvvet" : "Dinlenme",
    status: i === 0 ? "today" : "rest",
  })),
};

function backend(extra: Record<string, Handler> = {}, me = makeMe()) {
  return fakeApi({
    "POST /api/v1/auth/refresh": () => [200, PAIR],
    "GET /api/v1/me": () => [200, me],
    "GET /api/v1/today": () => [200, TODAY],
    "GET /api/v1/program": () => [200, PROGRAM],
    ...extra,
  });
}
const last = (calls: Call[], key: string) =>
  [...calls].reverse().find((c) => `${c.method} ${c.path}` === key);

beforeEach(async () => {
  store.__reset();
  await SecureStore.setItemAsync(REFRESH_KEY, "stored");
});

describe("today", () => {
  it("shows today's workout in the hero and starts it", async () => {
    backend();
    await renderRouter("./app", { initialUrl: "/" });
    await screen.findByText("Gün 7 / 22");
    expect(screen.getByLabelText("Bu hafta 3/5, program 7/22, seri 12 gün")).toBeTruthy();
    expect(screen.getByText("Isınmaya glute bridge ekledim.")).toBeTruthy();
    await fireEvent.press(screen.getByRole("button", { name: "Antrenmanı başlat" }));
    await waitFor(() => expect(screen).toHavePathname("/workout/s1"));
  });

  it("offers to write a program when there is none", async () => {
    const calls = backend({
      "GET /api/v1/today": () => [200, { ...TODAY, has_program: false, session: null }],
      "POST /api/v1/program": () => [201, PROGRAM],
    });
    await renderRouter("./app", { initialUrl: "/" });
    await fireEvent.press(await screen.findByRole("button", { name: "Programımı yaz" }));
    await waitFor(() => expect(last(calls, "POST /api/v1/program")).toBeTruthy());
  });
});

describe("program", () => {
  it("shows a picked day and moves it to another date", async () => {
    const calls = backend({ "PATCH /api/v1/program/sessions/s1": () => [200, {}] });
    await renderRouter("./app", { initialUrl: "/program" });
    await screen.findByText("Aralık programı");
    expect(screen.getByText("Isınmaya glute bridge ekledim.", { exact: false })).toBeTruthy();
    await fireEvent.press(
      screen.getByRole("button", { name: `${new Date(LATER.scheduled_on).getDate()} · Üst Vücut` }),
    );
    expect(screen.getAllByText("Üst Vücut").length).toBeGreaterThan(0);

    await fireEvent.press(
      screen.getByRole("button", { name: `${new Date(SESSION.scheduled_on).getDate()} · Alt Vücut Kuvvet` }),
    );
    await fireEvent.press(screen.getByRole("button", { name: "Başka güne taşı" }));
    const target = `Hangi güne taşınsın? ${new Date(day(1)).getDate()} · Dinlenme`;
    await fireEvent.press(screen.getByRole("button", { name: target }));
    await screen.findByText("Antrenman taşındı.");
    expect(last(calls, "PATCH /api/v1/program/sessions/s1")?.body).toEqual({ scheduled_on: day(1) });
  });
});

describe("equipment", () => {
  it("is locked on the Free plan", async () => {
    backend();
    await renderRouter("./app", { initialUrl: "/equipment" });
    await screen.findByText("Premium'da açık");
  });

  it("saves the equipment and rewrites the program on Premium", async () => {
    const me = makeMe();
    const premium = {
      ...me,
      plan: { ...me.plan, features: ["equipment_program"] },
      profile: { ...me.profile, sports: ["kuvvet"] },
    };
    const calls = backend(
      {
        "GET /api/v1/catalog": () => [
          200,
          {
            sports: { kuvvet: { tr: "Kuvvet", groups: [{ tr: "Ağırlık", items: ["db"] }], basic: ["db"] } },
            equipment: { db: { tr: "Dambıl", hint: "", details: ["2–10 kg", "10–20 kg"] } },
          },
        ],
        "PATCH /api/v1/me/profile": () => [200, premium],
        "POST /api/v1/program": () => [201, PROGRAM],
      },
      premium,
    );
    await renderRouter("./app", { initialUrl: "/equipment" });
    await fireEvent.press(await screen.findByRole("button", { name: "Dambıl" }));
    await fireEvent.press(screen.getByRole("button", { name: "10–20 kg" }));
    await fireEvent.press(screen.getByRole("button", { name: "Kaydet ve programı yeniden yaz" }));
    await screen.findByText("Ekipmanların kaydedildi, programın yeniden yazıldı.");
    expect(last(calls, "PATCH /api/v1/me/profile")?.body).toEqual({ equipment: { db: "10–20 kg" } });
    expect(last(calls, "POST /api/v1/program")).toBeTruthy();
  });
});

describe("workout", () => {
  it("logs sets with the rest timer, then saves the workout", async () => {
    const calls = backend({
      "POST /api/v1/workouts": () => [201, { log_id: "l1" }],
      "GET /api/v1/workouts/l1": () => [
        200,
        {
          log_id: "l1",
          session_id: "s1",
          duration_min: 40,
          volume_kg: 720,
          sets_done: 2,
          sets_planned: 2,
          sets: [
            { exercise: "back_squat", set_no: 1, reps: 6, load_kg: 60 },
            { exercise: "back_squat", set_no: 2, reps: 6, load_kg: 60 },
          ],
          records: [{ exercise: "back_squat" }],
        },
      ],
    });
    await renderRouter("./app", { initialUrl: "/workout/s1" });
    await screen.findByText("Set 1 / 2 · 6 tekrar · 60 kg");
    // the squat matches the shared pose catalog: figure + phase tabs
    expect(screen.getAllByRole("tab").length).toBeGreaterThan(1);

    await fireEvent.press(screen.getByRole("button", { name: "Artır: Ağırlık (kg)" }));
    expect(screen.getByText("Set 1 / 2 · 6 tekrar · 62,5 kg")).toBeTruthy(); // Turkish decimal comma
    await fireEvent.press(screen.getByRole("button", { name: "Seti tamamla" }));
    await screen.findByText("Dinlenme 1:30");
    await fireEvent.press(screen.getByRole("button", { name: "Dinlenmeyi atla" }));
    await fireEvent.press(screen.getByRole("button", { name: "Seti tamamla" }));
    await act(async () => {
      await fireEvent.press(screen.getAllByRole("button", { name: "Antrenmanı bitir" })[0]!);
    });
    await waitFor(() => expect(screen).toHavePathname("/workout-done/l1"));
    const body = last(calls, "POST /api/v1/workouts")?.body as { session_id: string; sets: unknown[] };
    expect(body.session_id).toBe("s1");
    expect(body.sets).toEqual([
      { exercise: "back_squat", set_no: 1, reps: 6, load_kg: 62.5 },
      { exercise: "back_squat", set_no: 2, reps: 6, load_kg: 62.5 }, // a raised load carries over
    ]);
    await screen.findByText("1 yeni rekor");
  });

  it("sends the effort review and shows the coach's answer", async () => {
    const calls = backend({
      "GET /api/v1/workouts/l1": () => [
        200,
        {
          log_id: "l1",
          session_id: "s1",
          duration_min: 40,
          volume_kg: 720,
          sets_done: 2,
          sets_planned: 2,
          sets: [],
          records: [],
        },
      ],
      "POST /api/v1/workouts/l1/review": () => [
        200,
        { feedback: "Güzel iş.", adjustment: "Gelecek hafta +2,5 kg.", pain_needs_consent: false },
      ],
    });
    await renderRouter("./app", { initialUrl: "/workout-done/l1" });
    await fireEvent.press(await screen.findByRole("button", { name: "7" }));
    await screen.findByText("7 · Zor");
    await fireEvent.press(screen.getByRole("button", { name: "Harika" }));
    await fireEvent.press(screen.getByRole("button", { name: "Gönder" }));
    await screen.findByText("Güzel iş.");
    expect(last(calls, "POST /api/v1/workouts/l1/review")?.body).toEqual({
      rpe: 7,
      mood: "great",
      pain_areas: [],
    });
  });
});
