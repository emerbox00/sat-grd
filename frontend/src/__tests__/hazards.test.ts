import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { describe, expect, it } from "vitest";
import { HAZARDS, recommendedForHazards } from "../hazards";
import { SIGNAL_GROUPS } from "../domains";

const J = JSON.parse(readFileSync(resolve(__dirname, "../../../backend/app/catalog/amenazas.json"), "utf8"));

describe("amenazas", () => {
  it("coincide con backend/app/catalog/amenazas.json", () => {
    expect(HAZARDS.map((h) => h.code)).toEqual(J.amenazas.map((h: { codigo: string }) => h.codigo));
    for (const [i, h] of HAZARDS.entries()) {
      const j = J.amenazas[i];
      expect([h.domain, h.ind, h.sat, h.factors, h.signals, !!h.pending]).toEqual([j.dominio, j.indicadores, j.satelite, j.factores, j.senales, !!j.pendiente]);
    }
  });
  it("cada señal existe en CAPTURAR", () => {
    const all = new Set(SIGNAL_GROUPS.flatMap((g) => g.items.map(([c]) => c)));
    for (const h of HAZARDS) for (const s of h.signals) expect(all.has(s)).toBe(true);
  });
  it("las amenazas marcan sus indicadores y fuentes", () => {
    const r = recommendedForHazards(["erosion_costera", "inundacion"]);
    expect(r.ind).toEqual(expect.arrayContaining(["HID-DESPL-COSTA", "HID-CAMBIO-SUP-AGUA", "GEN-SUPERFICIE"]));
    expect(r.src).toEqual(expect.arrayContaining(["sentinel2", "sentinel1_rtc", "glofas", "manual"]));
  });
});
