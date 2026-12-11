import { FormEvent, useMemo, useState } from "react";
import { L } from "../i18n";
import { api } from "../api";
import { useAsync } from "../hooks";
import { useAuth } from "../context";
import MapView, { type Overlay } from "./MapView";
import { Card, Empty, ErrorBox, Field, Loading, useNotice } from "./ui";
import type { Area, Geometry } from "../types";
import "./risk.css";

/* ------------------------------------------------------------------ mapa de riesgo */

interface Layer { fecha: string; valor: number | null; unidad: string; geometry: Geometry }
interface RiskMap {
  area: Geometry;
  capas: {
    agua?: { ultima: Layer; maxima?: Layer; registros: number };
    agua_radar?: { ultima: Layer; maxima?: Layer; registros: number };
    quemado?: { ultima: Layer; maxima?: Layer; registros: number };
    suelo?: { ultima: Layer; registros: number };
    ronda?: { geometry: Geometry; ronda_m: number };
    edificaciones?: { puntos: [number, number, string][]; recortados?: boolean; fecha: string; ronda_m?: number; ladera_grados?: number };
    servicios?: { tipo: string; nombre: string; lat: number; lon: number; distancia_m: number }[];
  };
}

const COLORS = {
  agua: "#38bdf8", aguaMax: "#1d4ed8", radar: "#22d3ee", quemado: "#f97316", suelo: "#a16207", ronda: "#60a5fa",
  casaRonda: "#ef4444", casaLadera: "#f59e0b", casa: "#94a3b8", servicio: "#a855f7",
};
const day = (s: string) => new Date(s).toLocaleDateString(undefined, { year: "numeric", month: "short", day: "numeric" });

