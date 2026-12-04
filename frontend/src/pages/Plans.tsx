import { L } from "../i18n";
import { useEffect, useRef } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { api } from "../api";
import { Empty, ErrorBox, LevelBadge, Loading, PlanStatusBadge } from "../components/ui";
import { useAsync } from "../hooks";
import { fmtDate, fmtNum } from "../labels";
import type { Plan } from "../types";

export default function Plans() {
  const [sp] = useSearchParams();
  const nav = useNavigate();
  const { data, error, loading, reload } = useAsync(() => api.get<Plan[]>("/plans"), []);
  const once = useRef(false);
  useEffect(() => {
    const area = sp.get("nuevo");
    if (area && !once.current) once.current = true; else return;
    if (area) api.post<Plan>("/plans", { title: L("Plan de intervención", "Intervention plan"), area_id: area }).then((p) => nav(`/planes/${p.id}`, { replace: true })).catch(() => {});
  }, []);
  const done = (data ?? []).map((p) => (p.tasks.length ? p.tasks.filter((t) => t.done).length / p.tasks.length : 0));
  return <div className="page">
    <div className="page-h"><h1>{L("Planes de acción", "Action plans")}</h1><p className="muted">{L("Se crean desde una alerta confirmada o desde la ficha de un área. Las recomendaciones automáticas se distinguen de las decisiones aprobadas.", "They are created from a confirmed alert or from an area’s profile. Automatic recommendations are kept apart from approved decisions.")}</p></div>
    {error ? <ErrorBox error={error} onRetry={reload} /> : loading ? <Loading /> : !data?.length ? <Empty>{L("No hay planes de acción.", "There are no action plans.")}</Empty> :
      <table className="tbl"><thead><tr><th>{L("Código", "Code")}</th><th>{L("Título", "Title")}</th><th>{L("Área", "Area")}</th><th>{L("Prioridad", "Priority")}</th><th>{L("Estado", "Status")}</th><th>{L("Origen", "Origin")}</th><th>{L("Responsable", "Owner")}</th><th>{L("Límite", "Due")}</th><th>{L("Coste", "Cost")}</th><th>{L("Avance", "Progress")}</th></tr></thead>
        <tbody>{data.map((p, i) => <tr key={p.id}>
          <td><Link to={`/planes/${p.id}`}>{p.code}</Link></td><td><Link to={`/planes/${p.id}`}>{p.title}</Link>{p.alternative_of_id && <div className="small muted">{L("alternativa", "alternative")}</div>}</td>
          <td>{p.area_name}</td><td><LevelBadge level={p.priority} /></td><td><PlanStatusBadge s={p.status} /></td>
          <td className="small">{p.origin === "decision_profesional" ? `${L("Aprobado por", "Approved by")} ${p.approved_by}` : L("Recomendación automática", "Automatic recommendation")}</td>
          <td>{p.responsible || "—"}</td><td>{fmtDate(p.due_date)}</td>
          <td>{p.estimated_cost != null ? `${fmtNum(p.estimated_cost)} ${p.cost_currency} (${p.cost_origin})` : L("sin dato", "no data")}</td>
          <td><progress value={done[i]} max={1} aria-label={L("Avance de tareas", "Task progress")} /> {Math.round(done[i] * 100)}%</td>
        </tr>)}</tbody></table>}
  </div>;
}
