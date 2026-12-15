/**
 * Screen flows through the real expo-router tree (app/) against a fake backend:
 * account gate, sign-in errors, sign-up with consents, onboarding saves, mode switch, consent withdrawal.
 */
import { act, fireEvent, screen, waitFor } from "@testing-library/react-native";
import * as SecureStore from "expo-secure-store";
import { renderRouter } from "expo-router/testing-library";
import { Alert } from "react-native";

import { REFRESH_KEY } from "../lib/api";
import { type Call, fakeApi, makeMe, PAIR } from "../test-api";

const store = SecureStore as unknown as { __reset: () => void };

const CATALOG = {
  goals: { muscle: { tr: "Kas yap", hint: "" }, mobility: { tr: "Esneklik", hint: "" } },
  max_goals: 2,
  levels: { new: { tr: "Yeni başlıyorum" }, some: { tr: "Biraz deneyimliyim" } },
  places: { home: { tr: "Ev" }, gym: { tr: "Salon" } },
  pain_areas: { knee: { tr: "Diz" } },
  days_per_week: [2, 6],
  session_minutes: [15, 90],
  sports: { kuvvet: { tr: "Kuvvet", groups: [{ tr: "Ağırlık", items: ["db"] }], basic: ["db"] } },
  equipment: { db: { tr: "Dambıl", hint: "", details: null } },
  branch_categories: {},
  branches: [],
  notification_topics: {},
  notification_channels: ["push"],
  locked_notifications: [],
};

const signedIn = async () => SecureStore.setItemAsync(REFRESH_KEY, "stored");

const start = (url = "/") => renderRouter("./app", { initialUrl: url });

const last = (calls: Call[], key: string) =>
  [...calls].reverse().find((c) => `${c.method} ${c.path}` === key);

beforeEach(() => store.__reset());

describe("account gate", () => {
  it("sends an unverified account to the code screen, then to onboarding", async () => {
    await signedIn();
    let me = makeMe({ verified: false, onboarded: false });
    const calls = fakeApi({
      "POST /api/v1/auth/refresh": () => [200, PAIR],
      "GET /api/v1/me": () => [200, me],
      "POST /api/v1/auth/verify-email": () => {
        me = makeMe({ verified: true, onboarded: false });
        return [200, me.user];
      },
      "GET /api/v1/catalog": () => [200, CATALOG],
      "GET /api/v1/coaches": () => [200, []],
    });
    await start();
    await screen.findByText("E-postanı doğrula");
    expect(screen).toHavePathname("/verify-email");

    await fireEvent.changeText(screen.getByLabelText("Doğrulama kodu"), "12a3456");
    await fireEvent.press(screen.getByRole("button", { name: "Doğrula" }));
    expect(last(calls, "POST /api/v1/auth/verify-email")?.body).toEqual({ code: "123456" });
    await screen.findByText("Hedefin ne?");
    expect(screen).toHavePathname("/onboarding");
  });

  it("opens the tabs for a ready account and sends the signed-out to welcome", async () => {
    await signedIn();
    fakeApi({ "POST /api/v1/auth/refresh": () => [200, PAIR], "GET /api/v1/me": () => [200, makeMe()] });
    await start();
    await screen.findByText(/Deniz$/);
    expect(screen.getAllByRole("tab")).toHaveLength(5);

    store.__reset();
    fakeApi({});
    await start();
    await screen.findByText("Hesap oluştur");
    expect(screen).toHavePathname("/welcome");
  });

  it("sends a signed-out deep link to an account screen to welcome", async () => {
    fakeApi({});
    await start("/settings/privacy");
    await screen.findByText("Hesap oluştur");
    expect(screen).toHavePathname("/welcome");
  });
});

