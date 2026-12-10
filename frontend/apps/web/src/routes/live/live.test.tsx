import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { fakeApi, json, ME } from "../../test/fake-api";
import { renderRoute } from "../../test/render";

// The LiveKit SDK needs WebRTC: a small stand-in records what the room page does with it.
const lk = vi.hoisted(() => ({
  connected: [] as string[][],
  published: [] as string[],
  mic: [] as boolean[],
}));
vi.mock("livekit-client", () => {
  class Emitter {
    on() {
      return this;
    }
    off() {
      return this;
    }
  }
  class LocalP extends Emitter {
    isLocal = true;
    name = "Deniz Y.";
    identity = "me";
    isMicrophoneEnabled = true;
    isCameraEnabled = true;
    getTrackPublication() {
      return undefined;
    }
    async enableCameraAndMicrophone() {}
    async setMicrophoneEnabled(v: boolean) {
      lk.mic.push(v);
    }
    async setCameraEnabled() {}
    async publishData(data: Uint8Array) {
      lk.published.push(new TextDecoder().decode(data));
    }
  }
  class Room extends Emitter {
    localParticipant = new LocalP();
    remoteParticipants = new Map();
    async connect(url: string, token: string) {
      lk.connected.push([url, token]);
    }
    async disconnect() {}
  }
  return {
    Room,
    RoomEvent: { ParticipantConnected: "pc", ParticipantDisconnected: "pd", DataReceived: "dr" },
    Track: { Source: { Camera: "camera" } },
  };
});

const APPROVED = {
  ...ME,
  trainer: { status: "approved" as const, reason: null, submitted_at: null, published: true },
};
const FUTURE = "2026-12-20T15:00:00Z";
const cls = (over: Record<string, unknown> = {}) => ({
  class_id: "c1",
  trainer_id: "t1",
  trainer_name: "Elif Kaya",
  title: "Pazar Yoga Akışı",
  branch: "yoga",
  level: "all",
  description: "",
  mode: "online",
  gym: null,
  starts_at: FUTURE,
  minutes: 60,
  capacity: 2,
  min_participants: 2,
  price: 250,
  status: "scheduled",
  cancel_reason: null,
  enrolled: 2,
  waitlisted: 0,
  my_status: null,
  room_open: false,
  ...over,
});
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
  branches: [{ slug: "yoga", category: "mind", tr: "Yoga", variants: [] }],
};

afterEach(() => vi.restoreAllMocks());

