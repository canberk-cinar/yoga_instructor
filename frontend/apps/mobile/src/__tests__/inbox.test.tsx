/**
 * M5 flows through the real router: the bell, notifications (filters, read, follow the link),
 * conversations, sending a message, turning push on and opening a tapped push.
 */
import { act, fireEvent, screen, waitFor } from "@testing-library/react-native";
import Constants from "expo-constants";
import * as Notifications from "expo-notifications";
import { renderRouter } from "expo-router/testing-library";
import * as SecureStore from "expo-secure-store";

import { REFRESH_KEY } from "../lib/api";
import { screenFor } from "../lib/links";
import { type Call, fakeApi, type Handler, makeMe, PAIR } from "../test-api";

const store = SecureStore as unknown as { __reset: () => void };
const CONV = "11111111-2222-3333-4444-555555555555";

const note = (id: string, type: string, title: string, over: object = {}) => ({
  notification_id: id,
  type,
  title,
  body: `${title} açıklaması`,
  link: null,
  action: null,
  read_at: null,
  created_at: new Date().toISOString(),
  ...over,
});
const PERSON = {
  conversation_id: CONV,
  role: "member",
  other_id: "t1",
  other_name: "Elif Kaya",
  last_body: "Yarın görüşürüz",
  last_message_at: new Date().toISOString(),
  unread: true,
};

function backend(extra: Record<string, Handler> = {}) {
  return fakeApi({
    "POST /api/v1/auth/refresh": () => [200, PAIR],
    "GET /api/v1/me": () => [200, makeMe()],
    "GET /api/v1/notifications/unread-count": () => [200, { unread: 2 }],
    "GET /api/v1/conversations/unread-count": () => [200, { unread: 1 }],
    "GET /api/v1/conversations": () => [200, [PERSON]],
    "GET /api/v1/chat/threads": () => [200, []],
    ...extra,
  });
}
const last = (calls: Call[], key: string) =>
  [...calls].reverse().find((c) => `${c.method} ${c.path}` === key);
const press = async (name: string | RegExp) =>
  act(async () => fireEvent.press(screen.getByRole("button", { name })));
const open = async (url: string) => {
  await renderRouter("./app", { initialUrl: url });
};
const project = Constants.expoConfig as { extra?: unknown } | null;

beforeEach(async () => {
  store.__reset();
  jest.clearAllMocks();
  if (project) delete project.extra;
  await SecureStore.setItemAsync(REFRESH_KEY, "r0");
});

