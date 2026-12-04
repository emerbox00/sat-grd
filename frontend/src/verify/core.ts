import { L } from "../i18n";
/**
 * Verificación de expedientes SAT-GRD. Sin dependencias del DOM: se prueba con vitest
 * y la usa la página pública del verificador. Debe dar el mismo resultado que
 * backend/app/services/expediente.py:verify_dict.
 */
import * as ed from "@noble/ed25519";
import { sha256 as nobleSha256 } from "@noble/hashes/sha256";
import { sha512 } from "@noble/hashes/sha512";

ed.etc.sha512Sync = (...m) => sha512(ed.etc.concatBytes(...m));

export const GENESIS = "0".repeat(64);
const enc = new TextEncoder();

export interface ChainEntry { secuencia: number; tipo: string; contenido: string; hash_anterior: string; hash: string }
export interface Expediente {
  formato: string; version_formato: string; generado_en: string;
  instancia?: { nombre: string; url: string };
  area: { id: string; codigo: string; nombre: string; simulada: boolean };
  cadena: { total: number; cabeza: string; entradas: ChainEntry[] };
  firma: { algoritmo: string; clave_publica: string; huella: string; mensaje: string; firma: string };
  presentacion?: string;
}
export interface EvidenceInfo {
  evidencia_id: string; observacion_id: string; archivo: string; sha256: string; sha256_dispositivo: string | null;
  hash_coincide: boolean | null; fecha_recepcion: string; bytes: number;
}
export interface ObsInfo {
  observacion_id: string; version: number; reemplaza_a: string | null; variable: string; valor: number | null;
  unidad: string; fecha_captura: string; fecha_recepcion: string; origen: string; notas: string;
  geometria: { type: string; coordinates: number[] } | null; gps_precision_m: number | null;
  marcas_integridad: string[]; simulada: boolean;
}

const hex = (b: Uint8Array) => Array.from(b, (x) => x.toString(16).padStart(2, "0")).join("");
const b64 = (s: string) => Uint8Array.from(atob(s), (c) => c.charCodeAt(0));

export async function sha256Hex(data: Uint8Array): Promise<string> {
  const subtle = globalThis.crypto?.subtle;
  if (subtle) {
    try { return hex(new Uint8Array(await subtle.digest("SHA-256", data as Uint8Array<ArrayBuffer>))); } catch { /* contexto no seguro */ }
  }
  return hex(nobleSha256(data));
}

export async function entryHash(prev: string, contenido: string) {
  return sha256Hex(enc.encode(`${prev}\n${contenido}`));
}

export async function verifyChain(entries: ChainEntry[]): Promise<string[]> {
  const problems: string[] = [];
  let prev = GENESIS;
  for (let i = 0; i < entries.length; i++) {
    const e = entries[i];
    const n = i + 1;
    if (e.secuencia !== n) problems.push(L(`Registro ${n}: su número de orden dice ${e.secuencia}; falta o sobra un registro.`, `Record ${n}: its sequence number says ${e.secuencia}; a record is missing or extra.`));
    if (e.hash_anterior !== prev) problems.push(L(`Registro ${n}: no enlaza con el registro anterior.`, `Record ${n}: it does not link to the previous record.`));
    if ((await entryHash(e.hash_anterior, e.contenido)) !== e.hash) problems.push(L(`Registro ${n}: su contenido no corresponde a su hash; fue modificado.`, `Record ${n}: its content does not match its hash; it was modified.`));
    prev = e.hash;
  }
  return problems;
}

export function manifest(doc: Expediente) {
  const n = doc.cadena.entradas.length;
  const head = n ? doc.cadena.entradas[n - 1].hash : GENESIS;
  const base = `satgrd-expediente/${doc.version_formato}\narea:${doc.area.id}\ngenerado:${doc.generado_en}\nentradas:${n}\ncabeza:${head}`;
  if (doc.version_formato === "1.0") return base;
  // Desde 1.1 la presentación (imágenes georreferenciadas, análisis de la orilla, alertas) también va firmada.
  return `${base}\npresentacion:${hex(nobleSha256(enc.encode(doc.presentacion ?? "")))}`;
}

