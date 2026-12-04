import { L } from "../i18n";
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
  ["problem", L("Problema identificado", "Problem identified")], ["evidence_summary", L("Evidencia disponible", "Available evidence")], ["preliminary_diagnosis", L("Diagnóstico preliminar", "Preliminary diagnosis")],
  ["recommended_actions", L("Acciones recomendadas", "Recommended actions")], ["human_resources", L("Recursos humanos", "Human resources")], ["equipment", L("Equipos necesarios", "Equipment needed")],
  ["dependencies", L("Dependencias", "Dependencies")], ["closure_criteria", L("Criterios de cierre", "Closure criteria")], ["expected_impact", L("Impacto esperado", "Expected impact")], ["residual_risk", L("Riesgo residual", "Residual risk")],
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
    run(() => api.patch(`/plans/${p.id}`, body), p.status === "aprobado" ? L("Guardado. La aprobación se revocó y el plan vuelve a «Propuesto».", "Saved. The approval was revoked and the plan goes back to “Proposed”.") : L("Plan guardado", "Plan saved"));
  };
  const set = (k: string) => (e: { target: { value: string } }) => setF({ ...f, [k]: e.target.value });
  return <div className="page">
    <p className="crumbs"><Link to="/planes">{L("Planes", "Plans")}</Link> / {p.code}</p>
    <div className="page-h"><h1>{p.title}</h1>
      <div className="row gap wrap"><PlanStatusBadge s={p.status} /><LevelBadge level={p.priority} />
        <span className={p.origin === "decision_profesional" ? "badge badge-ok" : "badge badge-auto"}>{p.origin === "decision_profesional" ? L(`Decisión profesional · aprobado por ${p.approved_by} el ${fmtDate(p.approved_at)}`, `Professional decision · approved by ${p.approved_by} on ${fmtDate(p.approved_at)}`) : L("Recomendación automática — pendiente de aprobación profesional", "Automatic recommendation — awaiting professional approval")}</span>
        <span className="muted">{L("Área", "Area")} <Link to={`/areas/${p.area_id}`}>{p.area_name}</Link>{p.alert_id && <> · <Link to={`/alertas/${p.alert_id}`}>{L("alerta de origen", "source alert")}</Link></>}</span></div>
    </div>
    {notice.node}
    <div className="grid-2">
      <form onSubmit={save}>
        <Card title={L("Contenido del plan", "Plan content")} actions={!locked && <button className="btn primary sm">{L("Guardar", "Save")}</button>}>
          <fieldset disabled={locked}>
            <Field label={L("Título", "Title")}><input value={f.title ?? ""} onChange={set("title")} /></Field>
            <div className="row gap">
              <Field label={L("Prioridad", "Priority")}><select value={f.priority} onChange={set("priority")}>{Object.entries(LEVEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></Field>
              <Field label={L("Tipo de intervención", "Intervention type")}><select value={f.intervention_type} onChange={set("intervention_type")}>{["inspeccion", "estudio_especializado", "mantenimiento_preventivo", "mitigacion", "reparacion", "monitoreo_reforzado"].map((x) => <option key={x}>{x}</option>)}</select></Field>
              <Field label={L("Responsable", "Owner")}><input value={f.responsible ?? ""} onChange={set("responsible")} /></Field>
            </div>
            {TEXT.map(([k, l]) => <Field key={k} label={l}><textarea rows={2} value={f[k] ?? ""} onChange={set(k)} /></Field>)}
            <div className="row gap">
              <Field label={L("Coste estimado", "Estimated cost")}><input type="number" min={0} step="any" value={f.estimated_cost ?? ""} onChange={set("estimated_cost")} /></Field>
              <Field label={L("Moneda", "Currency")}><input value={f.cost_currency ?? ""} onChange={set("cost_currency")} placeholder="COP, USD…" /></Field>
              <Field label={L("Origen del coste", "Cost origin")} hint={L("Obligatorio si hay coste", "Required if there is a cost")}><select value={f.cost_origin} onChange={set("cost_origin")}>{["sin_dato", "introducido", "catalogo", "estimacion"].map((x) => <option key={x}>{x}</option>)}</select></Field>
            </div>
            <div className="row gap">
              <Field label={L("Duración (días)", "Duration (days)")}><input type="number" min={0} value={f.estimated_duration_days ?? ""} onChange={set("estimated_duration_days")} /></Field>
              <Field label={L("Inicio", "Start")}><input type="date" value={f.start_date ?? ""} onChange={set("start_date")} /></Field>
              <Field label={L("Fecha límite", "Due date")}><input type="date" value={f.due_date ?? ""} onChange={set("due_date")} /></Field>
            </div>
            <p className="small muted">{L("Indicadores de seguimiento", "Tracking indicators")}: {p.tracking_indicators.join(", ") || "—"}. {L("SAT-GRD no inventa presupuestos: el coste solo existe si se introduce con su origen.", "SAT-GRD does not make up budgets: a cost exists only if it is entered with its origin.")}</p>
          </fieldset>
        </Card>
      </form>
      <div>
        {canWrite && PLAN_NEXT[p.status].length > 0 && <Card title={L("Estado de ejecución", "Execution status")}>
          <Field label={L("Comentario", "Comment")}><input value={comment} onChange={(e) => setComment(e.target.value)} /></Field>
          <div className="row gap wrap">{PLAN_NEXT[p.status].map((s) => <button key={s} className={`btn sm ${s === "aprobado" ? "primary" : s === "cancelado" ? "danger" : ""}`}
            onClick={() => run(() => api.post(`/plans/${p.id}/status`, { status: s, comment }), `${L("Estado", "Status")}: ${PLAN_STATUS[s]}`)}>→ {PLAN_STATUS[s]}</button>)}</div>
          <p className="small muted">{L("Aprobar exige responsable. Completar exige tareas cerradas y criterios de cierre.", "Approving requires an owner. Completing requires closed tasks and closure criteria.")}</p>
        </Card>}
        <Card title={`${L("Tareas", "Tasks")} (${p.tasks.filter((t) => t.done).length}/${p.tasks.length})`}>
          <ul className="plain">{p.tasks.map((t) => <li key={t.id}><label className="chk"><input type="checkbox" checked={t.done} disabled={locked} onChange={() => run(() => api.post(`/plans/${p.id}/tasks/${t.id}/toggle`), L("Tarea actualizada", "Task updated"))} /> {t.title}</label></li>)}</ul>
          {!locked && <div className="row gap"><input value={task} onChange={(e) => setTask(e.target.value)} placeholder={L("Nueva tarea", "New task")} aria-label={L("Nueva tarea", "New task")} />
            <button className="btn sm" disabled={!task.trim()} onClick={() => run(async () => { await api.post(`/plans/${p.id}/tasks`, { title: task }); setTask(""); }, L("Tarea añadida", "Task added"))}>{L("Añadir", "Add")}</button></div>}
        </Card>
        <Card title={L("Planes alternativos", "Alternative plans")} actions={canWrite && <button className="btn sm" onClick={async () => {
          try { const n = await api.post<Plan>("/plans", { title: `${L("Alternativa de", "Alternative to")} ${p.code}`, area_id: p.area_id, alternative_of_id: p.alternative_of_id ?? p.id, problem: p.problem, priority: p.priority }); nav(`/planes/${n.id}`); }
          catch (e) { notice.err((e as Error).message); }
        }}>{L("+ Alternativa", "+ Alternative")}</button>}>
          {(alts.data?.length ?? 0) < 2 ? <p className="small muted">{L("Sin alternativas. Cree una para comparar coste, tiempo, impacto esperado y riesgo residual.", "No alternatives. Create one to compare cost, time, expected impact and residual risk.")}</p> :
            <table className="tbl compact"><thead><tr><th>{L("Plan", "Plan")}</th><th>{L("Coste", "Cost")}</th><th>{L("Duración", "Duration")}</th><th>{L("Impacto esperado", "Expected impact")}</th><th>{L("Riesgo residual", "Residual risk")}</th></tr></thead>
              <tbody>{alts.data!.map((x) => <tr key={x.id} className={x.id === p.id ? "hl" : ""}><td><Link to={`/planes/${x.id}`}>{x.code}</Link>{x.es_original && L(" (original)", " (original)")}</td>
                <td>{x.coste != null ? `${fmtNum(x.coste)} ${x.moneda} (${x.origen_coste})` : L("sin dato", "no data")}</td><td>{x.duracion_dias ?? "—"} d</td><td className="small">{x.impacto_esperado || "—"}</td><td className="small">{x.riesgo_residual || "—"}</td></tr>)}</tbody></table>}
        </Card>
      </div>
    </div>
  </div>;
}
