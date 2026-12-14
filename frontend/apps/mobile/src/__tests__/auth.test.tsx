import { QueryClientProvider } from "@tanstack/react-query";
import { act, render, screen, waitFor } from "@testing-library/react-native";
import * as SecureStore from "expo-secure-store";
import { type ReactNode, useEffect } from "react";
import { Text } from "react-native";

import { makeQueryClient, REFRESH_KEY, resolveBaseUrl, secureRefreshStore } from "../lib/api";
import { AuthProvider, greetingKey, useAuth } from "../lib/auth";

const store = SecureStore as unknown as { __reset: () => void };

const ME = {
  user: { user_id: "u1", email: "deniz@example.com", display_name: "Deniz Ak", role: "member" },
  profile: { theme: "system" },
  trainer: { status: "approved", published: true },
};

type Handler = (url: string, init: { method: string; body: string | null }) => [number, unknown];

/** Replaces fetch; openapi-fetch hands it a Request, the session's refresh call a URL string. */
function mockFetch(handler: Handler) {
  const calls: { url: string; method: string; body: string | null }[] = [];
  globalThis.fetch = jest.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const req = typeof input === "object" && "url" in input ? (input as Request) : null;
    const url = req ? req.url : String(input);
    const method = req ? req.method : (init?.method ?? "GET");
    const body = req ? await req.text() : ((init?.body as string | undefined) ?? null);
    calls.push({ url, method, body: body || null });
    const [status, json] = handler(url, { method, body: body || null });
    return new Response(json === undefined ? null : JSON.stringify(json), {
      status,
      headers: { "Content-Type": "application/json" },
    });
  }) as typeof fetch;
  return calls;
}

let auth: ReturnType<typeof useAuth>;
const capture = (v: ReturnType<typeof useAuth>) => {
  auth = v;
};
function Probe() {
  const value = useAuth();
  useEffect(() => capture(value));
  return <Text>{`${value.status}:${value.mode}`}</Text>;
}

beforeEach(() => store.__reset());

describe("api", () => {
  it("finds the API next to the dev server, unless told", () => {
    expect(resolveBaseUrl("https://api.forma.app/", undefined, "ios")).toBe("https://api.forma.app");
    expect(resolveBaseUrl(undefined, "192.168.1.20:8081", "android")).toBe("http://192.168.1.20:8000");
    expect(resolveBaseUrl(undefined, "192.168.1.20:8081", "web")).toBe("http://localhost:8000");
  });

  it("keeps the refresh token in the keystore", async () => {
    await secureRefreshStore.save("r1");
    expect(await SecureStore.getItemAsync(REFRESH_KEY)).toBe("r1");
    await secureRefreshStore.save(null);
    expect(await secureRefreshStore.load()).toBeNull();
  });
});

function App({ children }: { children: ReactNode }) {
  return (
    <QueryClientProvider client={makeQueryClient()}>
      <AuthProvider>{children}</AuthProvider>
    </QueryClientProvider>
  );
}

describe("AuthProvider", () => {
  it("starts signed out without a stored token, and never calls the server", async () => {
    const calls = mockFetch(() => [500, {}]);
    await render(
      <App>
        <Probe />
      </App>,
    );
    await screen.findByText("anonymous:member");
    expect(calls).toHaveLength(0);
  });

  it("restores the session with the stored token, rotates it, and switches modes", async () => {
    await SecureStore.setItemAsync(REFRESH_KEY, "old");
    const calls = mockFetch((url) => {
      if (url.endsWith("/auth/refresh"))
        return [200, { access_token: "a1", refresh_token: "new", expires_in: 900 }];
      if (url.endsWith("/api/v1/me")) return [200, ME];
      return [404, {}];
    });
    await render(
      <App>
        <Probe />
      </App>,
    );
    await screen.findByText("ready:member");
    expect(JSON.parse(calls[0]!.body!)).toEqual({ refresh_token: "old" });
    expect(await SecureStore.getItemAsync(REFRESH_KEY)).toBe("new");
    expect(auth.canTrain).toBe(true);
    await act(() => auth.setMode("trainer"));
    await screen.findByText("ready:trainer");
  });

  it("drops a token the server rejects", async () => {
    await SecureStore.setItemAsync(REFRESH_KEY, "revoked");
    mockFetch(() => [401, { detail: "Invalid refresh token" }]);
    await render(
      <App>
        <Probe />
      </App>,
    );
    await screen.findByText("anonymous:member");
    expect(await SecureStore.getItemAsync(REFRESH_KEY)).toBeNull();
  });

  it("signs in, then out (revoking the token on the server)", async () => {
    const calls = mockFetch((url) => {
      if (url.endsWith("/auth/login"))
        return [200, { access_token: "a1", refresh_token: "r1", expires_in: 900 }];
      if (url.endsWith("/api/v1/me")) return [200, { ...ME, trainer: { status: "none", published: false } }];
      if (url.endsWith("/auth/logout")) return [204, undefined];
      return [404, {}];
    });
    await render(
      <App>
        <Probe />
      </App>,
    );
    await screen.findByText("anonymous:member");
    await act(() => auth.login("deniz@example.com", "secret-123"));
    await screen.findByText("ready:member");
    expect(await SecureStore.getItemAsync(REFRESH_KEY)).toBe("r1");
    await act(() => auth.setMode("trainer")); // not a trainer: stays a member
    await screen.findByText("ready:member");
    expect(auth.mode).toBe("member");

    await act(() => auth.logout());
    await waitFor(() => expect(screen.getByText("anonymous:member")).toBeTruthy());
    const out = calls.find((c) => c.url.endsWith("/auth/logout"))!;
    expect(JSON.parse(out.body!)).toEqual({ refresh_token: "r1" });
    expect(await SecureStore.getItemAsync(REFRESH_KEY)).toBeNull();
  });
});

describe("greeting", () => {
  it("follows the hour", () => {
    expect([greetingKey(7), greetingKey(13), greetingKey(21), greetingKey(2)]).toEqual([
      "morning",
      "day",
      "evening",
      "evening",
    ]);
  });
});
