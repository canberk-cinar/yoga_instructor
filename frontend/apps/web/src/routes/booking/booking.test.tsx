import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useEffect } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { fakeApi, ME } from "../../test/fake-api";
import { renderRoute } from "../../test/render";

// jsdom has no WebGL: the map is replaced by its buttons, and reports one viewport.
vi.mock("../../components/MapView/MapView", () => ({
  default: function FakeMap(props: {
    points: { id: string; name: string }[];
    onSelect: (id: string) => void;
    onMove: (b: [number, number, number, number]) => void;
  }) {
    const { onMove } = props;
    useEffect(() => onMove([40.98, 29.02, 41.0, 29.04]), [onMove]);
    return (
      <div role="region" aria-label="Salon haritası">
        {props.points.map((p) => (
          <button
            key={p.id}
            type="button"
            aria-label={`harita: ${p.name}`}
            onClick={() => props.onSelect(p.id)}
          />
        ))}
      </div>
    );
  },
}));

const APPROVED = {
  ...ME,
  trainer: { status: "approved" as const, reason: null, submitted_at: null, published: true },
};
const PROFILE = {
  user_id: "t1",
  display_name: "Elif Kaya",
  headline: "",
  bio: "",
  branches: ["yoga"],
  experience_years: 6,
  place: "both",
  city: "İstanbul",
  has_photo: false,
  published: true,
  certificates: [],
  price_online: 650,
  price_in_person: 800,
  rating_avg: 4.8,
  rating_count: 3,
  lessons: 12,
  gyms: [{ gym_id: "g1", name: "Demir Salon Moda", district: "Moda" }],
};
const GYM = {
  gym_id: "g1",
  name: "Demir Salon Moda",
  kind: "fitness_centre",
  address: "Moda Caddesi 41, Moda",
  district: "Moda",
  city: "İstanbul",
  lat: 40.99,
  lon: 29.03,
  tags: { opening_hours: "Mo-Su 06:00-23:00" },
  trainers: 1,
};
const FRI = "2026-12-18T06:00:00Z"; // 09:00 Istanbul
const FRI2 = "2026-12-18T07:00:00Z";
const booking = (over: Record<string, unknown> = {}) => ({
  booking_id: "b1",
  role: "member",
  other_id: "t1",
  other_name: "Elif Kaya",
  mode: "online",
  gym: null,
  starts_at: FRI,
  minutes: 50,
  price: 650,
  status: "requested",
  note: null,
  shared_summary: null,
  canceled_by: null,
  free_cancel: true,
  ended: false,
  can_review: false,
  ...over,
});

afterEach(() => vi.restoreAllMocks());

describe("explore gyms", () => {
  it("lists gyms in the map's view, shows one with its trainers and the OSM attribution", async () => {
    const queries: string[] = [];
    fakeApi({
      "GET /api/v1/gyms": (req) => (queries.push(new URL(req.url).search), [GYM]),
      "GET /api/v1/gyms/g1": () => ({
        ...GYM,
        trainer_ids: ["t1"],
        attribution: "© OpenStreetMap katkıcıları (ODbL)",
      }),
      "GET /api/v1/trainers/t1": () => PROFILE,
    });
    renderRoute("/explore");
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: /^Demir Salon Moda/ }));
    const panel = await screen.findByRole("region", { name: "Demir Salon Moda" });
    expect(within(panel).getByText("Açık saatler: Mo-Su 06:00-23:00")).toBeInTheDocument();
    expect(await within(panel).findByRole("link", { name: "Elif Kaya" })).toHaveAttribute(
      "href",
      "/trainers/t1",
    );
    expect(within(panel).getByRole("link", { name: "Yol tarifi" })).toHaveAttribute(
      "href",
      expect.stringContaining("openstreetmap.org/directions"),
    );
    expect(screen.getByText("Salon verisi © OpenStreetMap katkıcıları (ODbL)")).toBeInTheDocument();
    expect(queries.at(-1)).toContain("bbox=40.98000%2C29.02000%2C41.00000%2C29.04000"); // the map's view
  });
});

