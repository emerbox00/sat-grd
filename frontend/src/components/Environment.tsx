import { L, LOC } from "../i18n";
import { useState } from "react";
import { Area as RArea, Bar, CartesianGrid, ComposedChart, Line, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api } from "../api";
import { useAsync } from "../hooks";
import { fmtNum } from "../labels";
import type { Area } from "../types";
import { Card, ErrorBox, Loading } from "./ui";

interface Day { fecha: string; lluvia_mm: number | null; tmax_c: number | null; tmin_c: number | null; et0_mm: number | null }
interface Climate {
  punto: { lat: number; lon: number; elevacion_celda_m: number | null };
  periodo: { desde: string; hasta: string };
  diario: Day[];
  mensual: { mes: string; lluvia_mm: number }[];
  resumen: {
    lluvia_total_mm: number | null; dias_con_lluvia: number; dias_sin_dato: number;
    max_diaria: { mm: number; fecha: string } | null;
    max_3_dias: { mm: number; desde: string; hasta: string } | null;
    max_30_dias: { mm: number; desde: string; hasta: string } | null;
  };
  pronostico_7_dias: { fecha: string; lluvia_mm: number | null; prob_pct: number | null; tmax_c: number | null }[];
  fuente: string; atribucion: string; limitaciones: string; consultado_en: string;
}
interface Relief {
  estadisticas: { min_m: number; max_m: number; media_m: number; desnivel_m: number; pendiente_media_perfil_pct: number | null; pendiente_max_perfil_pct: number | null; puntos_muestreados: number };
  perfil: { distancia_m: number; elevacion_m: number | null }[];
  perfil_eje: string; espaciado_perfil_m: number;
  fuente: string; atribucion: string; limitaciones: string; consultado_en: string;
}

const PERIODS: [string, number][] = [[L("3 meses", "3 months"), 92], [L("1 año", "1 year"), 365], [L("3 años", "3 years"), 1095], [L("5 años", "5 years"), 1826]];
const iso = (d: Date) => d.toISOString().slice(0, 10);
const monthTick = (m: string) => new Date(m + "-15").toLocaleDateString(LOC, { month: "short", year: "2-digit" });
const dayTick = (d: string) => new Date(d + "T12:00:00").toLocaleDateString(LOC, { day: "numeric", month: "short" });
const stamp = (s: string) => new Date(s).toLocaleString(LOC, { dateStyle: "medium", timeStyle: "short" });

function Kpi({ label, value, unit, note }: { label: string; value: string; unit?: string; note?: string }) {
  return <div className="kpi"><span className="kpi-l">{label}</span><b className="kpi-v">{value}<small>{unit}</small></b>{note && <span className="kpi-n">{note}</span>}</div>;
}

function Source({ d }: { d: { fuente: string; atribucion: string; limitaciones: string; consultado_en: string } }) {
  return <div className="source-note">
    <p><span className="live-dot" aria-hidden /> {L("Dato real consultado el", "Real data retrieved on")} {stamp(d.consultado_en)} · {d.fuente}</p>
    <p className="muted small">{d.limitaciones}</p>
    <p className="muted small">{d.atribucion}</p>
  </div>;
}

