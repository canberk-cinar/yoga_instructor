/**
 * Who is signed in, and which mode (member / trainer) the tab bar shows.
 *
 * Boot: one refresh call with the token from the keystore. Success → load /me; failure → the
 * welcome screen. A refresh the server rejects clears the stored token (Session.signOutLocally).
 */
import { ApiError, unwrap } from "@forma/shared/api";
import type { Me } from "@forma/shared/domain";
import { createContext, type ReactNode, useCallback, useContext, useEffect, useMemo, useState } from "react";

import { api, refreshStore, session } from "./api";

export type Status = "loading" | "anonymous" | "ready";
export type Mode = "member" | "trainer";

interface AuthValue {
  status: Status;
  me: Me | null;
  mode: Mode;
  /** Trainer mode exists only for approved trainers. */
  canTrain: boolean;
  setMode: (m: Mode) => void;
  login: (email: string, password: string) => Promise<void>;
  logout: () => Promise<void>;
  reload: () => Promise<Me | null>;
}

const AuthContext = createContext<AuthValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [status, setStatus] = useState<Status>("loading");
  const [me, setMe] = useState<Me | null>(null);
  const [mode, setMode] = useState<Mode>("member");

  const reload = useCallback(async () => {
    try {
      const next = await unwrap(api.GET("/api/v1/me"));
      setMe(next);
      setStatus("ready");
      return next;
    } catch (e) {
      if (e instanceof ApiError && e.status === 401) {
        await session.signOutLocally();
        setMe(null);
        setStatus("anonymous");
        return null;
      }
      throw e;
    }
  }, []);

  useEffect(() => {
    let cancelled = false;
    void (async () => {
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

  const logout = useCallback(async () => {
    const token = await refreshStore.load();
    // Revokes this login's refresh-token family on the server; signing out locally happens anyway.
    await api
      .POST("/api/v1/auth/logout", { body: token ? { refresh_token: token } : undefined })
      .catch(() => undefined);
    await session.signOutLocally();
    setMe(null);
    setMode("member");
    setStatus("anonymous");
  }, []);

  const canTrain = me?.trainer.status === "approved";
  const value = useMemo(
    () =>
      ({
        status,
        me,
        mode: canTrain ? mode : "member",
        canTrain,
        setMode,
        login,
        logout,
        reload,
      }) as AuthValue,
    [status, me, mode, canTrain, login, logout, reload],
  );
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthValue {
  const v = useContext(AuthContext);
  if (!v) throw new Error("useAuth outside AuthProvider");
  return v;
}

/** "Günaydın" before 12, "İyi günler" before 18, then "İyi akşamlar". */
export function greetingKey(hour: number): "morning" | "day" | "evening" {
  if (hour >= 5 && hour < 12) return "morning";
  if (hour >= 12 && hour < 18) return "day";
  return "evening";
}
