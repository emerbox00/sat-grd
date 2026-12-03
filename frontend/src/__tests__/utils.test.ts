import { describe, expect, it } from "vitest";
import { fmtNum } from "../labels";
import { parseCoordsList } from "../geomUtils";

describe("parseCoordsList", () => {
  it("convierte líneas lat, lon a pares [lon, lat]", () => {
    expect(parseCoordsList("10.9, -74.8\n11, -74.7")).toEqual([[-74.8, 10.9], [-74.7, 11]]);
  });
  it("rechaza coordenadas fuera de rango o mal formadas", () => {
    expect(() => parseCoordsList("95, 10")).toThrow(/no válida/);
    expect(() => parseCoordsList("abc")).toThrow(/no válida/);
  });
});

describe("fmtNum", () => {
  it("no inventa valores ausentes", () => {
    expect(fmtNum(null)).toBe("—");
    expect(fmtNum(undefined)).toBe("—");
  });
  it("usa notación científica para magnitudes extremas", () => {
    expect(fmtNum(0.00001)).toMatch(/e-5/);
  });
});