export function ClimatePanel({ a }: { a: Area }) {
  const [days, setDays] = useState(365);
  const end = new Date();
  const start = new Date(end.getTime() - days * 86400000);
  const c = useAsync(() => api.get<Climate>(`/areas/${a.id}/clima?desde=${iso(start)}&hasta=${iso(end)}`), [a.id, days]);
  const head = <div className="seg" role="group" aria-label={L("Periodo", "Period")}>
    {PERIODS.map(([l, n]) => <button key={n} className={n === days ? "on" : ""} onClick={() => setDays(n)}>{l}</button>)}
  </div>;
  if (c.error) return <Card title={L("Lluvia y temperatura", "Rain and temperature")} actions={head}><ErrorBox error={c.error} onRetry={c.reload} /></Card>;
  if (!c.data) return <Card title={L("Lluvia y temperatura", "Rain and temperature")} actions={head}><Loading /></Card>;
  const d = c.data, r = d.resumen;
  const daily = days <= 400;
  const series = daily ? d.diario : d.mensual;
  return <Card title={L("Lluvia y temperatura", "Rain and temperature")} actions={head}>
    <div className="kpis">
      <Kpi label={L("Lluvia acumulada", "Accumulated rain")} value={fmtNum(r.lluvia_total_mm ?? NaN, 4)} unit=" mm" note={`${d.periodo.desde} ${L("a", "to")} ${d.periodo.hasta}`} />
      <Kpi label={L("Días con lluvia ≥ 1 mm", "Days with rain ≥ 1 mm")} value={String(r.dias_con_lluvia)} />
      <Kpi label={L("Máxima en un día", "Maximum in one day")} value={r.max_diaria ? fmtNum(r.max_diaria.mm, 3) : "—"} unit=" mm" note={r.max_diaria?.fecha} />
      <Kpi label={L("Máxima en 3 días", "Maximum in 3 days")} value={r.max_3_dias ? fmtNum(r.max_3_dias.mm, 3) : "—"} unit=" mm" note={r.max_3_dias ? `${r.max_3_dias.desde} ${L("a", "to")} ${r.max_3_dias.hasta}` : undefined} />
      <Kpi label={L("Máxima en 30 días", "Maximum in 30 days")} value={r.max_30_dias ? fmtNum(r.max_30_dias.mm, 4) : "—"} unit=" mm" note={r.max_30_dias ? `${L("hasta", "until")} ${r.max_30_dias.hasta}` : undefined} />
    </div>
    <div className="chart" aria-label={L("Lluvia en el periodo", "Rain in the period")}>
      <ResponsiveContainer width="100%" height={220}>
        <ComposedChart data={series} margin={{ top: 8, right: 16, bottom: 0, left: 0 }}>
          <CartesianGrid vertical={false} />
          <XAxis dataKey={daily ? "fecha" : "mes"} tickFormatter={daily ? dayTick : monthTick} fontSize={11} minTickGap={24} />
          <YAxis yAxisId="mm" fontSize={11} width={44} unit=" mm" />
          {daily && <YAxis yAxisId="c" orientation="right" fontSize={11} width={40} unit="°" domain={["dataMin - 2", "dataMax + 2"]} />}
          <Tooltip formatter={(v: number, n: string) => [n === L("Lluvia", "Rain") ? `${fmtNum(v, 3)} mm` : `${fmtNum(v, 3)} °C`, n]} />
          <Bar yAxisId="mm" dataKey="lluvia_mm" name={L("Lluvia", "Rain")} fill="#38bdf8" isAnimationActive={false} />
          {daily && <Line yAxisId="c" dataKey="tmax_c" name={L("Temperatura máxima", "Maximum temperature")} stroke="#f59e0b" dot={false} strokeWidth={1.5} isAnimationActive={false} />}
        </ComposedChart>
      </ResponsiveContainer>
      <p className="muted small">{daily ? L("Lluvia diaria (barras) y temperatura máxima (línea).", "Daily rain (bars) and maximum temperature (line).") : L("Lluvia acumulada por mes.", "Accumulated rain per month.")} {r.dias_sin_dato > 0 && L(`${r.dias_sin_dato} días sin dato.`, `${r.dias_sin_dato} days without data.`)}</p>
    </div>
    <h4>{L("Pronóstico de 7 días", "7-day forecast")}</h4>
    <div className="forecast">
      {d.pronostico_7_dias.map((f) => <div key={f.fecha} className="fc-day">
        <span>{dayTick(f.fecha)}</span>
        <b>{f.lluvia_mm != null ? `${fmtNum(f.lluvia_mm, 2)} mm` : "—"}</b>
        <span className="muted small">{f.prob_pct != null ? `${f.prob_pct} %` : ""}{f.tmax_c != null ? ` · ${Math.round(f.tmax_c)}°` : ""}</span>
      </div>)}
    </div>
    <Source d={d} />
  </Card>;
}

