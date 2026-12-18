import { CalendarClock, Film, ShieldCheck } from "lucide-react";
import { ReactNode, useEffect, useState } from "react";
import { api } from "../api";
import { useAuth } from "../context";
import { useAsync } from "../hooks";
import { L, LOC } from "../i18n";
import { fmtDate } from "../labels";
import type { Area, MonthlyStatus, SealStats } from "../types";
import { useNotice, InfoTip } from "./ui";

const RUN: Record<string, string> = { terminado: L("terminado", "done"), fallido: L("falló", "failed"), omitido: L("omitido", "skipped"), en_curso: L("en curso", "running") };
const MAIL: Record<string, string> = { enviado: L("enviado", "sent"), no_configurado: L("guardado, sin enviar (correo sin configurar)", "stored, not sent (email not set up)"), fallido: L("falló el envío", "sending failed") };
const ANALISIS: Record<string, string> = { verdor: L("verdor", "greenness"), agua: L("agua", "water"), suelo: L("suelo desnudo", "bare soil"), orilla: L("orilla", "shoreline"), quemado: L("área quemada", "burned area"), construido: L("construcción", "built-up"), radar: L("agua por radar", "radar water"),
  lluvias: L("lluvias extremas", "extreme rain"), rachas_secas: L("rachas secas", "dry spells"), sequias: L("sequías", "droughts"), calor: L("calor extremo", "extreme heat"),
  vientos: L("vientos fuertes", "strong winds"), crecientes: L("crecientes", "river floods"), oleaje: L("oleaje alto", "high waves"), sismos: L("sismos", "earthquakes"),
  enso: L("El Niño y La Niña", "El Niño and La Niña"), focos: L("focos de calor", "hotspots"), cicatrices: L("cicatrices", "scars") };
type Tone = "ok" | "off" | "wait" | "warn";
export const TOOLS_ID = "herramientas";

/** Tarjeta común de las herramientas del área: ícono, título y estado arriba; explicación; acciones abajo. */
export function ToolCard({ icon, title, status, tone = "off", children, actions, id }: {
  icon: ReactNode; title: ReactNode; status?: string; tone?: Tone; children: ReactNode; actions?: ReactNode; id?: string;
}) {
  return <section className="card tool" id={id}>
    <header className="tool-h">
      <span className="tool-ic" aria-hidden>{icon}</span>
      <h3>{title}</h3>
      {status && <span className={`tool-st t-${tone}`}>{status}</span>}
    </header>
    <div className="tool-b">{children}</div>
    {actions && <div className="tool-a">{actions}</div>}
  </section>;
}

function useMonthly(a: Area) {
  return useAsync(() => api.get<MonthlyStatus>(`/areas/${a.id}/mensual`), [a.id]);
}
function useSeals(a: Area) {
  return useAsync(() => api.get<SealStats>(`/areas/${a.id}/sellos`), [a.id]);
}
type TlInfo = { cuadros: number; desde: string | null; hasta: string | null; mp4: boolean };

