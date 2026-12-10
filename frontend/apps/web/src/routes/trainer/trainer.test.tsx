import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { fakeApi, ME } from "../../test/fake-api";
import { renderRoute } from "../../test/render";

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
  branches: [
    { slug: "yoga", category: "mind", tr: "Yoga", variants: [{ slug: "vinyasa", tr: "Vinyasa" }] },
    { slug: "kuvvet", category: "strength", tr: "Kuvvet", variants: [] },
  ],
};
const PROFILE = {
  user_id: "t1",
  display_name: "Elif Kaya",
  headline: "Kuvvet ve yoga",
  bio: "Altı yıldır ders veriyorum.",
  branches: ["yoga:vinyasa", "kuvvet"],
  experience_years: 6,
  place: "both",
  city: "İstanbul",
  has_photo: false,
  published: true,
  certificates: ["NASM CPT"],
  price_online: 650,
  price_in_person: null,
  rating_avg: null,
  rating_count: 0,
  lessons: 0,
  gyms: [],
};
const APPROVED = {
  ...ME,
  trainer: { status: "approved" as const, reason: null, submitted_at: null, published: true },
};
const VALID_ID = "10000000146";

afterEach(() => vi.restoreAllMocks());

describe("trainer application", () => {
  it("walks identity → expertise → profile → terms and sends the uploaded documents", async () => {
    let me = ME;
    const uploads: string[] = [];
    let sent: Record<string, unknown> | null = null;
    fakeApi({
      "GET /api/v1/catalog": () => CATALOG,
      "GET /api/v1/me": () => me,
      "POST /api/v1/trainer/application/documents": async (req) => {
        // jsdom's multipart body does not survive formData() parsing here: read the field from the text
        const kind = /name="kind"\r\n\r\n(\w+)/.exec(await req.text())?.[1] ?? "";
        uploads.push(kind);
        return {
          document_id: `d${uploads.length}`,
          kind,
          title: kind,
          content_type: "application/pdf",
          size_bytes: 9,
          verified: false,
        };
      },
      "POST /api/v1/trainer/application": async (req) => {
        sent = (await req.json()) as Record<string, unknown>;
        me = {
          ...ME,
          trainer: {
            status: "pending",
            reason: null,
            submitted_at: "2026-12-10T10:00:00Z",
            published: false,
          },
        };
        return me.trainer;
      },
    });
    renderRoute("/trainer/apply");
    const user = userEvent.setup();
    const file = new File(["%PDF-1.7"], "id.pdf", { type: "application/pdf" });
    const next = await screen.findByRole("button", { name: "Devam" });

    await user.type(screen.getByLabelText("Ad soyad (kimlikteki gibi)"), "Elif Kaya");
    await user.type(screen.getByLabelText("T.C. kimlik no"), "10000000147");
    expect(screen.getByText("11 haneli geçerli bir T.C. kimlik no gir.")).toBeInTheDocument();
    await user.clear(screen.getByLabelText("T.C. kimlik no"));
    await user.type(screen.getByLabelText("T.C. kimlik no"), VALID_ID);
    await user.upload(screen.getByLabelText("Kimlik ön yüz"), file);
    expect(await screen.findByText("Yüklendi · id_front")).toBeInTheDocument();
    expect(next).toBeDisabled(); // the back side is missing
    await user.upload(screen.getByLabelText("Kimlik arka yüz"), file);
    await waitFor(() => expect(next).toBeEnabled());
    await user.click(next);

    await user.click(screen.getByRole("button", { name: "Yoga" }));
    await user.upload(screen.getByLabelText("Belge yükle"), file);
    await user.click(await screen.findByRole("button", { name: "Devam" }));

    await user.type(
      screen.getByRole("textbox", { name: /Kısa tanıtım/ }),
      "Altı yıldır bireysel derslerde çalışıyorum.",
    );
    await user.click(screen.getByRole("button", { name: "Devam" }));

    const submit = screen.getByRole("button", { name: "Başvuruyu gönder" });
    expect(submit).toBeDisabled();
    for (const c of screen.getAllByRole("checkbox")) await user.click(c);
    await user.click(submit);
    expect(await screen.findByRole("heading", { name: "Başvurun inceleniyor" })).toBeInTheDocument();
    expect(uploads).toEqual(["id_front", "id_back", "certificate"]);
    expect(sent).toMatchObject({
      national_id: VALID_ID,
      branches: ["yoga"],
      document_ids: ["d1", "d2", "d3"],
      place: "online",
    });
  });

  it("trainer mode without an application offers to apply; a rejection shows the reviewer's note", async () => {
    fakeApi(
      {},
      {
        me: {
          ...ME,
          trainer: {
            status: "rejected",
            reason: "Sertifika okunmuyor",
            submitted_at: null,
            published: false,
          },
        },
      },
    );
    renderRoute("/trainer");
    expect(await screen.findByText("Sertifika okunmuyor")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Yeniden başvur" })).toHaveAttribute("href", "/trainer/apply");
  });
});

describe("portfolio and messages", () => {
  it("a member opens a portfolio, starts a conversation and sends a message", async () => {
    const sent: string[] = [];
    let messages: { message_id: string; mine: boolean; body: string; created_at: string }[] = [];
    const conv = {
      conversation_id: "c1",
      role: "member",
      other_id: "t1",
      other_name: "Elif Kaya",
      last_body: null,
      last_message_at: null,
      unread: false,
    };
    fakeApi({
      "GET /api/v1/catalog": () => CATALOG,
      "GET /api/v1/trainers/t1": () => PROFILE,
      "POST /api/v1/conversations": () => conv,
      "GET /api/v1/conversations": () => [conv],
      "GET /api/v1/conversations/c1/messages": () => messages,
      "POST /api/v1/conversations/c1/read": () => new Response(null, { status: 204 }),
      "POST /api/v1/conversations/c1/messages": async (req) => {
        const body = ((await req.json()) as { body: string }).body;
        sent.push(body);
        messages = [
          ...messages,
          { message_id: "m1", mine: true, body, created_at: new Date().toISOString() },
        ];
        return messages[0];
      },
    });
    renderRoute("/trainers/t1");
    const user = userEvent.setup();
    expect(await screen.findByRole("heading", { level: 1, name: "Elif Kaya" })).toBeInTheDocument();
    expect(screen.getByText("Yoga · Vinyasa")).toBeInTheDocument();
    expect(screen.getByText("NASM CPT")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Randevu al" })).toHaveAttribute("href", "/trainers/t1/book");

    await user.click(screen.getByRole("button", { name: "Mesaj gönder" }));
    expect(await screen.findByText("Henüz mesaj yok. İlk mesajı sen yaz.")).toBeInTheDocument();
    await user.type(screen.getByRole("textbox", { name: "Mesajın" }), "Merhaba hocam");
    await user.click(screen.getByRole("button", { name: "Gönder" }));
    expect(await screen.findByText("Merhaba hocam")).toBeInTheDocument();
    expect(sent).toEqual(["Merhaba hocam"]);
  });

  it("explore lists published trainers and filters by field", async () => {
    const queries: string[] = [];
    fakeApi({
      "GET /api/v1/catalog": () => CATALOG,
      "GET /api/v1/trainers": (req) => {
        queries.push(new URL(req.url).search);
        return new URL(req.url).searchParams.get("branch") === "kuvvet" ? [] : [PROFILE];
      },
    });
    renderRoute("/explore?tab=trainers");
    const user = userEvent.setup();
    expect(await screen.findByRole("link", { name: "Elif Kaya" })).toHaveAttribute("href", "/trainers/t1");
    await user.click(screen.getByRole("button", { name: "Kuvvet" }));
    expect(await screen.findByText("Bu filtrede yayında hoca yok.")).toBeInTheDocument();
    expect(queries).toContain("?branch=kuvvet");
  });

  it("an approved trainer edits and publishes the profile", async () => {
    let profile = { ...PROFILE, published: false };
    const patches: unknown[] = [];
    fakeApi(
      {
        "GET /api/v1/catalog": () => CATALOG,
        "GET /api/v1/trainer/profile": () => profile,
        "PATCH /api/v1/trainer/profile": async (req) => {
          const body = (await req.json()) as Record<string, unknown>;
          patches.push(body);
          profile = { ...profile, ...body };
          return profile;
        },
      },
      { me: APPROVED },
    );
    renderRoute("/trainer/profile");
    const user = userEvent.setup();
    expect(await screen.findByText("Profilin henüz yayında değil.")).toBeInTheDocument();
    const headline = screen.getByLabelText("Kısa başlık");
    await user.clear(headline);
    await user.type(headline, "Diz dostu kuvvet");
    await user.click(screen.getByRole("button", { name: "Kaydet" }));
    await user.click(await screen.findByRole("button", { name: "Yayınla" }));
    expect(
      await screen.findByText("Profilin yayında: öğrenciler seni Keşfet'te görüyor."),
    ).toBeInTheDocument();
    expect(patches[0]).toMatchObject({ headline: "Diz dostu kuvvet" });
    expect(patches[1]).toMatchObject({ published: true });
  });
});

describe("admin review", () => {
  it("is denied to members", async () => {
    fakeApi();
    renderRoute("/admin/trainer-applications");
    expect(await screen.findByRole("heading", { name: /yetki|erişim/i })).toBeInTheDocument();
  });
});