describe("sign in and sign up", () => {
  it("says the login was wrong without saying which part", async () => {
    fakeApi({ "POST /api/v1/auth/login": () => [401, { detail: "Invalid credentials" }] });
    await start("/login");
    await fireEvent.changeText(await screen.findByLabelText("E-posta"), "deniz@example.com");
    await fireEvent.changeText(screen.getByLabelText("Şifre"), "wrong-password");
    await fireEvent.press(screen.getByRole("button", { name: "Giriş yap" }));
    await screen.findByText("E-posta ya da şifre hatalı.");
    expect(await SecureStore.getItemAsync(REFRESH_KEY)).toBeNull();
  });

  it("tells a restored account that its deletion was canceled, once", async () => {
    fakeApi({
      "POST /api/v1/auth/login": () => [200, { ...PAIR, restored: true }],
      "GET /api/v1/me": () => [200, makeMe()],
    });
    await start("/login");
    await fireEvent.changeText(await screen.findByLabelText("E-posta"), "deniz@example.com");
    await fireEvent.changeText(screen.getByLabelText("Şifre"), "secret-123");
    await fireEvent.press(screen.getByRole("button", { name: "Giriş yap" }));
    await screen.findByText("Hesabın geri geldi. Silme isteği iptal edildi.");
    await fireEvent.press(screen.getByRole("button", { name: "Tamam" }));
    expect(screen.queryByText("Hesabın geri geldi. Silme isteği iptal edildi.")).toBeNull();
  });

  it("registers with the chosen role and grants only the ticked consents", async () => {
    let me = makeMe({ verified: false, onboarded: false });
    const calls = fakeApi({
      "GET /api/v1/consent-texts": () => [
        200,
        [
          { scope: "health_data", lang: "tr", version: "v1", sha256: "h1", text: "Sağlık metni" },
          { scope: "cross_border_llm", lang: "tr", version: "v1", sha256: "c1", text: "Aktarım metni" },
        ],
      ],
      "POST /api/v1/auth/register": () => [201, PAIR],
      "POST /api/v1/me/consents": () => [201, {}],
      "GET /api/v1/me": () => [200, me],
      "POST /api/v1/auth/verify-email/resend": () => [204],
    });
    await start("/signup");
    const submit = () =>
      screen.getByRole("button", { name: /Bilgileri doldur|Daha güçlü|koşullarını|Hesap oluştur/ });
    await screen.findByText("Hesap oluştur", { exact: false });
    expect(submit().props.accessibilityLabel).toBe("Bilgileri doldur");

    await fireEvent.press(screen.getByRole("radio", { name: "Hoca olarak" }));
    await fireEvent.changeText(screen.getByLabelText("Ad soyad"), "Deniz Ak");
    await fireEvent.changeText(screen.getByLabelText("E-posta"), "deniz@example.com");
    await fireEvent.changeText(screen.getByLabelText("Şifre"), "short");
    expect(submit().props.accessibilityLabel).toBe("Daha güçlü bir şifre yaz");
    await fireEvent.changeText(screen.getByLabelText("Şifre"), "Uzun-ve-guclu-1");
    expect(submit().props.accessibilityLabel).toBe("Kullanım koşullarını kabul et");
    await fireEvent.press(screen.getByRole("checkbox", { name: /Kullanım koşullarını/ }));
    await fireEvent.press(screen.getByRole("checkbox", { name: /Sağlık verilerimin/ }));
    await waitFor(() => expect(screen.getAllByText("Metni oku").length).toBe(2));

    me = makeMe({ verified: false, onboarded: false });
    await fireEvent.press(screen.getByRole("button", { name: "Hesap oluştur" }));
    await screen.findByText("E-postanı doğrula");
    expect(last(calls, "POST /api/v1/auth/register")?.body).toMatchObject({
      signup_intent: "trainer",
      accept_terms: true,
      display_name: "Deniz Ak",
    });
    const grants = calls.filter((c) => c.path === "/api/v1/me/consents");
    expect(grants.map((g) => g.body)).toEqual([
      { scope: "health_data", text_version: "v1", text_sha256: "h1" },
    ]);
    expect(await SecureStore.getItemAsync(REFRESH_KEY)).toBe("r1");
  });
});

