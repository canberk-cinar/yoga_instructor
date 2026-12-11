import { session } from "./api";

/** POST multipart with upload progress (fetch has none). Retries once after a token refresh. */
export function uploadWithProgress<T>(
  url: string,
  form: FormData,
  onProgress: (pct: number) => void,
): Promise<T> {
  const send = (): Promise<{ status: number; body: unknown }> =>
    new Promise((resolve, reject) => {
      const xhr = new XMLHttpRequest();
      xhr.open("POST", url);
      xhr.withCredentials = true;
      const token = session.accessToken;
      if (token) xhr.setRequestHeader("Authorization", `Bearer ${token}`);
      for (const [k, v] of Object.entries(session.headers)) xhr.setRequestHeader(k, v);
      xhr.upload.onprogress = (e) => {
        if (e.lengthComputable) onProgress(Math.round((100 * e.loaded) / e.total));
      };
      xhr.onload = () => {
        let body: unknown;
        try {
          body = JSON.parse(xhr.responseText);
        } catch {
          body = null;
        }
        resolve({ status: xhr.status, body });
      };
      xhr.onerror = () => reject(new Error("network"));
      xhr.send(form);
    });
  return send().then(async (r) => {
    let res = r;
    if (res.status === 401 && (await session.refresh())) res = await send();
    if (res.status >= 200 && res.status < 300) return res.body as T;
    const detail = (res.body as { detail?: unknown } | null)?.detail;
    throw Object.assign(new Error(`HTTP ${res.status}`), { status: res.status, detail });
  });
}
