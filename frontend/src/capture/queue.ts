import { L } from "../i18n";
/** Cola local de capturas en IndexedDB. Sobrevive a cierres de la app y a la falta de señal. */
import { api, ApiError, token } from "../api";

export interface Capture {
  client_uuid: string; area_id: string; area_name: string; captured_at: string; lat: string; lon: string;
  accuracy: string; note: string; distance?: string; signals?: string; relation?: string; inspection_id?: string; inspection_code?: string; photo: Blob; photo_name: string; photo_type: string; photo_sha256: string;
  record_hash: string; device_info: string; /** «prueba»: hecha en modo revisión, se queda en este dispositivo y nunca se envía. */ status: "pendiente" | "enviada" | "error" | "prueba";
  error?: string; server?: { received_at?: string; hash_coincide?: boolean; marcas?: string[]; duplicado?: boolean; observation_id?: string; inspeccion?: { codigo: string; distancia_m?: number | null; dentro?: boolean | null; error?: string } | null };
}

const DB = "satgrd-captura";
let dbp: Promise<IDBDatabase> | null = null;

function db(): Promise<IDBDatabase> {
  if (!dbp) dbp = new Promise((res, rej) => {
    const r = indexedDB.open(DB, 1);
    r.onupgradeneeded = () => {
      r.result.createObjectStore("captures", { keyPath: "client_uuid" });
      r.result.createObjectStore("kv");
    };
    r.onsuccess = () => res(r.result);
    r.onerror = () => rej(r.error);
  });
  return dbp;
}

function tx<T>(store: string, mode: IDBTransactionMode, fn: (s: IDBObjectStore) => IDBRequest<T>): Promise<T> {
  return db().then((d) => new Promise<T>((res, rej) => {
    const t = d.transaction(store, mode);
    const req = fn(t.objectStore(store));
    t.oncomplete = () => res(req.result);
    t.onerror = () => rej(t.error);
    t.onabort = () => rej(t.error ?? new Error(L("Transacción abortada (¿almacenamiento lleno?)", "Transaction aborted (is storage full?)")));
  }));
}

export const queue = {
  put: (c: Capture) => tx("captures", "readwrite", (s) => s.put(c)),
  all: () => tx<Capture[]>("captures", "readonly", (s) => s.getAll()),
  remove: (id: string) => tx("captures", "readwrite", (s) => s.delete(id)),
  setKV: (k: string, v: unknown) => tx("kv", "readwrite", (s) => s.put(v, k)),
  getKV: <T>(k: string) => tx<T>("kv", "readonly", (s) => s.get(k) as IDBRequest<T>),
};

export type SyncResult = { sent: number; failed: number; stopped?: string };

let running = false;
/** Envía las capturas pendientes, una a una. Se detiene sin perder nada si no hay red o sesión. */
export async function syncPending(onProgress?: () => void): Promise<SyncResult> {
  if (running) return { sent: 0, failed: 0, stopped: L("Ya hay una sincronización en curso", "A sync is already running") };
  running = true;
  let sent = 0, failed = 0;
  try {
    if (!navigator.onLine) return { sent, failed, stopped: L("Sin conexión", "Offline") };
    if (!token.get()) return { sent, failed, stopped: L("Inicie sesión para enviar", "Sign in to send") };
    const pending = (await queue.all()).filter((c) => c.status === "pendiente" || c.status === "error").sort((a, b) => a.captured_at.localeCompare(b.captured_at));
    for (const c of pending) {
      const f = new FormData();
      f.append("file", new File([c.photo], c.photo_name, { type: c.photo_type }));
      for (const k of ["client_uuid", "captured_at", "lat", "lon", "accuracy", "note", "device_info"] as const) f.append(k, c[k]);
      f.append("device_sha256", c.photo_sha256);
      f.append("device_record_hash", c.record_hash);
      f.append("distance", c.distance ?? "");
      f.append("relation", c.relation ?? "");
      if (c.signals && c.area_id) f.append("signals", c.signals);
      if (c.inspection_id && c.area_id) f.append("inspection_id", c.inspection_id);
      try {
        if (!c.area_id) {
          // Sitio nuevo: llega sin área y espera en OBSERVAR a que se cree o elija el área.
          const r = await api.post<{ duplicado: boolean; hash_coincide?: boolean; marcas?: string[]; captura: { id: string; received_at: string; hash_match: boolean; integrity_flags: string[] } }>("/field-captures", f);
          c.server = { received_at: r.captura.received_at, hash_coincide: r.hash_coincide ?? r.captura.hash_match,
            marcas: r.marcas ?? r.captura.integrity_flags, duplicado: r.duplicado };
        } else {
          const r = await api.post<{ duplicado: boolean; hash_coincide?: boolean; marcas?: string[]; inspeccion?: { codigo: string; distancia_m?: number | null; dentro?: boolean | null; error?: string } | null; observation: { id: string; received_at: string; evidence: { hash_match: boolean | null }[]; integrity_flags: string[] } }>(`/areas/${c.area_id}/field-captures`, f);
          c.server = { received_at: r.observation.received_at, hash_coincide: r.hash_coincide ?? r.observation.evidence[0]?.hash_match ?? undefined,
            marcas: r.marcas ?? r.observation.integrity_flags, duplicado: r.duplicado, observation_id: r.observation.id, inspeccion: r.inspeccion ?? null };
        }
        c.status = "enviada";
        c.error = undefined;
        await queue.put(c);
        sent++;
      } catch (e) {
        const err = e as ApiError;
        if (err.status === 0) return { sent, failed, stopped: L("Se perdió la conexión; se reintentará", "Connection lost; it will retry") };
        if (err.status === 401) return { sent, failed, stopped: L("La sesión expiró: inicie sesión para enviar (las capturas siguen guardadas)", "The session expired: sign in to send (captures are still saved)") };
        c.status = "error"; c.error = err.message; await queue.put(c); failed++;
      }
      onProgress?.();
    }
    return { sent, failed };
  } finally { running = false; }
}
