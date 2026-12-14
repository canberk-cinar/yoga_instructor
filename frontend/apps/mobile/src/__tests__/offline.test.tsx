/** M10: the saved copy (what is stored, when it is shown, when it is deleted) and web links. */
import { act, fireEvent, screen, waitFor } from "@testing-library/react-native";
import { File } from "expo-file-system";
import { renderRouter } from "expo-router/testing-library";
import * as SecureStore from "expo-secure-store";

import { REFRESH_KEY, refreshStore } from "../lib/api";
import { isoDay } from "../lib/training";
import { fromWebLink } from "../lib/links";
import { loadOffline, saveAccount, savePlan } from "../lib/offline";
import { fakeApi, makeMe, PAIR } from "../test-api";

const store = SecureStore as unknown as { __reset: () => void };
const disk = File as unknown as { __reset: () => void };

const PROGRAM = {
  title: "Aralık programı",
  coach: "atlas",
  starts_on: isoDay(new Date()),
  ends_on: isoDay(new Date()),
  sessions: [
    {
      session_id: "s1",
      scheduled_on: isoDay(new Date()),
      day_type: "lower",
      title: "Alt Vücut Kuvvet",
      minutes: 55,
      done: false,
      note: null,
      items: [],
    },
  ],
};
const account = () => {
  const me = makeMe();
  return { ...me, profile: { ...me.profile, phone: "+90 555 000 00 00", pain_areas: ["knee"] } };
};
function noNetwork() {
  globalThis.fetch = jest.fn(async () => {
    throw new TypeError("Network request failed");
  }) as typeof fetch;
}
const backend = () =>
  fakeApi({
    "POST /api/v1/auth/refresh": () => [200, PAIR],
    "GET /api/v1/me": () => [200, account()],
    "GET /api/v1/program": () => [200, PROGRAM],
  });

beforeEach(async () => {
  store.__reset();
  disk.__reset();
  await SecureStore.setItemAsync(REFRESH_KEY, "stored");
});

test("the program is saved without contact details or pain areas, and deleted on sign-out", async () => {
  backend();
  await renderRouter("./app", { initialUrl: "/program" });
  await screen.findByText("Aralık programı");
  await waitFor(() => expect(loadOffline()?.program).toBeTruthy());
  const saved = loadOffline()!;
  expect(saved.me.user.email).toBe("");
  expect(saved.me.profile.phone).toBeNull();
  expect(saved.me.profile.pain_areas).toEqual([]);

  await act(async () => refreshStore.clear());
  expect(loadOffline()).toBeNull();
});

test("without a server the saved program opens, and reconnecting brings the app back", async () => {
  saveAccount(account() as never);
  savePlan({ program: PROGRAM });
  noNetwork();
  await renderRouter("./app", { initialUrl: "/program" });
  await screen.findByText("Aralık programı");
  screen.getByText("İnternet bağlantın yok. Son kaydettiğimiz bilgileri gösteriyoruz.");
  expect(await SecureStore.getItemAsync(REFRESH_KEY)).toBe("stored");

  backend();
  await act(async () => fireEvent.press(screen.getByRole("button", { name: "Yeniden bağlan" })));
  await waitFor(() => expect(screen.queryByRole("button", { name: "Yeniden bağlan" })).toBeNull());
  screen.getByText("Aralık programı");
});

test("with nothing saved it says offline instead of signing out", async () => {
  noNetwork();
  await renderRouter("./app", { initialUrl: "/program" });
  await screen.findByRole("button", { name: "Yeniden bağlan" });
  expect(screen.queryByRole("button", { name: "Giriş yap" })).toBeNull();
  expect(await SecureStore.getItemAsync(REFRESH_KEY)).toBe("stored");
});

test("another account does not inherit the saved program", () => {
  saveAccount(account() as never);
  savePlan({ program: PROGRAM });
  const other = account();
  saveAccount({ ...other, user: { ...other.user, user_id: "u2" } } as never);
  expect(loadOffline()?.program).toBeUndefined();
});

test("web links open the matching screen", () => {
  expect(fromWebLink("https://forma.example/consents/shorts")).toBe("/video-consents");
  expect(fromWebLink("forma://trainer/studio")).toBe("/open-trainer?to=shorts");
  expect(fromWebLink("forma:///trainer/library/")).toBe("/lessons");
  expect(fromWebLink("https://forma.example/chat?coach=lina")).toBe("/coach?coach=lina");
  // Same path on both: left as it came, token included.
  const reset = "https://forma.example/reset-password?token=abc";
  expect(fromWebLink(reset)).toBe(reset);
});