describe("onboarding", () => {
  it("saves each answered step, skips without saving, and completes", async () => {
    await signedIn();
    let me = makeMe({ onboarded: false });
    const calls = fakeApi({
      "POST /api/v1/auth/refresh": () => [200, PAIR],
      "GET /api/v1/me": () => [200, me],
      "GET /api/v1/catalog": () => [200, CATALOG],
      "GET /api/v1/coaches": () => [200, []],
      "PATCH /api/v1/me/profile": () => [200, me],
      "POST /api/v1/me/profile/complete": () => {
        me = makeMe();
        return [200, me];
      },
    });
    await start();
    await screen.findByText("Hedefin ne?");
    await fireEvent.press(screen.getByRole("checkbox", { name: /Esneklik/ }));
    await fireEvent.press(screen.getByRole("button", { name: "Devam" }));
    await screen.findByText("Seni biraz tanıyalım");
    expect(last(calls, "PATCH /api/v1/me/profile")?.body).toEqual({ goals: ["muscle", "mobility"] });

    const patches = () => calls.filter((c) => c.method === "PATCH").length;
    const before = patches();
    await fireEvent.press(screen.getByRole("button", { name: "Şimdilik geç" }));
    await screen.findByText("Hangi dalları seviyorsun?");
    expect(patches()).toBe(before);
    // sport → place → equip → coach → done
    for (const title of ["Nerede antrenman yapacaksın?", "Evinde neler var?", "Koçunu seç", "Hazırsın!"]) {
      await fireEvent.press(screen.getByRole("button", { name: "Devam" }));
      await screen.findByText(title);
    }
    await fireEvent.press(screen.getByRole("button", { name: "Programıma geç" }));
    await waitFor(() => expect(screen).toHavePathname("/"));
    expect(last(calls, "PATCH /api/v1/me/profile")?.body).toEqual({ coach: "lina" }); // mobility → Lina
  });
});

describe("profile and mode", () => {
  it("switches an approved trainer to the trainer tabs and remembers it", async () => {
    await signedIn();
    fakeApi({
      "POST /api/v1/auth/refresh": () => [200, PAIR],
      "GET /api/v1/me": () => [200, makeMe({ trainer: "approved" })],
    });
    await start("/profile");
    await screen.findByText("Hesabındaki profiller");
    expect(screen.getByRole("radio", { name: /Eğitmen profili/ }).props.accessibilityState).toMatchObject({
      checked: true,
    });
    await fireEvent.press(screen.getByRole("button", { name: "Eğitmen moduna geç" }));
    await screen.findByText("Eğitmen moduna geçildi");
    await fireEvent.press(screen.getByRole("button", { name: "Eğitmen ana ekranına git" }));
    await waitFor(() => expect(screen).toHavePathname("/trainer"));
    expect(screen.getByRole("tab", { name: "Talepler" })).toBeTruthy();
    expect(await SecureStore.getItemAsync("forma.mode")).toBe("trainer");
  });

  it("offers no trainer mode to a member and explains how to become one", async () => {
    await signedIn();
    fakeApi({
      "POST /api/v1/auth/refresh": () => [200, PAIR],
      "GET /api/v1/me": () => [200, makeMe({ trainer: "pending" })],
    });
    await start("/profile");
    await screen.findByText("Eğitmen başvurun inceleniyor.");
    expect(screen.getAllByRole("radio")).toHaveLength(1);
    expect(screen.queryByRole("button", { name: "Eğitmen moduna geç" })).toBeNull();
  });
});

describe("privacy", () => {
  it("asks before withdrawing a consent, then deletes it", async () => {
    await signedIn();
    const alert = jest.spyOn(Alert, "alert").mockImplementation((_t, _m, buttons) => {
      buttons?.find((b) => b.style === "destructive")?.onPress?.();
    });
    const calls = fakeApi({
      "POST /api/v1/auth/refresh": () => [200, PAIR],
      "GET /api/v1/me": () => [200, makeMe()],
      "GET /api/v1/consent-texts": () => [200, []],
      "GET /api/v1/me/consents": () => [
        200,
        { scopes: { health_data: { granted_at: "2026-03-01T10:00:00Z" } } },
      ],
      "GET /api/v1/me/consents/history": () => [200, []],
      "DELETE /api/v1/me/consents/health_data": () => [204],
    });
    await start("/settings/privacy");
    const health = await screen.findByLabelText("Sağlık verisi işleme");
    expect(screen.getByText("Verildi · 1 Mart 2026")).toBeTruthy();
    await act(async () => fireEvent(health, "valueChange", false));
    await waitFor(() => expect(last(calls, "DELETE /api/v1/me/consents/health_data")).toBeTruthy());
    expect(alert).toHaveBeenCalledWith(
      "",
      expect.stringContaining("Rızayı geri çekersen"),
      expect.any(Array),
      expect.anything(),
    );
    alert.mockRestore();
  });
});
