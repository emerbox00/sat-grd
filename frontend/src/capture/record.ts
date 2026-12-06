import { sha256Hex } from "../verify/core";

/** Debe coincidir carácter a carácter con backend/app/api/capture.py:canonical_record. */
/** La versión 2 añade si quien toma la foto es habitante o visitante del lugar. */
export function canonicalRecord(r: { client_uuid: string; area_id: string; captured_at: string; lat: string; lon: string; accuracy: string; photo_sha256: string; note: string; relation?: string }) {
  if (r.relation) return ["satgrd-captura/2", r.client_uuid, r.area_id, r.captured_at, r.lat, r.lon, r.accuracy, r.photo_sha256, r.relation, r.note].join("\n");
  return ["satgrd-captura/1", r.client_uuid, r.area_id, r.captured_at, r.lat, r.lon, r.accuracy, r.photo_sha256, r.note].join("\n");
}

export async function recordHash(r: Parameters<typeof canonicalRecord>[0]) {
  return sha256Hex(new TextEncoder().encode(canonicalRecord(r)));
}

export function newUuid(): string {
  if (typeof (globalThis.crypto as Crypto | undefined)?.randomUUID === "function" && globalThis.isSecureContext) return crypto.randomUUID();
  const b = crypto.getRandomValues(new Uint8Array(16));
  b[6] = (b[6] & 0x0f) | 0x40; b[8] = (b[8] & 0x3f) | 0x80;
  const h = Array.from(b, (x) => x.toString(16).padStart(2, "0")).join("");
  return `${h.slice(0, 8)}-${h.slice(8, 12)}-${h.slice(12, 16)}-${h.slice(16, 20)}-${h.slice(20)}`;
}