describe("booking", () => {
  it("picks mode, gym, day and an open time, accepts the terms and sends the request", async () => {
    let sent: Record<string, unknown> | null = null;
    fakeApi({
      "GET /api/v1/trainers/t1": () => PROFILE,
      "GET /api/v1/trainers/t1/slots": () => ({
        modes: { online: 650, in_person: 800 },
        minutes: 50,
        gyms: PROFILE.gyms,
        slots: [
          { starts_at: FRI, taken: true },
          { starts_at: FRI2, taken: false },
        ],
      }),
      "POST /api/v1/bookings": async (req) => {
        sent = (await req.json()) as Record<string, unknown>;
        return booking({ starts_at: FRI2, mode: "in_person", price: 800 });
      },
    });
    renderRoute("/trainers/t1/book");
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Salonda · ₺800" }));
    expect(screen.getByRole("button", { name: "Demir Salon Moda" })).toHaveAttribute("aria-pressed", "true"); // the only gym
    expect(screen.getByRole("button", { name: "09:00" })).toBeDisabled(); // taken
    await user.click(screen.getByRole("button", { name: "10:00" }));
    const send = screen.getByRole("button", { name: "Talep gönder" });
    expect(send).toBeDisabled();
    await user.click(screen.getByRole("checkbox", { name: /İptal koşullarını/ }));
    await user.click(send);
    expect(await screen.findByRole("heading", { name: "Talebin gönderildi" })).toBeInTheDocument();
    expect(sent).toMatchObject({
      trainer_id: "t1",
      starts_at: FRI2,
      mode: "in_person",
      gym_id: "g1",
      accept_policy: true,
    });
  });

  it("my bookings: cancel with a late warning, review a finished lesson", async () => {
    let list = [
      booking({ booking_id: "b1", status: "confirmed", free_cancel: false, paid: true }),
      booking({ booking_id: "b2", status: "completed", ended: true, can_review: true }),
    ];
    const reviews: unknown[] = [];
    fakeApi({
      "GET /api/v1/bookings": () => list,
      "POST /api/v1/bookings/b1/cancel": () => {
        list = list.map((b) => (b.booking_id === "b1" ? { ...b, status: "canceled" } : b));
        return { booking: list[0], late: true };
      },
      "POST /api/v1/bookings/b2/review": async (req) => {
        reviews.push(await req.json());
        list = list.map((b) => (b.booking_id === "b2" ? { ...b, can_review: false } : b));
        return { review_id: "r1", rating: 4, comment: null, author: "Deniz Y.", created_at: FRI };
      },
    });
    renderRoute("/bookings");
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "İptal et" }));
    expect(
      screen.getByText("Ders saatine 24 saatten az kaldı: ödediğin ücretin yarısı iade edilir."),
    ).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Evet, iptal et" }));
    await waitFor(() => expect(screen.getAllByText("İptal edildi").length).toBeGreaterThan(0));

    await user.click(screen.getByRole("button", { name: "Değerlendir" }));
    await user.click(screen.getByRole("button", { name: "4 yıldız" }));
    await user.click(screen.getByRole("button", { name: "Gönder" }));
    await waitFor(() => expect(reviews).toEqual([{ rating: 4, comment: null }]));
  });
});

describe("trainer calendar", () => {
  it("accepts a request and saves the weekly availability", async () => {
    let list = [
      booking({
        role: "trainer",
        other_name: "Deniz Y.",
        note: "Diz hassas",
        shared_summary: "Atlas · 3 gün/hafta",
      }),
    ];
    let saved: unknown = null;
    fakeApi(
      {
        "GET /api/v1/bookings": () => list,
        "POST /api/v1/bookings/b1/accept": () => ((list = [{ ...list[0]!, status: "confirmed" }]), list[0]),
        "GET /api/v1/trainer/availability": () => ({ slots: [{ weekday: 0, minute: 540 }] }),
        "PUT /api/v1/trainer/availability": async (req) => ((saved = await req.json()), saved),
      },
      { me: APPROVED },
    );
    renderRoute("/trainer");
    const user = userEvent.setup();
    expect(await screen.findByText("“Diz hassas”")).toBeInTheDocument();
    expect(screen.getByText(/Atlas · 3 gün\/hafta/)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Kabul et" }));
    expect(await screen.findByText("Bekleyen talep yok.")).toBeInTheDocument();

    expect(await screen.findByRole("button", { name: "Pzt 09:00 · Açık" })).toHaveAttribute(
      "aria-pressed",
      "true",
    );
    await user.click(screen.getByRole("button", { name: "Sal 18:00 · Kapalı" }));
    await user.click(screen.getByRole("button", { name: "Kaydet" }));
    await waitFor(() =>
      expect(saved).toEqual({
        slots: expect.arrayContaining([
          { weekday: 0, minute: 540 },
          { weekday: 1, minute: 1080 },
        ]),
      }),
    );
  });
});
