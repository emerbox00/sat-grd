// Verificación cruzada: el expediente lo generó el backend (Python); aquí lo comprueba el código del verificador web.
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";
import { entryHash, Expediente, GENESIS, verifyExpediente } from "../verify/core";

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
});
