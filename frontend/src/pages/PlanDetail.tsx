import { FormEvent, useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api } from "../api";
import { Card, ErrorBox, Field, LevelBadge, Loading, PlanStatusBadge, useNotice } from "../components/ui";
import { useAuth, useRefresh } from "../context";
import { useAsync } from "../hooks";
import { LEVEL, PLAN_NEXT, PLAN_STATUS, fmtDate, fmtNum } from "../labels";
import type { Plan } from "../types";

type Alt = { id: string; code: string; title: string; status: string; coste: number | null; moneda: string; origen_coste: string; duracion_dias: number | null; impacto_esperado: string; riesgo_residual: string; es_original: boolean };
const TEXT: [keyof Plan, string][] = [
  ["problem", "Problema identificado"], ["evidence_summary", "Evidencia disponible"], ["preliminary_diagnosis", "Diagnóstico preliminar"],
  ["recommended_actions", "Acciones recomendadas"], ["human_resources", "Recursos humanos"], ["equipment", "Equipos necesarios"],
  ["dependencies", "Dependencias"], ["closure_criteria", "Criterios de cierre"], ["expected_impact", "Impacto esperado"], ["residual_risk", "Riesgo residual"],
];

export default function PlanDetail() {
  const { id } = useParams();
  const nav = useNavigate();
  const { canWrite } = useAuth();
  const { bump } = useRefresh();
  const notice = useNotice();
  const plan = useAsync(() => api.get<Plan>(`/plans/${id}`), [id]);
  const alts = useAsync(() => api.get<Alt[]>(`/plans/${id}/alternatives`), [id]);
  const [f, setF] = useState<Record<string, string>>({});
  const [task, setTask] = useState("");
  const [comment, setComment] = useState("");
  useEffect(() => {
    const p = plan.data; if (!p) return;
    setF({ ...Object.fromEntries(TEXT.map(([k]) => [k, String(p[k] ?? "")])), title: p.title, priority: p.priority, intervention_type: p.intervention_type,
      estimated_cost: p.estimated_cost?.toString() ?? "", cost_currency: p.cost_currency, cost_origin: p.cost_origin,
      estimated_duration_days: p.estimated_duration_days?.toString() ?? "", responsible: p.responsible,
      start_date: p.start_date?.slice(0, 10) ?? "", due_date: p.due_date?.slice(0, 10) ?? "" });
  }, [plan.data]);
  if (plan.error) return <ErrorBox error={plan.error} onRetry={plan.reload} />;
  if (!plan.data) return <Loading />;
  const p = plan.data;
  const locked = p.status === "completado" || p.status === "cancelado" || !canWrite;
  const run = async (fn: () => Promise<unknown>, ok: string) => { try { await fn(); notice.ok(ok); plan.reload(); alts.reload(); bump(); } catch (e) { notice.err((e as Error).message); } };
  const save = (e: FormEvent) => {
    e.preventDefault();
    const body: Record<string, unknown> = { ...f, estimated_cost: f.estimated_cost === "" ? null : +f.estimated_cost,
      estimated_duration_days: f.estimated_duration_days === "" ? null : +f.estimated_duration_days,
      start_date: f.start_date || null, due_date: f.due_date || null };
    run(() => api.patch(`/plans/${p.id}`, body), p.status === "aprobado" ? "Guardado. La aprobación se revocó y el plan vuelve a «Propuesto»." : "Plan guardado");
  };
  const set = (k: string) => (e: { target: { value: string } }) => setF({ ...f, [k]: e.target.value });
  return <div className="page">
    <p className="crumbs"><Link to="/planes">Planes</Link> / {p.code}</p>
    <div className="page-h"><h1>{p.title}</h1>
      <div className="row gap wrap"><PlanStatusBadge s={p.status} /><LevelBadge level={p.priority} />
        <span className={p.origin === "decision_profesional" ? "badge badge-ok" : "badge badge-auto"}>{p.origin === "decision_profesional" ? `Decisión profesional · aprobado por ${p.approved_by} el ${fmtDate(p.approved_at)}` : "Recomendación automática — pendiente de aprobación profesional"}</span>
        <span className="muted">Área <Link to={`/areas/${p.area_id}`}>{p.area_name}</Link>{p.alert_id && <> · <Link to={`/alertas/${p.alert_id}`}>alerta de origen</Link></>}</span></div>
    </div>
    {notice.node}
    <div className="grid-2">
      <form onSubmit={save}>
        <Card title="Contenido del plan" actions={!locked && <button className="btn primary sm">Guardar</button>}>
          <fieldset disabled={locked}>
            <Field label="Título"><input value={f.title ?? ""} onChange={set("title")} /></Field>
            <div className="row gap">
              <Field label="Prioridad"><select value={f.priority} onChange={set("priority")}>{Object.entries(LEVEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></Field>
              <Field label="Tipo de intervención"><select value={f.intervention_type} onChange={set("intervention_type")}>{["inspeccion", "estudio_especializado", "mantenimiento_preventivo", "mitigacion", "reparacion", "monitoreo_reforzado"].map((x) => <option key={x}>{x}</option>)}</select></Field>
              <Field label="Responsable"><input value={f.responsible ?? ""} onChange={set("responsible")} /></Field>
            </div>
            {TEXT.map(([k, l]) => <Field key={k} label={l}><textarea rows={2} value={f[k] ?? ""} onChange={set(k)} /></Field>)}
            <div className="row gap">
              <Field label="Coste estimado"><input type="number" min={0} step="any" value={f.estimated_cost ?? ""} onChange={set("estimated_cost")} /></Field>
              <Field label="Moneda"><input value={f.cost_currency ?? ""} onChange={set("cost_currency")} placeholder="COP, USD…" /></Field>
              <Field label="Origen del coste" hint="Obligatorio si hay coste"><select value={f.cost_origin} onChange={set("cost_origin")}>{["sin_dato", "introducido", "catalogo", "estimacion"].map((x) => <option key={x}>{x}</option>)}</select></Field>
            </div>
            <div className="row gap">
              <Field label="Duración (días)"><input type="number" min={0} value={f.estimated_duration_days ?? ""} onChange={set("estimated_duration_days")} /></Field>
              <Field label="Inicio"><input type="date" value={f.start_date ?? ""} onChange={set("start_date")} /></Field>
              <Field label="Fecha límite"><input type="date" value={f.due_date ?? ""} onChange={set("due_date")} /></Field>
            </div>
            <p className="small muted">Indicadores de seguimiento: {p.tracking_indicators.join(", ") || "—"}. TERRASCOPE no inventa presupuestos: el coste solo existe si se introduce con su origen.</p>
          </fieldset>
        </Card>
      </form>
      <div>
        {canWrite && PLAN_NEXT[p.status].length > 0 && <Card title="Estado de ejecución">
          <Field label="Comentario"><input value={comment} onChange={(e) => setComment(e.target.value)} /></Field>
          <div className="row gap wrap">{PLAN_NEXT[p.status].map((s) => <button key={s} className={`btn sm ${s === "aprobado" ? "primary" : s === "cancelado" ? "danger" : ""}`}
            onClick={() => run(() => api.post(`/plans/${p.id}/status`, { status: s, comment }), `Estado: ${PLAN_STATUS[s]}`)}>→ {PLAN_STATUS[s]}</button>)}</div>
          <p className="small muted">Aprobar exige responsable. Completar exige tareas cerradas y criterios de cierre.</p>
        </Card>}
        <Card title={`Tareas (${p.tasks.filter((t) => t.done).length}/${p.tasks.length})`}>
          <ul className="plain">{p.tasks.map((t) => <li key={t.id}><label className="chk"><input type="checkbox" checked={t.done} disabled={locked} onChange={() => run(() => api.post(`/plans/${p.id}/tasks/${t.id}/toggle`), "Tarea actualizada")} /> {t.title}</label></li>)}</ul>
          {!locked && <div className="row gap"><input value={task} onChange={(e) => setTask(e.target.value)} placeholder="Nueva tarea" aria-label="Nueva tarea" />
            <button className="btn sm" disabled={!task.trim()} onClick={() => run(async () => { await api.post(`/plans/${p.id}/tasks`, { title: task }); setTask(""); }, "Tarea añadida")}>Añadir</button></div>}
        </Card>
        <Card title="Planes alternativos" actions={canWrite && <button className="btn sm" onClick={async () => {
          try { const n = await api.post<Plan>("/plans", { title: `Alternativa de ${p.code}`, area_id: p.area_id, alternative_of_id: p.alternative_of_id ?? p.id, problem: p.problem, priority: p.priority }); nav(`/planes/${n.id}`); }
          catch (e) { notice.err((e as Error).message); }
        }}>+ Alternativa</button>}>
          {(alts.data?.length ?? 0) < 2 ? <p className="small muted">Sin alternativas. Cree una para comparar coste, tiempo, impacto esperado y riesgo residual.</p> :
            <table className="tbl compact"><thead><tr><th>Plan</th><th>Coste</th><th>Duración</th><th>Impacto esperado</th><th>Riesgo residual</th></tr></thead>
              <tbody>{alts.data!.map((x) => <tr key={x.id} className={x.id === p.id ? "hl" : ""}><td><Link to={`/planes/${x.id}`}>{x.code}</Link>{x.es_original && " (original)"}</td>
                <td>{x.coste != null ? `${fmtNum(x.coste)} ${x.moneda} (${x.origen_coste})` : "sin dato"}</td><td>{x.duracion_dias ?? "—"} d</td><td className="small">{x.impacto_esperado || "—"}</td><td className="small">{x.riesgo_residual || "—"}</td></tr>)}</tbody></table>}
        </Card>
      </div>
    </div>
  </div>;
}
