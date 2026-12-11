import { createApi } from "@forma/shared/api";
import { cookieStore, Session } from "@forma/shared/auth";
import { QueryClient } from "@tanstack/react-query";

export const baseUrl = import.meta.env.VITE_API_URL ?? "http://localhost:8000";
/** Absolute URL for an API path the server hands out (signed media links). */
export const apiUrl = (path: string) => (path.startsWith("http") ? path : `${baseUrl}${path}`);
// Looked up per call (not captured at import), so tests can stub globalThis.fetch.
const lazyFetch: typeof fetch = (input, init) => globalThis.fetch(input, init);

/**
 * Web session: the refresh token lives in an httpOnly cookie (X-Auth-Transport: cookie), the
 * access token only in memory. A page reload restores the session with one refresh call.
 */
export const session = new Session({ baseUrl, store: cookieStore, transport: "cookie", fetch: lazyFetch });

export const api = createApi({
  baseUrl,
  middleware: session.middleware(),
  credentials: "include",
  fetch: lazyFetch,
});

export function makeQueryClient() {
  return new QueryClient({
    defaultOptions: {
      queries: { staleTime: 30_000, retry: 1, refetchOnWindowFocus: false },
    },
  });
}