export function RiskMapTab({ a }: { a: Area }) {
  const m = useAsync(() => api.get<RiskMap>(`/areas/${a.id}/mapa-riesgo`), [a.id]);
  const [off, setOff] = useState<Record<string, boolean>>({});
  const c = m.data?.capas;
  const items = useMemo(() => {
    if (!c) return [] as { id: string; label: string; color: string; detail: string; ov: Overlay[] }[];
    const out: { id: string; label: string; color: string; detail: string; ov: Overlay[] }[] = [];
    if (c.agua?.maxima) out.push({ id: "aguaMax", label: L("Mayor extensión de agua registrada", "Largest water extent recorded"), color: COLORS.aguaMax,
      detail: `${c.agua.maxima.valor} ha · ${day(c.agua.maxima.fecha)}`, ov: [{ id: "aguaMax", geometry: c.agua.maxima.geometry, color: COLORS.aguaMax }] });
    if (c.agua) out.push({ id: "agua", label: L("Agua en la última imagen óptica", "Water in the latest optical image"), color: COLORS.agua,
      detail: `${c.agua.ultima.valor} ha · ${day(c.agua.ultima.fecha)}`, ov: [{ id: "agua", geometry: c.agua.ultima.geometry, color: COLORS.agua }] });
    if (c.agua_radar) out.push({ id: "radar", label: L("Agua vista por radar", "Water seen by radar"), color: COLORS.radar,
      detail: `${c.agua_radar.ultima.valor} ha · ${day(c.agua_radar.ultima.fecha)}`, ov: [{ id: "radar", geometry: c.agua_radar.ultima.geometry, color: COLORS.radar }] });
    if (c.quemado) out.push({ id: "quemado", label: L("Área quemada", "Burned area"), color: COLORS.quemado,
      detail: `${c.quemado.ultima.valor} ha · ${day(c.quemado.ultima.fecha)}`, ov: [{ id: "quemado", geometry: c.quemado.ultima.geometry, color: COLORS.quemado }] });
    if (c.suelo) out.push({ id: "suelo", label: L("Suelo desnudo (posibles cicatrices o movimientos de tierra)", "Bare soil (possible scars or earthworks)"), color: COLORS.suelo,
      detail: `${c.suelo.ultima.valor} % · ${day(c.suelo.ultima.fecha)}`, ov: [{ id: "suelo", geometry: c.suelo.ultima.geometry, color: COLORS.suelo }] });
    if (c.ronda) out.push({ id: "ronda", label: L(`Ronda hídrica (${c.ronda.ronda_m} m de cauces y costa)`, `Riparian strip (${c.ronda.ronda_m} m from streams and coast)`), color: COLORS.ronda,
      detail: "OpenStreetMap", ov: [{ id: "ronda", geometry: c.ronda.geometry, color: COLORS.ronda }] });
    const pts = c.edificaciones?.puntos ?? [];
    const group = (f: (s: string) => boolean) => pts.filter((p) => f(p[2])).map((p) => [p[0], p[1]]);
    const r = group((s) => s.includes("r")), l = group((s) => s.includes("l") && !s.includes("r")), o = group((s) => !s);
    if (r.length) out.push({ id: "casaRonda", label: L("Edificaciones en la ronda hídrica", "Buildings in the riparian strip"), color: COLORS.casaRonda,
      detail: String(r.length), ov: [{ id: "casaRonda", geometry: { type: "MultiPoint", coordinates: r } as Geometry, color: COLORS.casaRonda }] });
    if (l.length) out.push({ id: "casaLadera", label: L(`Edificaciones en ladera (${c.edificaciones?.ladera_grados ?? 15}° o más)`, `Buildings on slopes (${c.edificaciones?.ladera_grados ?? 15}° or more)`), color: COLORS.casaLadera,
      detail: String(l.length), ov: [{ id: "casaLadera", geometry: { type: "MultiPoint", coordinates: l } as Geometry, color: COLORS.casaLadera }] });
    if (o.length) out.push({ id: "casa", label: L("Otras edificaciones", "Other buildings"), color: COLORS.casa,
      detail: String(o.length), ov: [{ id: "casa", geometry: { type: "MultiPoint", coordinates: o } as Geometry, color: COLORS.casa }] });
    if (c.servicios?.length) out.push({ id: "serv", label: L("Servicios esenciales (escuelas, salud, refugios)", "Essential services (schools, health, shelters)"), color: COLORS.servicio,
      detail: String(c.servicios.length), ov: c.servicios.map((s, i) => ({ id: `s${i}`, geometry: { type: "Point", coordinates: [s.lon, s.lat] } as Geometry, color: COLORS.servicio, label: s.nombre || s.tipo })) });
    return out;
  }, [c]);
  if (m.error) return <ErrorBox error={m.error} onRetry={m.reload} />;
  if (!m.data) return <Loading />;
  const ov = items.filter((i) => !off[i.id]).flatMap((i) => i.ov);
  return <div className="risk-tab">
    <p className="small muted">{L("Dónde, dentro del área, está lo que muestran los datos: hasta dónde llegó el agua, qué se quemó, dónde quedó el suelo desnudo y qué casas están en la ronda o en ladera. Las manchas salen de los píxeles de 10 m de Sentinel; las casas, de OpenStreetMap.", "Where, inside the area, the data shows things: how far the water reached, what burned, where soil was left bare and which houses are in the riparian strip or on slopes. Patches come from 10 m Sentinel pixels; houses from OpenStreetMap.")}</p>
    {!items.length ? <Empty>{L("Todavía no hay capas. Las manchas aparecen al «Analizar el pasado» con agua, radar, quema o suelo; las casas y la ronda, con la consulta de exposición.", "No layers yet. Patches appear after «Analyse the past» with water, radar, burn or soil; houses and the riparian strip come with the exposure query.")}</Empty> :
      <div className="risk-grid">
        <MapView areas={[a]} overlays={ov} fitBbox={a.bbox} height={520} />
        <fieldset className="risk-legend"><legend>{L("Capas", "Layers")}</legend>
          {items.map((i) => <label key={i.id}><input type="checkbox" checked={!off[i.id]} onChange={() => setOff({ ...off, [i.id]: !off[i.id] })} />
            <span className="sw" style={{ background: i.color }} aria-hidden /> <span>{i.label}<br /><span className="small muted">{i.detail}</span></span></label>)}
          {c?.edificaciones?.recortados && <p className="small muted">{L("Se muestran primero las edificaciones en ronda y ladera; el resto está recortado.", "Buildings in the strip and on slopes come first; the rest is trimmed.")}</p>}
        </fieldset>
      </div>}
  </div>;
}