describe("live classes", () => {
  it("a full class offers the waitlist; joining and leaving update the card", async () => {
    let state: Record<string, unknown> = cls();
    fakeApi({
      "GET /api/v1/catalog": () => CATALOG,
      "GET /api/v1/classes": () => [state],
      "GET /api/v1/classes/mine": () => (state.my_status ? [state] : []),
      "GET /api/v1/bookings": () => [],
      "POST /api/v1/classes/c1/enroll": () => (
        (state = { ...state, my_status: "waitlisted", waitlisted: 1 }),
        { status: "waitlisted", class: state }
      ),
      "POST /api/v1/classes/c1/leave": () => ((state = { ...state, my_status: null, waitlisted: 0 }), state),
    });
    renderRoute("/live");
    const user = userEvent.setup();
    expect(await screen.findByText("2/2 kişi · En az 2 kişiyle yapılır")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Bekleme listesine gir" }));
    expect((await screen.findAllByText("Bekleme listesindesin")).length).toBeGreaterThan(0);
    await user.click(screen.getByRole("button", { name: "Ayrıl" }));
    expect(await screen.findByRole("button", { name: "Bekleme listesine gir" })).toBeInTheDocument();
  });

  it("an open room shows the enter button in my classes", async () => {
    fakeApi({
      "GET /api/v1/catalog": () => CATALOG,
      "GET /api/v1/classes": () => [],
      "GET /api/v1/classes/mine": () => [cls({ my_status: "enrolled", room_open: true })],
      "GET /api/v1/bookings": () => [],
    });
    renderRoute("/live");
    expect(await screen.findByRole("link", { name: "Odaya gir" })).toHaveAttribute("href", "/room/class/c1");
  });

  it("a trainer opens a class and reminds the participants", async () => {
    let created: Record<string, unknown> | null = null;
    let classes: ReturnType<typeof cls>[] = [];
    let reminded = 0;
    fakeApi(
      {
        "GET /api/v1/catalog": () => CATALOG,
        "GET /api/v1/trainer/profile": () => ({
          user_id: "t1",
          display_name: "Elif Kaya",
          headline: "",
          bio: "",
          branches: ["yoga"],
          experience_years: 6,
          place: "online",
          city: null,
          has_photo: false,
          published: true,
          certificates: [],
          price_online: 500,
          price_in_person: null,
          rating_avg: null,
          rating_count: 0,
          lessons: 0,
          gyms: [],
        }),
        "GET /api/v1/trainer/classes": () => classes,
        "POST /api/v1/trainer/classes": async (req) => {
          created = (await req.json()) as Record<string, unknown>;
          classes = [cls({ enrolled: 1 })];
          return classes[0];
        },
        "GET /api/v1/classes/c1": () => ({
          ...cls({ enrolled: 1 }),
          participants: [{ member_id: "m1", name: "Deniz Y.", status: "enrolled", attended: false }],
        }),
        "POST /api/v1/trainer/classes/c1/remind": () => ((reminded += 1), cls()),
      },
      { me: APPROVED },
    );
    renderRoute("/trainer/groups");
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText("Ders adı"), "Pazar Yoga Akışı");
    await user.selectOptions(screen.getByLabelText("Alan"), "yoga");
    await user.type(screen.getByLabelText("Tarih ve saat"), "2026-12-20T18:00");
    await user.click(screen.getByRole("button", { name: "Dersi aç" }));
    await waitFor(() =>
      expect(created).toMatchObject({
        title: "Pazar Yoga Akışı",
        branch: "yoga",
        mode: "online",
        capacity: 8,
        min_participants: 3,
      }),
    );
    await user.click(await screen.findByRole("button", { name: "Hatırlat" }));
    await waitFor(() => expect(reminded).toBe(1));
    expect(screen.getByText("Katılımcılar (1)")).toBeInTheDocument();
  });
});

describe("room", () => {
  it("connects with the issued token, toggles the mic and sends chat over the data channel", async () => {
    lk.connected.length = 0;
    lk.published.length = 0;
    fakeApi({
      "POST /api/v1/rooms/class/c1/token": () => ({
        url: "wss://lk.test",
        token: "tok",
        room: "class-c1",
        identity: "me",
        expires_at: FUTURE,
        title: "Pazar Yoga Akışı",
        other_name: "Elif Kaya",
        note: "Mat getir.",
      }),
    });
    renderRoute("/room/class/c1");
    const user = userEvent.setup();
    expect(await screen.findByRole("heading", { name: "Canlı ders · Elif Kaya" })).toBeInTheDocument();
    expect(lk.connected).toEqual([["wss://lk.test", "tok"]]);
    expect(screen.getByText("Mat getir.")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Mikrofon açık" }));
    expect(await screen.findByRole("button", { name: "Mikrofon kapalı" })).toBeInTheDocument();
    await user.click(screen.getByRole("tab", { name: "Sohbet" }));
    await user.type(screen.getByRole("textbox", { name: "Odaya mesaj yaz" }), "Merhaba hocam");
    await user.click(screen.getByRole("button", { name: "Gönder" }));
    expect(lk.published).toEqual(["Merhaba hocam"]);
    expect(screen.getByText("Merhaba hocam")).toBeInTheDocument();
  });

  it("explains a closed room", async () => {
    fakeApi({
      "POST /api/v1/rooms/booking/b1/token": () =>
        json({ detail: "The room opens 15 minutes before the lesson" }, 409),
    });
    renderRoute("/room/booking/b1");
    expect(await screen.findByRole("alert")).toHaveTextContent("Oda dersten 15 dakika önce açılır.");
  });
});
