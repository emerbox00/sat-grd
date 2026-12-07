import { describe, expect, it } from "vitest";
import fx from "../__fixtures__/estacional.json";
import { evaluate, median, monthBands } from "../seasonal";

describe("anomalías estacionales (igual que backend/app/services/seasonal.py)", () => {
  const rows = evaluate(fx.variable, fx.puntos.map((p) => ({ t: Date.parse(p.fecha), v: p.valor })));
  const byMes = Object.fromEntries(rows.map((r) => [r.mes, r]));
  const esperado = fx.esperado as Record<string, { z: number | null; clase: string; mediana: number | null }>;

  it("da la misma clase y el mismo z que Python en cada mes", () => {
    expect(Object.keys(byMes).sort()).toEqual(Object.keys(esperado).sort());
    for (const [mes, e] of Object.entries(esperado)) {
      expect(byMes[mes].clase, mes).toBe(e.clase);
      if (e.z == null) expect(byMes[mes].z).toBeNull();
      else expect(Math.abs(byMes[mes].z! - e.z), mes).toBeLessThan(1e-3);
      if (e.mediana != null) expect(Math.abs(byMes[mes].mediana! - e.mediana), mes).toBeLessThan(1e-6);
    }
  });

  it("detecta la caída de junio de 2024 como muy inusual y por debajo", () => {
    expect(byMes["2024-06"].clase).toBe("muy_inusual");
    expect(byMes["2024-06"].direccion).toBe("bajo");
  });

  it("calcula la mediana como Python (promedio de los dos centrales)", () => {
    expect(median([1, 3, 2, 4])).toBe(2.5);
    expect(median([5, 1, 3])).toBe(3);
  });

  it("arma la banda de cada mes sin el año elegido", () => {
    const b = monthBands(rows, 2024);
    expect(b.find((x) => x.m === 6)!.n).toBe(5);
  });
});
