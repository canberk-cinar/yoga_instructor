/**
 * Typed client for the FastAPI backend. Types come from the backend's OpenAPI document
 * (`openapi.json`, exported by backend/scripts/export_openapi.py) via `npm run gen:api`.
 *
 * Platform specifics (where tokens live) are injected: web keeps the access token in memory,
 * mobile in secure storage.
 */
import createClient, { type Middleware } from "openapi-fetch";

import type { components, paths } from "./schema";

export type { components, paths };
export type Schemas = components["schemas"];

export interface ApiOptions {
  baseUrl: string;
  /** Current access token, or null when signed out. */
  getAccessToken?: () => string | null;
  fetch?: typeof fetch;
}

/** Error body of every non-2xx response: {"detail": ...} (backend/src/routes/errors.py). */
export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly detail: unknown,
    readonly requestId: string | null,
  ) {
    super(typeof detail === "string" ? detail : `HTTP ${status}`);
    this.name = "ApiError";
  }
}

export function createApi(options: ApiOptions) {
  const client = createClient<paths>({
    baseUrl: options.baseUrl,
    ...(options.fetch ? { fetch: options.fetch } : {}),
  });
  const auth: Middleware = {
    onRequest({ request }) {
      const token = options.getAccessToken?.();
      if (token) request.headers.set("Authorization", `Bearer ${token}`);
      return request;
    },
  };
  client.use(auth);
  return client;
}

export type Api = ReturnType<typeof createApi>;

/** Unwraps an openapi-fetch result: the data, or an ApiError carrying the backend's detail. */
export async function unwrap<T>(
  call: Promise<{ data?: T; error?: unknown; response: Response }>,
): Promise<T> {
  const { data, error, response } = await call;
  if (!response.ok || data === undefined) {
    const detail = (error as { detail?: unknown } | undefined)?.detail ?? error;
    throw new ApiError(response.status, detail, response.headers.get("X-Request-ID"));
  }
  return data;
}