describe("Inbox", () => {
  it("counts unread on the bell and opens the notifications", async () => {
    backend({
      "GET /api/v1/notifications": () => [200, []],
      "GET /api/v1/today": () => [
        200,
        { coach: "atlas", has_program: false, streak_days: 0, week_done: 0, week_planned: 0, week: [] },
      ],
    });
    await open("/");
    await screen.findByRole("button", { name: "Bildirimler, 3 okunmamış" });
    await press("Bildirimler, 3 okunmamış");
    await waitFor(() => expect(screen).toHavePathname("/notifications"));
    expect(await screen.findByText("Bu filtrede bildirim yok.")).toBeTruthy();
  });

  it("filters, marks as read and follows the action link", async () => {
    let rows = [
      note("n1", "coach", "Atlas programını yazdı", { link: "/program", action: "Programı aç" }),
      note("n2", "booking", "Randevun onaylandı"),
    ];
    const calls = backend({
      "GET /api/v1/notifications": () => [200, rows],
      "POST /api/v1/notifications/n2/read": () => {
        rows = [rows[0]!, { ...rows[1]!, read_at: new Date().toISOString() as never }];
        return [204];
      },
      "POST /api/v1/notifications/n1/read": () => [204],
      "GET /api/v1/program": () => [404],
    });
    await open("/notifications");
    expect(await screen.findByText("Atlas programını yazdı")).toBeTruthy();
    await press("Randevu");
    expect(screen.queryByText("Atlas programını yazdı")).toBeNull();
    await press("Okundu işaretle");
    await waitFor(() => expect(screen.queryByRole("button", { name: "Okundu işaretle" })).toBeNull());
    await press("Hepsi");
    await press("Programı aç");
    await waitFor(() => expect(screen).toHavePathname("/program"));
    expect(last(calls, "POST /api/v1/notifications/n1/read")).toBeTruthy();
  });

  it("lists conversations, opens one, marks it read and sends a message", async () => {
    const rows = [
      { message_id: "m1", mine: false, body: "Yarın görüşürüz", created_at: PERSON.last_message_at },
    ];
    const calls = backend({
      [`GET /api/v1/conversations/${CONV}/messages`]: () => [200, rows],
      [`POST /api/v1/conversations/${CONV}/read`]: () => [204],
      [`POST /api/v1/conversations/${CONV}/messages`]: () => {
        rows.push({ message_id: "m2", mine: true, body: "Tamam", created_at: new Date().toISOString() });
        return [201, rows[1]];
      },
    });
    await open("/messages");
    await screen.findByText("Elif Kaya");
    await press("Elif Kaya, Yarın görüşürüz, okunmamış");
    await waitFor(() => expect(screen).toHavePathname(`/messages/${CONV}`));
    expect(await screen.findByLabelText(/^Elif Kaya: Yarın görüşürüz/)).toBeTruthy();
    expect(last(calls, `POST /api/v1/conversations/${CONV}/read`)).toBeTruthy();
    await act(async () => fireEvent.changeText(screen.getByLabelText("Mesajın"), "  Tamam "));
    await press("Gönder");
    expect(await screen.findByLabelText(/^Sen: Tamam/)).toBeTruthy();
    expect(last(calls, `POST /api/v1/conversations/${CONV}/messages`)?.body).toEqual({ body: "Tamam" });
  });

  it("turns push on from the card and registers the phone", async () => {
    project!.extra = { eas: { projectId: "p1" } };
    const calls = backend({
      "GET /api/v1/notifications": () => [200, []],
      "POST /api/v1/notifications/devices": () => [204],
    });
    await open("/notifications");
    expect(await screen.findByText("Anlık bildirimler")).toBeTruthy();
    await press("Bildirimleri aç");
    await waitFor(() => expect(screen.queryByText("Anlık bildirimler")).toBeNull());
    expect(last(calls, "POST /api/v1/notifications/devices")?.body).toEqual({
      token: "ExponentPushToken[test]",
      platform: "ios",
    });
  });

  it("offers no push without a project id", async () => {
    backend({ "GET /api/v1/notifications": () => [200, []] });
    await open("/notifications");
    expect(await screen.findByText("Bu filtrede bildirim yok.")).toBeTruthy();
    expect(screen.queryByText("Anlık bildirimler")).toBeNull();
    expect(Notifications.getExpoPushTokenAsync).not.toHaveBeenCalled();
  });

  it("opens the conversation when its push is tapped", async () => {
    project!.extra = { eas: { projectId: "p1" } };
    jest.mocked(Notifications.getLastNotificationResponse).mockReturnValueOnce({
      notification: {
        request: { content: { title: "Yeni mesajın var", data: { link: `/messages/${CONV}` } } },
      },
    } as unknown as Notifications.NotificationResponse);
    backend({
      "GET /api/v1/notifications": () => [200, []],
      [`GET /api/v1/conversations/${CONV}/messages`]: () => [200, []],
      [`POST /api/v1/conversations/${CONV}/read`]: () => [204],
    });
    await open("/notifications");
    await waitFor(() => expect(screen).toHavePathname(`/messages/${CONV}`));
  });

  it("follows only known links", () => {
    expect(screenFor("/program")).toBe("/program");
    expect(screenFor("/settings/privacy")).toBe("/settings/privacy");
    expect(screenFor("/bookings")).toBe("/bookings");
    expect(screenFor("/trainer")).toBe("/open-trainer");
    expect(screenFor("/premium")).toBe("/premium");
    expect(screenFor("/consents/shorts")).toBe("/video-consents");
    expect(screenFor("/trainer/studio?tab=shorts")).toEqual({
      pathname: "/open-trainer",
      params: { to: "shorts" },
    });
    expect(screenFor("https://evil.example")).toBe("/notifications");
    expect(screenFor("/messages/../login")).toBe("/notifications");
    expect(screenFor(undefined)).toBe("/notifications");
  });
});