/** Análisis mensual automático con aviso por correo: se activa o desactiva por persona y área. */
function Monthly({ a }: { a: Area }) {
  const { canWrite } = useAuth();
  const notice = useNotice();
  const q = useMonthly(a);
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
    !s.activo ? L(`Activado. Desde el día ${s.dia_del_mes} de cada mes se revisarán las imágenes nuevas y se avisará a ${s.correo}.`, `Turned on. From day ${s.dia_del_mes} of each month new images will be reviewed and ${s.correo} will be notified.`) : L("Desactivado. No llegarán más avisos de esta área.", "Turned off. No more notices will arrive for this area.")).finally(() => setOptimistic(null)); };
  const last = s.ejecuciones[0];
  const canToggle = s.puede_activar && canWrite;
  return <ToolCard icon={<CalendarClock size={18} />} title={L("Análisis mensual y aviso por correo", "Monthly analysis and email notice")}
    status={running ? L("Revisando…", "Reviewing…") : on ? L("Activado", "On") : L("Desactivado", "Off")} tone={running ? "wait" : on ? "ok" : "off"}
    actions={<>
      {canToggle ? <label className="switch">
        <input type="checkbox" role="switch" checked={on} disabled={busy} onChange={toggle} aria-label={L("Recibir el análisis mensual en mi correo", "Get the monthly analysis by email")} />
        <span>{on ? L("Recibo el aviso en mi correo", "I get the notice by email") : L("Recibir el aviso en mi correo", "Get the notice by email")}</span>
      </label> : <span className="small muted">{L("Lo activa una persona con rol de observador.", "Someone with the observer role turns it on.")}</span>}
      {on && canWrite && <span className="tool-a2">
        <button className="btn sm" disabled={busy || running} onClick={() => act(() => api.post(`/areas/${a.id}/mensual/ejecutar`), L("Revisión en marcha. El aviso llega al terminar; puede tardar unos minutos.", "Review running. The notice arrives when it finishes; it may take a few minutes."))}>{L("Revisar ahora", "Review now")}</button>
        <button className="btn sm ghost" disabled={busy} onClick={async () => { const r = await act(() => api.post<{ estado: string; detalle: string; para: string }>("/notificaciones/prueba")); if (r) (r.estado === "enviado" ? notice.ok : notice.err)(r.estado === "enviado" ? L(`Correo de prueba enviado a ${r.para}`, `Test email sent to ${r.para}`) : `${MAIL[r.estado] ?? r.estado}: ${r.detalle}`); }}>{L("Correo de prueba", "Test email")}</button>
      </span>}
    </>}>
    {notice.node}
    <p>{L(`Cada mes revisa las imágenes de satélite nuevas (${s.analisis.map((x) => ANALISIS[x] ?? x).join(", ")}), dice si los valores son normales para la época y le escribe a su correo.`, `Every month it reviews new satellite images (${s.analisis.map((x) => ANALISIS[x] ?? x).join(", ")}), says whether values are normal for the season and emails you.`)}</p>
    {on && <dl className="tool-dl">
      <dt>{L("Correo", "Email")}</dt><dd>{s.correo}</dd>
      <dt>{L("Próxima revisión", "Next review")}</dt><dd>{fmtDate(`${s.proxima}T12:00:00`)}</dd>
      {last && <><dt>{L("Última", "Last")}</dt><dd>{last.periodo} · {RUN[last.estado] ?? last.estado}{last.estado !== "en_curso" && ` · ${last.escenas_nuevas} ${L("imágenes nuevas", "new images")} · ${last.alertas_nuevas} ${L("alertas nuevas", "new alerts")}`}</dd></>}
      {s.ultimo_aviso && <><dt>{L("Último aviso", "Last notice")}</dt><dd>{MAIL[s.ultimo_aviso.estado] ?? s.ultimo_aviso.estado} · {fmtDate(s.ultimo_aviso.fecha, true)}</dd></>}
    </dl>}
    {on && !s.correo_configurado && <p className="tool-warn">{L("El servidor todavía no tiene un proveedor de correo: el análisis corre igual y el aviso queda guardado, pero no llega a su bandeja.", "The server has no email provider yet: the analysis runs anyway and the notice is stored, but it does not reach your inbox.")}</p>}
  </ToolCard>;
}

