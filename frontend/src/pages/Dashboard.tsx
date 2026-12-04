import { L } from "../i18n";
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
    <b className="kpi-v">{v}</b>{hint ? <span className="kpi-n">{hint}</span> : <span className="kpi-n">{L("Ver origen →", "See source →")}</span>}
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
      <h1>{L("Resumen general", "Overview")}</h1>
      <p className="muted">{L("Sistema de monitoreo del territorio con datos verificables", "Territory monitoring system with verifiable data")}</p>
      {d.areas_simuladas > 0 && <p className="sim-quiet"><SimBadge /> {L(`${d.areas_simuladas} de ${d.areas} áreas usan registros de ejemplo; las demás tienen solo datos reales.`, `${d.areas_simuladas} of ${d.areas} areas use example records; the others have real data only.`)}</p>}
    </div>
    {d.areas === 0 ? <Empty>{L("No hay áreas monitoreadas.", "There are no monitored areas.")} <Link to="/areas/nueva" className="btn primary">{L("Crear la primera área", "Create the first area")}</Link></Empty> : <>
      <div className="kpis">
        <Kpi icon={SquareStack} label={L("Áreas monitoreadas", "Monitored areas")} value={d.areas} to="/areas" />
        <Kpi icon={Eye} label={L("Observaciones vigentes", "Current observations")} value={d.observaciones} to="/informes" />
        <Kpi icon={Activity} tone="t-prev" label={L("Alertas activas", "Active alerts")} value={totalActive} to="/alertas?only_open=1" hint={Object.entries(d.alertas_activas).filter(([, v]) => v).map(([k, v]) => `${v} ${LEVEL[k].toLowerCase()}`).join(" · ") || L("ninguna", "none")} />
        <Kpi icon={Layers} label={L("Áreas con cambios", "Areas with changes")} value={d.areas_con_cambios} to={`/areas?ids=${d.ids.areas_con_cambios.join(",")}`} />
        <Kpi icon={ClipboardCheck} tone="t-warn" label={L("Inspección pendiente", "Inspection pending")} value={d.areas_inspeccion_pendiente} to={`/areas?ids=${d.ids.areas_inspeccion_pendiente.join(",")}`} hint={L("Vencida según periodicidad", "Overdue for its schedule")} />
        <Kpi icon={Wrench} label={L("Intervenciones pendientes", "Pending interventions")} value={d.planes_pendientes} to="/planes" />
        <Kpi icon={Hourglass} label={L("Sin datos recientes", "No recent data")} value={d.areas_sin_datos_recientes} to={`/areas?ids=${d.ids.areas_sin_datos_recientes.join(",")}`} hint={L("Más antiguos que su periodicidad", "Older than its schedule")} />
        <Kpi icon={Database} tone="t-brand" label={L("Fuentes verificadas", "Verified sources")} value={`${d.fuentes.conectadas}/${d.fuentes.total}`} to="/fuentes" hint={d.fuentes.sin_verificar ? `${d.fuentes.sin_verificar} ${L("sin verificar", "not verified")}` : L("todas verificadas", "all verified")} />
      </div>
      <div className="grid-main">
        <Card title={L("Mapa de áreas y alertas activas", "Map of areas and active alerts")} actions={<Link to="/mapa" className="btn sm">{L("Abrir mapa global", "Open global map")}</Link>}>
          <MapView areas={areas.data} alerts={activeAlerts} height={430}
            fitBbox={bboxOf(areas.data)} onSelectArea={(id) => nav(`/areas/${id}`)} onSelectAlert={(id) => nav(`/alertas/${id}`)} />
        </Card>
        <Card title={L("Situaciones prioritarias", "Priority situations")} actions={<Link to="/alertas" className="btn sm">{L("Todas", "All")}</Link>}>
          {d.prioritarias.length === 0 ? <Empty>{L("Sin alertas abiertas.", "No open alerts.")}</Empty> :
            <ol className="prio">{d.prioritarias.filter((a) => inRange(a.created_at)).map((a) => <li key={a.id}>
              <Link to={`/alertas/${a.id}`}>
                <div className="row between"><LevelBadge level={a.level} /><AlertStatusBadge s={a.status} /></div>
                <b>{a.title}</b>
                <div className="small muted">{ALERT_TYPE[a.alert_type] ?? a.alert_type} · {L("valor", "value")} {fmtNum(a.observed_value)} {a.unit} ({L("umbral", "threshold")} {fmtNum(a.threshold)}) · {L("tendencia", "trend")}: {trend(a)}</div>
                {a.recommended_action && <div className="prio-action">{L("Acción", "Action")}: {a.recommended_action.slice(0, 110)}{a.recommended_action.length > 110 ? "…" : ""}</div>}
                <div className="small muted">{L("Responsable", "Owner")}: {a.assignee || L("sin asignar", "unassigned")} · {L("desde", "since")} {fmtDate(a.created_at)} · {L("puntuación", "score")} {a.priority.puntuacion}{a.is_simulated && L(" · SIMULADO", " · SIMULATED")}</div>
              </Link></li>)}</ol>}
        </Card>
      </div>
      <div className="grid-3">
        <Card title={L("Alertas activas por nivel", "Active alerts by level")}>
          <ResponsiveContainer width="100%" height={180}>
            <BarChart data={Object.entries(d.alertas_activas).map(([k, v]) => ({ k: LEVEL[k], v, c: LV_COLORS[k] }))}>
              <CartesianGrid vertical={false} /><XAxis dataKey="k" fontSize={11} /><YAxis allowDecimals={false} fontSize={11} width={30} /><Tooltip />
              <Bar dataKey="v" name={L("Alertas", "Alerts")} isAnimationActive={false}>{Object.keys(d.alertas_activas).map((k) => <Cell key={k} fill={LV_COLORS[k]} />)}</Bar>
            </BarChart>
          </ResponsiveContainer>
        </Card>
        <Card title={L("Áreas por dominio", "Areas by domain")}>
          <ul className="dist">{byDomain.map((x) => <li key={x.k}>
            <div className="row between"><span>{x.l}</span><b className={`mono tone-${x.k}`}>{String(x.n).padStart(2, "0")}</b></div>
            <div className="bar"><i className={`fill-${x.k}`} style={{ width: `${(100 * x.n) / areas.data!.length}%` }} /></div>
          </li>)}</ul>
        </Card>
        <Card title={L("Calidad y actualización", "Quality and freshness")}>
          <ul className="plain">
            <li>{L("Alertas nuevas en 7 días", "New alerts in 7 days")}: <b>{d.alertas_nuevas_7d}</b></li>
            <li>{L("Resultados de indicadores con datos insuficientes", "Indicator results with insufficient data")}: <b>{d.indicadores_datos_insuficientes}</b></li>
            <li>{L("Fuentes sin verificar", "Unverified sources")}: <b>{d.fuentes.sin_verificar}</b> <Link to="/fuentes">{L("verificar", "verify")}</Link></li>
          </ul>
        </Card>
      </div>
    </>}
  </div>;
}

function trend(a: Alert) {
  if (a.previous_value == null || a.observed_value == null) return L("sin observación previa", "no previous observation");
  const d = a.observed_value - a.previous_value;
  return d === 0 ? L("estable", "stable") : `${d > 0 ? "↑" : "↓"} ${fmtNum(Math.abs(d), 3)} ${a.unit}`;
}

export function bboxOf(areas: Area[]): number[] | null {
  if (!areas.length) return null;
  return areas.reduce((b, a) => [Math.min(b[0], a.bbox[0]), Math.min(b[1], a.bbox[1]), Math.max(b[2], a.bbox[2]), Math.max(b[3], a.bbox[3])],
    [180, 90, -180, -90]);
}
