/** M8 flows through the real router: the free trial, a store subscription and the payout account. */
import { act, fireEvent, screen, waitFor } from "@testing-library/react-native";
import { renderRouter } from "expo-router/testing-library";
import * as SecureStore from "expo-secure-store";

import { MODE_KEY } from "../lib/auth";
import { REFRESH_KEY } from "../lib/api";
import { type Call, fakeApi, type Handler, makeMe, PAIR } from "../test-api";

const store = SecureStore as unknown as { __reset: () => void };

const PLANS = {
  plans: {
    free: { name: "Ücretsiz", price_month: 0, price_year: 0 },
    premium: { name: "Premium", price_month: 149, price_year: 1199 },
  },
  comparison: { member: [{ label: "Programı sohbetle düzenleme", feature: "program_chat" }], trainer: [] },
};
const status = (over: object = {}) => ({
  audience: "member",
  plan: "free",
  name: "Ücretsiz",
  paid: false,
  status: "free",
  access_until: null,
  features: [],
  ai_daily: 10,
  trial_available: true,
  store: false,
  ...over,
});
const PREMIUM = { plan: "premium", name: "Premium", paid: true, access_until: "2027-01-20T10:00:00Z" };

function backend(extra: Record<string, Handler> = {}, trainer = "none") {
  return fakeApi({
    "POST /api/v1/auth/refresh": () => [200, PAIR],
    "GET /api/v1/me": () => [200, makeMe({ trainer })],
    "GET /api/v1/notifications/unread-count": () => [200, { unread: 0 }],
    "GET /api/v1/conversations/unread-count": () => [200, { unread: 0 }],
    "GET /api/v1/plans": () => [200, PLANS],
    "GET /api/v1/subscription": () => [200, status()],
    "GET /api/v1/payments/orders": () => [200, []],
    "GET /api/v1/bookings": () => [200, []],
    "GET /api/v1/trainer/earnings": () => [
      200,
      { account: null, commission_pct: 15, pending: 55250, released: 0, month_net: 55250, items: [] },
    ],
    ...extra,
  });
}
const last = (calls: Call[], key: string) =>
  [...calls].reverse().find((c) => `${c.method} ${c.path}` === key);
const press = async (name: string | RegExp, role: "button" | "checkbox" = "button") =>
  act(async () => fireEvent.press(screen.getByRole(role, { name })));
const type = async (label: string, value: string) =>
  act(async () => fireEvent.changeText(screen.getByLabelText(label), value));

beforeEach(async () => {
  store.__reset();
  jest.clearAllMocks();
  await SecureStore.setItemAsync(REFRESH_KEY, "r0");
});

describe("Plans", () => {
  it("starts the free trial and offers no purchase", async () => {
    let now = status();
    const calls = backend({
      "GET /api/v1/subscription": () => [200, now],
      "POST /api/v1/subscription/trial": () => {
        now = status({ ...PREMIUM, status: "trialing", trial_available: false });
        return [201, now];
      },
    });
    await renderRouter("./app", { initialUrl: "/premium" });
    await screen.findByText("Telefondan satın alma henüz açık değil.");
    expect(screen.queryByRole("button", { name: /Satın al/i })).toBeNull();
    await press(/Deneme koşullarını okudum/, "checkbox");
    await press("7 gün ücretsiz dene");
    await screen.findByText("Premium açık");
    expect(screen.getByRole("button", { name: "Denemeyi iptal et" })).toBeTruthy();
    expect(last(calls, "POST /api/v1/subscription/trial")?.body).toEqual({ plan: "premium", period: "year" });
  });

  it("leaves a store subscription to the store", async () => {
    backend({
      "GET /api/v1/subscription": () => [
        200,
        status({ ...PREMIUM, status: "active", trial_available: false, store: true }),
      ],
    });
    await renderRouter("./app", { initialUrl: "/premium" });
    await screen.findByText(/uygulama mağazası üzerinden yenilenir/);
    expect(screen.queryByRole("button", { name: "Denemeyi iptal et" })).toBeNull();
  });
});

describe("Earnings", () => {
  it("shows what is waiting and saves a payout account", async () => {
    await SecureStore.setItemAsync(MODE_KEY, "trainer");
    const calls = backend({ "PUT /api/v1/trainer/payout-account": () => [200, {}] }, "approved");
    await renderRouter("./app", { initialUrl: "/earnings" });
    await waitFor(() => expect(screen.getAllByText("₺552,50").length).toBe(2));
    await type("Ad soyad ya da şirket unvanı", "Elif Kaya");
    await type("IBAN", "tr33 0006 1005 1978 6457 8413 26");
    await type("T.C. kimlik no", "10000000146");
    await type("Adres", "Moda Cad. 1");
    await type("Şehir", "İstanbul");
    await press(/Pazaryeri koşullarını/, "checkbox");
    await press("Kaydet");
    await waitFor(() =>
      expect(last(calls, "PUT /api/v1/trainer/payout-account")?.body).toMatchObject({
        iban: "TR330006100519786457841326",
        identity_number: "10000000146",
        tax_office: null,
      }),
    );
  });
});
