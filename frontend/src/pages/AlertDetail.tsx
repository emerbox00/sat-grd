import { L } from "../i18n";
import { useMemo, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { api } from "../api";
import MapView from "../components/MapView";
import { AlertStatusBadge, Card, ErrorBox, Field, LevelBadge, Loading, SimBadge, useNotice, InfoTip } from "../components/ui";
import { useAuth, useRefresh } from "../context";
import { useAsync } from "../hooks";
import { ALERT_NEXT, ALERT_STATUS, ALERT_TYPE, NATURE, QUALITY, fmtDate, fmtNum } from "../labels";
import type { Alert, Area, Observation } from "../types";
import { EvidenceLink } from "./AreaDetail";
import InspectionsCard from "../components/Inspections";

/** Botones de decisión como verbos: lo que la persona hace, no el estado al que pasa la alerta. */
const ACT: Record<string, string> = {
  en_revision: L("Poner en revisión", "Put under review"), confirmada: L("Confirmar", "Confirm"), descartada: L("Descartar", "Dismiss"),
  asignada: L("Marcar asignada", "Mark assigned"), en_intervencion: L("Iniciar intervención", "Start intervention"), resuelta: L("Marcar resuelta", "Mark resolved"),
};

const ACTION: Record<string, string> = {
  creada: L("creada", "created"), estado: L("estado", "status"), asignacion: L("asignación", "assignment"), comentario: L("comentario", "comment"),
  repeticion: L("repetición", "repeated"), inspeccion_solicitada: L("inspección pedida", "inspection requested"),
  foto_de_inspeccion: L("foto de la inspección", "inspection photo"), inspeccion_resuelta: L("inspección cerrada", "inspection closed"),
  inspeccion_cancelada: L("inspección cancelada", "inspection cancelled"),
};

export default function AlertDetail() {
  const { id } = useParams();
  const { canWrite } = useAuth();
  const { bump } = useRefresh();
  const notice = useNotice();
  const al = useAsync(() => api.get<Alert>(`/alerts/${id}`), [id]);
  const area = useAsync(() => (al.data ? api.get<Area>(`/areas/${al.data.area_id}`) : Promise.resolve(null)), [al.data?.area_id]);
  const obs = useAsync(() => (al.data ? api.get<Observation[]>(`/areas/${al.data.area_id}/observations?include_superseded=true`) : Promise.resolve([])), [al.data?.area_id]);
  const [comment, setComment] = useState("");
  const [assignee, setAssignee] = useState("");
  const evidence = useMemo(() => (obs.data ?? []).filter((o) => al.data?.evidence_observation_ids.includes(o.id)), [obs.data, al.data]);
  const overlays = useMemo(() => evidence.filter((o) => o.geometry).map((o, i) => ({ id: o.id, geometry: o.geometry!, color: i === 0 ? "#f59e0b" : "#38bdf8", label: fmtDate(o.acquisition_date) })), [evidence]);
  if (al.error) return <ErrorBox error={al.error} onRetry={al.reload} />;
  if (!al.data) return <Loading />;
  const a = al.data;
  const act = async (fn: () => Promise<unknown>, ok: string) => {
    try { await fn(); notice.ok(ok); setComment(""); al.reload(); bump(); } catch (e) { notice.err((e as Error).message); }
  };
  const setStatus = (s: string) => act(() => api.post(`/alerts/${a.id}/status`, { status: s, comment }), L(`Estado cambiado a «${ALERT_STATUS[s]}»`, `Status changed to “${ALERT_STATUS[s]}”`));
  return <div className="page">
    <p className="crumbs"><Link to="/alertas">{L("Alertas", "Alerts")}</Link> / {a.code}</p>
    <div className="page-h"><h1>{a.title} <SimBadge show={a.is_simulated} /></h1>
      <div className="row gap"><LevelBadge level={a.level} /><AlertStatusBadge s={a.status} /><span className="muted">{ALERT_TYPE[a.alert_type] ?? a.alert_type} · {L("creada", "created")} {fmtDate(a.created_at, true)} · {L("área", "area")} <Link to={`/areas/${a.area_id}`}>{a.area_name}</Link></span></div>
    </div>
    {notice.node}
    <div className="grid-2 alert-cols">
      <div>
        <Card title={L("Descripción y valores", "Description and values")}>
          <p>{a.description}</p>
          <dl className="dl">
            <dt>{L("Indicador", "Indicator")}</dt><dd><code>{a.indicator_code}</code></dd>
            <dt>{L("Valor observado", "Observed value")}</dt><dd><b>{fmtNum(a.observed_value, 6)} {a.unit}</b></dd>
            <dt>{L("Umbral", "Threshold")}<InfoTip term="umbral" /></dt><dd>{fmtNum(a.threshold)} {a.unit}</dd>
            <dt>{L("Valor de referencia", "Reference value")}<InfoTip term="referencia" /></dt><dd>{fmtNum(a.reference_value)} {a.unit}</dd>
            <dt>{L("Evolución", "Evolution")}</dt><dd>{a.previous_value != null ? L(`anterior ${fmtNum(a.previous_value)} → actual ${fmtNum(a.observed_value)} (${a.occurrences} ocurrencias)`, `previous ${fmtNum(a.previous_value)} → current ${fmtNum(a.observed_value)} (${a.occurrences} occurrences)`) : L("primera ocurrencia", "first occurrence")}</dd>
            <dt>{L("Confianza", "Confidence")}<InfoTip term="confianza" /></dt><dd>{a.confidence}</dd>
            <dt>{L(L("Responsable", "Owner"), "Owner")}</dt><dd>{a.assignee || L("sin asignar", "unassigned")}</dd>
          </dl>
          <div className="reco"><b>{L("Acción recomendada (automática, no aprobada):", "Recommended action (automatic, not approved):")}</b> {a.recommended_action}</div>
        </Card>
        <Card title={L("Evidencia que originó la alerta", "Evidence that triggered the alert")}>
          {area.data && <MapView areas={[area.data]} alerts={[a]} overlays={overlays} fitBbox={area.data.bbox} height={300} />}
          <div className="tbl-scroll"><table className="tbl compact"><thead><tr><th>{L("Fecha adquisición", "Acquisition date")}</th><th>{L("Variable", "Variable")}</th><th>{L("Valor", "Value")}</th><th>{L("Calidad", "Quality")}</th><th>{L("Naturaleza", "Nature")}</th><th>{L("Archivo", "File")}</th></tr></thead>
            <tbody>{evidence.map((o) => <tr key={o.id}><td>{fmtDate(o.acquisition_date, true)}</td><td>{o.variable}</td><td>{o.value !== null ? `${fmtNum(o.value)} ${o.unit}` : o.geometry?.type}</td><td>{QUALITY[o.quality]}</td><td className="small">{NATURE[o.nature]}</td>
              <td>{o.evidence.map((e) => <EvidenceLink key={e.id} id={e.id} name={e.filename} />)}</td></tr>)}</tbody></table></div>
          <p className="small muted">{L("Observaciones de entrada del cálculo que activó la regla.", "Input observations of the calculation that triggered the rule.")} <Link to={`/areas/${a.area_id}`}>{L("Ver todas en la ficha del área", "See all in the area profile")}</Link>.</p>
        </Card>
        <Card title={L("Por qué tiene esta prioridad", "Why it has this priority")}>
          <p><b>{a.priority.puntuacion} {L("puntos", "points")}</b>{a.priority.regla_de_seguridad && <> · <b className="danger-text">{a.priority.regla_de_seguridad}</b></>}</p>
          <table className="tbl compact"><tbody>{a.priority.componentes.map((c, i) => <tr key={i}><td>{c.componente}</td><td>{String(c.valor)}</td><td>{c.aporte > 0 ? "+" : ""}{c.aporte}</td></tr>)}</tbody></table>
          {a.priority.informacion_faltante.length > 0 && <p className="small"><b>{L("Información necesaria:", "Information needed:")}</b> {a.priority.informacion_faltante.join("; ")}</p>}
          <p className="small muted">{a.priority.nota}</p>
        </Card>
      </div>
      <div>
        <InspectionsCard alert={a} onChange={() => { al.reload(); bump(); }} />
        {canWrite && <Card title={L("Decidir", "Decide")}>
          <Field label={L("Comentario (obligatorio para confirmar o descartar)", "Comment (required to confirm or dismiss)")}><textarea rows={2} value={comment} onChange={(e) => setComment(e.target.value)} /></Field>
          <div className="row gap wrap">
            {(ALERT_NEXT[a.status] ?? []).map((s) => <button key={s} className={`btn sm ${s === "confirmada" ? "primary" : s === "descartada" ? "danger" : ""}`} onClick={() => setStatus(s)}>{ACT[s] ?? `→ ${ALERT_STATUS[s]}`}</button>)}
            <button className="btn sm" disabled={!comment.trim()} onClick={() => act(() => api.post(`/alerts/${a.id}/comments`, { comment }), L("Comentario añadido", "Comment added"))}>{L("Solo comentar", "Comment only")}</button>
          </div>
          <div className="row gap">
            <input placeholder={L("Responsable", "Owner")} value={assignee} onChange={(e) => setAssignee(e.target.value)} aria-label={L("Responsable", "Owner")} />
            <button className="btn sm" disabled={!assignee.trim()} onClick={() => act(() => api.post(`/alerts/${a.id}/assign`, { assignee }), L("Responsable asignado", "Owner assigned"))}>{L("Asignar", "Assign")}</button>
          </div>
        </Card>}
        <Card title={L("Historial de la alerta", "Alert history")}>
          <ol className="events">{a.events.map((e) => <li key={e.id}><span className="nowrap small">{fmtDate(e.at, true)}</span> <b>{ACTION[e.action] ?? e.action}</b>{e.to_status && ` → ${ALERT_STATUS[e.to_status]}`} · {e.user_name}{e.comment && <div className="small">{e.comment}</div>}</li>)}</ol>
        </Card>
      </div>
    </div>
  </div>;
}