/** Timelapse de las imágenes de satélite ya registradas, en GIF o video. También va dentro del expediente. */
function Timelapse({ a }: { a: Area }) {
  const notice = useNotice();
  const { isGuest } = useAuth();
  const [src, setSrc] = useState<"optico" | "radar">("optico");
  const [ms, setMs] = useState(700);
  const info = useAsync(() => api.get<TlInfo>(`/areas/${a.id}/timelapse/info?fuente=${src}`), [a.id, src]);
  const [preview, setPreview] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  useEffect(() => () => { if (preview) URL.revokeObjectURL(preview); }, [preview]);
  const q = (fmt: string) => `/areas/${a.id}/timelapse?formato=${fmt}&fuente=${src}&ms=${ms}`;
  const run = async (what: string, fn: () => Promise<void>) => { setBusy(what); try { await fn(); } catch (e) { notice.err((e as Error).message); } finally { setBusy(null); } };
  const n = info.data?.cuadros ?? 0;
  const ready = n >= 2;
  return <ToolCard icon={<Film size={18} />} title={L("Timelapse", "Timelapse")} status={info.data ? L(`${n} imágenes`, `${n} images`) : undefined} tone={ready ? "ok" : "off"}
    actions={ready ? <>
      <button className="btn sm primary" disabled={!!busy} onClick={() => run("ver", async () => setPreview(URL.createObjectURL(await api.blob(q("gif")))))}>{busy === "ver" ? L("Preparando…", "Preparing…") : L("Ver timelapse", "View timelapse")}</button>
      <button className="btn sm" disabled={!!busy} onClick={() => run("gif", () => api.download(q("gif"), `${a.code}_timelapse.gif`))}>{L("Descargar GIF", "Download GIF")}</button>
      {info.data?.mp4 && !isGuest && <button className="btn sm" disabled={!!busy} onClick={() => run("mp4", () => api.download(q("mp4"), `${a.code}_timelapse.mp4`))}>{busy === "mp4" ? L("Preparando…", "Preparing…") : L("Descargar video", "Download video")}</button>}
    </> : undefined}>
    {notice.node}
    <p>{ready ? L(`Animación con las imágenes con el área despejada, del ${fmtDate(info.data!.desde!)} al ${fmtDate(info.data!.hasta!)}. El GIF también va en el expediente con su huella.`, `Animation of the images with the area clear, from ${fmtDate(info.data!.desde!)} to ${fmtDate(info.data!.hasta!)}. The GIF also goes into the case file with its fingerprint.`)
      : L("Hacen falta al menos dos imágenes de satélite guardadas. Use «Analizar el pasado», más abajo, para traerlas.", "At least two saved satellite images are needed. Use “Analyse the past”, below, to get them.")}</p>
    {ready && <div className="tool-opts">
      <label>{L("Imágenes", "Images")} <select value={src} onChange={(e) => { setSrc(e.target.value as "optico" | "radar"); setPreview(null); }}>
        <option value="optico">{L("Color verdadero", "True colour")}</option><option value="radar">{L("Radar", "Radar")}</option></select></label>
      <label>{L("Velocidad", "Speed")} <select value={ms} onChange={(e) => { setMs(+e.target.value); setPreview(null); }}>
        <option value={1200}>{L("Lenta", "Slow")}</option><option value={700}>{L("Normal", "Normal")}</option><option value={350}>{L("Rápida", "Fast")}</option></select></label>
    </div>}
    {preview && <img className="mon-tl" src={preview} alt={L(`Timelapse de ${a.name}`, `Timelapse of ${a.name}`)} />}
  </ToolCard>;
}

