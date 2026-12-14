/**
 * Session handling shared by web and mobile. The platform decides where the refresh token lives:
 * - web: an httpOnly cookie (header X-Auth-Transport: cookie); this code never sees the token;
 * - mobile: secure storage, passed in the body.
 * The access token only ever lives in memory here.
 */
import type { Middleware } from "openapi-fetch";

export interface TokenPair {
  access_token: string;
  refresh_token?: string | null;
  expires_in: number;
}

export interface RefreshStore {
  /** Body token for the refresh call, or null for cookie transport. */
  load(): Promise<string | null>;
  save(token: string | null | undefined): Promise<void>;
  clear(): Promise<void>;
}

/** Web: the cookie holds the token, nothing to store client-side. */
export const cookieStore: RefreshStore = {
  load: async () => null,
  save: async () => {},
  clear: async () => {},
};

export interface SessionOptions {
  baseUrl: string;
  store: RefreshStore;
  /** "cookie" on the web, "body" on mobile. */
  transport: "cookie" | "body";
  fetch?: typeof fetch;
  onSignedOut?: () => void;
}

const AUTH_PATH = "/api/v1/auth/";

export class Session {
  private access: string | null = null;
  private refreshing: Promise<boolean> | null = null;

  constructor(private readonly opts: SessionOptions) {}

  get accessToken(): string | null {
    return this.access;
  }

  get headers(): Record<string, string> {
    return this.opts.transport === "cookie" ? { "X-Auth-Transport": "cookie" } : {};
  }

  /** Store a fresh pair from login / register / refresh. */
  async accept(pair: TokenPair): Promise<void> {
    this.access = pair.access_token;
    if (this.opts.transport === "body") await this.opts.store.save(pair.refresh_token);
  }

  /** Rotate the refresh token; true when a new access token was obtained. Concurrent callers share one call. */
  refresh(): Promise<boolean> {
    this.refreshing ??= this.doRefresh().finally(() => {
      this.refreshing = null;
    });
    return this.refreshing;
  }

  private async doRefresh(): Promise<boolean> {
    const body = this.opts.transport === "body" ? await this.opts.store.load() : null;
    if (this.opts.transport === "body" && !body) return false;
    const doFetch = this.opts.fetch ?? ((input, init) => globalThis.fetch(input, init));
    try {
      const res = await doFetch(`${this.opts.baseUrl}${AUTH_PATH}refresh`, {
        method: "POST",
        credentials: "include",
        headers: { ...this.headers, ...(body ? { "Content-Type": "application/json" } : {}) },
        body: body ? JSON.stringify({ refresh_token: body }) : undefined,
      });
      if (!res.ok) {
        // Only a rejection ends the session: a server fault or a rate limit must not sign out.
        if (res.status < 500 && res.status !== 429) await this.signOutLocally();
        return false;
      }
      await this.accept((await res.json()) as TokenPair);
      return true;
    } catch {
      return false; // offline: keep the stored token
    }
  }

  async signOutLocally(): Promise<void> {
    this.access = null;
    await this.opts.store.clear();
    this.opts.onSignedOut?.();
  }

  /** openapi-fetch middleware: bearer token, cookie transport header, one refresh-and-retry on 401. */
  middleware(): Middleware {
    const access = () => this.access;
    const headers = () => this.headers;
    const refresh = () => this.refresh();
    const doFetch = this.opts.fetch ?? ((r: Request) => globalThis.fetch(r));
    // Sending a request consumes its body, so the copy for the retry has to be taken before.
    const spares = new WeakMap<Request, Request>();
    return {
      onRequest({ request }) {
        const token = access();
        if (token) request.headers.set("Authorization", `Bearer ${token}`);
        for (const [k, v] of Object.entries(headers())) request.headers.set(k, v);
        if (token) spares.set(request, request.clone());
        return request;
      },
      async onResponse({ request, response }) {
        // A plain string check: React Native's URL polyfill has no `pathname`.
        const isAuthCall = request.url.replace(/^[a-z]+:\/\/[^/]+/i, "").startsWith(AUTH_PATH);
        if (response.status !== 401 || isAuthCall || !access()) return response;
        if (!(await refresh())) return response;
        const retry = spares.get(request) ?? request.clone();
        retry.headers.set("Authorization", `Bearer ${access()}`);
        return doFetch(retry);
      },
    };
  }
}
