import { L } from "./i18n";
const BASE = (import.meta.env.VITE_API_URL as string | undefined) || "/api";
const KEY = "satgrd.token";

export class ApiError extends Error {
  status: number;
  details?: unknown;
  constructor(status: number, message: string, details?: unknown) {
    super(message);
    this.status = status;
    this.details = details;
  }
}

export const token = {
  get: () => { try { return localStorage.getItem(KEY); } catch { return null; } },
  set: (t: string) => { try { localStorage.setItem(KEY, t); } catch { /* almacenamiento no disponible */ } },
  clear: () => { try { localStorage.removeItem(KEY); } catch { /* idem */ } },
};

let onUnauthorized: () => void = () => {};
export const setUnauthorizedHandler = (fn: () => void) => { onUnauthorized = fn; };

function message(body: unknown, status: number): { msg: string; details?: unknown } {
  if (body && typeof body === "object" && "detail" in body) {
    const d = (body as { detail: unknown; errores?: { campo: string; mensaje: string }[] }).detail;
    const errs = (body as { errores?: { campo: string; mensaje: string }[] }).errores;
    if (errs?.length) return { msg: `${d}: ${errs.map((e) => `${e.campo} — ${e.mensaje}`).join("; ")}`, details: errs };
    if (typeof d === "string") return { msg: d };
    if (d && typeof d === "object" && "mensaje" in d) {
      const dd = d as { mensaje: string; errores?: { fila: number; error: string }[] };
      return { msg: `${dd.mensaje}${dd.errores ? ": " + dd.errores.map((e) => `fila ${e.fila}: ${e.error}`).join("; ") : ""}`, details: dd };
    }
  }
  return { msg: status === 0 ? "No se pudo contactar con el servidor" : `Error HTTP ${status}` };
}

async function request<T>(method: string, path: string, body?: unknown, raw = false): Promise<T> {
  const headers: Record<string, string> = {};
  const t = token.get();
  if (t) headers.Authorization = `Bearer ${t}`;
  let payload: BodyInit | undefined;
  if (body instanceof FormData) payload = body;
  else if (body !== undefined) { headers["Content-Type"] = "application/json"; payload = JSON.stringify(body); }
  let res: Response;
  try {
    res = await fetch(`${BASE}${path}`, { method, headers, body: payload });
  } catch {
    throw new ApiError(0, L("No se pudo contactar con el servidor de SAT-GRD. ¿Está en marcha el backend?", "Could not reach the SAT-GRD server. Is the backend running?"));
  }
  if (res.status === 401 && !path.startsWith("/auth/login")) { token.clear(); onUnauthorized(); }
  if (!res.ok) {
    let b: unknown = null;
    try { b = await res.json(); } catch { /* cuerpo no JSON */ }
    const { msg, details } = message(b, res.status);
    throw new ApiError(res.status, msg, details);
  }
  if (raw) return res as unknown as T;
  if (res.status === 204) return undefined as T;
  return res.json() as Promise<T>;
}

export const api = {
  get: <T>(p: string) => request<T>("GET", p),
  post: <T>(p: string, b?: unknown) => request<T>("POST", p, b ?? {}),
  patch: <T>(p: string, b: unknown) => request<T>("PATCH", p, b),
  put: <T>(p: string, b: unknown) => request<T>("PUT", p, b),
  del: (p: string) => request<void>("DELETE", p),
  upload: <T>(p: string, file: File) => { const f = new FormData(); f.append("file", file); return request<T>("POST", p, f); },
  blob: async (p: string) => (await request<Response>("GET", p, undefined, true)).blob(),
  async download(p: string, fallback: string) {
    const res = await request<Response>("GET", p, undefined, true);
    const cd = res.headers.get("Content-Disposition") ?? "";
    const name = /filename="([^"]+)"/.exec(cd)?.[1] ?? fallback;
    const url = URL.createObjectURL(await res.blob());
    const a = document.createElement("a");
    a.href = url; a.download = name; document.body.appendChild(a); a.click(); a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 5000);
  },
};

const blobCache = new Map<string, Promise<string>>();
/** Descarga con un reintento; si falla, no queda en caché para que la próxima vez se vuelva a pedir. */
function cachedBlob(key: string, path: string): Promise<string> {
  if (!blobCache.has(key)) {
    const p = api.blob(path).catch(() => new Promise<Blob>((r) => setTimeout(r, 2500)).then(() => api.blob(path)))
      .then((b) => URL.createObjectURL(b));
    p.catch(() => blobCache.delete(key));
    blobCache.set(key, p);
  }
  return blobCache.get(key)!;
}
export function evidenceUrl(id: string): Promise<string> {
  return cachedBlob(id, `/evidence/${id}/file?vista=1`);
}
/** Miniatura (360 px) para las tiras de fotos: carga mucho más rápido que la foto entera. */
export function evidenceThumbUrl(id: string): Promise<string> {
  return cachedBlob(`mini:${id}`, `/evidence/${id}/file?mini=1`);
}
