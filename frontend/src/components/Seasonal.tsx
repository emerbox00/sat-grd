import { useMemo } from "react";
import { HelpLink, InfoTip } from "./ui";
import { L, LOC, lang } from "../i18n";
import { fmtNum, toTs } from "../labels";
import { evaluate, monthBands, type SeasonRow } from "../seasonal";
import type { Observation } from "../types";

/** Capa de la línea de tiempo → variable con serie mensual. */
export const SEASONAL_VAR: Record<string, { v: string; label: [string, string]; unit: string; dec: number }> = {
  agro: { v: "ndvi_medio", label: ["verdor (NDVI)", "greenness (NDVI)"], unit: "", dec: 2 },
  agua: { v: "agua_ha", label: ["superficie con agua", "water surface"], unit: " ha", dec: 1 },
  radar: { v: "agua_radar_ha", label: ["agua según el radar", "water according to radar"], unit: " ha", dec: 1 },
  suelo: { v: "suelo_desnudo_pct", label: ["suelo desnudo", "bare soil"], unit: " %", dec: 1 },
};
const MONTHS = lang === "en" ? ["J", "F", "M", "A", "M", "J", "J", "A", "S", "O", "N", "D"] : ["E", "F", "M", "A", "M", "J", "J", "A", "S", "O", "N", "D"];
const monthName = (m: number) => new Date(Date.UTC(2000, m - 1, 1)).toLocaleDateString(LOC, { month: "long", timeZone: "UTC" });
const CLASS: Record<string, [string, string]> = {
  normal: ["Normal para la temporada", "Normal for the season"], inusual: ["Inusual para la temporada", "Unusual for the season"],
  muy_inusual: ["Muy inusual para la temporada", "Very unusual for the season"], sin_referencia: ["Todavía sin referencia", "No reference yet"],
};

function sentence(r: SeasonRow, label: string, unit: string, dec: number) {
  const f = (v: number) => fmtNum(v, dec + 1);
  const when = L(`${monthName(r.m)} de ${r.anio}`, `${monthName(r.m)} ${r.anio}`);
  if (r.clase === "sin_referencia") return L(`En ${when} el ${label} fue ${f(r.valor)}${unit}. Todavía no hay suficientes años con datos de esta época (hacen falta 4 valores de 2 años) para saber si es normal.`,
    `In ${when} the ${label} was ${f(r.valor)}${unit}. There are not yet enough years with data for this time of year (4 values from 2 years are needed) to tell whether it is normal.`);
  const yrs = r.anios_ref, period = yrs.length > 1 ? `${yrs[0]}–${yrs[yrs.length - 1]}` : String(yrs[0]);
  const base = L(`En ${when} el ${label} fue ${f(r.valor)}${unit}. En esta época, entre ${period}, lo habitual fue ${f(r.mediana!)}${unit} (de ${f(r.min_ref!)} a ${f(r.max_ref!)}${unit}).`,
    `In ${when} the ${label} was ${f(r.valor)}${unit}. At this time of year, in ${period}, the usual value was ${f(r.mediana!)}${unit} (from ${f(r.min_ref!)} to ${f(r.max_ref!)}${unit}).`);
  if (r.clase === "normal") return base + L(" Está dentro de lo normal.", " It is within the normal range.");
  return base + (r.direccion === "alto" ? L(" Está por encima de lo habitual para la temporada.", " It is above what is usual for the season.") : L(" Está por debajo de lo habitual para la temporada.", " It is below what is usual for the season."));
}

/**
 * ¿Es normal para esta época del año? Compara el mes elegido en la línea de tiempo con lo medido en los mismos meses
 * de otros años en este sitio. Se calcula en el navegador con las observaciones (también en VERIFICAR).
 */
