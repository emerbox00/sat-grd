import { Activity, ClipboardCheck, Database, Eye, Hourglass, Layers, SquareStack, Wrench, type LucideIcon } from "lucide-react";
import { Link, useNavigate } from "react-router-dom";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis, Cell } from "recharts";
import { api } from "../api";
import MapView from "../components/MapView";
import { AlertStatusBadge, Card, Empty, ErrorBox, LevelBadge, Loading, SimBadge } from "../components/ui";
import { useTime } from "../context";
import { useAsync } from "../hooks";
import { ALERT_TYPE, DOMAIN, LEVEL, fmtDate, fmtNum } from "../labels";
import type { Alert, Area, Summary } from "../types";

const LV_COLORS: Record<string, string> = { informativa: "#60a5fa", preventiva: "#f59e0b", alta: "#f87171", critica: "#e11d48" };

function Kpi({ label, value, to, hint, icon: Icon, tone = "" }: { label: string; value: number | string; to: string; hint?: string; icon: LucideIcon; tone?: string }) {
  const v = typeof value === "number" && value < 10 ? String(value).padStart(2, "0") : value;
  return <Link to={to} className={`kpi ${tone}`} title={hint}>
    <span className="kpi-top"><span className="kpi-l">{label}</span><Icon size={16} className="kpi-ico" aria-hidden /></span>
    <b className="kpi-v">{v}</b>{hint ? <span className="kpi-n">{hint}</span> : <span className="kpi-n">Ver origen →</span>}
  </Link>;
}

