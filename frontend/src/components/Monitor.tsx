import { useEffect, useState } from "react";
import { api } from "../api";
import { useAuth } from "../context";
import { useAsync } from "../hooks";
import { L, LOC } from "../i18n";
import { fmtDate } from "../labels";
import type { Area, MonthlyStatus, SealStats } from "../types";
import { useNotice } from "./ui";

const RUN: Record<string, string> = { terminado: L("terminado", "done"), fallido: L("falló", "failed"), omitido: L("omitido", "skipped"), en_curso: L("en curso", "running") };
const MAIL: Record<string, string> = { enviado: L("enviado", "sent"), no_configurado: L("no enviado: correo sin configurar", "not sent: email not set up"), fallido: L("falló el envío", "sending failed") };
const ANALISIS: Record<string, string> = { verdor: L("verdor", "greenness"), agua: L("agua", "water"), suelo: L("suelo desnudo", "bare soil"), orilla: L("orilla", "shoreline"), quemado: L("área quemada", "burned area"), construido: L("construcción", "built-up"), radar: L("agua por radar", "radar water") };

/** Análisis mensual automático con aviso por correo: se activa o desactiva por persona y área. */
function Monthly({ a }: { a: Area }) {
  const { canWrite } = useAuth();
  const notice = useNotice();
  const q = useAsync(() => api.get<MonthlyStatus>(`/areas/${a.id}/mensual`), [a.id]);
  const [busy, setBusy] = useState(false);
  const [optimistic, setOptimistic] = useState<boolean | null>(null);
  const s = q.data;
  const running = s?.ejecuciones[0]?.estado === "en_curso";
  useEffect(() => { if (!running) return; const t = setInterval(q.reload, 5000); return () => clearInterval(t); }, [running, q.reload]);
  if (!s) return null;
  const act = async <T,>(fn: () => Promise<T>, ok?: string): Promise<T | undefined> => {
    setBusy(true);
    try { const r = await fn(); if (ok) notice.ok(ok); q.reload(); return r; } catch (e) { notice.err((e as Error).message); } finally { setBusy(false); }
  };
  const on = optimistic ?? s.activo;
  const toggle = () => { setOptimistic(!s.activo); act(() => api.put(`/areas/${a.id}/mensual`, { activo: !s.activo }),
    !s.activo ? L(`Activado. Cada mes, desde el día ${s.dia_del_mes}, se revisarán las imágenes nuevas y se avisará a ${s.correo}.`, `Turned on. Every month, from day ${s.dia_del_mes}, new images will be reviewed and ${s.correo} will be notified.`) : L("Desactivado. No se enviarán más avisos de esta área.", "Turned off. No more notices will be sent for this area.")).finally(() => setOptimistic(null)); };
  const last = s.ejecuciones[0];
  return <div className="mon-block">
    {notice.node}
    <div className="row between wrap gap">
      <div>
        <b>{L("Análisis mensual automático", "Automatic monthly analysis")}</b>
        <p className="small muted">{L(`Cada mes revisa las imágenes de satélite nuevas (${s.analisis.map((x) => ANALISIS[x] ?? x).join(", ")}), dice si los valores son normales para la época y le envía un aviso a su correo.`, `Every month it reviews new satellite images (${s.analisis.map((x) => ANALISIS[x] ?? x).join(", ")}), says whether values are normal for the season and sends a notice to your email.`)}</p>
      </div>
      {s.puede_activar && canWrite ? <label className="switch">
        <input type="checkbox" checked={on} disabled={busy} onChange={toggle} aria-label={L("Activar el análisis mensual con aviso por correo", "Turn on the monthly analysis with email notice")} />
        <span>{on ? L("Activado", "On") : L("Desactivado", "Off")}</span>
      </label> : <span className="small muted">{L("Lo activa una persona con rol de observador.", "Someone with the observer role turns it on.")}</span>}
    </div>
    {s.activo && <p className="small">{L(`Avisos a ${s.correo}. Próxima revisión: ${fmtDate(`${s.proxima}T12:00:00`)}.`, `Notices to ${s.correo}. Next review: ${fmtDate(`${s.proxima}T12:00:00`)}.`)} {s.suscriptores > 1 && L(`Lo tienen activado ${s.suscriptores} personas.`, `${s.suscriptores} people have it on.`)}</p>}
    {s.activo && !s.correo_configurado && <p className="small warn-text">{L("El servidor todavía no tiene correo configurado: el análisis corre igual y el aviso queda guardado en la bandeja de salida, pero no llega a su correo.", "The server has no email set up yet: the analysis runs anyway and the notice is stored in the outbox, but it does not reach your inbox.")} <span className="muted">({s.correo_detalle})</span></p>}
    {last && <p className="small muted">{L("Última revisión", "Last review")}: {last.periodo} · {RUN[last.estado] ?? last.estado}{last.estado !== "en_curso" && ` · ${last.escenas_nuevas} ${L("imágenes nuevas", "new images")} · ${last.alertas_nuevas} ${L("alertas nuevas", "new alerts")}`}{last.mensaje && last.estado !== "terminado" ? ` · ${last.mensaje}` : ""}</p>}
    {s.ultimo_aviso && <p className="small muted">{L("Último aviso", "Last notice")}: «{s.ultimo_aviso.asunto}» · {fmtDate(s.ultimo_aviso.fecha, true)} · {MAIL[s.ultimo_aviso.estado] ?? s.ultimo_aviso.estado}</p>}
    {s.activo && canWrite && <div className="row gap wrap">
      <button className="btn sm" disabled={busy || running} onClick={() => act(() => api.post(`/areas/${a.id}/mensual/ejecutar`), L("Revisión en marcha. El aviso llega al terminar (puede tardar unos minutos).", "Review running. The notice arrives when it finishes (it may take a few minutes)."))}>{running ? L("Revisando…", "Reviewing…") : L("Revisar ahora", "Review now")}</button>
      <button className="btn sm" disabled={busy} onClick={async () => { const r = await act(() => api.post<{ estado: string; detalle: string; para: string }>("/notificaciones/prueba")); if (r) (r.estado === "enviado" ? notice.ok : notice.err)(r.estado === "enviado" ? L(`Correo de prueba enviado a ${r.para}`, `Test email sent to ${r.para}`) : `${MAIL[r.estado] ?? r.estado}: ${r.detalle}`); }}>{L("Enviarme un correo de prueba", "Send me a test email")}</button>
    </div>}
  </div>;
}

