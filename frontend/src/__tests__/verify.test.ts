// Verificación cruzada: el expediente lo generó el backend (Python); aquí lo comprueba el código del verificador web.
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";
import { anchorText, checkOts, checkSeals, entryHash, Expediente, GENESIS, presentation, verifyExpediente } from "../verify/core";

const dir = join(__dirname, "../verify/__fixtures__");
const load = (): Expediente => JSON.parse(readFileSync(join(dir, "expediente.json"), "utf-8"));
const foto = new Uint8Array(readFileSync(join(dir, "foto1.jpg")));

describe("verificador de expedientes", () => {
  it("acepta un expediente íntegro y reconoce la foto", async () => {
    const r = await verifyExpediente(load(), [{ name: "foto1.jpg", data: foto }]);
    expect(r.chainProblems).toEqual([]);
    expect(r.signature.ok).toBe(true);
    expect(r.files[0].matches).toHaveLength(1);
    expect(r.files[0].matches[0].hash_coincide).toBe(true);
    expect(r.missing).toHaveLength(1); // la segunda foto no se cargó
    const flagged = [...r.parsed.observations.values()].filter((o) => o.marcas_integridad.length);
    expect(flagged[0].marcas_integridad).toContain("hash_archivo_no_coincide");
  });

  it("detecta una foto alterada aunque sea en un byte", async () => {
    const changed = foto.slice(); changed[changed.length - 3] ^= 1;
    const r = await verifyExpediente(load(), [{ name: "foto1.jpg", data: changed }]);
    expect(r.files[0].matches).toHaveLength(0);
  });

  it("detecta un registro modificado", async () => {
    const d = load();
    d.cadena.entradas[1].contenido = d.cadena.entradas[1].contenido.replace("Orilla", "Playa");
    const r = await verifyExpediente(d, []);
    expect(r.chainProblems.join(" ")).toMatch(/fue modificado/);
  });

  it("detecta un registro borrado", async () => {
    const d = load();
    d.cadena.entradas.splice(2, 1);
    const r = await verifyExpediente(d, []);
    expect(r.chainProblems.length).toBeGreaterThan(0);
    expect(r.signature.ok).toBe(false);
  });

  it("rechaza la firma si se rehace la cadena sin la clave privada", async () => {
    const d = load();
    d.cadena.entradas[1].contenido = d.cadena.entradas[1].contenido.replace("Orilla", "Playa");
    let prev = GENESIS;
    for (const e of d.cadena.entradas) { e.hash_anterior = prev; e.hash = await entryHash(prev, e.contenido); prev = e.hash; }
    const r = await verifyExpediente(d, []);
    expect(r.chainProblems).toEqual([]);
    expect(r.signature.ok).toBe(false);
  });

  it("rechaza archivos que no son expedientes", async () => {
    await expect(verifyExpediente({} as Expediente, [])).rejects.toThrow(/no es un expediente/);
  });

  it("firma también la presentación (1.1) y sigue aceptando expedientes 1.0", async () => {
    const d = load();
    expect(d.version_formato).toBe("1.1");
    expect(presentation(d)).not.toBeNull();
    const p = JSON.parse(d.presentacion!); p.imagenes = { ...p.imagenes, falsa: [0, 0, 1, 1] };
    const bad = { ...d, presentacion: JSON.stringify(p) };
    expect((await verifyExpediente(bad, [])).signature.ok).toBe(false);
    const old: Expediente = JSON.parse(readFileSync(join(dir, "expediente-1.0.json"), "utf-8"));
    expect((await verifyExpediente(old, [])).signature.ok).toBe(true);
  });
});

describe("sello de tiempo OpenTimestamps", () => {
  const magic = [0x00, 0x4f, 0x70, 0x65, 0x6e, 0x54, 0x69, 0x6d, 0x65, 0x73, 0x74, 0x61, 0x6d, 0x70, 0x73, 0x00, 0x00, 0x50, 0x72, 0x6f, 0x6f, 0x66, 0x00, 0xbf, 0x89, 0xe2, 0xe8, 0x84, 0xe8, 0x92, 0x94];
  const data = new TextEncoder().encode('{"formato":"satgrd-expediente"}');
  const mk = (digest: Uint8Array, tail: number[]) => new Uint8Array([...magic, 0x01, 0x08, ...digest, ...tail]);
  it("reconoce un sello pendiente y uno confirmado del mismo archivo", async () => {
    const { sha256 } = await import("@noble/hashes/sha256");
    const d = sha256(data);
    expect(checkOts(mk(d, [0x00, 0x83, 0xdf, 0xe3, 0x0d, 0x2e, 0xf9, 0x0c, 0x8e]), data)).toMatchObject({ ok: true, estado: "pendiente" });
    expect(checkOts(mk(d, [0x00, 0x05, 0x88, 0x96, 0x0d, 0x73, 0xd7, 0x19, 0x01]), data)).toMatchObject({ ok: true, estado: "confirmado" });
  });
  it("rechaza un sello de otro archivo", async () => {
    const { sha256 } = await import("@noble/hashes/sha256");
    const otro = sha256(new TextEncoder().encode("otro"));
    expect(checkOts(mk(otro, [0x00]), data).ok).toBe(false);
  });
});

describe("sellos de la cadena (expediente 1.3 generado por backend/tests/test_monitoreo.py)", () => {
  const loadS = (): Expediente => JSON.parse(readFileSync(join(__dirname, "../__fixtures__/expediente-sellos.json"), "utf-8"));
  it("el sello corresponde a la cabeza de la cadena", async () => {
    const d = loadS();
    expect(d.version_formato).toBe("1.3");
    const r = await verifyExpediente(d, []);
    expect(r.chainProblems).toEqual([]);
    expect(r.signature.ok).toBe(true);
    const s = checkSeals(d);
    expect(s).toHaveLength(1);
    expect(s[0]).toMatchObject({ ok: true, confirmado: false });
    expect(s[0].texto).toBe(anchorText(d.area.id, s[0].secuencia, d.cadena.entradas[s[0].secuencia - 1].hash));
  });
  it("delata una cadena rehecha después de sellarse aunque sea coherente consigo misma", async () => {
    const d = loadS();
    const ch = d.cadena.entradas;
    ch[0].contenido = ch[0].contenido.replace("Área sellada para JS", "Área cambiada");
    let prev = GENESIS;
    for (const e of ch) { e.hash_anterior = prev; e.hash = await entryHash(prev, e.contenido); prev = e.hash; }
    expect((await verifyExpediente(d, [])).chainProblems).toEqual([]);
    const s = checkSeals(d);
    expect(s[0].ok).toBe(false);
    expect(s[0].motivo).toMatch(/rehicieron/);
  });
  it("rechaza un .ots cambiado", () => {
    const d = loadS();
    const raw = Uint8Array.from(atob(d.sellos_cadena![0].ots_b64), (c) => c.charCodeAt(0));
    raw[40] ^= 1;
    d.sellos_cadena![0].ots_b64 = btoa(String.fromCharCode(...raw));
    expect(checkSeals(d)[0].ok).toBe(false);
  });
});
