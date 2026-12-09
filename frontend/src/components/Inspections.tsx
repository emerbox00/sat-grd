import { useEffect, useState } from "react";
import { api, evidenceUrl } from "../api";
import { useAuth } from "../context";
import { useAsync } from "../hooks";
import { L } from "../i18n";
import { fmtDate } from "../labels";
import type { Alert, Inspection } from "../types";
import { Badge, Card, Field, useNotice, HelpLink } from "./ui";

export const INSP_STATUS: Record<string, string> = {
  pendiente: L("Pendiente de visita", "Waiting for a visit"), con_fotos: L("Con fotos, por revisar", "Photos in, to review"),
  resuelta: L("Resuelta", "Resolved"), cancelada: L("Cancelada", "Cancelled"),
};
export const INSP_OUTCOME: Record<string, string> = {
  confirma: L("Confirma la alerta", "Confirms the alert"), descarta: L("Descarta la alerta", "Dismisses the alert"),
  no_concluyente: L("No concluyente", "Inconclusive"),
};
const dist = (m: number | null) => (m == null ? "—" : m < 1000 ? `${Math.round(m)} m` : `${(m / 1000).toFixed(1)} km`);

function Photo({ id, alt }: { id: string; alt: string }) {
  const [src, setSrc] = useState<string | null>(null);
  useEffect(() => { let ok = true; evidenceUrl(id).then((u) => ok && setSrc(u)).catch(() => ok && setSrc("")); return () => { ok = false; }; }, [id]);
  return src ? <a href={src} target="_blank" rel="noopener"><img className="insp-thumb" src={src} alt={alt} /></a> : <span className="insp-thumb ph" aria-hidden />;
}

