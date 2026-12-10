// Lo que le ha pasado al lugar en las últimas décadas: los episodios fuera de lo común que guardan los registros
// del pasado (lluvias, crecientes, oleaje, sismos, fuego, sequías…). Una fila por registro, con los íconos de los
// dominios a los que sirve, y las fases de El Niño y La Niña de fondo. La usan OBSERVAR y VERIFICAR.
import { Activity, CloudRain, Droplets, Flame, Globe, Mountain, Sun, Thermometer, Waves, Wind, type LucideIcon } from "lucide-react";
import { useMemo, useState } from "react";
import { DomainBadges } from "../domains";
import { L, LOC } from "../i18n";
import type { Observation } from "../types";
import "./past.css";

type Ev = { fecha: string; fin?: string; tipo: string; magnitud?: number | null; unidad?: string; texto: string };
type Factor = { key: string; nombre: string; dominios: string[]; resumen: string; eventos: Ev[]; aplica?: boolean };

const META: Record<string, { icon: LucideIcon; color: string; name: string }> = {
  lluvias: { icon: CloudRain, color: "#3b82f6", name: L("Lluvias extremas", "Extreme rain") },
  crecientes: { icon: Droplets, color: "#06b6d4", name: L("Crecientes del río", "River floods") },
  oleaje: { icon: Waves, color: "#0ea5e9", name: L("Oleaje alto", "High waves") },
  sequias: { icon: Sun, color: "#d97706", name: L("Sequías", "Droughts") },
  rachas_secas: { icon: Sun, color: "#f59e0b", name: L("Rachas secas", "Dry spells") },
  calor: { icon: Thermometer, color: "#ef4444", name: L("Calor extremo", "Extreme heat") },
  focos: { icon: Flame, color: "#f97316", name: L("Focos de calor", "Hotspots") },
  vientos: { icon: Wind, color: "#a3a3a3", name: L("Vientos fuertes", "Strong winds") },
  sismos: { icon: Activity, color: "#a855f7", name: L("Sismos", "Earthquakes") },
  cicatrices: { icon: Mountain, color: "#fb923c", name: L("Posibles cicatrices", "Possible scars") },
  enso: { icon: Globe, color: "#64748b", name: L("El Niño y La Niña", "El Niño and La Niña") },
};
const ORDER = Object.keys(META);
const yr = (s: string) => { const d = new Date(s.length === 7 ? s + "-15" : s); return d.getUTCFullYear() + (d.getUTCMonth() + d.getUTCDate() / 31) / 12; };

export function pastFactors(obs: Observation[]): Factor[] {
  const latest = new Map<string, Observation>();
  for (const o of obs) if (o.variable.startsWith("pasado_")) {
    const prev = latest.get(o.variable);
    if (!prev || prev.acquisition_date < o.acquisition_date) latest.set(o.variable, o);
  }
  return Array.from(latest.values()).map((o) => {
    const d = (o.details ?? {}) as { eventos?: Ev[]; dominios?: string[]; nombre?: string; aplica?: boolean };
    return { key: o.variable.slice(7), nombre: d.nombre ?? o.variable, dominios: d.dominios ?? [], resumen: o.method ?? "", eventos: d.eventos ?? [], aplica: d.aplica };
  }).sort((a, b) => ORDER.indexOf(a.key) - ORDER.indexOf(b.key));
}

