import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { fakeApi, json, ME } from "../test/fake-api";
import { renderRoute } from "../test/render";
import { CATALOG } from "./routes.test";

const TEXTS = [
  { scope: "health_data", version: "v1", lang: "tr", sha256: "a".repeat(64), text: "Sağlık metni" },
  { scope: "cross_border_llm", version: "v1", lang: "tr", sha256: "b".repeat(64), text: "Aktarım metni" },
];
const COACHES = [
  {
    slug: "atlas",
    name: "Atlas",
    focus: { tr: "Kuvvet", en: "" },
    description: { tr: "Net.", en: "" },
    ready: false,
    personal_health: false,
    lesson_plans: false,
  },
  {
    slug: "lina",
    name: "Lina",
    focus: { tr: "Yoga", en: "" },
    description: { tr: "Sakin.", en: "" },
    ready: true,
    personal_health: true,
    lesson_plans: true,
  },
];

afterEach(() => vi.restoreAllMocks());

const bodyOf = async (req: Request) => JSON.parse(await req.clone().text());

describe("sign-up and sign-in", () => {
  it("signs up with the optional consents and lands on verification", async () => {
    let registered = false;
    const unverified = { ...ME, user: { ...ME.user, email_verified: false, email_verified_at: null } };
    const { calls } = fakeApi(
      {
        "POST /api/v1/auth/refresh": () =>
          registered
            ? { access_token: "t", refresh_token: null, expires_in: 900 }
            : json({ detail: "x" }, 401),
        "GET /api/v1/consent-texts": () => TEXTS,
        "POST /api/v1/auth/register": () => (
          (registered = true),
          { access_token: "t", refresh_token: null, expires_in: 900 }
        ),
        "POST /api/v1/me/consents": () => ({
          user_id: ME.user.user_id,
          scopes: {},
          health_processing_allowed: false,
        }),
        "GET /api/v1/me": () => unverified,
      },
      { signedIn: false },
    );
    renderRoute("/signup");
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText("Ad soyad"), "Deniz Yılmaz");
    await user.type(screen.getByLabelText("E-posta"), "deniz@example.com");
    await user.type(screen.getByLabelText("Şifre"), "Uzun-sifre-2026");
    expect(screen.getByRole("button", { name: "Kullanım koşullarını kabul et" })).toBeInTheDocument();
    await user.click(screen.getByRole("checkbox", { name: /Kullanım koşullarını/ }));
    await user.click(screen.getByRole("checkbox", { name: /Sağlık verilerimin/ }));
    await user.click(screen.getByRole("button", { name: "Hesap oluştur" }));

    expect(await screen.findByRole("heading", { level: 1, name: "E-postanı doğrula" })).toBeInTheDocument();
    const register = calls.find((r) => r.url.endsWith("/auth/register"))!;
    expect(register.headers.get("X-Auth-Transport")).toBe("cookie");
    expect(await bodyOf(register)).toMatchObject({
      display_name: "Deniz Yılmaz",
      signup_intent: "member",
      accept_terms: true,
    });
    const grants = await Promise.all(calls.filter((r) => r.url.endsWith("/me/consents")).map(bodyOf));
    expect(grants).toEqual([{ scope: "health_data", text_version: "v1", text_sha256: "a".repeat(64) }]); // only the ticked one
  });

  it("shows one message for a wrong e-mail or password", async () => {
    fakeApi(
      { "POST /api/v1/auth/login": () => json({ detail: "Invalid e-mail or password" }, 401) },
      { signedIn: false },
    );
    renderRoute("/login");
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText("E-posta"), "a@b.co");
    await user.type(screen.getByLabelText("Şifre"), "whatever");
    await user.click(screen.getByRole("button", { name: "Giriş yap" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("E-posta ya da şifre hatalı.");
  });

  it("tells a restored account that its deletion was canceled", async () => {
    let signedIn = false;
    fakeApi(
      {
        "POST /api/v1/auth/login": () => {
          signedIn = true;
          return json({
            access_token: "tok",
            refresh_token: null,
            token_type: "bearer",
            expires_in: 900,
            restored: true,
          });
        },
        "GET /api/v1/me": () => (signedIn ? ME : json({ detail: "Not authenticated" }, 401)),
      },
      { signedIn: false },
    );
    renderRoute("/login");
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText("E-posta"), "a@b.co");
    await user.type(screen.getByLabelText("Şifre"), "whatever");
    await user.click(screen.getByRole("button", { name: "Giriş yap" }));
    expect(await screen.findByText("Hesabın geri geldi. Silme isteği iptal edildi.")).toBeInTheDocument();
  });

  it("verifies the e-mail code and shows the backend's attempt counter", async () => {
    let verified = false;
    const unverified = { ...ME, user: { ...ME.user, email_verified: false, email_verified_at: null } };
    fakeApi({
      "GET /api/v1/me": () =>
        verified ? { ...ME, profile: { ...ME.profile, onboarding_completed_at: null } } : unverified,
      "POST /api/v1/auth/verify-email": async (req) => {
        const { code } = await bodyOf(req);
        if (code !== "482913") return json({ detail: "The code is wrong. Attempts left: 4." }, 422);
        verified = true;
        return ME.user;
      },
      "GET /api/v1/catalog": () => CATALOG,
      "GET /api/v1/coaches": () => COACHES,
    });
    renderRoute("/verify-email");
    const user = userEvent.setup();
    const input = await screen.findByLabelText("Doğrulama kodu");
    await user.type(input, "11a1111");
    expect(input).toHaveValue("111111"); // digits only, six at most
    await user.click(screen.getByRole("button", { name: "Doğrula" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Attempts left: 4");
    await user.clear(input);
    await user.type(input, "482913");
    await user.click(screen.getByRole("button", { name: "Doğrula" }));
    expect(await screen.findByRole("heading", { level: 1, name: "Hedefin ne?" })).toBeInTheDocument();
  });

  it("the forgot-password page never says whether the account exists", async () => {
    fakeApi(
      { "POST /api/v1/auth/password/forgot": () => new Response(null, { status: 202 }) },
      { signedIn: false },
    );
    renderRoute("/forgot-password");
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText("E-posta"), "who@example.com");
    await user.click(screen.getByRole("button", { name: "Bağlantı gönder" }));
    expect(await screen.findByText(/hesap olup olmadığını söylemiyoruz/)).toBeInTheDocument();
  });
});

describe("onboarding", () => {
  it("saves each step and finishes on Today", async () => {
    let profile = {
      ...ME.profile,
      onboarding_completed_at: null as string | null,
      goals: [] as string[],
      sports: [] as string[],
      place: null as string | null,
      coach: null as string | null,
    };
    const patches: unknown[] = [];
    fakeApi({
      "GET /api/v1/me": () => ({ ...ME, profile }),
      "GET /api/v1/catalog": () => CATALOG,
      "GET /api/v1/coaches": () => COACHES,
      "PATCH /api/v1/me/profile": async (req) => {
        const body = await bodyOf(req);
        patches.push(body);
        profile = { ...profile, ...body };
        return { ...ME, profile };
      },
      "POST /api/v1/me/profile/complete": () => {
        profile = { ...profile, onboarding_completed_at: "2026-12-10T12:00:00Z" };
        return { ...ME, profile };
      },
    });
    renderRoute("/onboarding");
    const user = userEvent.setup();
    await screen.findByRole("heading", { level: 1, name: "Hedefin ne?" });
    await user.click(screen.getByRole("button", { name: /Yağ yakmak/ })); // muscle preselected + fat = 2
    expect(screen.getByRole("button", { name: /Kondisyon/ })).toBeDisabled(); // at most two
    await user.click(screen.getByRole("button", { name: "Devam" }));
    await screen.findByRole("heading", { level: 1, name: "Seni biraz tanıyalım" });
    expect(screen.getByText(/Ağrı bölgeleri sağlık verisidir/)).toBeInTheDocument(); // no consent: not asked
    await user.click(screen.getByRole("button", { name: "Haftada kaç gün: Artır" }));
    await user.click(screen.getByRole("button", { name: "Devam" }));
    await screen.findByRole("heading", { level: 1, name: "Hangi dalları seviyorsun?" });
    await user.click(screen.getByRole("button", { name: "Yoga ve mobilite" }));
    await user.click(screen.getByRole("button", { name: "Devam" }));
    await screen.findByRole("heading", { level: 1, name: "Nerede antrenman yapacaksın?" });
    await user.click(screen.getByRole("button", { name: "Devam" })); // home -> equipment step
    await screen.findByRole("heading", { level: 1, name: "Evinde neler var?" });
    await user.click(screen.getByRole("button", { name: "Temel seti seç" }));
    await user.click(screen.getByRole("button", { name: "Devam" }));
    await screen.findByRole("heading", { level: 1, name: "Koçunu seç" });
    const lina = (await screen.findByRole("heading", { name: "Lina" })).closest("article")!;
    expect(within(lina).getByText("Sana önerilen")).toBeInTheDocument(); // yoga chosen
    await user.click(screen.getByRole("button", { name: "Devam" }));
    await screen.findByRole("heading", { level: 1, name: "Hazırsın!" });
    await user.click(screen.getByRole("button", { name: "Programıma geç" }));
    expect(await screen.findByRole("heading", { level: 1, name: /Deniz/ })).toBeInTheDocument();

    expect(patches).toEqual([
      { goals: ["muscle", "fat"] },
      { level: "new", days_per_week: 4, session_minutes: 45 }, // no pain_areas without consent
      { sports: ["kuvvet", "yoga"] },
      { place: "home" },
      { equipment: { dumbbell: null, mat: null } },
      { coach: "lina" },
    ]);
  });
});

describe("settings", () => {
  it("locked notification switches cannot be turned off; others save at once", async () => {
    const patches: unknown[] = [];
    fakeApi({
      "GET /api/v1/catalog": () => CATALOG,
      "PATCH /api/v1/me/profile": async (req) => (patches.push(await bodyOf(req)), ME),
    });
    renderRoute("/settings/notifications");
    const user = userEvent.setup();
    expect(await screen.findByRole("switch", { name: "Ödeme ve abonelik · E-posta" })).toBeDisabled();
    await user.click(screen.getByRole("switch", { name: "AI koç ve program · SMS" }));
    await waitFor(() => expect(patches).toEqual([{ notifications: { "coach|sms": true } }]));
  });

  it("withdrawing the health consent asks first and then calls the API", async () => {
    let withdrawn = false;
    fakeApi({
      "GET /api/v1/consent-texts": () => TEXTS,
      "GET /api/v1/me/consents": () => ({
        user_id: ME.user.user_id,
        scopes: withdrawn ? {} : { health_data: { text_version: "v1", granted_at: "2026-12-09T10:00:00Z" } },
        health_processing_allowed: false,
      }),
      "GET /api/v1/me/consents/history": () => [],
      "DELETE /api/v1/me/consents/health_data": () => (
        (withdrawn = true),
        { withdrawn: 1, threads_deleted: 0 }
      ),
    });
    const confirm = vi.spyOn(window, "confirm").mockReturnValueOnce(false).mockReturnValueOnce(true);
    renderRoute("/settings/privacy");
    const user = userEvent.setup();
    const sw = await screen.findByRole("switch", { name: "Sağlık verisi işleme" });
    await waitFor(() => expect(sw).toHaveAttribute("aria-checked", "true"));
    await user.click(sw);
    expect(withdrawn).toBe(false); // cancelled
    await user.click(sw);
    await waitFor(() => expect(sw).toHaveAttribute("aria-checked", "false"));
    expect(confirm).toHaveBeenCalledTimes(2);
  });

  it("account deletion needs the word SİL", async () => {
    let deleted = false;
    fakeApi({
      "DELETE /api/v1/me": () => ((deleted = true), new Response(null, { status: 204 })),
      "POST /api/v1/auth/logout": () => new Response(null, { status: 204 }),
    });
    renderRoute("/settings/data");
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Hesabımı silmek istiyorum" }));
    const confirm = screen.getByRole("button", { name: "Hesabımı sil" });
    expect(confirm).toBeDisabled();
    await user.type(screen.getByLabelText("Onaylamak için SİL yaz"), "sil");
    expect(confirm).toBeEnabled(); // Turkish upper-casing: sil -> SİL
    await user.click(confirm);
    expect(await screen.findByRole("heading", { level: 1, name: "Tekrar hoş geldin" })).toBeInTheDocument();
    expect(deleted).toBe(true);
  });

  it("erasing now needs the word SİL and the password", async () => {
    let sent: unknown = null;
    fakeApi({
      "POST /api/v1/me/erase-now": async (req) => (
        (sent = await bodyOf(req)),
        new Response(null, { status: 204 })
      ),
      "POST /api/v1/auth/logout": () => new Response(null, { status: 204 }),
    });
    renderRoute("/settings/data");
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Hesabımı silmek istiyorum" }));
    const now = screen.getByRole("button", { name: "Beklemeden kalıcı olarak sil" });
    await user.type(screen.getByLabelText("Onaylamak için SİL yaz"), "sil");
    expect(now).toBeDisabled(); // no password yet
    await user.type(screen.getByLabelText("Şifren (beklemeden silmek için)"), "secret-123");
    await user.click(now);
    expect(await screen.findByRole("heading", { level: 1, name: "Tekrar hoş geldin" })).toBeInTheDocument();
    expect(sent).toEqual({ password: "secret-123" });
  });

  it("lists sessions and ends another one", async () => {
    let sessions = [
      {
        session_id: "11111111-1111-1111-1111-111111111111",
        device: "Firefox",
        last_active_at: "2026-12-10T10:00:00Z",
        current: true,
      },
      {
        session_id: "22222222-2222-2222-2222-222222222222",
        device: "Phone app",
        last_active_at: "2026-12-09T10:00:00Z",
        current: false,
      },
    ];
    fakeApi({
      "GET /api/v1/me/sessions": () => sessions,
      "DELETE /api/v1/me/sessions/22222222-2222-2222-2222-222222222222": () => {
        sessions = sessions.slice(0, 1);
        return new Response(null, { status: 204 });
      },
    });
    renderRoute("/settings/security");
    const user = userEvent.setup();
    expect(await screen.findByText("Bu cihaz")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Oturumu kapat" }));
    await waitFor(() => expect(screen.queryByText("Phone app")).toBeNull());
  });
});
