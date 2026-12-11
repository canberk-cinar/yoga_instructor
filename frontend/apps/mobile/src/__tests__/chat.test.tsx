/**
 * M2 flows through the real router: chat (send, reply styles, feedback, limit, outage, stored thread),
 * coach picking, and editing the program by chat (locked on Free, swap on Premium).
 */
import { fireEvent, screen, waitFor } from "@testing-library/react-native";
import * as SecureStore from "expo-secure-store";
import { renderRouter } from "expo-router/testing-library";

import { REFRESH_KEY } from "../lib/api";
import { type Call, fakeApi, type Handler, makeMe, PAIR } from "../test-api";

const store = SecureStore as unknown as { __reset: () => void };

const COACHES = [
  {
    slug: "atlas",
    name: "Atlas",
    focus: { tr: "kuvvet" },
    description: { tr: "Net ve veri odaklı." },
    ready: true,
  },
  {
    slug: "lina",
    name: "Lina",
    focus: { tr: "yoga" },
    description: { tr: "Sakin ve destekleyici." },
    ready: true,
  },
];
const quota = (used: number, limit = 10) => ({
  used,
  limit,
  remaining: limit - used,
  resets_at: "2026-12-12T00:00:00Z",
});
const reply = (over: Record<string, unknown> = {}) => ({
  reply: "Haftada **10–20 set** yeterli [1].",
  reply_kind: "answer",
  turn_id: "turn-1",
  thread_id: "th-1",
  removed_claims: [],
  ...over,
});

function backend(extra: Record<string, Handler> = {}, me = makeMe()) {
  const profile = { ...me.profile, coach: "atlas" };
  return fakeApi({
    "POST /api/v1/auth/refresh": () => [200, PAIR],
    "GET /api/v1/me": () => [200, { ...me, profile }],
    "GET /api/v1/coaches": () => [200, COACHES],
    "GET /api/v1/me/quota": () => [200, quota(3)],
    "GET /api/v1/chat/threads": () => [200, []],
    ...extra,
  });
}

const last = (calls: Call[], key: string) =>
  [...calls].reverse().find((c) => `${c.method} ${c.path}` === key);

beforeEach(async () => {
  store.__reset();
  await SecureStore.setItemAsync(REFRESH_KEY, "stored");
});