/** Timelapse de las imágenes de satélite ya registradas, en GIF o video. También va dentro del expediente. */
function Timelapse({ a }: { a: Area }) {
  const notice = useNotice();
  const [src, setSrc] = useState<"optico" | "radar">("optico");
  const [ms, setMs] = useState(700);
  const info = useAsync(() => api.get<{ cuadros: number; desde: string | null; hasta: string | null; mp4: boolean }>(`/areas/${a.id}/timelapse/info?fuente=${src}`), [a.id, src]);
  const [preview, setPreview] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  useEffect(() => () => { if (preview) URL.revokeObjectURL(preview); }, [preview]);
  const q = (fmt: string) => `/areas/${a.id}/timelapse?formato=${fmt}&fuente=${src}&ms=${ms}`;
  const run = async (what: string, fn: () => Promise<void>) => { setBusy(what); try { await fn(); } catch (e) { notice.err((e as Error).message); } finally { setBusy(null); } };
  const n = info.data?.cuadros ?? 0;
  return <div className="mon-block">
    {notice.node}
    <b>{L("Timelapse", "Timelapse")}</b>
    <p className="small muted">{n >= 2 ? L(`${n} imágenes de satélite con el área despejada, del ${fmtDate(info.data!.desde!)} al ${fmtDate(info.data!.hasta!)}. Solo usa imágenes registradas en la cadena; el GIF también va en el expediente con su huella.`, `${n} satellite images with the area clear, from ${fmtDate(info.data!.desde!)} to ${fmtDate(info.data!.hasta!)}. It only uses images recorded in the chain; the GIF also goes into the case file with its fingerprint.`)
      : L("Hacen falta al menos dos imágenes de satélite guardadas. Pida el análisis del pasado para tenerlas.", "At least two saved satellite images are needed. Request the past analysis to get them.")}</p>
    <div className="row gap wrap">
      <select value={src} onChange={(e) => { setSrc(e.target.value as "optico" | "radar"); setPreview(null); }} aria-label={L("Imágenes", "Images")}>
        <option value="optico">{L("Color verdadero (Sentinel-2)", "True colour (Sentinel-2)")}</option><option value="radar">{L("Radar (Sentinel-1)", "Radar (Sentinel-1)")}</option></select>
      <select value={ms} onChange={(e) => { setMs(+e.target.value); setPreview(null); }} aria-label={L("Velocidad", "Speed")}>
        <option value={1200}>{L("Lento", "Slow")}</option><option value={700}>{L("Normal", "Normal")}</option><option value={350}>{L("Rápido", "Fast")}</option></select>
      <button className="btn sm" disabled={n < 2 || !!busy} onClick={() => run("ver", async () => setPreview(URL.createObjectURL(await api.blob(q("gif")))))}>{busy === "ver" ? L("Preparando…", "Preparing…") : L("Ver", "View")}</button>
      <button className="btn sm" disabled={n < 2 || !!busy} onClick={() => run("gif", () => api.download(q("gif"), `${a.code}_timelapse.gif`))}>{L("Descargar GIF", "Download GIF")}</button>
      {info.data?.mp4 && <button className="btn sm" disabled={n < 2 || !!busy} onClick={() => run("mp4", () => api.download(q("mp4"), `${a.code}_timelapse.mp4`))}>{busy === "mp4" ? L("Preparando…", "Preparing…") : L("Descargar video (MP4)", "Download video (MP4)")}</button>}
    </div>
    {preview && <img className="mon-tl" src={preview} alt={L(`Timelapse de ${a.name}`, `Timelapse of ${a.name}`)} />}
  </div>;
}

