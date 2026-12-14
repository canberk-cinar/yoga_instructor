/**
 * Mobile API client. Unlike the web (httpOnly cookie), the phone keeps the refresh token in the
 * platform keystore (iOS Keychain / Android Keystore via expo-secure-store) and sends it in the
 * request body. The access token only ever lives in memory.
 */
import { createApi } from "@forma/shared/api";
import { type RefreshStore, Session } from "@forma/shared/auth";
import { QueryClient } from "@tanstack/react-query";
import Constants from "expo-constants";
import * as SecureStore from "expo-secure-store";
import { Platform } from "react-native";

import { clearOffline } from "./offline";

export const REFRESH_KEY = "forma.refresh";

/**
 * EXPO_PUBLIC_API_URL wins. In development without it, the API is assumed on port 8000 of the
 * machine that serves the bundle (Expo's hostUri), so a phone on the same Wi-Fi reaches it.
 */
export function resolveBaseUrl(
  explicit: string | undefined,
  hostUri: string | undefined,
  os: string,
): string {
  if (explicit) return explicit.replace(/\/$/, "");
  const host = hostUri?.split(":")[0];
  if (host && os !== "web") return `http://${host}:8000`;
  return "http://localhost:8000";
}

export const baseUrl = resolveBaseUrl(
  process.env.EXPO_PUBLIC_API_URL,
  Constants.expoConfig?.hostUri,
  Platform.OS,
);

/** Keystore-backed: readable after the first unlock, never synced to other devices or backups. */
export const secureRefreshStore: RefreshStore = {
  load: () => SecureStore.getItemAsync(REFRESH_KEY),
  save: async (token) => {
    if (token)
      await SecureStore.setItemAsync(REFRESH_KEY, token, {
        keychainAccessible: SecureStore.AFTER_FIRST_UNLOCK_THIS_DEVICE_ONLY,
      });
    else await SecureStore.deleteItemAsync(REFRESH_KEY);
  },
  clear: () => {
    clearOffline(); // every way of ending a session comes through here
    return SecureStore.deleteItemAsync(REFRESH_KEY);
  },
};

/** The browser preview (expo start --web) has no keystore: the session lasts until a reload. */
function memoryStore(): RefreshStore {
  let token: string | null = null;
  return {
    load: async () => token,
    save: async (t) => void (token = t ?? null),
    clear: async () => void (token = null),
  };
}

export const refreshStore = Platform.OS === "web" ? memoryStore() : secureRefreshStore;

// Looked up per call, so tests can replace globalThis.fetch.
const lazyFetch: typeof fetch = (input, init) => globalThis.fetch(input, init);

export const session = new Session({ baseUrl, store: refreshStore, transport: "body", fetch: lazyFetch });

export const api = createApi({ baseUrl, middleware: session.middleware(), fetch: lazyFetch });

export function makeQueryClient() {
  const client = new QueryClient({ defaultOptions: { queries: { staleTime: 30_000, retry: 1 } } });
  // Kept for the whole run: offline they come from the saved copy and cannot be fetched again.
  client.setQueryDefaults(["program"], { gcTime: Infinity });
  client.setQueryDefaults(["today"], { gcTime: Infinity });
  return client;
}