/* ------------------------------------------------------------------ avisos */

interface Contact { id: string; name: string; role: string; email: string; phone: string; min_level: string; consent: boolean; consent_note: string; consent_at: string | null; active: boolean; unsubscribed_at: string | null }
interface NoticeRow { id: string; level: string; title: string; trigger: string; emails_sent: number; emails_failed: number; created_at: string; url: string; pdf: string; whatsapp_texto?: string; whatsapp?: { contacto: string; rol: string; enlace: string | null }[] }
interface Bulletin { titulo: string; urgencia: string; plazo: string; que_pasa: string[]; expuestos: string[]; que_hacer: { accion: string; plazo: string; responsable: string }[] }

const ROLE: Record<string, string> = {
  cmgrd: L("Consejo Municipal de Gestión del Riesgo", "Municipal Risk Council"), jac: L("Junta de Acción Comunal", "Community Action Board"),
  lider: L("Líder comunitario", "Community leader"), vecino: L("Vecino", "Neighbour"), institucion: L("Institución", "Institution"), otro: L("Otro", "Other"),
};
const LVL: Record<string, string> = {
  inmediata: L("Actuar ya", "Act now"), prioritaria: L("Estar atentos", "Stay alert"), programada: L("Planear", "Plan"), normalidad: L("Normalidad", "Back to normal"), seguimiento: L("Seguimiento", "Monitoring"),
};
const MINLVL: Record<string, string> = {
  inmediata: L("Solo cuando haya que actuar ya", "Only when action is needed now"),
  prioritaria: L("También cuando haya que estar atentos", "Also when it is time to stay alert"),
  programada: L("Todos los avisos, incluidos los de planear", "Every notice, including planning ones"),
};

