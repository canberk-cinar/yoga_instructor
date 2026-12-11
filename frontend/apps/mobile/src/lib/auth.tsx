/**
 * Who is signed in, which mode (member / trainer) the tab bar shows, and the account's language.
 *
 * Boot: one refresh call with the token from the keystore. Success → load /me; failure → the
 * welcome screen. A refresh the server rejects clears the stored token (Session.signOutLocally).
 * The mode is remembered on the device (not a secret, but the keystore is the one store we have).
 */
import { ApiError, type Schemas, unwrap } from "@forma/shared/api";
import type { Me } from "@forma/shared/domain";
import { defaultLocale, type Locale, type Messages, messages } from "@forma/shared/i18n";
import * as SecureStore from "expo-secure-store";
import { createContext, type ReactNode, useCallback, useContext, useEffect, useMemo, useState } from "react";

import { api, refreshStore, session } from "./api";

export type Status = "loading" | "anonymous" | "ready";
export type Mode = "member" | "trainer";
export type RegisterBody = Schemas["RegisterIn"];

export const MODE_KEY = "forma.mode";

interface AuthValue {
  status: Status;
  me: Me | null;
  mode: Mode;
  /** Trainer mode exists only for approved trainers. */
  canTrain: boolean;
  setMode: (m: Mode) => void;
  /** Replace the cached account (after PATCH /me/profile and similar). */
  setMe: (me: Me) => void;
  login: (email: string, password: string) => Promise<void>;
  register: (body: RegisterBody) => Promise<void>;
  logout: () => Promise<void>;
  reload: () => Promise<Me | null>;
}

const AuthContext = createContext<AuthValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [status, setStatus] = useState<Status>("loading");
  const [me, setMeState] = useState<Me | null>(null);
  const [mode, setModeState] = useState<Mode>("member");

  const setMe = useCallback((next: Me) => {
    setMeState(next);
    setStatus("ready");
  }, []);

  const setMode = useCallback((m: Mode) => {
    setModeState(m);
    void SecureStore.setItemAsync(MODE_KEY, m).catch(() => undefined);
  }, []);

  const reload = useCallback(async () => {
    try {
      const next = await unwrap(api.GET("/api/v1/me"));
      setMe(next);
      return next;
    } catch (e) {
      if (e instanceof ApiError && e.status === 401) {
        await session.signOutLocally();
        setMeState(null);
        setStatus("anonymous");
        return null;
      }
      throw e;
    }
  }, [setMe]);

  useEffect(() => {
    let cancelled = false;
    void (async () => {
      const saved = await SecureStore.getItemAsync(MODE_KEY).catch(() => null);
      if (!cancelled && saved === "trainer") setModeState("trainer");
      const ok = await session.refresh();
      if (cancelled) return;
      if (!ok) return setStatus("anonymous");
      await reload().catch(() => !cancelled && setStatus("anonymous"));
    })();
    return () => {
      cancelled = true;
    };
  }, [reload]);

  const login = useCallback(
    async (email: string, password: string) => {
      await session.accept(await unwrap(api.POST("/api/v1/auth/login", { body: { email, password } })));
      await reload();
    },
    [reload],
  );

  const register = useCallback(
    async (body: RegisterBody) => {
      await session.accept(await unwrap(api.POST("/api/v1/auth/register", { body })));
      await reload();
    },
    [reload],
  );

  const logout = useCallback(async () => {
    const token = await refreshStore.load();
    // Revokes this login's refresh-token family on the server; signing out locally happens anyway.
    await api
      .POST("/api/v1/auth/logout", { body: token ? { refresh_token: token } : undefined })
      .catch(() => undefined);
    await session.signOutLocally();
    await SecureStore.deleteItemAsync(MODE_KEY).catch(() => undefined);
    setMeState(null);
    setModeState("member");
    setStatus("anonymous");
  }, []);

  const canTrain = me?.trainer.status === "approved";
  const value = useMemo<AuthValue>(
    () => ({
      status,
      me,
      mode: canTrain ? mode : "member",
      canTrain,
      setMode,
      setMe,
      login,
      register,
      logout,
      reload,
    }),
    [status, me, mode, canTrain, setMode, setMe, login, register, logout, reload],
  );
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthValue {
  const v = useContext(AuthContext);
  if (!v) throw new Error("useAuth outside AuthProvider");
  return v;
}

/** The account's language (Settings › Profile), Turkish before sign-in and outside the provider. */
export function useT(): Messages {
  const locale = useContext(AuthContext)?.me?.profile.locale;
  return messages[(locale === "en" || locale === "tr" ? locale : defaultLocale) as Locale];
}

/** The account's locale tag for dates and numbers ("82,5 kg" in Turkish, "82.5 kg" in English). */
export function useLocale(): "tr-TR" | "en-GB" {
  return useContext(AuthContext)?.me?.profile.locale === "en" ? "en-GB" : "tr-TR";
}

/** "Günaydın" before 12, "İyi günler" before 18, then "İyi akşamlar". */
export function greetingKey(hour: number): "morning" | "day" | "evening" {
  if (hour >= 5 && hour < 12) return "morning";
  if (hour >= 12 && hour < 18) return "day";
  return "evening";
}
