import { validIban } from "@forma/shared/domain";
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { fakeApi, ME } from "../../test/fake-api";
import { renderRoute } from "../../test/render";

const APPROVED = {
  ...ME,
  trainer: { status: "approved" as const, reason: null, submitted_at: null, published: true },
};
const IBAN = "TR330006100519786457841326";
const earnings = (over: Record<string, unknown> = {}) => ({
  account: null,
  commission_pct: 15,
  pending: 55250,
  released: 0,
  month_net: 55250,
  items: [
    {
      earning_id: "e1",
      purpose: "booking",
      lesson_at: "2026-12-20T15:00:00Z",
      gross: 65000,
      commission_pct: 15,
      commission: 9750,
      net: 55250,
      reversed: 0,
      status: "pending",
      released_at: null,
    },
  ],
  ...over,
});

afterEach(() => vi.restoreAllMocks());

describe("earnings", () => {
  it("validates Turkish IBANs like the server", () => {
    expect(validIban("TR33 0006 1005 1978 6457 8413 26")).toBe(true);
    expect(validIban("TR330006100519786457841327")).toBe(false);
    expect(validIban("DE89370400440532013000")).toBe(false);
  });

  it("shows the ledger and sets up the payout account", async () => {
    let state: ReturnType<typeof earnings> = earnings();
    let sent: Record<string, unknown> | null = null;
    fakeApi(
      {
        "GET /api/v1/trainer/earnings": () => state,
        "PUT /api/v1/trainer/payout-account": async (req) => {
          sent = (await req.json()) as Record<string, unknown>;
          const account = {
            kind: "personal",
            legal_name: "Elif Kaya",
            iban_masked: "TR•• •••• •••• •••• •••• 1326",
            tax_office: null,
            address: "Moda Cad. 1",
            city: "İstanbul",
            commission_pct: 15,
            updated_at: "2026-12-11T10:00:00Z",
          };
          state = earnings({ account });
          return account;
        },
      },
      { me: APPROVED },
    );
    renderRoute("/trainer/income");
    const user = userEvent.setup();
    expect(await screen.findByText("Bu ay")).toBeInTheDocument();
    expect(screen.getAllByText(/552,50/).length).toBeGreaterThan(0);

    await user.type(screen.getByLabelText("Ad soyad ya da şirket unvanı"), "Elif Kaya");
    await user.type(screen.getByLabelText("IBAN"), "TR330006100519786457841327");
    expect(screen.getByText("Geçerli bir TR IBAN gir.")).toBeInTheDocument();
    await user.clear(screen.getByLabelText("IBAN"));
    await user.type(screen.getByLabelText("IBAN"), IBAN);
    await user.type(screen.getByLabelText("T.C. kimlik no"), "10000000146");
    await user.type(screen.getByLabelText("Adres"), "Moda Cad. 1");
    await user.type(screen.getByLabelText("Şehir"), "İstanbul");
    const save = screen.getByRole("button", { name: "Kaydet" });
    expect(save).toBeDisabled();
    await user.click(screen.getByRole("checkbox", { name: /Pazaryeri koşullarını/ }));
    await user.click(save);
    expect(await screen.findByText("TR•• •••• •••• •••• •••• 1326")).toBeInTheDocument();
    expect(sent).toMatchObject({
      kind: "personal",
      iban: IBAN,
      identity_number: "10000000146",
      tax_office: null,
      accept_terms: true,
    });
  });

  it("the calendar warns a trainer without a payout account", async () => {
    fakeApi(
      {
        "GET /api/v1/trainer/earnings": () => earnings(),
        "GET /api/v1/bookings": () => [],
        "GET /api/v1/trainer/availability": () => ({ slots: [] }),
      },
      { me: APPROVED },
    );
    renderRoute("/trainer");
    expect(await screen.findByRole("link", { name: "Ödeme hesabını ekle" })).toHaveAttribute(
      "href",
      "/trainer/income",
    );
  });

  it("a paid order has a printable receipt", async () => {
    fakeApi({
      "GET /api/v1/payments/orders/o1": () => ({
        order_id: "0a1b2c3d-0000-0000-0000-000000000000",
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
      }),
    });
    renderRoute("/pay/receipt/o1");
    expect(await screen.findByRole("heading", { name: "Ödeme makbuzu" })).toBeInTheDocument();
    await waitFor(() => expect(screen.getByText("0A1B2C3D")).toBeInTheDocument());
    expect(screen.getByText(/650/)).toBeInTheDocument();
  });
});
