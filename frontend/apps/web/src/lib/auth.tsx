import { ApiError, type Schemas, unwrap } from "@forma/shared/api";
import type { Me } from "@forma/shared/domain";
import { createContext, type ReactNode, useCallback, useContext, useEffect, useMemo, useState } from "react";

import { api, session } from "./api";

type Status = "loading" | "anonymous" | "ready";

interface AuthValue {
  status: Status;
  me: Me | null;
  /** Replace the cached account (after PATCH /me/profile and similar). */
  setMe: (me: Me) => void;
  reload: () => Promise<Me | null>;
  login: (email: string, password: string) => Promise<void>;
  register: (body: RegisterBody) => Promise<void>;
  logout: () => Promise<void>;
}

export type RegisterBody = Schemas["RegisterIn"];

const AuthContext = createContext<AuthValue | null>(null);

export function applyTheme(theme: string | undefined) {
  const root = document.documentElement;
  if (theme === "light" || theme === "dark") root.setAttribute("data-theme", theme);
  else root.removeAttribute("data-theme");
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [status, setStatus] = useState<Status>("loading");
  const [me, setMeState] = useState<Me | null>(null);

  const setMe = useCallback((next: Me) => {
    setMeState(next);
    setStatus("ready");
    applyTheme(next.profile.theme);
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
      const ok = await session.refresh(); // restores the session from the cookie, if any
      if (cancelled) return;
      if (!ok) {
        setStatus("anonymous");
        return;
      }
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
    await api.POST("/api/v1/auth/logout", {}).catch(() => undefined);
    await session.signOutLocally();
    setMeState(null);
    setStatus("anonymous");
    applyTheme(undefined);
  }, []);

  const value = useMemo(
    () => ({ status, me, setMe, reload, login, register, logout }),
    [status, me, setMe, reload, login, register, logout],
  );
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthValue {
  const v = useContext(AuthContext);
  if (!v) throw new Error("useAuth outside AuthProvider");
  return v;
}

/** Where a signed-in account must go before the app: verify e-mail, then onboarding. */
export function gateFor(me: Me): "/verify-email" | "/onboarding" | null {
  if (!me.user.email_verified) return "/verify-email";
  if (!me.profile.onboarding_completed_at) return "/onboarding";
  return null;
}