export default function SeasonalPanel({ kind, obs, cur }: { kind: string; obs: Observation[]; cur: number }) {
  const cfg = SEASONAL_VAR[kind];
  const rows = useMemo(() => cfg ? evaluate(cfg.v, obs.filter((o) => o.variable === cfg.v && o.value != null && o.valid !== false).map((o) => ({ t: toTs(o.acquisition_date), v: o.value! }))) : [], [cfg, obs]);
  if (!cfg || rows.length < 2) return null;
  const r = [...rows].reverse().find((x) => x.t <= cur + 86400000) ?? rows[0];
  const label = L(...cfg.label);
  const bands = monthBands(rows, r.anio);
  const year = rows.filter((x) => x.anio === r.anio);
  const all = [...bands.flatMap((b) => [b.lo, b.hi]), ...year.map((y) => y.valor)];
  const lo = Math.min(...all), hi = Math.max(...all), pad = (hi - lo) * 0.1 || Math.abs(hi) * 0.1 || 1;
  const W = 600, H = 170, x = (m: number) => 28 + ((m - 1) / 11) * (W - 44), y = (v: number) => H - 22 - ((v - (lo - pad)) / (hi - lo + 2 * pad)) * (H - 36);
  const band = bands.length > 1 ? `M${bands.map((b) => `${x(b.m)},${y(b.hi)}`).join(" L")} L${[...bands].reverse().map((b) => `${x(b.m)},${y(b.lo)}`).join(" L")} Z` : "";
  const med = bands.map((b, i) => `${i ? "L" : "M"}${x(b.m)},${y(b.med)}`).join(" ");
  const line = year.map((p, i) => `${i ? "L" : "M"}${x(p.m)},${y(p.valor)}`).join(" ");
  return <section className={`card tl-season season-${r.clase}`}>
    <header className="card-h"><h3>{L("¿Es normal para esta época del año?", "Is this normal for this time of year?")}<HelpLink to="estacional" label={L("comparación con otros años", "comparison with other years")} /></h3><span className="tl-meta mono">{L(`${monthName(r.m)} de ${r.anio}`, `${monthName(r.m)} ${r.anio}`)}</span></header>
    <div className="season-body">
      <div className="season-verdict">
        <span className="dz-pill">{L(...CLASS[r.clase])}{r.z != null && r.clase !== "normal" ? ` · z ${r.z > 0 ? "+" : "−"}${fmtNum(Math.abs(r.z), 2)}` : ""}</span><InfoTip term="inusual" />
        <p>{sentence(r, label, cfg.unit, cfg.dec)}</p>
        <p className="small muted">{L("Se compara con los mismos meses (y los vecinos) de otros años en este mismo sitio. Un valor inusual no dice por qué cambió: conviene verificarlo en campo.", "It is compared with the same months (and their neighbours) of other years at this same site. An unusual value does not say why it changed: it is worth checking in the field.")}</p>
      </div>
      <svg className="season-chart" viewBox={`0 0 ${W} ${H}`} role="img" aria-label={L(`Rango habitual de cada mes y valores de ${r.anio}`, `Usual range for each month and values for ${r.anio}`)}>
        {band && <path className="s-band" d={band} />}
        {bands.length > 1 && <path className="s-med" d={med} fill="none" />}
        {year.length > 1 && <path className="s-year" d={line} fill="none" />}
        {year.map((p) => <circle key={p.mes} className={`s-pt c-${p.clase}${p.mes === r.mes ? " on" : ""}`} cx={x(p.m)} cy={y(p.valor)} r={p.mes === r.mes ? 6 : 3.5}><title>{`${monthName(p.m)} ${p.anio}: ${fmtNum(p.valor, cfg.dec + 1)}${cfg.unit}`}</title></circle>)}
        {MONTHS.map((m, i) => <text key={i} x={x(i + 1)} y={H - 6} textAnchor="middle" className="s-ax">{m}</text>)}
      </svg>
      <p className="season-legend small"><span><i className="sw-band" />{L("rango de otros años", "range in other years")}</span><span><i className="sw-med" />{L("mediana", "median")}</span><span><i className="sw-year" />{r.anio}</span></p>
    </div>
  </section>;
}
