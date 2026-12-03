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
    if (area) api.post<Plan>("/plans", { title: "Plan de intervención", area_id: area }).then((p) => nav(`/planes/${p.id}`, { replace: true })).catch(() => {});
  }, []);
  const done = (data ?? []).map((p) => (p.tasks.length ? p.tasks.filter((t) => t.done).length / p.tasks.length : 0));
  return <div className="page">
    <div className="page-h"><h1>Planes de acción</h1><p className="muted">Se crean desde una alerta confirmada o desde la ficha de un área. Las recomendaciones automáticas se distinguen de las decisiones aprobadas.</p></div>
    {error ? <ErrorBox error={error} onRetry={reload} /> : loading ? <Loading /> : !data?.length ? <Empty>No hay planes de acción.</Empty> :
      <table className="tbl"><thead><tr><th>Código</th><th>Título</th><th>Área</th><th>Prioridad</th><th>Estado</th><th>Origen</th><th>Responsable</th><th>Límite</th><th>Coste</th><th>Avance</th></tr></thead>
        <tbody>{data.map((p, i) => <tr key={p.id}>
          <td><Link to={`/planes/${p.id}`}>{p.code}</Link></td><td><Link to={`/planes/${p.id}`}>{p.title}</Link>{p.alternative_of_id && <div className="small muted">alternativa</div>}</td>
          <td>{p.area_name}</td><td><LevelBadge level={p.priority} /></td><td><PlanStatusBadge s={p.status} /></td>
          <td className="small">{p.origin === "decision_profesional" ? `Aprobado por ${p.approved_by}` : "Recomendación automática"}</td>
          <td>{p.responsible || "—"}</td><td>{fmtDate(p.due_date)}</td>
          <td>{p.estimated_cost != null ? `${fmtNum(p.estimated_cost)} ${p.cost_currency} (${p.cost_origin})` : "sin dato"}</td>
          <td><progress value={done[i]} max={1} aria-label="Avance de tareas" /> {Math.round(done[i] * 100)}%</td>
        </tr>)}</tbody></table>}
  </div>;
}