/** Sellos de la cadena en Bitcoin (OpenTimestamps). */
function Seals({ a }: { a: Area }) {
  const { canWrite } = useAuth();
  const notice = useNotice();
  const q = useAsync(() => api.get<SealStats>(`/areas/${a.id}/sellos`), [a.id]);
  const [busy, setBusy] = useState(false);
  const s = q.data;
  if (!s) return null;
  const last = s.items[s.items.length - 1];
  const conf = [...s.items].reverse().find((x) => x.estado === "confirmado");
  return <div className="mon-block">
    {notice.node}
    <b>{L("Sellos de la cadena en Bitcoin", "Chain seals on Bitcoin")}</b>
    <p className="small">{conf ? L(`Los registros 1 a ${conf.secuencia} de ${s.registros} están sellados y confirmados en Bitcoin${conf.bloque_bitcoin ? ` (bloque ${conf.bloque_bitcoin}${conf.fecha_bloque ? `, ${new Date(conf.fecha_bloque + "Z").toLocaleDateString(LOC)}` : ""})` : ""}: desde entonces nadie puede rehacerlos sin que se note.`, `Records 1 to ${conf.secuencia} of ${s.registros} are sealed and confirmed on Bitcoin${conf.bloque_bitcoin ? ` (block ${conf.bloque_bitcoin}${conf.fecha_bloque ? `, ${new Date(conf.fecha_bloque + "Z").toLocaleDateString(LOC)}` : ""})` : ""}: since then nobody can rebuild them unnoticed.`)
      : last ? L(`Sello pedido hasta el registro ${last.secuencia}; Bitcoin lo confirma en unas horas.`, `Seal requested up to record ${last.secuencia}; Bitcoin confirms it within a few hours.`)
      : L("La cadena todavía no tiene sellos. Se piden solos una vez al día cuando hay registros nuevos.", "The chain has no seals yet. They are requested automatically once a day when there are new records.")}
      {last && last.secuencia < s.registros && <span className="muted"> {L(`Los registros ${last.secuencia + 1} a ${s.registros} entran en el próximo sello.`, `Records ${last.secuencia + 1} to ${s.registros} go into the next seal.`)}</span>}</p>
    {canWrite && s.registros > (last?.secuencia ?? 0) && <button className="btn sm" disabled={busy} onClick={async () => { setBusy(true); try { await api.post(`/areas/${a.id}/sellos`); notice.ok(L("Sello pedido a OpenTimestamps", "Seal requested from OpenTimestamps")); q.reload(); } catch (e) { notice.err((e as Error).message); } finally { setBusy(false); } }}>{L("Sellar ahora", "Seal now")}</button>}
  </div>;
}

export default function MonitorBar({ a }: { a: Area }) {
  return <section className="card mon-bar">
    <Monthly a={a} />
    <Timelapse a={a} />
    <Seals a={a} />
  </section>;
}