export default function PastEvents({ obs, cur }: { obs: Observation[]; cur: number | null }) {
  const factors = useMemo(() => pastFactors(obs), [obs]);
  const [sel, setSel] = useState<string | null>(null);
  if (!factors.length) return null;
  const rows = factors.filter((f) => f.key !== "enso" && f.aplica !== false);
  const enso = factors.find((f) => f.key === "enso");
  const now = new Date().getUTCFullYear() + new Date().getUTCMonth() / 12;
  const all = rows.flatMap((f) => f.eventos.map((e) => yr(e.fecha)));
  const y0 = Math.floor(Math.min(1980, ...all));
  const W = 1000, padL = 8, rowH = 24, top = 22, H = top + Math.max(1, rows.length) * rowH + 6;
  const x = (y: number) => padL + ((y - y0) / (now - y0)) * (W - padL - 8);
  const ticks = Array.from({ length: Math.floor((now - y0) / 5) + 1 }, (_, i) => y0 + 5 * i).filter((t) => t % 5 === 0);
  const f = rows.find((r) => r.key === sel) ?? null;
  const curY = cur ? new Date(cur).getUTCFullYear() + new Date(cur).getUTCMonth() / 12 : null;
  return <section className="past">
    <header className="past-h">
      <h3>{L("Lo que ha pasado en el lugar", "What has happened at the place")}</h3>
      <p className="small muted">{L("Episodios fuera de lo común para este mismo punto, según registros abiertos de las últimas décadas. Toque una fila para ver sus eventos. Los íconos de colores muestran a qué dominios sirve cada registro.", "Unusual episodes for this same spot, from open records of recent decades. Tap a row to see its events. The coloured icons show which domains each record serves.")}</p>
    </header>
    <div className="past-rows">
      {rows.map((r) => { const M = META[r.key]; const I = M?.icon ?? Globe; return <button key={r.key} className={`past-row ${sel === r.key ? "on" : ""}`} onClick={() => setSel(sel === r.key ? null : r.key)} aria-pressed={sel === r.key}>
        <I size={15} style={{ color: M?.color }} aria-hidden /><b>{M?.name ?? r.nombre}</b><span className="past-n">{r.eventos.length}</span><DomainBadges domains={r.dominios} size={12} />
      </button>; })}
    </div>
    <svg viewBox={`0 0 ${W} ${H}`} className="past-svg" role="img" aria-label={L("Eventos del pasado por año", "Past events by year")}>
      {enso?.eventos.map((e, i) => <rect key={i} x={x(yr(e.fecha))} y={top - 4} width={Math.max(2, x(yr(e.fin ?? e.fecha)) - x(yr(e.fecha)))} height={H - top}
        fill={e.tipo === "nina" ? "#3b82f6" : "#ef4444"} opacity={0.09}><title>{e.texto}</title></rect>)}
      {x(2018) > padL && <rect x={x(2018)} y={top - 4} width={x(now) - x(2018)} height={H - top} fill="none" stroke="var(--line2)" strokeDasharray="3 3"><title>{L("Periodo con imágenes de satélite", "Period with satellite images")}</title></rect>}
      {ticks.map((t) => <g key={t}><line x1={x(t)} x2={x(t)} y1={top - 6} y2={H} stroke="var(--line)" /><text x={x(t) + 2} y={12} fontSize="11" fill="var(--muted)">{t}</text></g>)}
      {rows.map((r, i) => {
        const M = META[r.key]; const mags = r.eventos.map((e) => e.magnitud ?? 0); const mx = Math.max(1, ...mags);
        return <g key={r.key} opacity={sel && sel !== r.key ? 0.3 : 1}>
          {r.eventos.map((e, k) => <circle key={k} cx={x(yr(e.fecha))} cy={top + i * rowH + rowH / 2} r={3 + 5 * ((e.magnitud ?? 0) / mx)}
            fill={M?.color ?? "#999"} fillOpacity={0.55} stroke={M?.color ?? "#999"}><title>{e.texto} · {new Date(e.fecha).toLocaleDateString(LOC)}</title></circle>)}
        </g>;
      })}
      {curY && curY >= y0 && <line x1={x(curY)} x2={x(curY)} y1={top - 6} y2={H} stroke="var(--ink)" strokeWidth={1.5}><title>{L("Fecha elegida en la línea de tiempo", "Date chosen on the timeline")}</title></line>}
    </svg>
    <p className="small muted past-legend">{enso && <><span className="sw nina" /> La Niña <span className="sw nino" /> El Niño · </>}<span className="sw img" /> {L("periodo con imágenes", "period with images")} · {L("el tamaño del punto crece con la magnitud", "dot size grows with magnitude")}</p>
    {enso && <p className="small">{enso.resumen}</p>}
    {f && <div className="past-detail">
      <p>{f.resumen}</p>
      <ol>{[...f.eventos].sort((a, b) => (b.magnitud ?? 0) - (a.magnitud ?? 0)).slice(0, 12).map((e, k) => <li key={k}><b>{new Date(e.fecha).toLocaleDateString(LOC, { day: "numeric", month: "short", year: "numeric" })}</b> · {e.texto}</li>)}</ol>
      {f.eventos.length > 12 && <p className="small muted">{L(`Y ${f.eventos.length - 12} más, de menor magnitud.`, `And ${f.eventos.length - 12} more, of lower magnitude.`)}</p>}
    </div>}
    {factors.filter((x) => x.aplica === false).map((x) => <p key={x.key} className="small muted">{META[x.key]?.name ?? x.nombre}: {x.resumen}</p>)}
  </section>;
}