/** Sellos de la cadena en Bitcoin (OpenTimestamps). */
function Seals({ a }: { a: Area }) {
  const { canWrite } = useAuth();
  const notice = useNotice();
  const q = useSeals(a);
  const [busy, setBusy] = useState(false);
  const s = q.data;
  if (!s) return null;
  const last = s.items[s.items.length - 1];
  const conf = [...s.items].reverse().find((x) => x.estado === "confirmado");
  const status = conf ? L(`Sellado hasta el ${conf.secuencia}`, `Sealed up to ${conf.secuencia}`) : last ? L("Confirmando…", "Confirming…") : L("Sin sellos", "No seals");
  return <ToolCard icon={<ShieldCheck size={18} />} title={<>{L("Sellos en Bitcoin", "Bitcoin seals")}<InfoTip term="sello" /></>} status={status} tone={conf ? "ok" : last ? "wait" : "off"}
    actions={canWrite && s.registros > (last?.secuencia ?? 0) ? <button className="btn sm" disabled={busy} onClick={async () => { setBusy(true); try { await api.post(`/areas/${a.id}/sellos`); notice.ok(L("Sello pedido a OpenTimestamps", "Seal requested from OpenTimestamps")); q.reload(); } catch (e) { notice.err((e as Error).message); } finally { setBusy(false); } }}>{L("Sellar ahora", "Seal now")}</button> : undefined}>
    {notice.node}
    <p>{conf ? L(`Los registros 1 a ${conf.secuencia} de ${s.registros} quedaron fijados en Bitcoin${conf.fecha_bloque ? ` el ${new Date(conf.fecha_bloque + "Z").toLocaleDateString(LOC)}` : ""}: desde entonces nadie puede rehacerlos sin que se note.`, `Records 1 to ${conf.secuencia} of ${s.registros} were fixed on Bitcoin${conf.fecha_bloque ? ` on ${new Date(conf.fecha_bloque + "Z").toLocaleDateString(LOC)}` : ""}: since then nobody can rebuild them unnoticed.`)
      : last ? L(`Sello pedido hasta el registro ${last.secuencia}; Bitcoin lo confirma en unas horas.`, `Seal requested up to record ${last.secuencia}; Bitcoin confirms it within a few hours.`)
      : L("Cada día, si hay registros nuevos, el sistema fija la cadena en Bitcoin para que nadie pueda rehacerla después sin que se note.", "Each day, if there are new records, the system fixes the chain on Bitcoin so nobody can rebuild it later unnoticed.")}</p>
    {last && last.secuencia < s.registros && <p className="small muted">{L(`Los registros ${last.secuencia + 1} a ${s.registros} entran en el próximo sello.`, `Records ${last.secuencia + 1} to ${s.registros} go into the next seal.`)}</p>}
  </ToolCard>;
}

/** Las herramientas del área, todas con el mismo formato. `expediente` es la tarjeta del expediente firmado. */
export default function AreaTools({ a, expediente }: { a: Area; expediente: ReactNode }) {
  return <section className="tools" id={TOOLS_ID} aria-labelledby="tools-h">
    <header className="tools-h"><h2 id="tools-h">{L("Herramientas del área", "Area tools")}</h2>
      <p>{L("Expediente, seguimiento automático, timelapse y sellos. Todo lo que producen queda en la cadena de registros del área.", "Case file, automatic follow-up, timelapse and seals. Everything they produce stays in the area's chain of records.")}</p></header>
    <div className="tools-grid">
      {expediente}
      <Monthly a={a} />
      <Timelapse a={a} />
      <Seals a={a} />
    </div>
  </section>;
}

/** Franja corta arriba de la línea de tiempo: estado de las herramientas y acceso directo a ellas. */
export function ToolsSummary({ a }: { a: Area }) {
  const m = useMonthly(a), s = useSeals(a);
  const t = useAsync(() => api.get<TlInfo>(`/areas/${a.id}/timelapse/info`), [a.id]);
  const go = () => document.getElementById(TOOLS_ID)?.scrollIntoView({ behavior: "smooth", block: "start" });
  const conf = s.data ? [...s.data.items].reverse().find((x) => x.estado === "confirmado") : undefined;
  return <nav className="tools-sum" aria-label={L("Estado de las herramientas del área", "Area tools status")}>
    <button className={`chip ${m.data?.activo ? "on" : ""}`} onClick={go}><CalendarClock size={14} aria-hidden />{L("Aviso mensual", "Monthly notice")}: <b>{m.data ? (m.data.activo ? L("activado", "on") : L("desactivado", "off")) : "…"}</b></button>
    <button className={`chip ${(t.data?.cuadros ?? 0) >= 2 ? "on" : ""}`} onClick={go}><Film size={14} aria-hidden />{L("Timelapse", "Timelapse")}: <b>{t.data ? L(`${t.data.cuadros} imágenes`, `${t.data.cuadros} images`) : "…"}</b></button>
    <button className={`chip ${conf ? "on" : ""}`} onClick={go}><ShieldCheck size={14} aria-hidden />{L("Sellos", "Seals")}: <b>{s.data ? (conf ? L(`hasta el registro ${conf.secuencia}`, `up to record ${conf.secuencia}`) : s.data.items.length ? L("confirmando", "confirming") : L("todavía no", "not yet")) : "…"}</b></button>
  </nav>;
}