/** Presentación firmada (1.1). Solo se usa si la firma es válida. */
export interface Presentation {
  imagenes: Record<string, number[]>; nubosidad_pct: Record<string, number>; validas: Record<string, boolean>;
  linea_costa: Record<string, unknown> | null;
  alertas: { id: string; codigo: string; titulo: string; nivel: string; estado: string; creada: string }[];
}
export function presentation(doc: Expediente): Presentation | null {
  if (!doc.presentacion) return null;
  try { return JSON.parse(doc.presentacion) as Presentation; } catch { return null; }
}

export async function fingerprint(publicB64: string) {
  const h = (await sha256Hex(b64(publicB64))).slice(0, 32).toUpperCase();
  return h.match(/.{4}/g)!.join(" ");
}

export function verifySignature(doc: Expediente): { ok: boolean; motivo?: string } {
  const f = doc.firma;
  if (!f || f.algoritmo !== "Ed25519") return { ok: false, motivo: L("El expediente no trae una firma Ed25519.", "The case file has no Ed25519 signature.") };
  if (f.mensaje !== manifest(doc)) return { ok: false, motivo: L("Lo firmado no corresponde a la cadena de este expediente (se añadieron, quitaron o cambiaron registros después de firmar).", "What was signed does not match this case file’s chain (records were added, removed or changed after signing).") };
  try {
    return ed.verify(b64(f.firma), enc.encode(f.mensaje), b64(f.clave_publica)) ? { ok: true } : { ok: false, motivo: L("La firma no es válida para esta clave pública.", "The signature is not valid for this public key.") };
  } catch {
    return { ok: false, motivo: L("La firma o la clave pública están mal formadas.", "The signature or the public key is malformed.") };
  }
}

export function parseChain(doc: Expediente) {
  const evidences = new Map<string, EvidenceInfo[]>();
  const observations = new Map<string, ObsInfo>();
  let area: Record<string, unknown> | null = null;
  let retro = 0;
  for (const e of doc.cadena.entradas) {
    let c: Record<string, unknown>;
    try { c = JSON.parse(e.contenido); } catch { continue; }
    if (c.registro_retroactivo) retro++;
    if (c.tipo === "area_creada" || c.tipo === "area_editada") area = c.area as Record<string, unknown>;
    if (c.tipo === "observacion") { const o = c.observacion as ObsInfo; observations.set(o.observacion_id, o); }
    if (c.tipo === "evidencia") {
      const ev = c.evidencia as EvidenceInfo;
      evidences.set(ev.sha256, [...(evidences.get(ev.sha256) ?? []), ev]);
    }
  }
  const superseded = new Set([...observations.values()].map((o) => o.reemplaza_a).filter(Boolean) as string[]);
  return { evidences, observations, area, superseded, retro };
}

export interface FileCheck { name: string; sha256: string; matches: EvidenceInfo[] }
export interface Report {
  chainProblems: string[]; signature: { ok: boolean; motivo?: string }; fingerprint: string;
  files: FileCheck[]; missing: EvidenceInfo[]; parsed: ReturnType<typeof parseChain>;
}

export async function verifyExpediente(doc: Expediente, files: { name: string; data: Uint8Array }[]): Promise<Report> {
  if (doc?.formato !== "satgrd-expediente" || !doc.cadena?.entradas) throw new Error(L("El archivo no es un expediente de SAT-GRD.", "The file is not a SAT-GRD case file."));
  const chainProblems = await verifyChain(doc.cadena.entradas);
  const signature = verifySignature(doc);
  const parsed = parseChain(doc);
  const checks: FileCheck[] = [];
  for (const f of files) {
    const h = await sha256Hex(f.data);
    checks.push({ name: f.name, sha256: h, matches: parsed.evidences.get(h) ?? [] });
  }
  const seen = new Set(checks.map((c) => c.sha256));
  const missing = [...parsed.evidences.entries()].filter(([h]) => !seen.has(h)).flatMap(([, v]) => v);
  return { chainProblems, signature, fingerprint: await fingerprint(doc.firma.clave_publica), files: checks, missing, parsed };
}
