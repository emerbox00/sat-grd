import { describe, expect, it } from "vitest";
import fx from "../__fixtures__/evolucion.json";
import { profilesByYear, yearly } from "../evolution";

// Mismo archivo que backend/tests/test_evolucion.py: las dos versiones del cálculo deben dar lo mismo.
describe("evolución año por año", () => {
  it("orilla: mediana por perfil y por año, + hacia el mar", () => {
    expect(profilesByYear(fx.costa as never)).toEqual(fx.esperado.perfiles);
  });
  it("otros indicadores: mediana, mínimo y máximo por año", () => {
    const got = yearly(fx.puntos.map(([t, v]) => ({ t: Date.parse(t as string), v: v as number })));
    expect(got).toEqual(fx.esperado.anual);
  });
  it("sin valores por perfil (expediente 1.3) no hay curvas", () => {
    expect(profilesByYear({ series: [{ fecha: "2020-01-01", perfiles: 3 }] })).toBeNull();
  });
});
