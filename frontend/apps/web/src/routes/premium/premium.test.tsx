import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { fakeApi, ME, PREMIUM_PLAN } from "../../test/fake-api";
import { renderRoute } from "../../test/render";

const PLANS = {
  plans: {
    free: { audience: "member", name: "Ücretsiz", paid: false, price_month: 0, price_year: 0 },
    premium: { audience: "member", name: "Premium", paid: true, price_month: 149, price_year: 1199 },
    standard: {
      audience: "trainer",
      name: "Standart",
      paid: false,
      price_month: 0,
      price_year: 0,
      commission_pct: 15,
    },
    pro: {
      audience: "trainer",
      name: "Pro",
      paid: true,
      price_month: 399,
      price_year: 3790,
      commission_pct: 8,
    },
  },
  comparison: {
    member: [
      { label: "AI koç sohbeti", feature: null, free_note: "günde 10 mesaj", paid_note: "günde 100 mesaj" },
      { label: "Programı sohbetle düzenleme", feature: "program_chat" },
    ],
    trainer: [{ label: "Shorts stüdyosu (AI kırpma)", feature: "shorts" }],
  },
  trial_days: 7,
};

afterEach(() => vi.restoreAllMocks());

describe("premium", () => {
  it("compares plans by period and starts a trial after the terms are ticked", async () => {
    let me = ME;
    const trials: unknown[] = [];
    fakeApi({
      "GET /api/v1/plans": () => PLANS,
      "GET /api/v1/me": () => me,
      "POST /api/v1/subscription/trial": async (req) => {
        trials.push(await req.json());
        me = { ...ME, plan: PREMIUM_PLAN };
        return PREMIUM_PLAN;
      },
    });
    renderRoute("/premium");
    const user = userEvent.setup();
    expect(await screen.findByText("₺100", { exact: false })).toBeInTheDocument(); // 1199 / 12, yearly by default
    expect(screen.getByText("₺1.199 yıllık faturalanır")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Aylık" }));
    expect(screen.getByRole("button", { name: "Aylık satın al · ₺149" })).toBeInTheDocument();
    expect(screen.getByText("AI koç sohbeti · günde 100 mesaj")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "7 gün ücretsiz dene" }));
    const start = screen.getByRole("button", { name: "Denemeyi başlat" });
    expect(start).toBeDisabled();
    await user.click(screen.getByRole("checkbox", { name: /Deneme koşullarını/ }));
    await user.click(start);
    expect(await screen.findByRole("heading", { name: "Premium açık" })).toBeInTheDocument();
    expect(screen.getByText("Programı sohbetle düzenleme", { selector: "li" })).toBeInTheDocument();
    expect(trials).toEqual([{ plan: "premium", period: "month" }]);
  });

  it("trainer plans are shown but cannot be started yet", async () => {
    fakeApi({ "GET /api/v1/plans": () => PLANS });
    renderRoute("/premium");
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Hocalar için" }));
    expect(screen.getByRole("button", { name: "Hoca planları eğitmen moduyla açılacak" })).toBeDisabled();
    expect(screen.getByText(/%8 komisyon/)).toBeInTheDocument();
  });

  it("an active trial can be canceled", async () => {
    let me = { ...ME, plan: PREMIUM_PLAN };
    fakeApi({
      "GET /api/v1/plans": () => PLANS,
      "GET /api/v1/me": () => me,
      "POST /api/v1/subscription/cancel": () => {
        me = { ...ME, plan: { ...PREMIUM_PLAN, status: "canceled" } };
        return me.plan;
      },
    });
    renderRoute("/premium");
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Denemeyi iptal et" }));
    await waitFor(() => expect(screen.getByText(/İptal edildi · erişim/)).toBeInTheDocument());
  });
});
