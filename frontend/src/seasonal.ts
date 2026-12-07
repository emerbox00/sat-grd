/**
 * Anomalías por estacionalidad: ¿el valor de un mes es normal para esa época del año en el mismo sitio?
 * Misma regla que backend/app/services/seasonal.py (la prueba seasonal.test.ts usa la misma serie que la de Python):
 * un valor por mes (mediana), referencia = otros años en el mismo mes y los meses vecinos (±1), al menos 4 valores
 * de 2 años, z robusto = (valor − mediana) / max(1,4826·MAD, mínimo de la variable).
 */
export const WINDOW = 1, MIN_REF = 4, MIN_YEARS = 2, Z_UNUSUAL = 2, Z_VERY = 3.5;
export const FLOORS: Record<string, [number, number]> = {
  ndvi_medio: [0.02, 0], agua_ha: [0.1, 0.05], agua_radar_ha: [0.1, 0.05], suelo_desnudo_pct: [1, 0],
};
export type Clase = "normal" | "inusual" | "muy_inusual" | "sin_referencia";
export interface SeasonRow {
  mes: string; anio: number; m: number; valor: number; t: number; n_ref: number; anios_ref: number[];
  mediana: number | null; escala: number | null; min_ref: number | null; max_ref: number | null;
  z: number | null; clase: Clase; direccion: "alto" | "bajo" | null;
}

export const median = (xs: number[]) => {
  const s = [...xs].sort((a, b) => a - b), n = s.length;
  return n % 2 ? s[(n - 1) / 2] : (s[n / 2 - 1] + s[n / 2]) / 2;
};
const near = (a: number, b: number) => { const d = Math.abs(a - b) % 12; return Math.min(d, 12 - d) <= WINDOW; };
export const classify = (z: number | null): Clase => z == null ? "sin_referencia" : Math.abs(z) < Z_UNUSUAL ? "normal" : Math.abs(z) < Z_VERY ? "inusual" : "muy_inusual";

/** `points`: fecha en milisegundos UTC y valor. */
export function evaluate(variable: string, points: { t: number; v: number }[]): SeasonRow[] {
  const by = new Map<string, { t: number; v: number }[]>();
  for (const p of points) {
    const d = new Date(p.t);
    const k = `${d.getUTCFullYear()}-${String(d.getUTCMonth() + 1).padStart(2, "0")}`;
    by.set(k, [...(by.get(k) ?? []), p]);
  }
  const months = [...by.keys()].sort().map((k) => {
    const rows = by.get(k)!;
    return { mes: k, anio: +k.slice(0, 4), m: +k.slice(5), valor: median(rows.map((r) => r.v)), t: Math.max(...rows.map((r) => r.t)) };
  });
  const [fa, ff] = FLOORS[variable] ?? [0, 0];
  return months.map((p) => {
    const ref = months.filter((q) => q.anio !== p.anio && near(q.m, p.m));
    const years = [...new Set(ref.map((q) => q.anio))].sort((a, b) => a - b);
    const row: SeasonRow = { ...p, n_ref: ref.length, anios_ref: years, mediana: null, escala: null, min_ref: null, max_ref: null, z: null, clase: "sin_referencia", direccion: null };
    if (ref.length >= MIN_REF && years.length >= MIN_YEARS) {
      const vals = ref.map((q) => q.valor);
      const med = median(vals);
      const mad = median(vals.map((v) => Math.abs(v - med)));
      const scale = Math.max(1.4826 * mad, fa, ff * Math.abs(med));
      const z = scale > 0 ? (p.valor - med) / scale : 0;
      Object.assign(row, { mediana: med, escala: scale, min_ref: Math.min(...vals), max_ref: Math.max(...vals), z, clase: classify(z), direccion: z > 0 ? "alto" : z < 0 ? "bajo" : null });
    }
    return row;
  });
}

/** Banda de referencia por mes del calendario (1–12): mínimo, mediana y máximo de todos los años con dato. */
export function monthBands(rows: SeasonRow[], excludeYear?: number) {
  const out: { m: number; lo: number; med: number; hi: number; n: number }[] = [];
  for (let m = 1; m <= 12; m++) {
    const vals = rows.filter((r) => r.m === m && r.anio !== excludeYear).map((r) => r.valor);
    if (vals.length) out.push({ m, lo: Math.min(...vals), med: median(vals), hi: Math.max(...vals), n: vals.length });
  }
  return out;
}
