# Shared UI components

Framework: React 18 + TypeScript, Vite 5, React Router 6. No component library (custom primitives). CSS: one vanilla stylesheet with CSS variables (`frontend/src/styles.css`), dark theme. Charts: Recharts. Map: MapLibre GL 4 with OpenStreetMap raster tiles (inverted to dark). PWA via vite-plugin-pwa. Standalone public verifier page built separately (`frontend/verificador/`) with its own light CSS.

`ui.tsx` holds all primitives: Badge, LevelBadge, SimBadge, Loading, ErrorBox, Empty, Card, Tabs, Field, Help, useNotice.

### `frontend/src/components/ui.tsx`

```tsx
import { ReactNode, useState } from "react";
import { ALERT_STATUS, LEVEL, LEVEL_ICON, PLAN_STATUS, RESULT_STATUS, SOURCE_STATUS } from "../labels";

export const Badge = ({ kind, children, title }: { kind: string; children: ReactNode; title?: string }) =>
  <span className={`badge badge-${kind}`} title={title}>{children}</span>;

export const LevelBadge = ({ level }: { level: string }) =>
  <Badge kind={`lv-${level}`} title={`Nivel ${LEVEL[level]}`}><b aria-hidden>{LEVEL_ICON[level]}</b> {LEVEL[level] ?? level}</Badge>;

export const AlertStatusBadge = ({ s }: { s: string }) => <Badge kind={`st-${s}`}>{ALERT_STATUS[s] ?? s}</Badge>;
export const PlanStatusBadge = ({ s }: { s: string }) => <Badge kind={`pl-${s}`}>{PLAN_STATUS[s] ?? s}</Badge>;
export const ResultBadge = ({ s }: { s: string }) =>
  <Badge kind={`rs-${s}`}>{s === "ok" ? "✓" : s === "requiere_validacion" ? "?" : "∅"} {RESULT_STATUS[s] ?? s}</Badge>;
export const SourceBadge = ({ s }: { s: string }) =>
  <Badge kind={`src-${s}`}>{s === "conectada" ? "●" : s === "sin_verificar" ? "○" : "×"} {SOURCE_STATUS[s] ?? s}</Badge>;
export const SimBadge = ({ show = true }: { show?: boolean }) =>
  show ? <Badge kind="sim" title="Datos simulados de demostración: no usar para decisiones">SIMULADO</Badge> : null;

export const Loading = ({ label = "Cargando…" }: { label?: string }) => <div className="loading" role="status"><span className="spinner" />{label}</div>;
export const ErrorBox = ({ error, onRetry }: { error: string; onRetry?: () => void }) =>
  <div className="error-box" role="alert"><b>No se pudo completar la operación.</b> {error}{onRetry && <button className="btn sm" onClick={onRetry}>Reintentar</button>}</div>;
export const Empty = ({ children }: { children: ReactNode }) => <div className="empty">{children}</div>;

export function Card({ title, children, actions, className = "" }: { title?: ReactNode; children: ReactNode; actions?: ReactNode; className?: string }) {
  return <section className={`card ${className}`}>
    {(title || actions) && <header className="card-h"><h3>{title}</h3><div className="row gap">{actions}</div></header>}
    <div className="card-b">{children}</div>
  </section>;
}

export function Tabs({ tabs, initial }: { tabs: { id: string; label: ReactNode; content: () => ReactNode }[]; initial?: string }) {
  const [cur, setCur] = useState(initial ?? tabs[0].id);
  const t = tabs.find((x) => x.id === cur) ?? tabs[0];
  return <div>
    <div className="tabs" role="tablist">
      {tabs.map((x) => <button key={x.id} role="tab" aria-selected={x.id === cur} className={x.id === cur ? "tab on" : "tab"} onClick={() => setCur(x.id)}>{x.label}</button>)}
    </div>
    <div className="tab-body">{t.content()}</div>
  </div>;
}

export const Field = ({ label, children, hint }: { label: string; children: ReactNode; hint?: string }) =>
  <label className="field"><span>{label}</span>{children}{hint && <small>{hint}</small>}</label>;

export const Help = ({ text }: { text: string }) => <span className="help" title={text} aria-label={text}>?</span>;

export function useNotice() {
  const [msg, setMsg] = useState<{ t: "ok" | "err"; m: string } | null>(null);
  const node = msg ? <div className={`notice ${msg.t}`} role="status">{msg.m}<button onClick={() => setMsg(null)} aria-label="Cerrar">×</button></div> : null;
  return { node, ok: (m: string) => setMsg({ t: "ok", m }), err: (m: string) => setMsg({ t: "err", m }), clear: () => setMsg(null) };
}

```

### `frontend/src/components/Charts.tsx`

```tsx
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

```