export default function Dashboard() {
  const nav = useNavigate();
  const { inRange } = useTime();
  const s = useAsync(() => api.get<Summary>("/dashboard/summary"), []);
  const areas = useAsync(() => api.get<Area[]>("/areas"), []);
  const alerts = useAsync(() => api.get<Alert[]>("/alerts?only_open=true"), []);
  if (s.error) return <ErrorBox error={s.error} onRetry={s.reload} />;
  if (!s.data || !areas.data) return <Loading />;
  const d = s.data;
  const activeAlerts = (alerts.data ?? []).filter((a) => inRange(a.created_at));
  const totalActive = Object.values(d.alertas_activas).reduce((a, b) => a + b, 0);
  const byDomain = Object.entries(DOMAIN).map(([k, l]) => ({ k, l, n: areas.data!.filter((a) => a.domain === k).length })).filter((x) => x.n);
  return <div className="page">
    <div className="page-h">
      <h1>Resumen general</h1>
      <p className="muted">Monitoreo de territorio e infraestructura con evidencia verificable</p>
      {d.areas_simuladas > 0 && <p className="sim-quiet"><SimBadge /> {d.areas_simuladas} de {d.areas} áreas usan registros de ejemplo; las demás tienen solo datos reales.</p>}
    </div>
    {d.areas === 0 ? <Empty>No hay áreas monitoreadas. <Link to="/areas/nueva" className="btn primary">Crear la primera área</Link></Empty> : <>
      <div className="kpis">
        <Kpi icon={SquareStack} label="Áreas monitoreadas" value={d.areas} to="/areas" />
        <Kpi icon={Eye} label="Observaciones vigentes" value={d.observaciones} to="/informes" />
        <Kpi icon={Activity} tone="t-prev" label="Alertas activas" value={totalActive} to="/alertas?only_open=1" hint={Object.entries(d.alertas_activas).filter(([, v]) => v).map(([k, v]) => `${v} ${LEVEL[k].toLowerCase()}`).join(" · ") || "ninguna"} />
        <Kpi icon={Layers} label="Áreas con cambios" value={d.areas_con_cambios} to={`/areas?ids=${d.ids.areas_con_cambios.join(",")}`} />
        <Kpi icon={ClipboardCheck} tone="t-warn" label="Inspección pendiente" value={d.areas_inspeccion_pendiente} to={`/areas?ids=${d.ids.areas_inspeccion_pendiente.join(",")}`} hint="Vencida según periodicidad" />
        <Kpi icon={Wrench} label="Intervenciones pendientes" value={d.planes_pendientes} to="/planes" />
        <Kpi icon={Hourglass} label="Sin datos recientes" value={d.areas_sin_datos_recientes} to={`/areas?ids=${d.ids.areas_sin_datos_recientes.join(",")}`} hint="Más antiguos que su periodicidad" />
        <Kpi icon={Database} tone="t-brand" label="Fuentes verificadas" value={`${d.fuentes.conectadas}/${d.fuentes.total}`} to="/fuentes" hint={d.fuentes.sin_verificar ? `${d.fuentes.sin_verificar} sin verificar` : "todas verificadas"} />
      </div>
      <div className="grid-main">
        <Card title="Mapa de áreas y alertas activas" actions={<Link to="/mapa" className="btn sm">Abrir mapa global</Link>}>
          <MapView areas={areas.data} alerts={activeAlerts} height={430}
            fitBbox={bboxOf(areas.data)} onSelectArea={(id) => nav(`/areas/${id}`)} onSelectAlert={(id) => nav(`/alertas/${id}`)} />
        </Card>
        <Card title="Situaciones prioritarias" actions={<Link to="/alertas" className="btn sm">Todas</Link>}>
          {d.prioritarias.length === 0 ? <Empty>Sin alertas abiertas.</Empty> :
            <ol className="prio">{d.prioritarias.filter((a) => inRange(a.created_at)).map((a) => <li key={a.id}>
              <Link to={`/alertas/${a.id}`}>
                <div className="row between"><LevelBadge level={a.level} /><AlertStatusBadge s={a.status} /></div>
                <b>{a.title}</b>
                <div className="small muted">{ALERT_TYPE[a.alert_type] ?? a.alert_type} · valor {fmtNum(a.observed_value)} {a.unit} (umbral {fmtNum(a.threshold)}) · tendencia: {trend(a)}</div>
                {a.recommended_action && <div className="prio-action">Acción: {a.recommended_action.slice(0, 110)}{a.recommended_action.length > 110 ? "…" : ""}</div>}
                <div className="small muted">Responsable: {a.assignee || "sin asignar"} · desde {fmtDate(a.created_at)} · puntuación {a.priority.puntuacion}{a.is_simulated && " · SIMULADO"}</div>
              </Link></li>)}</ol>}
        </Card>
      </div>
      <div className="grid-3">
        <Card title="Alertas activas por nivel">
          <ResponsiveContainer width="100%" height={180}>
            <BarChart data={Object.entries(d.alertas_activas).map(([k, v]) => ({ k: LEVEL[k], v, c: LV_COLORS[k] }))}>
              <CartesianGrid vertical={false} /><XAxis dataKey="k" fontSize={11} /><YAxis allowDecimals={false} fontSize={11} width={30} /><Tooltip />
              <Bar dataKey="v" name="Alertas" isAnimationActive={false}>{Object.keys(d.alertas_activas).map((k) => <Cell key={k} fill={LV_COLORS[k]} />)}</Bar>
            </BarChart>
          </ResponsiveContainer>
        </Card>
        <Card title="Áreas por dominio">
          <ul className="dist">{byDomain.map((x) => <li key={x.k}>
            <div className="row between"><span>{x.l}</span><b className={`mono tone-${x.k}`}>{String(x.n).padStart(2, "0")}</b></div>
            <div className="bar"><i className={`fill-${x.k}`} style={{ width: `${(100 * x.n) / areas.data!.length}%` }} /></div>
          </li>)}</ul>
        </Card>
        <Card title="Calidad y actualización">
          <ul className="plain">
            <li>Alertas nuevas en 7 días: <b>{d.alertas_nuevas_7d}</b></li>
            <li>Resultados de indicadores con datos insuficientes: <b>{d.indicadores_datos_insuficientes}</b></li>
            <li>Fuentes sin verificar: <b>{d.fuentes.sin_verificar}</b> <Link to="/fuentes">verificar</Link></li>
          </ul>
        </Card>
      </div>
    </>}
  </div>;
}

function trend(a: Alert) {
  if (a.previous_value == null || a.observed_value == null) return "sin observación previa";
  const d = a.observed_value - a.previous_value;
  return d === 0 ? "estable" : `${d > 0 ? "↑" : "↓"} ${fmtNum(Math.abs(d), 3)} ${a.unit}`;
}

export function bboxOf(areas: Area[]): number[] | null {
  if (!areas.length) return null;
  return areas.reduce((b, a) => [Math.min(b[0], a.bbox[0]), Math.min(b[1], a.bbox[1]), Math.max(b[2], a.bbox[2]), Math.max(b[3], a.bbox[3])],
    [180, 90, -180, -90]);
}