export function NoticesTab({ a }: { a: Area }) {
  const { canWrite } = useAuth();
  const notice = useNotice();
  const cs = useAsync(() => (canWrite ? api.get<Contact[]>(`/areas/${a.id}/contactos`) : Promise.resolve([])), [a.id, canWrite]);
  const ns = useAsync(() => (canWrite ? api.get<{ avisos: NoticeRow[]; correo_configurado: boolean; correo_detalle: string }>(`/areas/${a.id}/avisos`) : Promise.resolve(null)), [a.id, canWrite]);
  const pv = useAsync(() => api.get<Bulletin>(`/areas/${a.id}/boletin/vista`), [a.id]);
  const empty = { name: "", role: "jac", email: "", phone: "", min_level: "prioritaria", consent: false, consent_note: "" };
  const [f, setF] = useState(empty);
  const [busy, setBusy] = useState(false);
  const add = async (e: FormEvent) => {
    e.preventDefault(); setBusy(true);
    try { await api.post(`/areas/${a.id}/contactos`, { ...f, email: f.email || null }); setF(empty); cs.reload(); notice.ok(L("Contacto guardado.", "Contact saved.")); }
    catch (err) { notice.err((err as Error).message); } finally { setBusy(false); }
  };
  const remove = async (c: Contact) => {
    if (!confirm(L(`¿Borrar a ${c.name} y sus datos?`, `Delete ${c.name} and their data?`))) return;
    try { await api.del(`/contactos/${c.id}`); cs.reload(); } catch (err) { notice.err((err as Error).message); }
  };
  const issue = async () => {
    if (!confirm(L("Se enviará el boletín de hoy por correo a los contactos que corresponden a su nivel. ¿Enviar?", "Today's bulletin will be emailed to the contacts matching its level. Send?"))) return;
    setBusy(true);
    try { const r = await api.post<NoticeRow>(`/areas/${a.id}/avisos`, { confirm: true }); notice.ok(L(`Boletín emitido: ${r.emails_sent} correos enviados.`, `Bulletin issued: ${r.emails_sent} emails sent.`)); ns.reload(); }
    catch (err) { notice.err((err as Error).message); } finally { setBusy(false); }
  };
  if (!canWrite) return <Empty>{L("Los avisos y los contactos los administra el equipo del área.", "Notices and contacts are managed by the area team.")}</Empty>;
  if (cs.error) return <ErrorBox error={cs.error} onRetry={cs.reload} />;
  const last = ns.data?.avisos[0];
  return <div className="notices-tab">
    {notice.node}
    <p className="small muted">{L("Cuando la urgencia del informe sube a «estar atentos» o «actuar ya», SAT-GRD arma un boletín de una página y lo envía por correo a estas personas. Para WhatsApp prepara el mensaje con el enlace al boletín: usted lo envía desde su teléfono.", "When the report's urgency rises to «stay alert» or «act now», SAT-GRD builds a one-page bulletin and emails it to these people. For WhatsApp it prepares the message with the bulletin link: you send it from your phone.")}</p>
    {ns.data && !ns.data.correo_configurado && <p className="notice err" role="status">{L("El correo todavía no está configurado en el servidor: los avisos quedan guardados pero no salen. ", "Email is not configured on the server yet: notices are stored but not sent. ")}{ns.data.correo_detalle}</p>}

    {pv.data && <Card title={L("Boletín de hoy", "Today's bulletin")} actions={<button className="btn primary sm" disabled={busy} onClick={issue}>{L("Emitir y enviar", "Issue and send")}</button>}>
      <p className={`lvl-band lvl-${pv.data.urgencia}`}><b>{LVL[pv.data.urgencia] ?? pv.data.urgencia}</b> · {pv.data.plazo}</p>
      <p><b>{pv.data.titulo}</b></p>
      <ul className="small">{pv.data.que_pasa.slice(0, 3).map((t, i) => <li key={i}>{t}</li>)}</ul>
      {pv.data.que_hacer.length > 0 && <><p className="small"><b>{L("Qué hacer", "What to do")}</b></p>
        <ul className="small">{pv.data.que_hacer.map((r, i) => <li key={i}>{r.accion} <span className="muted">({r.plazo})</span></li>)}</ul></>}
    </Card>}

    {last && <Card title={L("Último aviso emitido", "Latest notice")}>
      <p><span className={`lvl-band lvl-${last.level}`}>{LVL[last.level] ?? last.level}</span> {last.title}</p>
      <p className="small muted">{new Date(last.created_at).toLocaleString()} · {last.trigger === "automatico" ? L("automático", "automatic") : L("manual", "manual")} · {L(`${last.emails_sent} correos enviados`, `${last.emails_sent} emails sent`)}{last.emails_failed ? L(`, ${last.emails_failed} sin enviar`, `, ${last.emails_failed} not sent`) : ""}</p>
      <p className="row gap"><a className="btn sm" href={last.url} target="_blank" rel="noreferrer">{L("Ver boletín", "Open bulletin")}</a><a className="btn sm" href={last.pdf} target="_blank" rel="noreferrer">PDF</a></p>
      {!!last.whatsapp?.length && <><p className="small"><b>WhatsApp</b> · {L("abre el chat con el mensaje listo; usted decide si lo envía.", "opens the chat with the message ready; you decide whether to send it.")}</p>
        <ul className="wa-list">{last.whatsapp.map((w, i) => <li key={i}>{w.enlace ? <a href={w.enlace} target="_blank" rel="noreferrer">{w.contacto}</a> : w.contacto} <span className="small muted">{ROLE[w.rol] ?? w.rol}</span></li>)}</ul></>}
      {ns.data && ns.data.avisos.length > 1 && <details><summary className="small">{L("Avisos anteriores", "Earlier notices")} ({ns.data.avisos.length - 1})</summary>
        <ul className="small">{ns.data.avisos.slice(1).map((n) => <li key={n.id}><a href={n.url} target="_blank" rel="noreferrer">{new Date(n.created_at).toLocaleDateString()}</a> · {LVL[n.level] ?? n.level} · {n.title}</li>)}</ul></details>}
    </Card>}

    <Card title={L("Quiénes reciben los avisos", "Who receives the notices")}>
      {!cs.data ? <Loading /> : !cs.data.length ? <p className="small muted">{L("Todavía no hay contactos.", "No contacts yet.")}</p> :
        <div className="table-wrap"><table className="tbl compact"><thead><tr><th>{L("Nombre", "Name")}</th><th>{L("Rol", "Role")}</th><th>{L("Correo y teléfono", "Email and phone")}</th><th>{L("Recibe", "Receives")}</th><th /></tr></thead>
          <tbody>{cs.data.map((c) => <tr key={c.id} className={c.active ? "" : "muted"}><td>{c.name}{!c.active && <span className="small"> · {L("se dio de baja", "unsubscribed")}</span>}</td><td>{ROLE[c.role] ?? c.role}</td>
            <td className="small">{c.email}{c.email && c.phone ? " · " : ""}{c.phone}</td><td className="small">{MINLVL[c.min_level]}</td>
            <td><button className="btn sm" onClick={() => remove(c)}>{L("Borrar", "Delete")}</button></td></tr>)}</tbody></table></div>}
      <form className="contact-form" onSubmit={add}>
        <Field label={L("Nombre", "Name")}><input required minLength={2} value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} /></Field>
        <Field label={L("Rol", "Role")}><select value={f.role} onChange={(e) => setF({ ...f, role: e.target.value })}>{Object.entries(ROLE).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></Field>
        <Field label={L("Correo", "Email")}><input type="email" value={f.email} onChange={(e) => setF({ ...f, email: e.target.value })} /></Field>
        <Field label={L("Celular (WhatsApp)", "Mobile (WhatsApp)")}><input inputMode="tel" value={f.phone} onChange={(e) => setF({ ...f, phone: e.target.value })} placeholder="300 123 4567" /></Field>
        <Field label={L("Qué avisos recibe", "Which notices")}><select value={f.min_level} onChange={(e) => setF({ ...f, min_level: e.target.value })}>{Object.entries(MINLVL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></Field>
        <Field label={L("Cómo dio su consentimiento", "How they consented")}><input value={f.consent_note} onChange={(e) => setF({ ...f, consent_note: e.target.value })} placeholder={L("En la reunión de la JAC del 5 de diciembre", "At the community meeting on 5 December")} /></Field>
        <label className="consent"><input type="checkbox" checked={f.consent} onChange={(e) => setF({ ...f, consent: e.target.checked })} /> {L("La persona aceptó recibir avisos de esta área y sabe que puede darse de baja con el enlace de cada correo.", "The person agreed to receive notices for this area and knows they can unsubscribe with the link in each email.")}</label>
        <button className="btn primary sm" disabled={busy || !f.consent || !f.name || (!f.email && !f.phone)}>{L("Agregar contacto", "Add contact")}</button>
      </form>
    </Card>
  </div>;
}

/* ------------------------------------------------------------------ eventos ocurridos y calibración */

interface Ev { id: string; occurred_on: string; kind: string; origin: string; status: string; description: string; people: number; families: number; deaths: number; houses_destroyed: number; houses_damaged: number }
interface CalRow { umbral: number; aciertos: number; eventos: number; tasa_aciertos: number | null; dias_alerta_anio: number; actual: boolean }
interface CalIndex { indice: string; nombre: string; indicador?: string; umbral_actual?: number; tabla?: CalRow[]; propuesto?: number; razon?: string; error?: string; eventos_con_dato?: number; anios?: number }

export const EVENT_KIND: Record<string, string> = {
  deslizamiento: L("Deslizamiento", "Landslide"), inundacion: L("Inundación", "Flood"), creciente: L("Creciente súbita", "Flash flood"),
  avenida_torrencial: L("Avenida torrencial", "Debris flow"), incendio_forestal: L("Incendio forestal", "Wildfire"), sequia: L("Sequía", "Drought"),
  vendaval: L("Vendaval", "Windstorm"), erosion: L("Erosión", "Erosion"), erosion_costera: L("Erosión costera", "Coastal erosion"),
  sismo: L("Sismo", "Earthquake"), colapso_estructural: L("Colapso estructural", "Structural collapse"), otro: L("Otro", "Other"),
};

export function EventsTab({ a }: { a: Area }) {
  const { canWrite } = useAuth();
  const notice = useNotice();
  const evs = useAsync(() => api.get<Ev[]>(`/areas/${a.id}/eventos`), [a.id]);
  const [cal, setCal] = useState<{ indices: CalIndex[]; eventos_confirmados: number } | null>(null);
  const [busy, setBusy] = useState(false);
  const empty = { occurred_on: "", kind: "deslizamiento", description: "", people: 0, houses_damaged: 0 };
  const [f, setF] = useState(empty);
  const run = async (fn: () => Promise<unknown>, ok?: string) => {
    setBusy(true);
    try { await fn(); if (ok) notice.ok(ok); } catch (err) { notice.err((err as Error).message); } finally { setBusy(false); }
  };
  const add = (e: FormEvent) => { e.preventDefault(); run(async () => { await api.post(`/areas/${a.id}/eventos`, f); setF(empty); evs.reload(); }, L("Evento registrado.", "Event recorded.")); };
  const ungrd = () => run(async () => {
    const r = await api.post<{ nuevos: number; municipio: string | null; motivo?: string }>(`/areas/${a.id}/eventos/ungrd`);
    evs.reload();
    notice.ok(r.motivo ?? L(`${r.nuevos} emergencias nuevas de la UNGRD en ${r.municipio}. Revise cuáles ocurrieron en esta área.`, `${r.nuevos} new UNGRD emergencies in ${r.municipio}. Check which ones happened in this area.`));
  });
  const review = (e: Ev, status: string) => run(async () => { await api.post(`/eventos/${e.id}/revision`, { status }); evs.reload(); setCal(null); });
  const calibrate = () => run(async () => setCal(await api.get(`/areas/${a.id}/calibracion`)));
  const apply = (ix: CalIndex) => {
    if (!ix.indicador || ix.propuesto == null) return;
    if (!confirm(L(`Cambiar el umbral de alerta de «${ix.nombre}» a ${ix.propuesto}? Queda registrado en la auditoría.`, `Change the alert threshold of «${ix.nombre}» to ${ix.propuesto}? It is logged in the audit trail.`))) return;
    run(async () => { await api.post(`/areas/${a.id}/calibracion/aplicar`, { indicator_code: ix.indicador, threshold: ix.propuesto, confirm: true, reason: ix.razon ?? "" }); await calibrate(); }, L("Umbral aplicado.", "Threshold applied."));
  };
  if (evs.error) return <ErrorBox error={evs.error} onRetry={evs.reload} />;
  if (!evs.data) return <Loading />;
  const pending = evs.data.filter((e) => e.status === "propuesto");
  const confirmed = evs.data.filter((e) => e.status === "confirmado");
  const row = (e: Ev, actions: boolean) => <li key={e.id} className={`ev ev-${e.status}`}>
    <span className="ev-date">{e.occurred_on}</span> <b>{EVENT_KIND[e.kind] ?? e.kind}</b> <span className="small muted">{e.origin === "ungrd" ? "UNGRD" : L("comunidad", "community")}</span>
    {(e.people > 0 || e.houses_damaged > 0 || e.houses_destroyed > 0 || e.deaths > 0) && <span className="small"> · {[e.people && L(`${e.people} personas`, `${e.people} people`), e.houses_damaged && L(`${e.houses_damaged} viviendas averiadas`, `${e.houses_damaged} damaged homes`), e.houses_destroyed && L(`${e.houses_destroyed} destruidas`, `${e.houses_destroyed} destroyed`), e.deaths && L(`${e.deaths} fallecidos`, `${e.deaths} deaths`)].filter(Boolean).join(", ")}</span>}
    {e.description && <p className="small muted">{e.description.slice(0, 280)}</p>}
    {actions && canWrite && <span className="row gap"><button className="btn sm" disabled={busy} onClick={() => review(e, "confirmado")}>{L("Ocurrió en esta área", "Happened in this area")}</button><button className="btn sm" disabled={busy} onClick={() => review(e, "descartado")}>{L("Fue en otro sitio", "Was elsewhere")}</button></span>}
  </li>;
  return <div className="events-tab">
    {notice.node}
    <p className="small muted">{L("Lo que de verdad pasó en el lugar. Con estos eventos se mide si los índices de SAT-GRD habrían avisado a tiempo y cuántas falsas alarmas habrían dado. Solo cuentan los confirmados.", "What actually happened here. These events measure whether SAT-GRD's indices would have warned in time and how many false alarms they would have raised. Only confirmed events count.")}</p>
    {canWrite && <Card title={L("Registrar un evento", "Record an event")} actions={<button className="btn sm" disabled={busy} onClick={ungrd}>{L("Traer emergencias de la UNGRD", "Fetch UNGRD emergencies")}</button>}>
      <form className="event-form" onSubmit={add}>
        <Field label={L("Fecha", "Date")}><input type="date" required max={new Date().toISOString().slice(0, 10)} value={f.occurred_on} onChange={(e) => setF({ ...f, occurred_on: e.target.value })} /></Field>
        <Field label={L("Qué pasó", "What happened")}><select value={f.kind} onChange={(e) => setF({ ...f, kind: e.target.value })}>{Object.entries(EVENT_KIND).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></Field>
        <Field label={L("Personas afectadas", "People affected")}><input type="number" min={0} value={f.people} onChange={(e) => setF({ ...f, people: +e.target.value })} /></Field>
        <Field label={L("Viviendas averiadas", "Damaged homes")}><input type="number" min={0} value={f.houses_damaged} onChange={(e) => setF({ ...f, houses_damaged: +e.target.value })} /></Field>
        <Field label={L("Descripción", "Description")}><input value={f.description} maxLength={4000} onChange={(e) => setF({ ...f, description: e.target.value })} /></Field>
        <button className="btn primary sm" disabled={busy || !f.occurred_on}>{L("Guardar", "Save")}</button>
      </form>
    </Card>}
    {pending.length > 0 && <Card title={L(`Por revisar (${pending.length})`, `To review (${pending.length})`)}>
      <p className="small muted">{L("La UNGRD registra por municipio: confirme solo los que ocurrieron en esta área.", "UNGRD records by municipality: confirm only those that happened in this area.")}</p>
      <ul className="ev-list">{pending.map((e) => row(e, true))}</ul></Card>}
    <Card title={L(`Eventos confirmados (${confirmed.length})`, `Confirmed events (${confirmed.length})`)} actions={confirmed.length > 0 && <button className="btn sm" disabled={busy} onClick={calibrate}>{busy && !cal ? L("Calculando…", "Computing…") : L("Medir aciertos de los umbrales", "Measure threshold performance")}</button>}>
      {confirmed.length ? <ul className="ev-list">{confirmed.map((e) => row(e, false))}</ul> : <p className="small muted">{L("Todavía no hay eventos confirmados.", "No confirmed events yet.")}</p>}
    </Card>
    {cal && cal.indices.map((ix) => <Card key={ix.indice} title={ix.nombre}>
      {ix.error ? <p className="small muted">{ix.error}</p> : <>
        <p className="small muted">{L(`Índice reconstruido día por día durante ${ix.anios} años, con ${ix.eventos_con_dato} eventos con dato. Acierto: el índice ya estaba en el umbral el día del evento o en los 3 días antes.`, `Index rebuilt day by day over ${ix.anios} years, with ${ix.eventos_con_dato} events with data. Hit: the index was already at the threshold on the event day or the 3 days before.`)}</p>
        <div className="table-wrap"><table className="tbl compact"><thead><tr><th>{L("Umbral", "Threshold")}</th><th>{L("Eventos anticipados", "Events anticipated")}</th><th>{L("Días de alerta al año", "Alert days per year")}</th></tr></thead>
          <tbody>{ix.tabla?.map((r) => <tr key={r.umbral} className={r.actual ? "cal-now" : r.umbral === ix.propuesto ? "cal-pick" : ""}>
            <td>{r.umbral}{r.actual ? L(" · actual", " · current") : ""}{r.umbral === ix.propuesto && !r.actual ? L(" · propuesto", " · proposed") : ""}</td>
            <td>{r.aciertos} / {r.eventos}</td><td>{r.dias_alerta_anio}</td></tr>)}</tbody></table></div>
        {ix.razon && <p className="small">{ix.razon}</p>}
        {canWrite && ix.propuesto != null && ix.propuesto !== ix.umbral_actual && <button className="btn primary sm" disabled={busy} onClick={() => apply(ix)}>{L(`Usar ${ix.propuesto} como umbral de alerta`, `Use ${ix.propuesto} as alert threshold`)}</button>}
      </>}
    </Card>)}
  </div>;
}