describe("chat", () => {
  it("sends to the chosen coach, shows the reply and takes feedback", async () => {
    const calls = backend({
      "POST /api/v1/chat": () => [200, reply()],
      "POST /api/v1/feedback": () => [201, { advice: null }],
    });
    await renderRouter("./app", { initialUrl: "/coach" });
    await screen.findByText("AI koç · kuvvet");
    // empty chat: the coach's intro and suggested questions
    expect(screen.getByText("Net ve veri odaklı.")).toBeTruthy();
    await fireEvent.press(screen.getByRole("button", { name: "Haftada kaç set yapmalıyım?" }));
    await screen.findByText(/10–20 set/);
    expect(last(calls, "POST /api/v1/chat")?.body).toEqual({
      message: "Haftada kaç set yapmalıyım?",
      coach: "atlas",
    });
    expect(screen.getByLabelText("Sen: Haftada kaç set yapmalıyım?")).toBeTruthy();
    expect(screen).toHavePathname("/coach");

    await fireEvent.press(screen.getByRole("button", { name: "Faydalı" }));
    await screen.findByText("Geri bildirimin için teşekkürler.");
    expect(last(calls, "POST /api/v1/feedback")?.body).toMatchObject({ turn_id: "turn-1", kind: "up" });

    // the next message continues the same thread
    await fireEvent.changeText(screen.getByLabelText("Atlas'a mesaj yaz"), "Peki ya dinlenme?");
    await fireEvent.press(screen.getByRole("button", { name: "Gönder" }));
    await waitFor(() => expect(last(calls, "POST /api/v1/chat")?.body).toMatchObject({ thread_id: "th-1" }));
  });

  it("shows an emergency reply as an alert, without feedback", async () => {
    backend({
      "POST /api/v1/chat": () => [
        200,
        reply({ reply: "Hemen 112'yi ara.", reply_kind: "emergency", turn_id: "t2" }),
      ],
    });
    await renderRouter("./app", { initialUrl: "/coach" });
    await fireEvent.changeText(await screen.findByLabelText("Atlas'a mesaj yaz"), "göğsüm ağrıyor");
    await fireEvent.press(screen.getByRole("button", { name: "Gönder" }));
    await screen.findByText("Hemen 112'yi ara.");
    expect(screen.getByRole("alert")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Faydalı" })).toBeNull();
  });

  it("locks the input when the daily limit is used up (MobileChatLimit)", async () => {
    backend({ "GET /api/v1/me/quota": () => [200, quota(10)] });
    await renderRouter("./app", { initialUrl: "/coach" });
    await screen.findByText("Günlük AI mesaj hakkın doldu");
    // The reset time is shown in the phone's time zone (CI runs in UTC, phones in Istanbul).
    const reset = new Date("2026-12-12T00:00:00Z").toLocaleTimeString("tr-TR", {
      hour: "2-digit",
      minute: "2-digit",
    });
    expect(screen.getByText(`Bugün 10 / 10 mesaj · ${reset} itibarıyla yenilenir`)).toBeTruthy();
    expect(screen.getByLabelText("Atlas'a mesaj yaz").props.editable).toBe(false);
    expect(screen.getByRole("button", { name: "Gönder" }).props.accessibilityState).toMatchObject({
      disabled: true,
    });
    expect(screen.getByRole("button", { name: "Premium'a bak" })).toBeTruthy();
  });

  it("keeps the draft and says so when the service is down", async () => {
    backend({ "POST /api/v1/chat": () => [503, { detail: "LLM unavailable" }] });
    await renderRouter("./app", { initialUrl: "/coach" });
    await fireEvent.changeText(await screen.findByLabelText("Atlas'a mesaj yaz"), "merhaba");
    await fireEvent.press(screen.getByRole("button", { name: "Gönder" }));
    await screen.findByText("AI koç şu an kapalı");
    expect(screen.getByLabelText("Atlas'a mesaj yaz").props.value).toBe("merhaba");
  });

  it("opens a stored thread with masked user lines", async () => {
    backend({
      "GET /api/v1/chat/threads/th-9/messages": () => [
        200,
        [
          { role: "user", content: "", redacted: true },
          { role: "assistant", content: "Isınmayla başla." },
        ],
      ],
    });
    await renderRouter("./app", { initialUrl: "/coach?thread=th-9" });
    await screen.findByText("Isınmayla başla.");
    expect(screen.getByText("Bu mesaj güvenlik için saklanmadı.")).toBeTruthy();
  });
});

describe("coaches", () => {
  it("saves the picked coach and starts the talk", async () => {
    const calls = backend({
      "PATCH /api/v1/me/profile": () => [
        200,
        { ...makeMe(), profile: { ...makeMe().profile, coach: "lina" } },
      ],
    });
    await renderRouter("./app", { initialUrl: "/coaches" });
    await screen.findByText("Atlas ile ilk görüşme");
    const pickButtons = screen.getAllByRole("button", { name: "Bu koçu seç" });
    await fireEvent.press(pickButtons[0]!);
    await screen.findByText("Lina ile ilk görüşme");
    expect(last(calls, "PATCH /api/v1/me/profile")?.body).toEqual({ coach: "lina" });
    await fireEvent.press(screen.getByRole("button", { name: "Görüşmeyi başlat" }));
    await waitFor(() => expect(screen).toHavePathname("/coach"));
  });
});

describe("program chat", () => {
  const PROGRAM = {
    coach: "atlas",
    sessions: [
      {
        session_id: "s1",
        scheduled_on: "2099-01-05",
        done: false,
        title: "Alt vücut",
        items: [{ index: 0, name: "Squat" }],
      },
    ],
  };

  it("is locked on the Free plan", async () => {
    backend();
    await renderRouter("./app", { initialUrl: "/program-chat" });
    await screen.findByText("Premium'da açık");
    expect(screen.getByRole("button", { name: "7 gün ücretsiz dene" })).toBeTruthy();
  });

  it("offers alternatives and swaps a move on Premium", async () => {
    const premium = { ...makeMe(), plan: { ...makeMe().plan, features: ["program_chat"] } };
    const calls = backend(
      {
        "GET /api/v1/program": () => [200, PROGRAM],
        "GET /api/v1/program/sessions/s1/alternatives": () => [
          200,
          [{ exercise: "goblet_squat", name: "Goblet squat", cues: ["Göğüs dik"] }],
        ],
        "POST /api/v1/program/sessions/s1/swap": () => [200, {}],
      },
      premium,
    );
    await renderRouter("./app", { initialUrl: "/program-chat" });
    await fireEvent.press(await screen.findByRole("button", { name: "Squat yerine ne koyabilirim?" }));
    await screen.findByText("Goblet squat");
    await fireEvent.press(screen.getByRole("button", { name: "Bunu koy" }));
    await screen.findByText("Squat yerine Goblet squat koydum. Set ve tekrar aynı kaldı.");
    expect(last(calls, "POST /api/v1/program/sessions/s1/swap")?.body).toEqual({
      index: 0,
      exercise: "goblet_squat",
    });
  });
});