export function ReliefPanel({ a }: { a: Area }) {
  const r = useAsync(() => api.get<Relief>(`/areas/${a.id}/relieve`), [a.id]);
  if (r.error) return <Card title={L("Relieve", "Relief")}><ErrorBox error={r.error} onRetry={r.reload} /></Card>;
  if (!r.data) return <Card title={L("Relieve", "Relief")}><Loading /></Card>;
  const d = r.data, s = d.estadisticas;
  const prof = d.perfil.filter((p) => p.elevacion_m != null);
  return <Card title={L("Relieve", "Relief")}>
    <div className="kpis">
      <Kpi label={L("Elevación mínima", "Minimum elevation")} value={fmtNum(s.min_m, 4)} unit=" m" />
      <Kpi label={L("Elevación media", "Mean elevation")} value={fmtNum(s.media_m, 4)} unit=" m" />
      <Kpi label={L("Elevación máxima", "Maximum elevation")} value={fmtNum(s.max_m, 4)} unit=" m" />
      <Kpi label={L("Desnivel", "Elevation range")} value={fmtNum(s.desnivel_m, 4)} unit=" m" />
      <Kpi label={L("Pendiente media del perfil", "Mean profile slope")} value={s.pendiente_media_perfil_pct != null ? fmtNum(s.pendiente_media_perfil_pct, 3) : "—"} unit=" %" note={s.pendiente_max_perfil_pct != null ? `${L("máx.", "max.")} ${fmtNum(s.pendiente_max_perfil_pct, 3)} %` : undefined} />
    </div>
    <ProfileChart data={prof} />
    <p className="muted small">{L(`Perfil a lo largo del ${d.perfil_eje}: ${d.perfil.length} puntos, uno cada ${fmtNum(d.espaciado_perfil_m, 3)} m. Con celdas de 90 m, puntos vecinos pueden caer en la misma celda.`, `Profile along the ${d.perfil_eje}: ${d.perfil.length} points, one every ${fmtNum(d.espaciado_perfil_m, 3)} m. With 90 m cells, neighboring points may fall in the same cell.`)}</p>
    <Source d={d} />
  </Card>;
}

function ProfileChart({ data }: { data: { distancia_m: number; elevacion_m: number | null }[] }) {
  return <div className="chart">
    <ResponsiveContainer width="100%" height={220}>
      <ComposedChart data={data} margin={{ top: 8, right: 16, bottom: 0, left: 0 }}>
        <defs><linearGradient id="relief" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor="#22d3ee" stopOpacity={0.55} /><stop offset="100%" stopColor="#22d3ee" stopOpacity={0.05} /></linearGradient></defs>
        <CartesianGrid vertical={false} />
        <XAxis dataKey="distancia_m" type="number" domain={[0, "dataMax"]} fontSize={11} tickFormatter={(v) => v >= 1000 ? `${fmtNum(v / 1000, 2)} km` : `${Math.round(v)} m`} />
        <YAxis fontSize={11} width={44} unit=" m" domain={["dataMin - 2", "dataMax + 2"]} />
        <Tooltip labelFormatter={(v) => `${Math.round(Number(v))} ${L("m desde el inicio", "m from the start")}`} formatter={(v: number) => [`${fmtNum(v, 4)} m`, L("Elevación", "Elevation")]} />
        <RArea dataKey="elevacion_m" stroke="#22d3ee" fill="url(#relief)" strokeWidth={2} isAnimationActive={false} />
      </ComposedChart>
    </ResponsiveContainer>
  </div>;
}

export default function EnvironmentTab({ a }: { a: Area }) {
  return <div className="stack">
    <p className="muted">{L("Estos datos no son simulados aunque el área sea de ejemplo: se consultan en vivo en fuentes abiertas cada vez que abre esta pestaña.", "These data are not simulated even if the area is an example: they are retrieved live from open sources each time you open this tab.")}</p>
    <ClimatePanel a={a} />
    <ReliefPanel a={a} />
  </div>;
}
