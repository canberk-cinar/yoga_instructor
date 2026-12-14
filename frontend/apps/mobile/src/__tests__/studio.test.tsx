/** M9a flows through the real router: the lesson library, the assistant and the animation studio. */
import { MOVES } from "@forma/shared/poses";
import { act, fireEvent, screen, waitFor } from "@testing-library/react-native";
import { renderRouter } from "expo-router/testing-library";
import * as SecureStore from "expo-secure-store";
import * as Speech from "expo-speech";

import { MODE_KEY } from "../lib/auth";
import { REFRESH_KEY } from "../lib/api";
import { type Call, fakeApi, type Handler, makeMe, PAIR } from "../test-api";

const store = SecureStore as unknown as { __reset: () => void };

const lesson = (over: object = {}) => ({
  lesson_id: "lib1",
  status: "approved",
  owned: false,
  library: true,
  branch: "yoga",
  variant: null,
  level: "beginner",
  minutes: 45,
  place: "both",
  title: "Sabah akışı",
  blurb: "Güne yumuşak başlangıç.",
  blocks: [
    { name: "Isınma", minutes: 10, moves: [{ name: "Kedi inek", dose: "8 nefes" }] },
    { name: "Ana bölüm", minutes: 30, moves: [{ name: "Savaşçı", dose: "5 nefes" }] },
  ],
  notice: true,
  based_on: null,
  ...over,
});
const MINE = lesson({
  lesson_id: "own1",
  library: false,
  owned: true,
  status: "private",
  title: "Kendi dersim",
});

function backend(extra: Record<string, Handler> = {}) {
  return fakeApi({
    "POST /api/v1/auth/refresh": () => [200, PAIR],
    "GET /api/v1/me": () => [200, makeMe({ trainer: "approved" })],
    "GET /api/v1/notifications/unread-count": () => [200, { unread: 0 }],
    "GET /api/v1/conversations/unread-count": () => [200, { unread: 0 }],
    "GET /api/v1/catalog": () => [200, { branches: [{ slug: "yoga", tr: "Yoga", en: "Yoga" }] }],
    "GET /api/v1/lessons/library": () => [200, { total: 1, counts: { yoga: 1 }, items: [lesson()] }],
    "GET /api/v1/lessons/lib1": () => [200, lesson()],
    "POST /api/v1/lessons/lib1/copy": () => [201, MINE],
    "GET /api/v1/lessons/own1": () => [200, MINE],
    "GET /api/v1/trainer/lessons": () => [200, [MINE]],
    "PATCH /api/v1/trainer/lessons/own1": (body) => [200, { ...MINE, ...(body as object) }],
    "GET /api/v1/trainer/animations": () => [200, []],
    ...extra,
  });
}
const last = (calls: Call[], key: string) =>
  [...calls].reverse().find((c) => `${c.method} ${c.path}` === key);
const press = async (name: string | RegExp, role: "button" | "checkbox" = "button") =>
  act(async () => fireEvent.press(screen.getByRole(role, { name })));
const type = async (label: string, value: string) =>
  act(async () => fireEvent.changeText(screen.getByLabelText(label), value));
const open = async (initialUrl: string) => {
  await SecureStore.setItemAsync(REFRESH_KEY, "r0");
  await SecureStore.setItemAsync(MODE_KEY, "trainer");
  await renderRouter("./app", { initialUrl });
};

beforeEach(() => {
  store.__reset();
  jest.clearAllMocks();
});

test("a library lesson is converted and the copy edited", async () => {
  const calls = backend();
  await open("/lessons");
  await waitFor(() => screen.getByText("Sabah akışı"));
  screen.getByText("1 spor dalı · 1 hazır ders");
  await press("Planı gör: Sabah akışı");
  await waitFor(() => screen.getByText("Genel içeriktir, tıbbi tavsiye değildir."));
  await press("Derse dönüştür");
  await waitFor(() => screen.getByRole("button", { name: "Düzenle" }));
  expect(last(calls, "POST /api/v1/lessons/lib1/copy")).toBeTruthy();

  await press("Düzenle");
  await type("Ders adı", "Akşam akışı");
  await press("Kaldır: Kedi inek");
  await type("Hareket (Isınma)", "Çocuk pozu");
  await type("Doz (Isınma)", "1 dk");
  await press("Hareket ekle: Isınma");
  await press("Kaydet");
  await waitFor(() => screen.getByText("Kaydedildi"));
  expect(last(calls, "PATCH /api/v1/trainer/lessons/own1")!.body).toEqual({
    title: "Akşam akışı",
    blocks: [{ name: "Isınma", minutes: 10, moves: [{ name: "Çocuk pozu", dose: "1 dk" }] }, MINE.blocks[1]],
  });
});

test("the assistant shows coverage and adds a suggested move to a lesson", async () => {
  const calls = backend({
    "POST /api/v1/trainer/assistant": () => [
      200,
      {
        text: "Denge çalışması az.",
        intent: "analyze",
        coverage: { Denge: 20 },
        suggestions: [{ area: "Denge", name: "Ağaç pozu", dose: "30 sn" }],
        chips: ["Yeni ders planı yaz"],
        plan: null,
        lessons_seen: 1,
      },
    ],
  });
  await open("/assistant");
  await waitFor(() => screen.getByRole("button", { name: "Derslerimi analiz et" }));
  await press("Derslerimi analiz et");
  await waitFor(() => screen.getByText("Denge çalışması az."));
  screen.getByLabelText("Denge: %20");
  expect(screen.getByRole("button", { name: "Derse ekle: Ağaç pozu" })).toBeDisabled();
  await press("Kendi dersim");
  await press("Derse ekle: Ağaç pozu");
  await waitFor(() => screen.getByText("Eklendi: Ağaç pozu"));
  const body = last(calls, "PATCH /api/v1/trainer/lessons/own1")!.body as { blocks: typeof MINE.blocks };
  expect(body.blocks[1]!.moves.at(-1)).toEqual({ name: "Ağaç pozu", dose: "30 sn" });
});

test("a move is described, narrated and saved to a lesson", async () => {
  const calls = backend({
    "POST /api/v1/trainer/animations": (body) => [201, { animation_id: "a1", ...(body as object) }],
  });
  const squat = MOVES.find((m) => m.key === "squat")!;
  await open("/animations");
  await waitFor(() => screen.getByLabelText("Hareketi anlat"));
  await type("Hareketi anlat", `${squat.name} göster, yavaşlat`);
  await press("Gönder");
  screen.getByText(`${squat.name} hazır. Önizlemeden izleyebilirsin.`);
  await press("Sesli anlatım", "checkbox");
  await press("Duraklat");
  await press("Oynat");
  await waitFor(() => expect(Speech.speak).toHaveBeenCalledWith(squat.steps[0], { language: "tr-TR" }));
  await press("Kendi dersim");
  await press("Animasyonu kaydet");
  await waitFor(() => screen.getByText("Animasyon kaydedildi"));
  expect(last(calls, "POST /api/v1/trainer/animations")!.body).toEqual({
    move: "squat",
    title: squat.name,
    speed: "slow",
    style: "line",
    mirror: false,
    narration: true,
    lesson_id: "own1",
  });
});
