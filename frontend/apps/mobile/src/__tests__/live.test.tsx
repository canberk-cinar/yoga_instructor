/**
 * M7 flows through the real router: joining a class, the live room (LiveKit stood in) and opening a
 * group class as a trainer.
 */
import { act, fireEvent, screen, waitFor } from "@testing-library/react-native";
import { renderRouter } from "expo-router/testing-library";
import * as SecureStore from "expo-secure-store";

import { MODE_KEY } from "../lib/auth";
import { REFRESH_KEY } from "../lib/api";
import { type Call, fakeApi, type Handler, makeMe, PAIR } from "../test-api";

const mockRoom = { sent: [] as string[], disconnected: false, listeners: {} as Record<string, () => void> };

// LiveKit is native: a room with one other participant, camera off on both sides.
jest.mock("@livekit/react-native", () => ({
  registerGlobals: jest.fn(),
  AudioSession: { startAudioSession: jest.fn(async () => {}), stopAudioSession: jest.fn(async () => {}) },
  VideoTrack: () => null,
}));
jest.mock("livekit-client", () => {
  const participant = (name: string, isLocal: boolean) => ({
    identity: name,
    name,
    isLocal,
    isMicrophoneEnabled: true,
    isCameraEnabled: false,
    getTrackPublication: () => undefined,
    async setMicrophoneEnabled(on: boolean) {
      this.isMicrophoneEnabled = on;
    },
    async setCameraEnabled() {},
    async enableCameraAndMicrophone() {},
    async publishData(data: Uint8Array) {
      mockRoom.sent.push(new TextDecoder().decode(data));
    },
  });
  return {
    Track: { Source: { Camera: "camera" } },
    RoomEvent: new Proxy({}, { get: (_t, key) => key }),
    Room: class {
      localParticipant = participant("Deniz", true);
      remoteParticipants = new Map([["t", participant("Elif Kaya", false)]]);
      on(event: string, fn: () => void) {
        mockRoom.listeners[event] = fn;
      }
      async connect() {}
      async disconnect() {
        mockRoom.disconnected = true;
      }
    },
  };
});
jest.mock("expo-keep-awake", () => ({ useKeepAwake: () => {} }));

const store = SecureStore as unknown as { __reset: () => void };
const CID = "dddddddd-2222-3333-4444-555555555555";
const klass = (over: object = {}) => ({
  class_id: CID,
  trainer_id: "t1",
  trainer_name: "Elif Kaya",
  title: "Sabah yogası",
  branch: "yoga",
  level: "all",
  description: "",
  mode: "online",
  gym: null,
  starts_at: "2027-01-05T06:00:00Z",
  minutes: 60,
  capacity: 8,
  min_participants: 3,
  price: 250,
  status: "scheduled",
  cancel_reason: null,
  enrolled: 2,
  waitlisted: 0,
  my_status: null,
  my_paid: false,
  lesson_id: null,
  room_open: false,
  ...over,
});

function backend(extra: Record<string, Handler> = {}, trainer = "none") {
  return fakeApi({
    "POST /api/v1/auth/refresh": () => [200, PAIR],
    "GET /api/v1/me": () => [200, makeMe({ trainer })],
    "GET /api/v1/catalog": () => [200, { branches: [{ slug: "yoga", tr: "Yoga", variants: [] }] }],
    "GET /api/v1/notifications/unread-count": () => [200, { unread: 0 }],
    "GET /api/v1/conversations/unread-count": () => [200, { unread: 0 }],
    "GET /api/v1/classes": () => [200, [klass()]],
    "GET /api/v1/classes/mine": () => [200, []],
    "GET /api/v1/bookings": () => [200, []],
    "GET /api/v1/trainer/classes": () => [200, []],
    "GET /api/v1/trainer/lessons": () => [200, []],
    "GET /api/v1/trainer/profile": () => [200, { gyms: [] }],
    ...extra,
  });
}
const last = (calls: Call[], key: string) =>
  [...calls].reverse().find((c) => `${c.method} ${c.path}` === key);
const press = async (name: string | RegExp, role: "button" | "radio" = "button") =>
  act(async () => fireEvent.press(screen.getByRole(role, { name })));
const type = async (label: string, value: string) =>
  act(async () => fireEvent.changeText(screen.getByLabelText(label), value));

beforeEach(async () => {
  store.__reset();
  jest.clearAllMocks();
  mockRoom.sent = [];
  mockRoom.disconnected = false;
  await SecureStore.setItemAsync(REFRESH_KEY, "r0");
});

describe("Live classes", () => {
  it("joins a class from the catalog", async () => {
    let status: string | null = null;
    const calls = backend({
      "GET /api/v1/classes": () => [200, [klass({ my_status: status })]],
      [`POST /api/v1/classes/${CID}/enroll`]: () => {
        status = "enrolled";
        return [200, { status, class: klass({ my_status: status }) }];
      },
    });
    await renderRouter("./app", { initialUrl: "/live" });
    await screen.findByText("Sabah yogası");
    await press("Kaydol");
    await screen.findByText("Kayıtlısın");
    expect(screen.getByRole("button", { name: /250.*öde|öde.*250/i })).toBeTruthy();
    expect(last(calls, `POST /api/v1/classes/${CID}/enroll`)).toBeTruthy();
  });

  it("enters the room, mutes, chats and leaves", async () => {
    backend({
      "GET /api/v1/classes/mine": () => [200, [klass({ my_status: "enrolled", room_open: true })]],
      [`POST /api/v1/rooms/class/${CID}/token`]: () => [
        200,
        { url: "wss://x", token: "t", title: "Sabah yogası", other_name: "Elif Kaya", note: "Isınma" },
      ],
    });
    await renderRouter("./app", { initialUrl: "/live" });
    await screen.findByRole("button", { name: "Odaya gir" });
    await press("Odaya gir");
    await screen.findByText("Isınma");
    await press("Mikrofon açık");
    expect(screen.getByRole("button", { name: "Mikrofon kapalı" })).toBeTruthy();
    await press("Sohbet", "radio");
    await type("Odaya mesaj yaz", "Merhaba");
    await press("Gönder");
    expect(mockRoom.sent).toEqual(["Merhaba"]);
    await press("Dersten ayrıl");
    await waitFor(() => expect(screen).toHavePathname("/live"));
    expect(mockRoom.disconnected).toBe(true);
  });

  it("says when rooms are closed", async () => {
    backend({ [`POST /api/v1/rooms/booking/b1/token`]: () => [503, { detail: "off" }] });
    await renderRouter("./app", { initialUrl: "/room/booking/b1" });
    expect(await screen.findByText("Canlı ders odaları şu an kapalı.")).toBeTruthy();
  });

  it("opens a group class at Istanbul time", async () => {
    await SecureStore.setItemAsync(MODE_KEY, "trainer");
    const calls = backend({ "POST /api/v1/trainer/classes": () => [201, klass()] }, "approved");
    await renderRouter("./app", { initialUrl: "/trainer-classes" });
    await screen.findByLabelText("Ders adı");
    await type("Ders adı", "Akşam akışı");
    await press("Yoga");
    await press("18:30");
    await press("Dersi aç");
    await screen.findByText("Ders açıldı");
    const body = last(calls, "POST /api/v1/trainer/classes")?.body as Record<string, unknown>;
    expect(body).toMatchObject({ title: "Akşam akışı", branch: "yoga", price: 250, gym_id: null });
    expect(body.starts_at).toMatch(/T15:30:00\.000Z$/);
  });
});
