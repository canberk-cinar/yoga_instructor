import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import type * as Payments from "../../lib/payments";
import { fakeApi, ME } from "../../test/fake-api";
import { renderRoute } from "../../test/render";

const checkout = vi.hoisted(() => ({ urls: [] as string[] }));
vi.mock("../../lib/payments", async (orig) => ({
  ...(await orig<typeof Payments>()),
  goToCheckout: (url: string) => checkout.urls.push(url),
}));

const order = (over: Record<string, unknown> = {}) => ({
  order_id: "o1",
  purpose: "booking",
  description: "Bire bir ders",
  amount: 65000,
  currency: "TRY",
  status: "paid",
  refunded_amount: 0,
  failure: null,
  created_at: "2026-12-11T10:00:00Z",
  paid_at: "2026-12-11T10:01:00Z",
  refunds: [],
  return_to: "/bookings",
  ...over,
});

afterEach(() => {
  vi.restoreAllMocks();
  checkout.urls.length = 0;
});

describe("payments", () => {
  it("the result page reads the outcome from the API", async () => {
    fakeApi({ "GET /api/v1/payments/orders/o1": () => order() });
    renderRoute("/pay/result/o1");
    expect(await screen.findByRole("heading", { name: "Ödeme alındı" })).toBeInTheDocument();
    expect(screen.getByText("Bire bir ders · ₺650")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Devam et" })).toHaveAttribute("href", "/bookings");
  });

  it("a failed payment offers to try again", async () => {
    fakeApi({
      "GET /api/v1/payments/orders/o2": () =>
        order({ order_id: "o2", status: "failed", failure: "x", paid_at: null }),
    });
    renderRoute("/pay/result/o2");
    expect(await screen.findByRole("heading", { name: "Ödeme tamamlanamadı" })).toBeInTheDocument();
    expect(screen.getByRole("alert")).toHaveTextContent("Kartından para çekilmedi");
  });

  it("the test checkout reports success and lands on the result", async () => {
    const sent: unknown[] = [];
    fakeApi({
      "POST /api/v1/payments/fake/tok1/complete": async (req) => (sent.push(await req.json()), order()),
      "GET /api/v1/payments/orders/o1": () => order(),
    });
    renderRoute("/pay/fake/tok1");
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Ödemeyi tamamla" }));
    expect(await screen.findByRole("heading", { name: "Ödeme alındı" })).toBeInTheDocument();
    expect(sent).toEqual([{ success: true }]);
  });

  it("a confirmed unpaid lesson is paid through the hosted checkout", async () => {
    fakeApi({
      "GET /api/v1/bookings": () => [
        {
          booking_id: "b1",
          role: "member",
          other_id: "t1",
          other_name: "Elif Kaya",
          mode: "online",
          gym: null,
          starts_at: "2026-12-20T15:00:00Z",
          minutes: 50,
          price: 650,
          status: "confirmed",
          note: null,
          shared_summary: null,
          canceled_by: null,
          free_cancel: true,
          ended: false,
          can_review: false,
          paid: false,
        },
      ],
      "POST /api/v1/payments/booking/b1": () => ({
        order_id: "o1",
        page_url: "https://pay.test/tok",
        amount: 65000,
      }),
    });
    renderRoute("/bookings");
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Öde · ₺650" }));
    await waitFor(() => expect(checkout.urls).toEqual(["https://pay.test/tok"]));
  });

  it("premium can be bought for a period", async () => {
    fakeApi(
      {
        "GET /api/v1/plans": () => ({
          plans: {
            free: { audience: "member", name: "Ücretsiz", paid: false, price_month: 0, price_year: 0 },
            premium: { audience: "member", name: "Premium", paid: true, price_month: 149, price_year: 1199 },
            standard: { audience: "trainer", name: "Standart", paid: false, price_month: 0, price_year: 0 },
            pro: { audience: "trainer", name: "Pro", paid: true, price_month: 399, price_year: 3790 },
          },
          comparison: { member: [], trainer: [] },
          trial_days: 7,
        }),
        "GET /api/v1/payments/orders": () => [
          order({ purpose: "premium", description: "Forma Premium · yıllık", amount: 119900 }),
        ],
        "POST /api/v1/payments/premium": () => ({
          order_id: "o9",
          page_url: "https://pay.test/p",
          amount: 119900,
        }),
      },
      { me: ME },
    );
    renderRoute("/premium");
    const user = userEvent.setup();
    expect(await screen.findByText("Forma Premium · yıllık", { exact: false })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Yıllık satın al · ₺1.199" }));
    await waitFor(() => expect(checkout.urls).toEqual(["https://pay.test/p"]));
  });
});
