/** Evolución del fenómeno, año por año. El mismo cálculo está en backend/app/services/evolution.py (para el PDF)
 *  y las dos versiones se prueban con el mismo archivo de ejemplo (__fixtures__/evolucion.json).
 *
 *  Orilla: en cada perfil se toma la mediana de todas las fechas de un mismo año. La mediana del año reduce el efecto
 *  de la marea y del oleaje de una sola imagen. El valor es la posición de la orilla respecto de la línea base, con
 *  signo positivo hacia el mar: una curva más baja que la anterior quiere decir que la orilla entró en tierra.
 *
 *  Otros indicadores: mediana, mínimo y máximo de las imágenes de cada año. */

export interface ProfileInput { fecha: string; perfiles: number; perfil_m?: (number | null)[] | null }
export interface CoastInput { con_signo?: boolean; espaciado_m?: number; linea_base?: string; series: ProfileInput[] }
export interface YearProfile { year: number; n: number; y: (number | null)[] }
export interface Profiles { x: number[]; years: YearProfile[]; signed: boolean; base: string | null; spacing: number }

const median = (v: number[]) => {
  const s = [...v].sort((a, b) => a - b);
  const m = s.length >> 1;
  return s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2;
};
const r1 = (v: number) => Math.round(v * 10) / 10 + 0; // + 0 evita el −0

/** Curvas de la orilla por año. Devuelve null si el análisis no trae los valores de cada perfil. */
export function profilesByYear(coast: CoastInput | null | undefined): Profiles | null {
  const ser = (coast?.series ?? []).filter((s) => s.perfiles > 0 && Array.isArray(s.perfil_m) && s.perfil_m.length);
  if (!coast || !ser.length) return null;
  const k = Math.max(...ser.map((s) => s.perfil_m!.length));
  const spacing = coast.espaciado_m ?? 50;
  const signed = coast.con_signo !== false;
  const byYear = new Map<number, ProfileInput[]>();
  for (const s of ser) {
    const y = Number(s.fecha.slice(0, 4));
    byYear.set(y, [...(byYear.get(y) ?? []), s]);
  }
  const years = [...byYear.keys()].sort((a, b) => a - b).map((year) => {
    const rows = byYear.get(year)!;
    const y = Array.from({ length: k }, (_, i) => {
      const v = rows.map((r) => r.perfil_m![i]).filter((x): x is number => x != null);
      // Perfil con distancia: + = la orilla entró en tierra. En la gráfica, + = hacia el mar.
      return v.length ? r1(signed ? -median(v) : median(v)) : null;
    });
    return { year, n: rows.length, y };
  });
  return { x: Array.from({ length: k }, (_, i) => (i + 0.5) * spacing), years, signed, base: coast.linea_base ?? ser[0].fecha, spacing };
}

export interface YearStat { year: number; n: number; med: number; lo: number; hi: number }

/** Escala vertical que no deja que unos pocos perfiles extremos (la boca de un río, un espolón) aplasten el resto:
 *  va del percentil 2 al 98, siempre con el cero. `clipped` dice si algún valor quedó fuera. */
export function robustRange(vals: number[]): { lo: number; hi: number; clipped: boolean } {
  if (!vals.length) return { lo: -1, hi: 1, clipped: false };
  const s = [...vals].sort((a, b) => a - b);
  const q = (p: number) => s[Math.min(s.length - 1, Math.max(0, Math.round(p * (s.length - 1))))];
  let lo = Math.min(0, q(0.02)), hi = Math.max(0, q(0.98));
  const pad = (hi - lo) * 0.12 || 5;
  lo -= pad; hi += pad;
  return { lo, hi, clipped: s[0] < lo || s[s.length - 1] > hi };
}

/** Marco de la gráfica de la orilla con proporción conocida, como un plano: `ex` = cuántas veces se amplía la escala
 *  vertical respecto de la horizontal (1 = escala real). `pw` es el ancho del dibujo en las mismas unidades que el alto.
 *  El alto sale de los datos y de la escala; si los datos no caben en el alto máximo, se centra en la mayoría de los
 *  perfiles y `clipped` lo avisa. */
export function plotFrame(vals: number[], x1: number, ex: number, pw: number, minH = 170, maxH = 420): { lo: number; hi: number; h: number; clipped: boolean } {
  const k = (pw / x1) * ex; // unidades de dibujo por metro, en vertical
  const all = vals.length ? vals : [0];
  let lo = Math.min(0, ...all), hi = Math.max(0, ...all);
  let span = (hi - lo) * 1.1 || 10;
  let clipped = false;
  if (span * k > maxH) {
    const r = robustRange(all);
    lo = r.lo; hi = r.hi; span = hi - lo;
    if (span * k > maxH) span = maxH / k;
    clipped = all.some((v) => v < (lo + hi) / 2 - span / 2 || v > (lo + hi) / 2 + span / 2);
  }
  const h = Math.max(minH, Math.min(maxH, span * k));
  span = h / k;
  const c = (lo + hi) / 2;
  return { lo: c - span / 2, hi: c + span / 2, h, clipped };
}

/** Mediana, mínimo y máximo de cada año. */
export function yearly(points: { t: number; v: number }[]): YearStat[] {
  const by = new Map<number, number[]>();
  for (const p of points) {
    const y = new Date(p.t).getUTCFullYear();
    by.set(y, [...(by.get(y) ?? []), p.v]);
  }
  return [...by.keys()].sort((a, b) => a - b).map((year) => {
    const v = by.get(year)!;
    return { year, n: v.length, med: Math.round(median(v) * 1000) / 1000, lo: Math.min(...v), hi: Math.max(...v) };
  });
}

/** Colores de los años: del más antiguo al más reciente. El año más reciente se dibuja aparte, en el color del texto. */
export const YEAR_COLORS = ["#7c3aed", "#2563eb", "#0891b2", "#059669", "#65a30d", "#d97706", "#ea580c", "#dc2626", "#db2777"];
export function yearColor(i: number, total: number): string {
  if (total <= 1) return YEAR_COLORS[3];
  return YEAR_COLORS[Math.round((i / Math.max(total - 2, 1)) * (YEAR_COLORS.length - 1))] ?? YEAR_COLORS[YEAR_COLORS.length - 1];
}
