import { CartesianGrid, ErrorBar, Line, LineChart, ReferenceLine, ResponsiveContainer, Scatter, ComposedChart, Tooltip, XAxis, YAxis, Legend } from "recharts";
import { fmtDate, fmtNum, toTs } from "../labels";
import type { VariableSeries } from "../types";

const tick = (t: number) => new Date(t).toLocaleDateString("es", { timeZone: "UTC", month: "short", year: "2-digit" });

/** Serie temporal: puntos válidos unidos; excluidos como puntos huecos sin unir. Huecos de datos visibles. */
export function SeriesChart({ s, baselineId, threshold, inRange }: { s: VariableSeries; baselineId?: string; threshold?: number | null; inRange: (iso: string) => boolean }) {
  const pts = s.points.filter((p) => inRange(p.fecha));
  if (!pts.length) return <p className="muted">Sin valores en la ventana temporal seleccionada.</p>;
  const valid = pts.filter((p) => p.valida).map((p) => ({ t: toTs(p.fecha), v: p.valor, e: p.incertidumbre ?? 0, id: p.id }));
  const invalid = pts.filter((p) => !p.valida).map((p) => ({ t: toTs(p.fecha), x: p.valor, motivo: p.motivo }));
  const base = pts.find((p) => p.id === baselineId) ?? pts.find((p) => p.valida);
  return <div className="chart" aria-label={`Serie temporal de ${s.variable}`}>
    <ResponsiveContainer width="100%" height={260}>
      <ComposedChart margin={{ top: 10, right: 20, bottom: 5, left: 0 }}>
        <CartesianGrid stroke="#e3e8eb" />
        <XAxis dataKey="t" type="number" domain={["dataMin", "dataMax"]} scale="time" tickFormatter={tick} fontSize={11} />
        <YAxis fontSize={11} width={60} tickFormatter={(v) => fmtNum(v, 3)} />
        <Tooltip labelFormatter={(t) => fmtDate(new Date(Number(t)).toISOString())} formatter={(v: number, n) => [`${fmtNum(v)} ${s.unit}`, n]} />
        <Legend wrapperStyle={{ fontSize: 11 }} />
        {base && <ReferenceLine y={base.valor} stroke="#8b9bab" strokeDasharray="4 3" label={{ value: "línea base", fontSize: 10, position: "insideTopLeft" }} />}
        {threshold != null && <ReferenceLine y={threshold} stroke="#f87171" strokeDasharray="6 3" label={{ value: "umbral", fontSize: 10, fill: "#f87171", position: "insideBottomLeft" }} />}
        <Line data={valid} dataKey="v" name="Valor válido" stroke="#22d3ee" strokeWidth={2} dot={{ r: 3 }} isAnimationActive={false}>
          <ErrorBar dataKey="e" stroke="#5b7383" width={3} />
        </Line>
        {invalid.length > 0 && <Scatter data={invalid} dataKey="x" name="Excluido (calidad/nubes)" fill="#0b1117" stroke="#f87171" shape="circle" isAnimationActive={false} />}
      </ComposedChart>
    </ResponsiveContainer>
    <p className="muted small">Barras: incertidumbre declarada. Los puntos huecos rojos no se usan en los cálculos. No se interpolan fechas sin datos.</p>
  </div>;
}

export function HistoryChart({ rows, unit }: { rows: { t: number; v: number | null }[]; unit: string }) {
  const data = rows.filter((r) => r.v !== null);
  if (data.length < 2) return <p className="muted">Se necesitan al menos dos cálculos distintos para dibujar la evolución.</p>;
  return <ResponsiveContainer width="100%" height={180}>
    <LineChart data={data} margin={{ top: 8, right: 16, bottom: 0, left: 0 }}>
      <CartesianGrid stroke="#eef1f3" />
      <XAxis dataKey="t" type="number" domain={["dataMin", "dataMax"]} scale="time" tickFormatter={tick} fontSize={10} />
      <YAxis fontSize={10} width={56} tickFormatter={(v) => fmtNum(v, 3)} />
      <Tooltip labelFormatter={(t) => fmtDate(new Date(Number(t)).toISOString())} formatter={(v: number) => `${fmtNum(v)} ${unit}`} />
      <Line dataKey="v" stroke="#a78bfa" dot isAnimationActive={false} />
    </LineChart>
  </ResponsiveContainer>;
}
