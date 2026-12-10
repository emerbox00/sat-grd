import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { describe, expect, it } from "vitest";
import { ALWAYS_SRC, BASE_IND, DOMAIN_INFO, DOMAIN_ORDER, DOMAIN_REC, IND_PLAIN, IND_SOURCES, SRC_PLAIN, orphanedBy, recommendedFor } from "../domains";

const J = JSON.parse(readFileSync(resolve(__dirname, "../../../backend/app/catalog/dominios.json"), "utf8"));

describe("dominios", () => {
  it("coincide con backend/app/catalog/dominios.json", () => {
    expect(BASE_IND).toEqual(J.base);
    expect(ALWAYS_SRC).toEqual(J.siempre);
    expect(IND_SOURCES).toEqual(J.fuentes_por_indicador);
    for (const d of DOMAIN_ORDER) {
      expect(DOMAIN_REC[d].ind).toEqual(J.dominios[d].indicadores);
      expect(DOMAIN_REC[d].comp).toEqual(J.dominios[d].complementarias);
    }
  });
  it("todo tiene su explicación", () => {
    for (const d of DOMAIN_ORDER) expect(DOMAIN_INFO[d].def.length).toBeGreaterThan(10);
    for (const c of Object.keys(IND_SOURCES)) expect(IND_PLAIN[c]).toBeTruthy();
    for (const s of Object.values(IND_SOURCES).flat()) expect(SRC_PLAIN[s]).toBeTruthy();
  });
  it("marca las fuentes que necesitan los indicadores recomendados", () => {
    const r = recommendedFor("hidrologia");
    expect(r.ind).toContain("HID-DESPL-COSTA");
    expect(r.src).toEqual(expect.arrayContaining(["manual", "sentinel2", "sentinel1_rtc", "meteo"]));
    expect(r.src).not.toContain("gnss_topo");
  });
  it("avisa qué indicador se queda sin datos", () => {
    const ind = ["HID-DESPL-COSTA", "HID-CAMBIO-SUP-AGUA"];
    expect(orphanedBy("sentinel2", ind, ["sentinel2", "sentinel1_rtc"])).toEqual(["HID-DESPL-COSTA"]);
    expect(orphanedBy("sentinel1_rtc", ind, ["sentinel2", "sentinel1_rtc"])).toEqual([]);
  });
});