/** Ciclo alerta → inspección de campo → decisión. Se pide aquí, se atiende en CAPTURAR y se cierra aquí. */
export default function InspectionsCard({ alert, onChange }: { alert: Alert; onChange: () => void }) {
  const { canWrite } = useAuth();
  const notice = useNotice();
  const list = useAsync(async () => {
    const rows = await api.get<Inspection[]>(`/inspections?alert_id=${alert.id}`);
    return Promise.all(rows.map((r) => api.get<Inspection>(`/inspections/${r.id}`)));
  }, [alert.id, alert.updated_at]);
  const people = useAsync(() => (canWrite ? api.get<{ id: string; name: string }[]>("/inspectors") : Promise.resolve([])), [canWrite]);
  const [f, setF] = useState({ instructions: "", radius_m: "100", assignee_id: "", due_date: "" });
  const [comment, setComment] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const open = (list.data ?? []).filter((i) => i.status === "pendiente" || i.status === "con_fotos");
  const closed = alert.status === "resuelta" || alert.status === "descartada";

  const run = async (fn: () => Promise<unknown>, ok: string) => {
    setBusy(true);
    try { await fn(); notice.ok(ok); list.reload(); onChange(); } catch (e) { notice.err((e as Error).message); } finally { setBusy(false); }
  };
  const request = () => run(() => api.post(`/alerts/${alert.id}/inspections`, {
    instructions: f.instructions, radius_m: +f.radius_m || 100, assignee_id: f.assignee_id || null,
    due_date: f.due_date ? `${f.due_date}T23:59:00` : null,
  }).then(() => setF({ instructions: "", radius_m: "100", assignee_id: "", due_date: "" })),
  L("Inspección pedida. Aparece en CAPTURAR para quien la atienda.", "Inspection requested. It shows up in CAPTURE for whoever handles it."));
  const resolve = (i: Inspection, outcome: string) => run(() => api.post(`/inspections/${i.id}/resolve`, { outcome, comment: comment[i.id] ?? "" }),
    L(`Inspección ${i.code} cerrada: ${INSP_OUTCOME[outcome].toLowerCase()}`, `Inspection ${i.code} closed: ${INSP_OUTCOME[outcome].toLowerCase()}`));
  const cancel = (i: Inspection) => run(() => api.post(`/inspections/${i.id}/cancel`, { reason: comment[i.id] ?? "" }), L("Inspección cancelada", "Inspection cancelled"));

  return <Card title={<>{L("Verificación en campo", "Field check")}<HelpLink to="alertas" label={L("pedir una inspección", "request an inspection")} /></>}>
    {notice.node}
    <p className="small muted">{L("El satélite muestra qué cambió, no por qué. Pida a alguien de la comunidad que vaya al sitio y tome fotos con CAPTURAR: las fotos confirman o descartan la alerta y quedan en el registro encadenado.", "The satellite shows what changed, not why. Ask someone from the community to go to the site and take photos with CAPTURE: the photos confirm or dismiss the alert and stay in the chained record.")}</p>
    {(list.data ?? []).map((i) => <div key={i.id} className={`insp insp-${i.status}`}>
      <div className="row between wrap">
        <b>{i.code}</b>
        <Badge kind={i.status === "resuelta" ? (i.outcome === "confirma" ? "lv-alta" : "ok") : i.status === "cancelada" ? "st-descartada" : "lv-preventiva"}>{i.status === "resuelta" && i.outcome ? INSP_OUTCOME[i.outcome] : INSP_STATUS[i.status]}</Badge>
      </div>
      <p className="small">{i.assignee_name ? L(`Asignada a ${i.assignee_name}`, `Assigned to ${i.assignee_name}`) : L("Sin asignar: la ve cualquier capturador", "Unassigned: any capturer sees it")}
        {i.due_date && ` · ${L("hasta el", "by")} ${fmtDate(i.due_date)}`} · {L("radio", "radius")} {i.radius_m} m · <a href={`https://www.openstreetmap.org/?mlat=${i.lat}&mlon=${i.lon}#map=17/${i.lat}/${i.lon}`} target="_blank" rel="noopener">{i.lat.toFixed(5)}, {i.lon.toFixed(5)}</a></p>
      {i.instructions && <p className="small">{i.instructions}</p>}
      {i.photos?.length ? <div className="insp-photos">{i.photos.map((p) => {
        const chk = i.photo_checks.find((c) => c.observacion_id === p.observation_id);
        const ev = p.evidence[0];
        return <figure key={p.observation_id}>
          {ev && <Photo id={ev.id} alt={L(`Foto de campo del ${fmtDate(p.acquisition_date, true)}`, `Field photo from ${fmtDate(p.acquisition_date, true)}`)} />}
          <figcaption className="small">{fmtDate(p.acquisition_date, true)}<br />
            {chk?.distancia_m != null && <span className={chk.dentro === false ? "danger-text" : ""}>{chk.dentro === false ? L(`a ${dist(chk.distancia_m)}: fuera del radio`, `${dist(chk.distancia_m)} away: outside the radius`) : L(`a ${dist(chk.distancia_m)} del punto`, `${dist(chk.distancia_m)} from the point`)}</span>}
            {ev?.hash_match === false ? <b className="danger-text"> · {L("hash no coincide", "hash mismatch")}</b> : ev ? <> · {L("hash verificado", "hash verified")}</> : null}
            {p.note && <><br />«{p.note}»</>}</figcaption>
        </figure>;
      })}</div> : i.status !== "cancelada" && <p className="small muted">{L("Todavía no llegan fotos.", "No photos yet.")}</p>}
      {i.outcome_comment && <p className="small"><b>{i.status === "cancelada" ? L("Motivo", "Reason") : L("Conclusión", "Conclusion")}:</b> {i.outcome_comment} {i.closed_by_name && <span className="muted">· {i.closed_by_name}, {fmtDate(i.closed_at!, true)}</span>}</p>}
      {canWrite && (i.status === "pendiente" || i.status === "con_fotos") && <div className="insp-close">
        <Field label={L("Qué se vio en campo (obligatorio para cerrar)", "What was seen in the field (required to close)")}><textarea rows={2} value={comment[i.id] ?? ""} onChange={(e) => setComment({ ...comment, [i.id]: e.target.value })} /></Field>
        <div className="row gap wrap">
          <button className="btn sm primary" disabled={busy || !i.photos?.length || !(comment[i.id] ?? "").trim()} onClick={() => resolve(i, "confirma")} title={!i.photos?.length ? L("Hace falta al menos una foto", "At least one photo is needed") : ""}>{L("Las fotos confirman la alerta", "Photos confirm the alert")}</button>
          <button className="btn sm danger" disabled={busy || !i.photos?.length || !(comment[i.id] ?? "").trim()} onClick={() => resolve(i, "descarta")}>{L("Las fotos la descartan", "Photos dismiss it")}</button>
          <button className="btn sm" disabled={busy || !(comment[i.id] ?? "").trim()} onClick={() => resolve(i, "no_concluyente")}>{L("No concluyente", "Inconclusive")}</button>
          <button className="btn sm" disabled={busy || !(comment[i.id] ?? "").trim()} onClick={() => cancel(i)}>{L("Cancelar la visita", "Cancel the visit")}</button>
        </div>
      </div>}
    </div>)}
    {canWrite && !closed && !open.length && <div className="insp-new">
      <h4>{L("Pedir una inspección en campo", "Request a field inspection")}</h4>
      <Field label={L("Qué fotografiar", "What to photograph")} hint={L("Por ejemplo: la orilla frente a la escuela, desde el muelle.", "For example: the shore in front of the school, from the pier.")}>
        <textarea rows={2} maxLength={1000} value={f.instructions} onChange={(e) => setF({ ...f, instructions: e.target.value })} /></Field>
      <div className="row gap wrap">
        <Field label={L("Quién va", "Who goes")}><select value={f.assignee_id} onChange={(e) => setF({ ...f, assignee_id: e.target.value })}>
          <option value="">{L("Cualquier capturador", "Any capturer")}</option>
          {(people.data ?? []).map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
        </select></Field>
        <Field label={L("Radio (m)", "Radius (m)")}><input type="number" min={10} max={5000} value={f.radius_m} onChange={(e) => setF({ ...f, radius_m: e.target.value })} /></Field>
        <Field label={L("Fecha límite", "Due date")}><input type="date" value={f.due_date} onChange={(e) => setF({ ...f, due_date: e.target.value })} /></Field>
      </div>
      <p className="small muted">{L("El punto es el de la alerta. Si asigna a alguien y el correo está configurado, le llega un aviso.", "The point is the alert's. If you assign someone and email is set up, they get a notice.")}</p>
      <button className="btn primary" disabled={busy} onClick={request}>{L("Pedir inspección", "Request inspection")}</button>
    </div>}
  </Card>;
}
