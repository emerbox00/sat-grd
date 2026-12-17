import PastEvents from "./PastEvents";
import { L, LOC, lang } from "../i18n";
/** Comparación con canchas de fútbol para leer hectáreas. */
const fields = (ha: number) => { const n = Math.max(1, Math.round(ha / 0.714 /* cancha de 105 × 68 m */)); return L(`como ${n} ${n === 1 ? "cancha" : "canchas"} de fútbol`, `about ${n} football ${n === 1 ? "pitch" : "pitches"}`); };
import { ChevronLeft, ChevronRight, Pause, Play, Satellite, Camera, Ruler, TriangleAlert, Maximize2 } from "lucide-react";
import { KeyboardEvent, PointerEvent, ReactNode, createContext, useContext, useEffect, useMemo, useRef, useState } from "react";
import { api } from "../api";
import { useAsync } from "../hooks";
import { fmtNum, toTs } from "../labels";
import type { Alert, Area, Geometry, Observation } from "../types";
import HistoryCard from "./History";
import { Empty, ErrorBox, Loading, InfoTip } from "./ui";
import { TimelineEnvCtx, useImage } from "./timelineEnv";
import DateCompare from "./DateCompare";
import SeasonalPanel, { SEASONAL_VAR } from "./Seasonal";
import BaseTiles, { BASE_ATTRIB, BASE_TILES, LABEL_ATTRIB, LABEL_TILES, ROAD_TILES } from "./BaseTiles";
import { plotFrame, profilesByYear, yearColor, yearly, type CoastInput, type Profiles } from "../evolution";
import { ZoomControls, ZoomCtx, ZoomView, clampView, frameTransform, homeView, niceUnit, unitLabel, useZoomGestures, widthM } from "./zoom";

/* ------------------------------------------------------------------ tipos y utilidades */

interface CoastPoint { fecha: string; observacion_id: string; perfiles: number; punto_max?: number[] | null; cambio_medio_m?: number; area_neta_ha?: number | null; pct_perfiles_retroceso?: number | null; retroceso_max_m?: number | null }
export interface Coast { estado: string; lado_mar?: "izquierda" | "derecha" | null; con_signo?: boolean; perfiles?: number; longitud_km?: number; tasa_m_anio?: number | null; series: CoastPoint[]; metodo?: string; limitaciones?: string }
type Kind = "costa" | "agro" | "agua" | "radar" | "suelo" | "quemado" | "infra" | "urbano" | "general";
const KIND_LABEL: Record<Kind, string> = lang === "en"
  ? { costa: "Shoreline", agro: "Greenness", agua: "Water", radar: "Water (radar)", suelo: "Bare soil", quemado: "Burned area", infra: "Embankment", urbano: "Built-up", general: "Data" }
  : { costa: "Orilla", agro: "Verdor", agua: "Agua", radar: "Agua (radar)", suelo: "Suelo desnudo", quemado: "Área quemada", infra: "Terraplén", urbano: "Construcción", general: "Datos" };
type Lane = "satelite" | "campo" | "medicion" | "alerta";

const DAY = 86400000;
const mes = (t: number) => new Date(t).toLocaleDateString(LOC, { month: "long", year: "numeric", timeZone: "UTC" });
const dia = (t: number) => new Date(t).toLocaleDateString(LOC, { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" });
const n1 = (v: number) => fmtNum(Math.round(v * 10) / 10, 3);

function laneOf(o: Observation): Lane {
  if (o.kind === "captura_campo" || o.origin === "captura_campo") return "campo";
  if (o.origin === "sentinel2" || o.origin === "sentinel1" || (o.evidence.length > 0 && o.image_bounds)) return "satelite";
  return "medicion";
}
function kindsOf(obs: Observation[]): Kind[] {
  const v = new Set(obs.map((o) => o.variable));
  const out: Kind[] = [];
  if (v.has("linea_costa")) out.push("costa");
  if (v.has("ndvi_medio")) out.push("agro");
  if (v.has("agua_ha")) out.push("agua");
  if (v.has("agua_radar_ha")) out.push("radar");
  if (v.has("suelo_desnudo_pct")) out.push("suelo");
  if (v.has("area_quemada_ha")) out.push("quemado");
  if (v.has("desplazamiento_vertical_mm") || v.has("condicion_inspeccion")) out.push("infra");
  if (v.has("superficie_edificada_ha")) out.push("urbano");
  return out.length ? out : ["general"];
}
/** Variables que pertenecen a cada capa, para que la pista solo marque sus fechas. */
const KIND_VARS: Partial<Record<Kind, string[]>> = { costa: ["linea_costa"], agro: ["ndvi_medio"], agua: ["agua_ha"], radar: ["agua_radar_ha"], suelo: ["suelo_desnudo_pct"], quemado: ["area_quemada_ha"], urbano: ["superficie_edificada_ha"] };
const vegWord = (a: Area) => (a.domain === "agricultura" ? L("el cultivo", "the crop") : L("la vegetación", "the vegetation"));
/** Último elemento con fecha ≤ t (o el primero si no hay ninguno anterior). */
function atOrBefore<T>(items: T[], t: number, ts: (x: T) => number): T | null {
  let best: T | null = null;
  for (const it of items) if (ts(it) <= t + DAY / 2) best = it;
  return best;
}
function nearest<T>(items: T[], t: number, ts: (x: T) => number): T | null {
  let best: T | null = null, d = Infinity;
  for (const it of items) { const x = Math.abs(ts(it) - t); if (x < d) { d = x; best = it; } }
  return best;
}
const otime = (o: Observation) => toTs(o.acquisition_date);

/* ------------------------------------------------------------------ componente principal */

/** De dónde salen las imágenes. En OBSERVAR, del servidor; en VERIFICAR, de los archivos del expediente que el
 *  navegador comprobó (si una foto no se cargó o no coincide, no hay imagen). */
export { TimelineEnvCtx, type TimelineEnv } from "./timelineEnv";

/** Quién tomó cada foto. Solo llega a observador y administración; el resto ve habitante o visitante. */
export interface Author { id: string; nombre: string; correo: string | null; telefono: string | null; acepta_contacto: boolean | null; fotos: number; relaciones: string[] }
export interface Participants { fotos_por_relacion: { habitante: number; visitante: number; no_declarada: number }; ve_personas: boolean; ve_contacto?: boolean; personas?: Author[]; autor_por_foto?: Record<string, string> }
const AuthorsCtx = createContext<Participants | null>(null);
export const relationLabel = (r: string) => (r === "habitante" ? L("habitante del lugar", "lives in the place") : r === "visitante" ? L("visitante del lugar", "visitor to the place") : L("no declarada", "not declared"));

export default function TimelineTab({ a, footer }: { a: Area; footer?: ReactNode }) {
  const obsQ = useAsync(() => api.get<Observation[]>(`/areas/${a.id}/observations`), [a.id]);
  const alertsQ = useAsync(() => api.get<Alert[]>(`/alerts?area_id=${a.id}`), [a.id]);
  const all = useMemo(() => (obsQ.data ?? []).filter((o) => !o.superseded).sort((x, y) => otime(x) - otime(y)), [obsQ.data]);
  const hasCoast = all.some((o) => o.variable === "linea_costa");
  const coastQ = useAsync(() => (hasCoast ? api.get<Coast>(`/areas/${a.id}/linea-costa`) : Promise.resolve(null)), [a.id, hasCoast, all.length]);
  const peopleQ = useAsync(() => api.get<Participants>(`/areas/${a.id}/participantes`).catch(() => null), [a.id, all.length]);
  if (obsQ.error) return <ErrorBox error={obsQ.error} onRetry={obsQ.reload} />;
  if (!obsQ.data || alertsQ.loading || (hasCoast && coastQ.loading)) return <Loading />;
  const reload = () => { obsQ.reload(); alertsQ.reload(); coastQ.reload(); };
  return <AuthorsCtx.Provider value={peopleQ.data ?? null}><TimelineView a={a} all={all} alerts={alertsQ.data ?? []} coast={coastQ.data ?? null}
    empty={<HistoryCard a={a} onDone={reload} />}
    after={<>{footer}<HistoryCard a={a} compact onDone={reload} /></>} /></AuthorsCtx.Provider>;
}

/** Línea de tiempo con sus cinco vistas, a partir de datos ya cargados. La usan OBSERVAR y VERIFICAR. */
/** Datos que el sistema consulta solo (lluvia del día, caudal, exposición, registros del pasado…): no son fechas de la
 *  línea de tiempo; los registros del pasado se dibujan aparte. */
const SYSTEM_VARS = new Set(["lluvia_indice", "caudal_indice", "oleaje_indice", "racha_seca_indice", "balance_hidrico_pct",
  "focos_calor", "exposicion", "pendiente_grados", "senales_campo", "senales_deslizamiento",
  "poblacion_expuesta", "nivel_rio_percentil", "alerta_ideam_deslizamiento", "alerta_ideam_incendio", "alerta_ideam_hidrologica"]);

export function TimelineView({ a, all: allIn, alerts, coast, empty, after }: {
  a: Area; all: Observation[]; alerts: Alert[]; coast: Coast | null; empty?: ReactNode; after?: ReactNode;
}) {
  const all = useMemo(() => allIn.filter((o) => !SYSTEM_VARS.has(o.variable) && !o.variable.startsWith("pasado_")), [allIn]);
  const past = useMemo(() => allIn.filter((o) => o.variable.startsWith("pasado_")), [allIn]);
  const kinds = kindsOf(all);
  const [picked, setPicked] = useState<Kind | null>(null);
  const kind = picked && kinds.includes(picked) ? picked : kinds[0];
  // Con varias capas, la pista y las fotos se limitan a las fechas de la capa elegida (las fotos de campo siempre se ven).
  const obs = useMemo(() => {
    const vars = kinds.length > 1 ? KIND_VARS[kind] : undefined;
    return vars ? all.filter((o) => vars.includes(o.variable) || laneOf(o) === "campo") : all;
  }, [all, kind, kinds.length]);

  const events = useMemo(() => {
    const ev: { t: number; lane: Lane; id: string; label: string }[] = obs.map((o) => ({ t: otime(o), lane: laneOf(o), id: o.id, label: o.variable }));
    for (const al of alerts) ev.push({ t: toTs(al.created_at), lane: "alerta", id: al.id, label: al.title });
    return ev.sort((x, y) => x.t - y.t);
  }, [obs, alerts]);
  const keys = useMemo(() => Array.from(new Set(events.filter((e) => e.lane !== "alerta").map((e) => Math.round(e.t / DAY) * DAY))).sort((x, y) => x - y), [events]);
  const [cur, setCur] = useState<number | null>(null);
  const [playing, setPlaying] = useState(false);
  const [zv, setZv] = useState<ZoomView>(() => homeView(a.bbox));
  useEffect(() => setZv(homeView(a.bbox)), [a.id]);
  const zoom = useMemo(() => ({ v: zv, set: (v: ZoomView) => setZv(clampView(v, a.bbox)), bbox: a.bbox }), [zv, a.bbox]);
  useEffect(() => { if (cur === null && keys.length) setCur(keys[keys.length - 1]); }, [keys, cur]);
  useEffect(() => {
    if (!playing || !keys.length) return;
    const id = setInterval(() => setCur((c) => {
      const i = keys.findIndex((k) => k > (c ?? 0));
      if (i < 0) { setPlaying(false); return c; }
      return keys[i];
    }), 1100);
    return () => clearInterval(id);
  }, [playing, keys]);

  if (!keys.length || cur === null) return <div className="tl">
    <Empty>{L("Esta área todavía no tiene observaciones. Puede pedir que el sistema revise las imágenes de satélite de años anteriores, o esperar al primer registro de campo.", "This area has no observations yet. You can ask the system to review satellite images from previous years, or wait for the first field record.")}</Empty>
    {empty}
    <PastEvents obs={past} cur={null} />
  </div>;

  const step = (dir: -1 | 1) => {
    setPlaying(false);
    const i = keys.findIndex((k) => k >= cur);
    const j = Math.max(0, Math.min(keys.length - 1, (keys[i] === cur ? i : dir > 0 ? i - 1 : i) + dir));
    setCur(keys[j]);
  };
  const series = mainSeries(kind, obs, coast);
  const story = storyAt(kind, cur, obs, coast, a);
  return <div className="tl">
    {kinds.length > 1 && <nav className="tl-layers" aria-label={L("Qué mirar", "What to look at")}>
      {kinds.map((k) => <button key={k} className={k === kind ? "on" : ""} aria-pressed={k === kind} onClick={() => { setPicked(k); setCur(null); }}>{KIND_LABEL[k]}</button>)}
    </nav>}
    <header className="tl-story">
      <h2>{story.headline}</h2>
      <p>{story.sub}</p>
    </header>
    <Track keys={keys} events={events} cur={cur} setCur={(t) => { setPlaying(false); setCur(t); }} series={series}
      alerts={alerts} playing={playing} onPlay={() => { if (cur === keys[keys.length - 1]) setCur(keys[0]); setPlaying(!playing); }} onStep={step} />
    <ZoomCtx.Provider value={zoom}>
    <div className="tl-grid">
      <SatellitePanel obs={satObs(all, obs)} all={all} cur={cur} focus={kind === "costa" ? focusAt(coast, cur) : null} />
      <VectorPanel kind={kind} obs={obs} cur={cur} coast={coast} a={a} ext={satExtent(all, obs, cur) ?? a.bbox} />
      <EvolutionPanel kind={kind} obs={obs} coast={coast} cur={cur} />
      <FieldPanel obs={obs} cur={cur} />
      <NumbersPanel kind={kind} obs={obs} cur={cur} coast={coast} />
    </div>
    </ZoomCtx.Provider>
    {SEASONAL_VAR[kind] && <SeasonalPanel kind={kind} obs={obs} cur={cur} />}
    <PastEvents obs={past} cur={cur} />
    {after}
    <footer className="tl-foot">
      {L("Fuentes", "Sources")}: {Array.from(new Set(obs.map((o) => o.is_simulated ? L("registros de ejemplo", "example records") : o.origin === "sentinel2" ? "Sentinel-2 (Copernicus)" : o.origin === "sentinel1" ? "Sentinel-1 (Copernicus)" : o.origin === "captura_campo" ? L("fotos de campo verificadas", "verified field photos") : L("registros técnicos", "technical records")))).join(" · ")} · {L("cada dato queda en el registro encadenado del área.", "every data point stays in the area’s chained record.")}
      {coast?.limitaciones && <span className="muted"> {coast.limitaciones}</span>}
    </footer>
  </div>;
}

/** Extensión de la imagen satelital que se muestra en la fecha elegida. La vista gráfica usa la misma, así que las dos
 *  vistas tienen la misma escala y el mismo centro. */
function satExtent(all: Observation[], obs: Observation[], cur: number): number[] | null {
  const sat = satObs(all, obs).filter((o) => laneOf(o) === "satelite" && o.image_bounds && o.evidence.some((e) => e.content_type.startsWith("image/")));
  const o = atOrBefore(sat, cur, otime) ?? sat[0];
  return o?.image_bounds ?? null;
}

/** Alto de un dibujo de ancho W con las proporciones reales (en metros) de la extensión. */
function heightFor(ext: number[], W: number) {
  const kx = Math.cos(((ext[1] + ext[3]) / 2) * Math.PI / 180);
  return Math.round(Math.max(180, Math.min(900, (W * (ext[3] - ext[1])) / ((ext[2] - ext[0]) * kx || 1))));
}

/** El recorte de satélite queda en una sola observación por escena; se ofrece en todas las capas de esa fecha. */
function satObs(all: Observation[], obs: Observation[]) {
  const days = new Set(obs.map((o) => Math.round(otime(o) / DAY)));
  return all.filter((o) => days.has(Math.round(otime(o) / DAY)) || o.evidence.length === 0);
}

/* ------------------------------------------------------------------ línea de tiempo interactiva */

function Track({ keys, events, cur, setCur, series, alerts, playing, onPlay, onStep }: {
  keys: number[]; events: { t: number; lane: Lane; id: string }[]; cur: number; setCur: (t: number) => void;
  series: { t: number; v: number }[]; alerts: Alert[]; playing: boolean; onPlay: () => void; onStep: (d: -1 | 1) => void;
}) {
  const ref = useRef<HTMLDivElement>(null);
  const t0 = Math.min(keys[0], ...events.map((e) => e.t)), t1 = Math.max(keys[keys.length - 1], ...events.map((e) => e.t));
  const span = Math.max(t1 - t0, DAY);
  const pad = span * 0.02;
  const x = (t: number) => ((t - (t0 - pad)) / (span + 2 * pad)) * 100;
  const years: number[] = [];
  for (let y = new Date(t0).getUTCFullYear(); y <= new Date(t1).getUTCFullYear() + 1; y++) {
    const ty = Date.UTC(y, 0, 1);
    if (ty >= t0 - pad && ty <= t1 + pad) years.push(ty);
  }
  const pick = (clientX: number) => {
    const r = ref.current!.getBoundingClientRect();
    const t = (t0 - pad) + ((clientX - r.left) / r.width) * (span + 2 * pad);
    setCur(nearest(keys, t, (k) => k)!);
  };
  const drag = useRef(false);
  const onDown = (e: PointerEvent) => { drag.current = true; (e.target as Element).setPointerCapture?.(e.pointerId); pick(e.clientX); };
  const onMove = (e: PointerEvent) => { if (drag.current) pick(e.clientX); };
  const onKey = (e: KeyboardEvent) => {
    if (e.key === "ArrowLeft") { e.preventDefault(); onStep(-1); }
    if (e.key === "ArrowRight") { e.preventDefault(); onStep(1); }
    if (e.key === "Home") { e.preventDefault(); setCur(keys[0]); }
    if (e.key === "End") { e.preventDefault(); setCur(keys[keys.length - 1]); }
  };
  const lanes: { id: Lane; label: string; icon: JSX.Element }[] = [
    { id: "satelite", label: L("Satélite", "Satellite"), icon: <Satellite size={13} /> },
    { id: "campo", label: L("Fotos de campo", "Field photos"), icon: <Camera size={13} /> },
    { id: "medicion", label: L("Mediciones", "Measurements"), icon: <Ruler size={13} /> },
    { id: "alerta", label: L("Alertas", "Alerts"), icon: <TriangleAlert size={13} /> },
  ].filter((l) => events.some((e) => e.lane === l.id)) as never;
  // Curva del indicador principal, en la misma escala de tiempo.
  const vs = series.map((p) => p.v);
  const lo = Math.min(...vs), hi = Math.max(...vs), padv = (hi - lo) * 0.12 || Math.abs(hi) * 0.05 || 1;
  const vmin = lo - padv, vmax = hi + padv;
  const y = (v: number) => 54 - ((v - vmin) / (vmax - vmin || 1)) * 46;
  const path = series.map((p, i) => `${i ? "L" : "M"}${x(p.t) * 10},${y(p.v)}`).join(" ");
  const curPt = atOrBefore(series, cur, (p) => p.t);
  return <section className="card tl-track">
    <div className="tl-controls">
      <button className="btn icon" onClick={onPlay} aria-label={playing ? L("Pausar", "Pause") : L("Reproducir", "Play")}>{playing ? <Pause size={18} /> : <Play size={18} />}</button>
      <button className="btn icon" onClick={() => onStep(-1)} aria-label={L("Fecha anterior", "Previous date")}><ChevronLeft size={18} /></button>
      <button className="btn icon" onClick={() => onStep(1)} aria-label={L("Fecha siguiente", "Next date")}><ChevronRight size={18} /></button>
      <span className="tl-date mono">{dia(cur)}</span>
      <span className="tl-hint">{L("Arrastre el cursor o use ← →", "Drag the cursor or use ← →")}</span>
    </div>
    <div className="tl-rail" ref={ref} tabIndex={0} role="slider" aria-label={L("Fecha seleccionada", "Selected date")}
      aria-valuemin={keys[0]} aria-valuemax={keys[keys.length - 1]} aria-valuenow={cur} aria-valuetext={dia(cur)}
      onPointerDown={onDown} onPointerMove={onMove} onPointerUp={() => (drag.current = false)} onKeyDown={onKey}>
      <div className="tl-years">{years.map((t) => <span key={t} style={{ left: `${x(t)}%` }}>{new Date(t).getUTCFullYear()}</span>)}</div>
      {lanes.map((l) => <div key={l.id} className={`tl-lane lane-${l.id}`}>
        <span className="tl-lane-l">{l.icon}{l.label}</span>
        {events.filter((e) => e.lane === l.id).map((e) => <i key={e.id} style={{ left: `${x(e.t)}%` }} className={Math.abs(e.t - cur) < DAY ? "on" : ""} />)}
      </div>)}
      {series.length > 1 && <svg className="tl-spark" viewBox="0 0 1000 60" preserveAspectRatio="none" aria-hidden>
        <path d={path} fill="none" vectorEffect="non-scaling-stroke" />
        {alerts.map((al) => <line key={al.id} className="tl-alertline" x1={x(toTs(al.created_at)) * 10} x2={x(toTs(al.created_at)) * 10} y1={0} y2={60} vectorEffect="non-scaling-stroke" />)}
      </svg>}
      {series.length > 1 && <div className="tl-dots">{series.map((p) => <i key={p.t} style={{ left: `${x(p.t)}%`, top: `${(y(p.v) / 60) * 100}%` }} className={curPt === p ? "on" : ""} />)}</div>}
      <div className={`tl-cursor${x(cur) > 90 ? " end" : x(cur) < 10 ? " start" : ""}`} style={{ left: `${x(cur)}%` }}><span className="mono">{dia(cur)}</span></div>
    </div>
  </section>;
}

/* ------------------------------------------------------------------ paneles */

function Panel({ title, meta, children, note, wide }: { title: React.ReactNode; meta?: string; note?: string; children: React.ReactNode; wide?: boolean }) {
  return <section className={`card tl-panel${wide ? " tl-wide" : ""}`}>
    <header className="card-h"><h3>{title}</h3>{meta && <span className="tl-meta mono">{meta}</span>}</header>
    {note && <p className="tl-note">{note}</p>}
    <div className="tl-panel-b">{children}</div>
  </section>;
}

function gapNote(t: number, cur: number, what: "imagen" | "foto") {
  const d = Math.round((cur - t) / DAY);
  if (Math.abs(d) < 2) return undefined;
  const w = what === "imagen" ? L("Imagen más cercana", "Nearest image") : L("Foto más cercana", "Nearest photo");
  return d > 0 ? L(`${w}: ${dia(t)}, ${d} días antes de la fecha elegida.`, `${w}: ${dia(t)}, ${d} days before the chosen date.`) : L(`${w}: ${dia(t)}, ${-d} días después.`, `${w}: ${dia(t)}, ${-d} days after.`);
}

/** Mientras carga, un indicador; si la imagen no está disponible (en VERIFICAR: no se cargó o no coincide), lo dice. */
function Ph({ src }: { src: string | null }) {
  const { standalone } = useContext(TimelineEnvCtx);
  return <div className="tl-ph">{src === "" ? <span className="tl-noimg">{standalone
    ? L("Imagen no disponible: no se cargó con el expediente o su huella no coincide.", "Image not available: it was not loaded with the case file or its fingerprint does not match.")
    : L("No se pudo cargar la imagen ahora. Cambie de foto y vuelva, o recargue la página.", "The image could not be loaded right now. Switch photos and come back, or reload the page.")}</span> : <span className="spinner" />}</div>;
}



/** Zona más afectada que calcula el sistema (hoy solo para la orilla), en la fecha elegida. */
function focusAt(coast: Coast | null, cur: number): { p: number[]; label: string } | null {
  if (!coast?.series.length) return null;
  const s = atOrBefore(coast.series, cur, (x) => toTs(x.fecha));
  if (!s?.punto_max || s === coast.series[0] || !s.retroceso_max_m) return null;
  return { p: s.punto_max, label: L(`la orilla entró ${n1(s.retroceso_max_m)} m`, `the shoreline moved ${n1(s.retroceso_max_m)} m inland`) };
}

/** Flecha de norte y barra de escala fijas sobre un marco HTML que se acerca. */
function MapMarks({ extent, ks }: { extent: number[]; ks: number }) {
  const vis = widthM(extent) / ks, unit = niceUnit(vis * 0.22);
  return <>
    <div className="zm-north" aria-hidden><svg viewBox="-10 -14 20 30"><path d="M0 -12 L7 8 L0 3 L-7 8 Z" /><text y={15} textAnchor="middle">N</text></svg></div>
    <div className="zm-scale" aria-label={L(`Escala: la barra mide ${unitLabel(unit)}`, `Scale: the bar is ${unitLabel(unit)}`)}><i style={{ width: `${(unit / vis) * 100}%` }} /><span>{unitLabel(unit)}</span></div>
  </>;
}

function SatellitePanel({ obs, all, cur, focus }: { obs: Observation[]; all: Observation[]; cur: number; focus: { p: number[]; label: string } | null }) {
  const sat = obs.filter((o) => laneOf(o) === "satelite" && o.evidence.some((e) => e.content_type.startsWith("image/")));
  const o = atOrBefore(sat, cur, otime) ?? sat[0] ?? null;
  const src = useImage(o?.evidence.find((e) => e.content_type.startsWith("image/"))?.id);
  const z = useContext(ZoomCtx);
  const b = o?.image_bounds ?? null;
  const frame = useZoomGestures(b);
  const [cmp, setCmp] = useState(false);
  // Vista satelital (imagen de la fecha) o vista base (mapa actual), con etiquetas opcionales sobre la satelital.
  const [view, setView] = useState<"sat" | "base">("sat");
  const [labels, setLabels] = useState(false);
  const [px, setPx] = useState(600);
  if (!o) return <Panel title={L("Vista satelital", "Satellite view")}><Empty>{L("Esta área todavía no tiene imágenes de satélite guardadas.", "This area has no saved satellite images yet.")}</Empty></Panel>;
  const allSat = all.filter((x) => laneOf(x) === "satelite" && x.image_bounds && x.evidence.some((e) => e.content_type.startsWith("image/")));
  if (cmp) return <Panel title={L("Comparar dos fechas", "Compare two dates")}><DateCompare sat={allSat} all={all} cur={cur} onClose={() => setCmp(false)} /></Panel>;
  const base = sat[0];
  const t = b && z ? frameTransform(b, z.v, z.bbox) : null;
  const proj = (g: Geometry | null) => (g && g.type === "LineString" && b ? (g.coordinates as number[][]).map(([lon, lat]) => `${((lon - b[0]) / (b[2] - b[0])) * 100},${((b[3] - lat) / (b[3] - b[1])) * 100}`).join(" ") : null);
  const style = t ? { transform: `translate(${(0.5 - t.ks * t.uc) * 100}%, ${(0.5 - t.ks * t.vc) * 100}%) scale(${t.ks})` } : undefined;
  const fp = focus && t ? t.toFrame(focus.p[0], focus.p[1]) : null;
  const fIn = fp && fp[0] > 0.02 && fp[0] < 0.98 && fp[1] > 0.02 && fp[1] < 0.98;
  const isLine = o.variable === "linea_costa" || base?.variable === "linea_costa";
  return <Panel title={<>{L("Vista satelital", "Satellite view")}<InfoTip term="sentinel" /></>} meta={`${o.origin === "sentinel2" ? "Sentinel-2" : o.origin === "sentinel1" ? L("Sentinel-1 (radar)", "Sentinel-1 (radar)") : L("Imagen", "Image")} · ${dia(otime(o))}`} note={gapNote(otime(o), cur, "imagen")}>
    <div className="tl-view" role="group" aria-label={L("Qué se ve en el recuadro", "What the box shows")}>
      <button type="button" className="btn xs" aria-pressed={view === "sat"} onClick={() => setView("sat")}>{L("Vista satelital", "Satellite view")}</button>
      <button type="button" className="btn xs" aria-pressed={view === "base"} onClick={() => setView("base")}>{L("Vista base", "Base view")}</button>
      <button type="button" className="btn xs tl-view-lab" aria-pressed={labels && view === "sat"} disabled={view !== "sat"} title={view !== "sat" ? L("La vista base ya trae sus etiquetas", "The base view already has its labels") : undefined} onClick={() => setLabels(!labels)}>{L("Etiquetas", "Labels")}</button>
    </div>
    <div className="tl-sat"><div className={`tl-sat-in zm-frame${t && t.ks > 1 ? " zoomed" : ""}`} ref={(n) => { (frame as (n: HTMLDivElement | null) => void)(n); if (n && Math.abs(n.clientWidth - px) > 40) setPx(n.clientWidth); }}>
      <div className="zm-inner" style={style}>
        {src ? <img src={src} draggable={false} style={view === "base" ? { visibility: "hidden" } : undefined} alt={L(`Imagen satelital del ${dia(otime(o))}`, `Satellite image from ${dia(otime(o))}`)} /> : <Ph src={src} />}
        {src && b && t && view === "base" && <BaseTiles e={b} ks={t.ks} uc={t.uc} vc={t.vc} px={px} template={BASE_TILES} />}
        {src && b && t && view === "sat" && labels && <><BaseTiles e={b} ks={t.ks} uc={t.uc} vc={t.vc} px={px} template={ROAD_TILES} className="labels" />
          <BaseTiles e={b} ks={t.ks} uc={t.uc} vc={t.vc} px={px} template={LABEL_TILES} className="labels" /></>}
        {src && <svg viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden>
          {base && base !== o && proj(base.geometry) && <polyline className="l-base" points={proj(base.geometry)!} vectorEffect="non-scaling-stroke" />}
          {proj(o.geometry) && <polyline className="l-cur" points={proj(o.geometry)!} vectorEffect="non-scaling-stroke" />}
        </svg>}
      </div>
      {src && fp && fIn && <div className={`zm-focus${fp[0] > 0.55 ? " left" : ""}`} style={{ left: `${fp[0] * 100}%`, top: `${fp[1] * 100}%` }}><i /><span>{L("Zona más afectada", "Most affected zone")} · {focus!.label}</span></div>}
      {src && b && t && <MapMarks extent={b} ks={t.ks} />}
      {src && <ZoomControls />}
      {src && isLine && <div className="tl-legend"><span><i className="sw-cur" />{L("orilla en", "shoreline in")} {new Date(otime(o)).getUTCFullYear()}</span>{base && base !== o && <span><i className="sw-base" />{L("orilla en", "shoreline in")} {new Date(otime(base)).getUTCFullYear()}</span>}</div>}
    </div></div>
    {view === "base" && <p className="tl-view-note">{L("Mapa actual: muestra el lugar como está dibujado hoy, no como estaba en la fecha elegida.", "Current map: it shows the place as it is drawn today, not as it was on the chosen date.")} <span>{BASE_ATTRIB}</span></p>}
    {view === "sat" && labels && <p className="tl-view-note"><span>{LABEL_ATTRIB}</span></p>}
    {allSat.length > 1 && <div className="tl-sat-tools"><button className="btn xs" onClick={() => setCmp(true)}>⇆ {L("Comparar dos fechas con deslizador", "Compare two dates with a slider")}</button></div>}
  </Panel>;
}

const imgOf = (o: Observation) => o.evidence.find((e) => e.content_type.startsWith("image/"));
const dayKey = (t: number) => new Date(t).toLocaleDateString("en-CA");

function Thumb({ o, on, onClick }: { o: Observation; on: boolean; onClick: () => void }) {
  const src = useImage(imgOf(o)?.id, true);
  const [bad, setBad] = useState(false);
  return <button type="button" className={`tl-thumb${on ? " on" : ""}`} onClick={onClick} aria-pressed={on}
    aria-label={L(`Foto de las ${new Date(otime(o)).toLocaleTimeString(LOC, { hour: "2-digit", minute: "2-digit" })}`, `Photo at ${new Date(otime(o)).toLocaleTimeString(LOC, { hour: "2-digit", minute: "2-digit" })}`)}>
    {src && !bad ? <img src={src} alt="" onError={() => setBad(true)} /> : <span className={bad ? "tl-thumb-bad" : undefined}>{bad ? "?" : ""}</span>}
  </button>;
}

function FieldPanel({ obs, cur }: { obs: Observation[]; cur: number }) {
  const caps = useMemo(() => obs.filter((o) => laneOf(o) === "campo" && imgOf(o)).sort((x, y) => otime(x) - otime(y)), [obs]);
  const anchor = atOrBefore(caps, cur, otime) ?? nearest(caps, cur, otime);
  // Todas las fotos del área: la fecha de la línea de tiempo elige la de partida; luego se recorren libremente.
  const [pick, setPick] = useState<string | null>(null);
  useEffect(() => setPick(null), [anchor?.id]);
  const o = caps.find((x) => x.id === pick) ?? anchor;
  const ev = o ? imgOf(o) : undefined;
  const src = useImage(ev?.id);
  const [bad, setBad] = useState<string | null>(null);
  const { standalone } = useContext(TimelineEnvCtx);
  const people = useContext(AuthorsCtx);
  const strip = useRef<HTMLDivElement>(null);
  const drag = useRef<{ x: number; id: number } | null>(null);
  const [dx, setDx] = useState(0);
  const i = o ? caps.indexOf(o) : -1;
  useEffect(() => {
    (strip.current?.querySelector(".tl-thumb.on") as HTMLElement | null)?.scrollIntoView({ block: "nearest", inline: "center", behavior: "smooth" });
  }, [i]);
  if (!o || !ev) return <Panel title={L("Fotos de campo", "Field photos")}><Empty>{L("Todavía no hay fotos tomadas en el sitio.", "No photos have been taken on site yet.")} {!standalone && <a href="/captura" className="btn sm">{L("Tomar una foto", "Take a photo")}</a>}</Empty></Panel>;
  const go = (k: number) => { const n = i + k; if (n >= 0 && n < caps.length) setPick(caps[n].id); };
  const down = (e: PointerEvent<HTMLDivElement>) => {
    if ((e.target as HTMLElement).closest("button")) return;   // los botones de flecha hacen su propio clic
    drag.current = { x: e.clientX, id: e.pointerId }; e.currentTarget.setPointerCapture(e.pointerId);
  };
  const move = (e: PointerEvent<HTMLDivElement>) => { if (drag.current) setDx(e.clientX - drag.current.x); };
  const up = (e: PointerEvent<HTMLDivElement>) => {
    if (!drag.current) return;
    const d = e.clientX - drag.current.x;
    drag.current = null; setDx(0);
    if (Math.abs(d) > 50) go(d < 0 ? 1 : -1);
  };
  const key = (e: KeyboardEvent<HTMLDivElement>) => {
    if (e.key === "ArrowLeft") { e.preventDefault(); go(-1); }
    if (e.key === "ArrowRight") { e.preventDefault(); go(1); }
    if (e.key === "Home") { e.preventDefault(); setPick(caps[0].id); }
    if (e.key === "End") { e.preventDefault(); setPick(caps[caps.length - 1].id); }
  };
  const when = new Date(otime(o));
  const p = o.geometry?.type === "Point" ? (o.geometry.coordinates as number[]) : null;
  return <Panel title={L("Fotos de campo", "Field photos")} meta={L(`${caps.length} en total`, `${caps.length} in total`)} note={gapNote(otime(o), cur, "foto")}>
    <div className="tl-photo">
      <div className="ph-date">
        <span className="ph-day">{when.toLocaleDateString(LOC, { weekday: "long", day: "numeric", month: "long", year: "numeric" })}</span>
        <span className="ph-time">{when.toLocaleTimeString(LOC, { hour: "2-digit", minute: "2-digit" })}</span>
      </div>
      <div className="ph-stage" tabIndex={0} role="group" aria-roledescription={L("carrusel", "carousel")}
        aria-label={L(`Foto ${i + 1} de ${caps.length}. Arrastre o use las flechas para cambiar.`, `Photo ${i + 1} of ${caps.length}. Drag or use the arrows to change.`)}
        onPointerDown={down} onPointerMove={move} onPointerUp={up} onPointerCancel={() => { drag.current = null; setDx(0); }} onKeyDown={key}>
        <div className="ph-img" style={dx ? { transform: `translateX(${dx}px)`, transition: "none" } : undefined}>
          {src && bad !== src ? <img src={src} alt={o.notes || L("Foto de campo", "Field photo")} draggable={false} onError={() => setBad(src)} />
            : src ? <div className="tl-ph"><span className="tl-noimg">{L(`Este navegador no puede mostrar esta foto (${ev.content_type}). El original está guardado intacto y se puede descargar.`, `This browser cannot show this photo (${ev.content_type}). The original is stored intact and can be downloaded.`)}</span></div>
            : <Ph src={src} />}
        </div>
        {src && bad !== src && <button type="button" className="ph-full" onClick={() => window.open(src, "_blank", "noopener")} aria-label={L("Ver la foto completa en otra pestaña", "View the full photo in another tab")}><Maximize2 size={16} /> {L("Ver completa", "View full size")}</button>}
        <span className="ph-count">{L(`Foto ${i + 1} de ${caps.length}`, `Photo ${i + 1} of ${caps.length}`)}</span>
        <button type="button" className="ph-nav prev" onClick={() => go(-1)} disabled={i <= 0} aria-label={L("Foto anterior", "Previous photo")}><ChevronLeft size={26} /></button>
        <button type="button" className="ph-nav next" onClick={() => go(1)} disabled={i >= caps.length - 1} aria-label={L("Foto siguiente", "Next photo")}><ChevronRight size={26} /></button>
      </div>
      {caps.length > 1 && <div className="tl-thumbs ph-strip" ref={strip} role="group" aria-label={L(`Las ${caps.length} fotos del área`, `All ${caps.length} photos of the area`)}>
        <div>{caps.map((x, k) => <span key={x.id} className="ph-tw">
          {(k === 0 || dayKey(otime(x)) !== dayKey(otime(caps[k - 1]))) && <small>{new Date(otime(x)).toLocaleDateString(LOC, { day: "numeric", month: "short", year: "2-digit" })}</small>}
          <Thumb o={x} on={x === o} onClick={() => setPick(x.id)} />
        </span>)}</div>
      </div>}
      <dl>
        <dt>{L("Quién la tomó", "Taken by")}</dt><dd>{(() => {
          const au = people?.autor_por_foto?.[o.id] ? people.personas?.find((x) => x.id === people.autor_por_foto![o.id]) : undefined;
          const rel = relationLabel(o.author_relation ?? "");
          if (!au) return <>{L("Una persona que se declara", "A person who declares")} {rel}</>;
          return <>{au.nombre} · {rel}{au.telefono && <> · <a href={`tel:${au.telefono}`}>{au.telefono}</a></>}{au.correo && <> · <a href={`mailto:${au.correo}`}>{au.correo}</a></>}{au.acepta_contacto === false && <small className="muted"> · {L("no autorizó contacto de terceros", "did not allow third-party contact")}</small>}</>;
        })()}</dd>
        {o.notes && <><dt>{L("Nota", "Note")}</dt><dd>{o.notes}</dd></>}
        {p && <><dt>{L("Ubicación declarada", "Declared location")}</dt><dd className="mono">{p[1].toFixed(5)}, {p[0].toFixed(5)}{o.gps_accuracy_m != null && ` · ±${Math.round(o.gps_accuracy_m)} m`}</dd></>}
        <dt>{L("Huella de la foto", "Photo fingerprint")}</dt><dd className="mono">{ev.sha256.slice(0, 8)}…{ev.sha256.slice(-6)} {ev.hash_match === true && <span className="badge badge-ok">✓ {L("coincide", "matches")}</span>}{ev.hash_match === false && <span className="badge badge-src-error">✗ {L("no coincide", "does not match")}</span>}</dd>
      </dl>
    </div>
  </Panel>;
}

/* ------------------------------------------------------------------ vista gráfica en vectores */

function VectorPanel({ kind, obs, cur, coast, a, ext }: { kind: Kind; obs: Observation[]; cur: number; coast: Coast | null; a: Area; ext: number[] }) {
  const title = L("Vista gráfica", "Graphic view");
  if (kind === "costa") return <Panel title={title} meta={L("esquema a escala", "to-scale diagram")}><CoastVector obs={obs} cur={cur} coast={coast} a={a} ext={ext} /></Panel>;
  if (kind === "agro") return <Panel title={title} meta={a.domain === "agricultura" ? L("verdor del cultivo", "crop greenness") : L("verdor del área", "area greenness")}><AgroVector obs={obs} cur={cur} a={a} ext={ext} /></Panel>;
  if (kind === "agua") return <Panel title={title} meta={L("1 cuadro = 1 % del área", "1 square = 1 % of the area")}><FractionVector obs={obs} cur={cur} a={a} variable="agua_ha" /></Panel>;
  if (kind === "radar") return <Panel title={title} meta={L("1 cuadro = 1 % del área", "1 square = 1 % of the area")}><FractionVector obs={obs} cur={cur} a={a} variable="agua_radar_ha" /></Panel>;
  if (kind === "quemado") return <Panel title={title} meta={L("1 cuadro = 1 % del área", "1 square = 1 % of the area")}><FractionVector obs={obs} cur={cur} a={a} variable="area_quemada_ha" /></Panel>;
  if (kind === "suelo") return <Panel title={title} meta={L("1 cuadro = 1 % del área", "1 square = 1 % of the area")}><FractionVector obs={obs} cur={cur} a={a} variable="suelo_desnudo_pct" /></Panel>;
  if (kind === "infra") return <Panel title={title} meta={L("perfil del terraplén", "embankment profile")}><InfraVector obs={obs} cur={cur} /></Panel>;
  if (kind === "urbano") return <Panel title={title} meta={L("1 cuadro = 1 ha", "1 square = 1 ha")}><UrbanVector obs={obs} cur={cur} a={a} /></Panel>;
  return <Panel title={title}><Empty>{L("No hay una vista gráfica para este tipo de dato todavía.", "There is no graphic view for this kind of data yet.")}</Empty></Panel>;
}

/** Proyección local en metros (equirectangular) dentro del rectángulo del área. */
function localProj(bbox: number[], W: number, H: number) {
  const [x0, y0, x1, y1] = bbox;
  const kx = Math.cos(((y0 + y1) / 2) * Math.PI / 180) * 111320, ky = 110540;
  const wm = (x1 - x0) * kx, hm = (y1 - y0) * ky;
  const s = Math.min(W / wm, H / hm);
  const ox = (W - wm * s) / 2, oy = (H - hm * s) / 2;
  return { p: ([lon, lat]: number[]) => [ox + (lon - x0) * kx * s, oy + (y1 - lat) * ky * s] as [number, number], s, box: [ox, oy, ox + wm * s, oy + hm * s] };
}

/** Transformación SVG de un recuadro `box` según el acercamiento compartido, y la misma función para puntos sueltos. */
function useSvgZoom(bbox: number[], box: number[]) {
  const z = useContext(ZoomCtx);
  const t = z ? frameTransform(bbox, z.v, z.bbox) : null;
  const ks = t?.ks ?? 1;
  const [bx0, by0, bx1, by1] = box, bw = bx1 - bx0, bh = by1 - by0;
  const tx = t ? bx0 + bw * (0.5 - ks * t.uc) - ks * bx0 : 0, ty = t ? by0 + bh * (0.5 - ks * t.vc) - ks * by0 : 0;
  return { ks, transform: `translate(${tx} ${ty}) scale(${ks})`, at: (q: number[]) => [tx + ks * q[0], ty + ks * q[1]] as [number, number] };
}

function CoastVector({ obs, cur, coast, a, ext }: { obs: Observation[]; cur: number; coast: Coast | null; a: Area; ext: number[] }) {
  const lines = obs.filter((o) => o.variable === "linea_costa" && o.geometry?.type === "LineString" && o.valid);
  const W = 600, H = heightFor(ext, W);
  const pr = localProj(ext, W, H);
  const zm = useSvgZoom(ext, pr.box);
  const frame = useZoomGestures(ext);
  if (lines.length === 0) return <Empty>{L("Sin líneas de costa registradas.", "No recorded shorelines.")}</Empty>;
  const base = lines[0], o = atOrBefore(lines, cur, otime) ?? base;
  const pb = (base.geometry!.coordinates as number[][]).map(pr.p);
  let pc = (o.geometry!.coordinates as number[][]).map(pr.p);
  const d2 = (u: number[], v: number[]) => (u[0] - v[0]) ** 2 + (u[1] - v[1]) ** 2;
  if (d2(pc[0], pb[0]) > d2(pc[pc.length - 1], pb[0])) pc = [...pc].reverse();
  // Esquinas del recuadro del lado del mar (según el modelo de elevación).
  const [bx0, by0, bx1, by1] = pr.box;
  const corners = [[bx0, by0], [bx1, by0], [bx1, by1], [bx0, by1]];
  const side = coast?.lado_mar;
  const chord = [pb[pb.length - 1][0] - pb[0][0], pb[pb.length - 1][1] - pb[0][1]];
  // En pantalla el eje y apunta hacia abajo: «izquierda» geográfica equivale a cruz < 0.
  const isSea = (c: number[]) => { const cr = chord[0] * (c[1] - pb[0][1]) - chord[1] * (c[0] - pb[0][0]); return side === "izquierda" ? cr < 0 : cr > 0; };
  const seaCorners = side ? corners.filter(isSea) : [];
  const mid = [(pc[0][0] + pc[pc.length - 1][0]) / 2, (pc[0][1] + pc[pc.length - 1][1]) / 2];
  const ang = (c: number[]) => Math.atan2(c[1] - mid[1], c[0] - mid[0]);
  const endA = ang(pc[pc.length - 1]);
  const ordered = [...seaCorners].sort((u, v) => ((ang(u) - endA + 4 * Math.PI) % (2 * Math.PI)) - ((ang(v) - endA + 4 * Math.PI) % (2 * Math.PI)));
  const seaPts = [...pc, ...ordered];
  const between = [...pb, ...[...pc].reverse()];
  const s = coast?.series.find((x) => x.observacion_id === o.id);
  const ha = s?.area_neta_ha ?? null;
  // Barra de escala redonda.
  const unit = niceUnit((W * 0.22) / (pr.s * zm.ks)), sc = pr.s * zm.ks;
  const pts = (p: number[][]) => p.map((q) => q.join(",")).join(" ");
  const pm = s?.punto_max && o !== base ? s.punto_max : null;
  const pmXY = pm ? zm.at(pr.p(pm)) : null;
  const pmIn = pmXY && pmXY[0] > bx0 + 4 && pmXY[0] < bx1 - 4 && pmXY[1] > by0 + 4 && pmXY[1] < by1 - 4;
  // Recuadro ampliado (unos 500 m) alrededor del punto más afectado, para que el cambio se vea.
  const roomy = H >= 260;  // en franjas muy delgadas el recuadro ampliado taparía el dibujo
  const inset = pm && roomy ? (() => {
    const d = 0.0024, ib = [pm[0] - d, pm[1] - d, pm[0] + d, pm[1] + d], IW = Math.min(210, Math.round(H * 0.62));
    const ip = localProj(ib, IW, IW);
    const cb = (base.geometry!.coordinates as number[][]).map(ip.p), cc = (o.geometry!.coordinates as number[][]).map(ip.p);
    const ccOriented = d2(cc[0], cb[0]) > d2(cc[cc.length - 1], cb[0]) ? [...cc].reverse() : cc;
    const sea = seaCorners.length ? (() => {
      const crn = [[0, 0], [IW, 0], [IW, IW], [0, IW]];
      const ch = [cb[cb.length - 1][0] - cb[0][0], cb[cb.length - 1][1] - cb[0][1]];
      const isS = (c: number[]) => { const cr = ch[0] * (c[1] - cb[0][1]) - ch[1] * (c[0] - cb[0][0]); return side === "izquierda" ? cr < 0 : cr > 0; };
      const sc = crn.filter(isS); const md = [IW / 2, IW / 2];
      const ea = Math.atan2(ccOriented[ccOriented.length - 1][1] - md[1], ccOriented[ccOriented.length - 1][0] - md[0]);
      const an = (c: number[]) => ((Math.atan2(c[1] - md[1], c[0] - md[0]) - ea + 4 * Math.PI) % (2 * Math.PI));
      return [...ccOriented, ...sc.sort((u, v) => an(u) - an(v))];
    })() : null;
    const bar = 100 * ip.s;
    return <g transform={`translate(${W - IW - 12} ${H - IW - 12})`} className="v-inset">
      <clipPath id="inset-clip"><rect width={IW} height={IW} rx={8} /></clipPath>
      <g clipPath="url(#inset-clip)">
        <rect width={IW} height={IW} className="v-land" />
        {sea && <polygon points={pts(sea)} className="v-sea" />}
        <polygon points={pts([...cb, ...[...ccOriented].reverse()])} className={ha != null && ha < 0 ? "v-gain" : "v-loss"} />
        <polyline points={pts(cb)} className="v-base" /><polyline points={pts(ccOriented)} className="v-cur" />
      </g>
      <rect width={IW} height={IW} rx={8} className="v-inset-frame" />
      <text x={10} y={20} className="v-label">{L("Zona más afectada", "Most affected zone")}</text>
      <text x={10} y={38} className="v-label strong">{L(`la orilla entró ${n1(s!.retroceso_max_m ?? 0)} m`, `the shoreline moved ${n1(s!.retroceso_max_m ?? 0)} m inland`)}</text>
      <g transform={`translate(10 ${IW - 14})`} className="v-scale"><line x1={0} x2={bar} y1={0} y2={0} /><text x={bar / 2} y={-6} textAnchor="middle">100 m</text></g>
    </g>;
  })() : null;
  return <figure className="vec zm-fig">
    <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={L("Esquema de la orilla en la fecha elegida frente a la línea base", "Diagram of the shoreline at the chosen date against the baseline")}>
      <clipPath id="coast-clip"><rect x={bx0} y={by0} width={bx1 - bx0} height={by1 - by0} /></clipPath>
      <g clipPath="url(#coast-clip)"><g transform={zm.transform} className="zm-g">
        <rect x={bx0 - W} y={by0 - H} width={bx1 - bx0 + 2 * W} height={by1 - by0 + 2 * H} className="v-land" />
        {seaCorners.length > 0 && <polygon points={pts(seaPts)} className="v-sea" />}
        <polygon points={pts(between)} className={ha != null && ha < 0 ? "v-gain" : "v-loss"} />
        <polyline points={pts(pb)} className="v-base" />
        <polyline points={pts(pc)} className="v-cur" />
      </g></g>
      {pmXY && pmIn && <g className="v-focus"><circle cx={pmXY[0]} cy={pmXY[1]} r={14} />{roomy && <line x1={pmXY[0] + 10} y1={pmXY[1] + 10} x2={W - Math.min(210, Math.round(H * 0.62)) - 12} y2={H - Math.min(210, Math.round(H * 0.62)) - 12} />}</g>}
      {seaCorners.length > 0 && <text x={seaCorners[0][0] + (seaCorners[0][0] < W / 2 ? 130 : -18)} y={seaCorners[0][1] + (seaCorners[0][1] < H / 2 ? 30 : -18)} className="v-label sea" textAnchor={seaCorners[0][0] < W / 2 ? "start" : "end"}>{/litoral|costa|playa/i.test(a.name) ? L("Mar Caribe", "Caribbean Sea") : L("Agua", "Water")}</text>}
      {(() => {
        // La etiqueta de tierra va en una esquina del lado de tierra (la contraria al mar), lejos de los botones.
        const land = side ? corners.filter((c) => !isSea(c)) : [[bx1, by0]];
        const c = land.find((q) => q[0] > W / 2) ?? land[0];
        if (!c) return null;
        const right = c[0] > W / 2, top = c[1] < H / 2;
        return <text x={c[0] + (right ? -44 : 16)} y={c[1] + (top ? 30 : -34)} className="v-label land" textAnchor={right ? "end" : "start"}>{L("Tierra firme", "Mainland")}</text>;
      })()}
      <g transform={`translate(${bx1 - 28} ${by0 + 22})`} className="v-north"><path d="M0 -12 L7 8 L0 3 L-7 8 Z" /><text y={24} textAnchor="middle">N</text></g>
      {inset}
      <g transform={`translate(${bx0 + 16} ${by1 - 18})`} className="v-scale"><line x1={0} x2={unit * sc} y1={0} y2={0} /><line x1={0} x2={0} y1={-5} y2={5} /><line x1={unit * sc} x2={unit * sc} y1={-5} y2={5} /><text x={(unit * sc) / 2} y={-8} textAnchor="middle">{unitLabel(unit)}</text></g>
      <rect ref={frame as (n: SVGRectElement | null) => void} x={bx0} y={by0} width={bx1 - bx0} height={by1 - by0} className={`zm-hit${zm.ks > 1 ? " zoomed" : ""}`} />
    </svg>
    <ZoomControls />
    <figcaption>
      <span><i className="sw-base" />{L("Orilla en", "Shoreline in")} {new Date(otime(base)).getUTCFullYear()} {L("(inicio)", "(start)")}</span>
      <span><i className="sw-cur" />{L("Orilla en", "Shoreline on")} {dia(otime(o))}</span>
      {ha != null && Math.abs(ha) >= 0.05 && o !== base && <span><i className={ha < 0 ? "sw-gain" : "sw-loss"} />{ha >= 0 ? L(`Tierra que se llevó el mar: ≈ ${n1(ha)} ha`, `Land taken by the sea: ≈ ${n1(ha)} ha`) : L(`Tierra ganada al mar: ≈ ${n1(-ha)} ha`, `Land gained from the sea: ≈ ${n1(-ha)} ha`)}</span>}
    </figcaption>
  </figure>;
}

function ndviColor(v: number) {
  // De suelo (pardo) a vegetación vigorosa (verde intenso), con paradas fijas para que se lea igual siempre.
  const stops: [number, [number, number, number]][] = [[0.2, [161, 120, 72]], [0.45, [201, 180, 88]], [0.65, [122, 178, 76]], [0.85, [34, 139, 64]]];
  const c = v <= stops[0][0] ? stops[0][1] : v >= stops[3][0] ? stops[3][1] : (() => {
    for (let i = 1; i < stops.length; i++) if (v <= stops[i][0]) { const [a0, ca] = stops[i - 1], [a1, cb] = stops[i]; const k = (v - a0) / (a1 - a0); return ca.map((x, j) => Math.round(x + (cb[j] - x) * k)) as [number, number, number]; }
    return stops[3][1];
  })();
  return `rgb(${c.join(",")})`;
}

function AgroVector({ obs, cur, a, ext }: { obs: Observation[]; cur: number; a: Area; ext: number[] }) {
  const s = obs.filter((o) => o.variable === "ndvi_medio" && o.valid && o.value != null);
  const o = atOrBefore(s, cur, otime);
  const W = 600, H = heightFor(ext, W) + 70, pr = localProj(ext, W, H - 70);
  const zm = useSvgZoom(ext, pr.box);
  const frame = useZoomGestures(ext);
  if (!o) return <Empty>{L("Sin mediciones de verdor antes de esta fecha.", "No greenness measurements before this date.")}</Empty>;
  const ring = (a.geometry.coordinates as number[][][])[0].map(pr.p);
  const v = o.value!;
  const rows: JSX.Element[] = [];
  const [bx0, by0, bx1, by1] = pr.box;
  for (let y = by0 + 8; y < by1; y += 14) rows.push(<line key={y} x1={bx0} x2={bx1} y1={y} y2={y} />);
  const gx = (k: number) => 40 + ((k - 0.2) / 0.7) * (W - 80);
  const unit = niceUnit((W * 0.22) / (pr.s * zm.ks)), sc = pr.s * zm.ks;
  return <figure className="vec zm-fig">
    <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={`${L("Bloque coloreado según su verdor", "Block colored by its greenness")}: ${fmtNum(v, 2)}`}>
      <defs><clipPath id="agro-clip"><polygon points={ring.map((q) => q.join(",")).join(" ")} /></clipPath>
        <linearGradient id="agro-scale">{[0.2, 0.45, 0.65, 0.85].map((k, i) => <stop key={k} offset={`${(i / 3) * 100}%`} stopColor={ndviColor(k)} />)}</linearGradient></defs>
      <rect x={0} y={0} width={W} height={H - 70} className="v-land" />
      <clipPath id="agro-box"><rect x={0} y={0} width={W} height={H - 70} /></clipPath>
      <g clipPath="url(#agro-box)"><g transform={zm.transform} className="zm-g">
        <g clipPath="url(#agro-clip)"><rect x={bx0} y={by0} width={bx1 - bx0} height={by1 - by0} fill={ndviColor(v)} />{a.domain === "agricultura" && <g className="v-rows">{rows}</g>}</g>
        <polygon points={ring.map((q) => q.join(",")).join(" ")} className="v-outline" />
      </g></g>
      <g transform={`translate(${W - 28} 22)`} className="v-north"><path d="M0 -12 L7 8 L0 3 L-7 8 Z" /><text y={24} textAnchor="middle">N</text></g>
      <g transform={`translate(16 ${H - 88})`} className="v-scale"><line x1={0} x2={unit * sc} y1={0} y2={0} /><line x1={0} x2={0} y1={-5} y2={5} /><line x1={unit * sc} x2={unit * sc} y1={-5} y2={5} /><text x={(unit * sc) / 2} y={-8} textAnchor="middle">{unitLabel(unit)}</text></g>
      <rect ref={frame as (n: SVGRectElement | null) => void} x={0} y={0} width={W} height={H - 70} className={`zm-hit${zm.ks > 1 ? " zoomed" : ""}`} />
      <g transform={`translate(0 ${H - 52})`}>
        <rect x={40} y={10} width={W - 80} height={12} rx={6} fill="url(#agro-scale)" />
        <text x={40} y={42} className="v-label">{L("Suelo, agua o planta débil", "Soil, water or weak plants")}</text><text x={W - 40} y={42} textAnchor="end" className="v-label">{L("Vegetación vigorosa", "Vigorous vegetation")}</text>
        <g transform={`translate(${gx(Math.max(0.2, Math.min(0.9, v)))} 16)`} className="v-marker"><circle r={9} /><text y={-14} textAnchor="middle">{fmtNum(v, 2)}</text></g>
      </g>
    </svg>
    <ZoomControls />
    <figcaption><span>{L("Escena del", "Scene from")} {dia(otime(o))} · {o.cloud_cover_pct ? L(`${Math.round(o.cloud_cover_pct)} % del área con nubes (no se cuentan)`, `${Math.round(o.cloud_cover_pct)} % of the area under clouds (not counted)`) : L("área sin nubes", "cloud-free area")}</span></figcaption>
  </figure>;
}

function InfraVector({ obs, cur }: { obs: Observation[]; cur: number }) {
  const d = obs.filter((o) => o.variable === "desplazamiento_vertical_mm" && o.valid && o.value != null);
  const insp = obs.filter((o) => o.variable === "condicion_inspeccion" && o.value != null);
  const o = atOrBefore(d, cur, otime), i = atOrBefore(insp, cur, otime);
  if (!o && !i) return <Empty>{L("Sin mediciones antes de esta fecha.", "No measurements before this date.")}</Empty>;
  const mm = o?.value ?? 0, EX = 400; // exageración vertical
  const drop = Math.min(80, Math.abs(mm) * EX / 100);
  const W = 600, H = 400;
  const cond = i?.value ?? null;
  const condTxt = cond == null ? L("sin inspección", "no inspection") : (lang === "en" ? ["", "very good", "good", "fair", "poor", "critical"] : ["", "muy buena", "buena", "regular", "deficiente", "crítica"])[Math.round(cond)] ?? String(cond);
  return <figure className="vec">
    <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={L("Perfil del terraplén de acceso con el asentamiento exagerado", "Profile of the access embankment with exaggerated settlement")}>
      <rect x={0} y={0} width={W} height={H} className="v-sky" />
      <rect x={0} y={300} width={W} height={100} className="v-land" />
      <rect x={330} y={260} width={W - 330} height={140} className="v-sea" />
      <text x={W - 20} y={385} textAnchor="end" className="v-label sea">{L("Río Magdalena", "Magdalena River")}</text>
      <polygon points={`40,300 120,${170 + drop} 330,${170 + drop * 0.6} 330,300`} className="v-fill" />
      <line x1={110} x2={330} y1={170} y2={170} className="v-base" />
      <line x1={120} x2={330} y1={170 + drop} y2={170 + drop * 0.6} className="v-cur" />
      <rect x={330} y={160} width={W - 330} height={12} className="v-deck" />
      {[400, 480].map((x) => <rect key={x} x={x} y={172} width={14} height={110} className="v-deck" />)}
      <g className="v-dim"><line x1={90} x2={90} y1={170} y2={170 + drop} /><text x={84} y={170 + drop / 2 + 4} textAnchor="end">{fmtNum(mm, 3)} mm</text></g>
      <text x={40} y={40} className="v-label">{L("Terraplén de acceso · altura de 2018 (línea punteada)", "Access embankment · 2018 height (dashed line)")}</text>
      <text x={40} y={60} className="v-label muted">{L(`El hundimiento se dibuja ${EX} veces más grande para que se vea`, `The settlement is drawn ${EX} times larger so it can be seen`)}</text>
    </svg>
    <figcaption><span>{L("Última inspección", "Latest inspection")}: <b>{condTxt}</b>{i && ` (${dia(otime(i))})`}</span></figcaption>
  </figure>;
}

/** Cuadrícula de 100 cuadros: cada uno es el 1 % del área. Sirve para agua y para suelo desnudo. */
type FracVar = "agua_ha" | "agua_radar_ha" | "suelo_desnudo_pct" | "area_quemada_ha";
const FRAC: Record<FracVar, { cls: string; sw: string; es: string; en: string; what: [string, string] }> = {
  agua_ha: { cls: "v-water", sw: "sw-water", es: "cubiertas de agua", en: "covered by water", what: ["agua", "water"] },
  agua_radar_ha: { cls: "v-water", sw: "sw-water", es: "con agua según el radar", en: "with water according to radar", what: ["agua (radar)", "water (radar)"] },
  suelo_desnudo_pct: { cls: "v-bare", sw: "sw-bare", es: "sin vegetación", en: "without vegetation", what: ["suelo desnudo", "bare soil"] },
  area_quemada_ha: { cls: "v-burn", sw: "sw-burn", es: "quemadas desde la imagen anterior", en: "burned since the previous image", what: ["área quemada", "burned area"] },
};
function FractionVector({ obs, cur, a, variable }: { obs: Observation[]; cur: number; a: Area; variable: FracVar }) {
  const s = obs.filter((o) => o.variable === variable && o.valid && o.value != null);
  const o = atOrBefore(s, cur, otime);
  if (!o) return <Empty>{L("Sin mediciones antes de esta fecha.", "No measurements before this date.")}</Empty>;
  const total = polyAreaHa(a.geometry);
  const isHa = variable !== "suelo_desnudo_pct";
  const pct = isHa ? (100 * o.value!) / Math.max(total, 0.01) : o.value!;
  const basePct = variable === "area_quemada_ha" ? 0 : isHa ? (100 * s[0].value!) / Math.max(total, 0.01) : s[0].value!;
  const f = FRAC[variable];
  const on = Math.max(0, Math.min(100, pct > 0 && pct < 1 ? 1 : Math.round(pct))), was = Math.max(0, Math.min(100, Math.round(basePct)));
  const cls = f.cls;
  const cell = 34, gap = 4;
  return <figure className="vec">
    <svg viewBox={`0 0 ${10 * (cell + gap) + 16} ${10 * (cell + gap) + 16}`} role="img" aria-label={L(`${on} de cada 100 partes del área: ${f.what[0]}`, `${on} of every 100 parts of the area: ${f.what[1]}`)}>
      {Array.from({ length: 100 }, (_, k) => {
        const lit = k < on, gone = !lit && k < was;
        return <rect key={k} x={8 + (k % 10) * (cell + gap)} y={8 + Math.floor(k / 10) * (cell + gap)} width={cell} height={cell} rx={4}
          className={lit ? cls : gone ? "v-was" : "v-rest"} />;
      })}
    </svg>
    <figcaption>
      <span><i className={f.sw} />{L(`${on} de cada 100 partes ${f.es}`, `${on} of every 100 parts ${f.en}`)}{pct > 0 && pct < 1 && L(" (menos de una)", " (less than one)")}</span>
      {was > on && <span><i className="sw-was" />{L(`${was - on} partes que lo estaban en ${new Date(otime(s[0])).getUTCFullYear()}`, `${was - on} parts that were in ${new Date(otime(s[0])).getUTCFullYear()}`)}</span>}
      <span>{L("Escena del", "Scene from")} {dia(otime(o))}</span>
    </figcaption>
  </figure>;
}

/** Superficie aproximada de un polígono en hectáreas (proyección local; suficiente para un esquema). */
function polyAreaHa(g: Geometry): number {
  if (g.type !== "Polygon") return 0;
  const r = (g.coordinates as number[][][])[0];
  const lat0 = r.reduce((s, p) => s + p[1], 0) / r.length;
  const kx = Math.cos(lat0 * Math.PI / 180) * 111320, ky = 110540;
  let s = 0;
  for (let i = 0; i < r.length - 1; i++) s += r[i][0] * kx * r[i + 1][1] * ky - r[i + 1][0] * kx * r[i][1] * ky;
  return Math.abs(s) / 2 / 1e4;
}

function UrbanVector({ obs, cur, a }: { obs: Observation[]; cur: number; a: Area }) {
  const s = obs.filter((o) => o.variable === "superficie_edificada_ha" && o.valid && o.value != null);
  const o = atOrBefore(s, cur, otime);
  if (!o) return <Empty>{L("Sin mediciones antes de esta fecha.", "No measurements before this date.")}</Empty>;
  const total = Math.max(1, Math.round(polyAreaHa(a.geometry)));
  const built = Math.round(o.value!);
  const flood = atOrBefore(obs.filter((x) => x.variable === "zona_afectada"), cur, otime);
  const cols = 14, cell = 30, gap = 4;
  return <figure className="vec">
    <svg viewBox={`0 0 600 ${Math.ceil(total / cols) * (cell + gap) + 20}`} role="img" aria-label={L(`${built} de ${total} hectáreas construidas`, `${built} of ${total} hectares built up`)}>
      {Array.from({ length: total }, (_, k) => <rect key={k} x={20 + (k % cols) * (cell + gap)} y={10 + Math.floor(k / cols) * (cell + gap)} width={cell} height={cell} rx={4}
        className={k < built ? "v-built" : "v-green"} />)}
    </svg>
    <figcaption><span><i className="sw-built" />{built} {L("ha construidas", "ha built up")}</span><span><i className="sw-green" />{total - built} {L("ha sin construir", "ha not built")}</span>{flood && <span>{L("Último anegamiento registrado", "Latest recorded flooding")}: {dia(otime(flood))}</span>}</figcaption>
  </figure>;
}

/* ------------------------------------------------------------------ cifras y titulares */

/* ------------------------------------------------------------------ datos del área: antes (primeros años con datos) y ahora */

type Meta = { mode: "disp" | "level"; label: [string, string]; unit: string; dec: number; bad: "up" | "down" | "both"; eps: number };
const META: Partial<Record<Kind, Meta>> = {
  costa: { mode: "disp", label: ["retroceso de la orilla", "shoreline retreat"], unit: " m", dec: 1, bad: "up", eps: 2 },
  infra: { mode: "disp", label: ["hundimiento del terraplén", "embankment settlement"], unit: " mm", dec: 1, bad: "up", eps: 2 },
  agro: { mode: "level", label: ["verdor (NDVI)", "greenness (NDVI)"], unit: "", dec: 2, bad: "down", eps: 0.02 },
  agua: { mode: "level", label: ["superficie con agua", "water surface"], unit: " ha", dec: 1, bad: "both", eps: 0.1 },
  radar: { mode: "level", label: ["agua según el radar", "water according to radar"], unit: " ha", dec: 1, bad: "both", eps: 0.1 },
  suelo: { mode: "level", label: ["suelo desnudo", "bare soil"], unit: " %", dec: 1, bad: "up", eps: 1 },
  quemado: { mode: "level", label: ["área quemada entre imágenes", "burned area between images"], unit: " ha", dec: 1, bad: "up", eps: 0.1 },
  urbano: { mode: "level", label: ["superficie construida", "built-up area"], unit: " ha", dec: 1, bad: "up", eps: 0.5 },
};

type Sev = "normal" | "mejor" | "atencion" | "grave";
interface Compare { m: Meta; years: string; normal: number; lo: number; hi: number; now: number; nowT: number; inRef: boolean; sev: Sev; verdict: string; sentence: string }

/** «Antes» es lo que se midió en el mismo sitio en sus primeros años con datos (hasta dos). No se afirma que fuera un estado sano. */
function compareAt(kind: Kind, obs: Observation[], coast: Coast | null, cur: number): Compare | null {
  const m = META[kind];
  if (!m) return null;
  const ser = [...mainSeries(kind, obs, coast)].sort((x, y) => x.t - y.t);
  if (ser.length < 3) return null;
  const t0 = ser[0].t, span = ser[ser.length - 1].t - t0;
  const refEnd = t0 + Math.min(730 * DAY, Math.max(span / 3, 1));
  let ref = ser.filter((p) => p.t <= refEnd);
  if (ref.length < 2) ref = ser.slice(0, 2);
  const nowP = atOrBefore(ser, cur, (p) => p.t);
  if (!nowP) return null;
  const vals = ref.map((p) => p.v);
  const lo = Math.min(...vals), hi = Math.max(...vals), mean = vals.reduce((x, y) => x + y, 0) / vals.length;
  const now = nowP.v;
  const y0 = new Date(ref[0].t).getUTCFullYear(), y1 = new Date(ref[ref.length - 1].t).getUTCFullYear();
  const years = y0 === y1 ? String(y0) : `${y0}–${y1}`;
  const fmt = (v: number) => (m.dec === 2 ? fmtNum(v, 2) : n1(v));
  const label = L(m.label[0], m.label[1]);
  const inside = now >= lo - m.eps * 0.5 && now <= hi + m.eps * 0.5;
  const up = now > hi;
  const badDir = m.bad === "both" || (m.bad === "up" ? up : !up);
  let normal: number, ratio: number, verdict: string, sentence: string;
  if (m.mode === "disp") {
    normal = Math.max(Math.abs(lo), Math.abs(hi), m.eps);
    ratio = Math.abs(now) / normal;
    verdict = inside ? L(`Sin cambio notable frente a ${years}`, `No notable change against ${years}`) : L(`${n1(ratio)} veces más que en ${years}`, `${n1(ratio)} times more than in ${years}`);
    sentence = kind === "costa"
      ? L(`En ${years} la orilla iba y venía hasta ${n1(normal)} m con las temporadas. Hoy está ${n1(Math.abs(now))} m ${now >= 0 ? "tierra adentro" : "mar afuera"} de donde estaba al empezar.`,
          `In ${years} the shoreline moved back and forth up to ${n1(normal)} m with the seasons. Today it is ${n1(Math.abs(now))} m ${now >= 0 ? "inland" : "seaward"} of where it was at the start.`)
      : L(`En ${years} el ${label} variaba hasta ${n1(normal)}${m.unit}. Hoy va en ${n1(Math.abs(now))}${m.unit}.`, `In ${years} the ${label} varied up to ${n1(normal)}${m.unit}. Today it is ${n1(Math.abs(now))}${m.unit}.`);
  } else {
    normal = mean;
    const big = Math.abs(mean) > 4 * m.eps;
    const pct = big ? ((now - mean) / Math.abs(mean)) * 100 : null;
    ratio = (Math.abs(now - mean)) / Math.max((hi - lo) / 2, m.eps);
    verdict = inside ? L(`Sin cambio notable frente a ${years}`, `No notable change against ${years}`)
      : pct != null ? L(`${pct >= 0 ? "+" : "−"}${n1(Math.abs(pct))} % frente a ${years}`, `${pct >= 0 ? "+" : "−"}${n1(Math.abs(pct))} % against ${years}`)
      : L(`${now >= mean ? "+" : "−"}${fmt(Math.abs(now - mean))}${m.unit} frente a ${years}`, `${now >= mean ? "+" : "−"}${fmt(Math.abs(now - mean))}${m.unit} against ${years}`);
    sentence = L(`Entre ${years} el ${label} estuvo entre ${fmt(lo)} y ${fmt(hi)}${m.unit} (promedio ${fmt(mean)}). En la fecha elegida marca ${fmt(now)}${m.unit}.`,
      `In ${years} the ${label} ranged from ${fmt(lo)} to ${fmt(hi)}${m.unit} (average ${fmt(mean)}). On the chosen date it reads ${fmt(now)}${m.unit}.`);
  }
  const sev: Sev = inside ? "normal" : !badDir ? "mejor" : ratio >= 3 ? "grave" : "atencion";
  return { m, years, normal, lo, hi, now, nowT: nowP.t, inRef: nowP.t <= refEnd, sev, verdict, sentence };
}

const SEV_LABEL: Record<Sev, [string, string]> = { normal: ["Sin cambio notable", "No notable change"], mejor: ["Cambio favorable", "Favourable change"], atencion: ["Cambio moderado", "Moderate change"], grave: ["Cambio fuerte", "Strong change"] };

function NormalCompare({ c }: { c: Compare }) {
  const fmt = (v: number) => (c.m.dec === 2 ? fmtNum(v, 2) : n1(v));
  const disp = c.m.mode === "disp";
  const a = disp ? c.normal : Math.abs(c.normal), b = Math.abs(c.now);
  const max = Math.max(a, b, c.m.eps) * 1.08;
  const band = disp ? null : [Math.max(0, c.lo) / max, Math.max(0, c.hi) / max];
  return <div className={`dz sev-${c.sev}`}>
    <div className="dz-hero">
      <span className="dz-pill">{L(...SEV_LABEL[c.sev])}</span>
      <b>{c.verdict}</b>
      <p>{c.sentence}</p>
    </div>
    <div className="dz-bars" role="img" aria-label={`${L("Antes", "Before")} (${c.years}): ${fmt(a)}${c.m.unit}; ${L("ahora", "now")}: ${fmt(b)}${c.m.unit}`}>
      <div className="dz-row">
        <span className="dz-k">{L("Antes", "Before")} ({c.years}){disp && <small>{L("vaivén máximo", "largest swing")}</small>}{!disp && <small>{L("promedio", "average")}</small>}</span>
        <div className="dz-track">{band && <em style={{ left: `${band[0] * 100}%`, width: `${Math.max(0.6, (band[1] - band[0]) * 100)}%` }} />}<i className="dz-normal" style={{ width: `${(a / max) * 100}%` }} /></div>
        <span className="dz-v mono">{fmt(a)}<small>{c.m.unit}</small></span>
      </div>
      <div className="dz-row">
        <span className="dz-k">{L("Ahora", "Now")} ({dia(c.nowT)})</span>
        <div className="dz-track">{band && <em style={{ left: `${band[0] * 100}%`, width: `${Math.max(0.6, (band[1] - band[0]) * 100)}%` }} />}<i className="dz-now" style={{ width: `${(b / max) * 100}%` }} /></div>
        <span className="dz-v mono">{fmt(b)}<small>{c.m.unit}</small></span>
      </div>
    </div>
    <p className="dz-foot">{c.inRef
      ? L(`La fecha elegida cae dentro de ${c.years}, el periodo con el que se compara. Avance en la línea de tiempo para ver la comparación.`, `The chosen date falls inside ${c.years}, the period used for comparison. Move forward on the timeline to see the comparison.`)
      : L(`«Antes» es lo que el satélite midió en este mismo sitio en ${c.years}, los primeros años con datos${band ? "; la franja clara marca el rango de ese periodo" : ""}. No quiere decir que entonces el sitio estuviera bien: el problema puede venir de más atrás.`, `“Before” is what the satellite measured at this same site in ${c.years}, the first years with data${band ? "; the light band marks that period’s range" : ""}. It does not mean the site was fine then: the problem may go further back.`)}</p>
  </div>;
}

function NumbersPanel({ kind, obs, cur, coast }: { kind: Kind; obs: Observation[]; cur: number; coast: Coast | null }) {
  const nums = numbersAt(kind, obs, cur, coast);
  const c = compareAt(kind, obs, coast, cur);
  return <Panel title={L("Datos del área", "Area data")} meta={c ? L(`antes (${c.years}) y ahora`, `before (${c.years}) and now`) : undefined}>
    {c && <NormalCompare c={c} />}
    {nums.length === 0 ? (!c && <Empty>{L("Sin cifras para esta fecha.", "No figures for this date.")}</Empty>) : <div className="tl-nums">
      {nums.map((n) => <div key={n.label} className={`tl-num ${n.tone ?? ""}`}><b className="mono">{n.value}<small>{n.unit}</small></b><span>{n.label}</span>{n.note && <em>{n.note}</em>}</div>)}
    </div>}
  </Panel>;
}

type Num = { value: string; unit?: string; label: string; note?: string; tone?: string };

function numbersAt(kind: Kind, obs: Observation[], cur: number, coast: Coast | null): Num[] {
  if (kind === "costa" && coast?.series.length) {
    const s = atOrBefore(coast.series, cur, (p) => toTs(p.fecha));
    if (!s || s.cambio_medio_m == null) return [];
    const signed = coast.con_signo;
    const out: Num[] = [{ value: n1(Math.abs(s.cambio_medio_m)), unit: " m", tone: s.cambio_medio_m > 0 ? "t-loss" : "t-gain",
      label: signed ? (s.cambio_medio_m >= 0 ? L("retrocedió la orilla, en promedio", "the shoreline retreated, on average") : L("avanzó la orilla, en promedio", "the shoreline advanced, on average")) : L("se movió la orilla, en promedio", "the shoreline moved, on average"),
      note: L(`desde ${dia(toTs(coast.series[0].fecha))} · ${s.perfiles} perfiles cada 50 m`, `since ${dia(toTs(coast.series[0].fecha))} · ${s.perfiles} profiles every 50 m`) }];
    if (s.area_neta_ha != null && Math.abs(s.area_neta_ha) >= 0.05) out.push({ value: n1(Math.abs(s.area_neta_ha)), unit: " ha", tone: s.area_neta_ha > 0 ? "t-loss" : "t-gain",
      label: s.area_neta_ha > 0 ? L("de tierra que se llevó el mar", "of land taken by the sea") : L("de tierra ganada al mar", "of land gained from the sea"), note: fields(Math.abs(s.area_neta_ha)) });
    if (s.pct_perfiles_retroceso != null) out.push({ value: String(s.pct_perfiles_retroceso), unit: " %", label: L("de la costa retrocedió más de 10 m", "of the coast retreated more than 10 m"), note: s.retroceso_max_m ? L(`el punto más afectado: ${n1(s.retroceso_max_m)} m`, `most affected point: ${n1(s.retroceso_max_m)} m`) : undefined });
    return out;
  }
  const serie = (v: string) => obs.filter((o) => o.variable === v && o.valid && o.value != null);
  if (kind === "agro") {
    const s = serie("ndvi_medio"); const o = atOrBefore(s, cur, otime); if (!o) return [];
    const b = s[0].value!, v = o.value!;
    // Con un verdor inicial casi nulo (agua, arena) el cambio en % no tiene sentido: se da en puntos del índice.
    const rel = Math.abs(b) >= 0.15;
    const ch = rel ? ((v - b) / b) * 100 : v - b;
    const prev = s[s.indexOf(o) - 1];
    return [
      { value: fmtNum(v, 2), label: L(`verdor (NDVI): ${v >= 0.75 ? "vigoroso" : v >= 0.6 ? "moderado" : v >= 0.3 ? "bajo" : "casi sin vegetación"}`, `greenness (NDVI): ${v >= 0.75 ? "vigorous" : v >= 0.6 ? "moderate" : v >= 0.3 ? "low" : "almost no vegetation"}`), note: L("0 = suelo desnudo o agua · 1 = vegetación muy densa", "0 = bare soil or water · 1 = very dense vegetation") },
      { value: `${ch >= 0 ? "+" : "−"}${rel ? n1(Math.abs(ch)) : fmtNum(Math.abs(ch), 2)}`, unit: rel ? " %" : L(" puntos", " points"), tone: rel && ch < -10 ? "t-loss" : "", label: L(`frente al inicio (${dia(otime(s[0]))})`, `compared with the start (${dia(otime(s[0]))})`) },
      ...(prev ? [{ value: String(Math.round((otime(o) - otime(prev)) / DAY)), unit: L(" días", " days"), label: L("desde la medición anterior", "since the previous measurement") }] : []),
    ];
  }
  if (kind === "agua" || kind === "suelo") {
    const variable = kind === "agua" ? "agua_ha" : "suelo_desnudo_pct";
    const s = serie(variable); const o = atOrBefore(s, cur, otime); if (!o) return [];
    const b = s[0].value!, v = o.value!, d = v - b;
    const since = L(`frente a ${dia(otime(s[0]))}`, `compared with ${dia(otime(s[0]))}`);
    if (kind === "agua") return [
      { value: n1(v), unit: " ha", label: L("cubiertas de agua", "covered by water"), note: fields(v) },
      { value: `${d >= 0 ? "+" : "−"}${n1(Math.abs(d))}`, unit: " ha", tone: Math.abs(d) > 0.05 * Math.max(b, 1) ? (d > 0 ? "t-gain" : "t-loss") : "", label: d >= 0 ? L("más agua", "more water") : L("menos agua", "less water"), note: since },
    ];
    return [
      { value: n1(v), unit: " %", tone: v > 30 ? "t-loss" : "", label: L("del área sin cubierta vegetal", "of the area without plant cover"), note: L("terreno expuesto: erosión, quema, cosecha u obra", "exposed ground: erosion, burning, harvest or works") },
      { value: `${d >= 0 ? "+" : "−"}${n1(Math.abs(d))}`, unit: L(" puntos", " points"), tone: d > 5 ? "t-loss" : d < -5 ? "t-gain" : "", label: d >= 0 ? L("más suelo expuesto", "more exposed soil") : L("menos suelo expuesto", "less exposed soil"), note: since },
    ];
  }
  if (kind === "infra") {
    const s = serie("desplazamiento_vertical_mm"); const o = atOrBefore(s, cur, otime);
    const out: Num[] = [];
    if (o) {
      out.push({ value: n1(Math.abs(o.value!)), unit: " mm", tone: Math.abs(o.value!) > 20 ? "t-loss" : "", label: o.value! < 0 ? L("ha bajado el terraplén", "the embankment has sunk") : L("ha subido el terraplén", "the embankment has risen"), note: L(`desde ${dia(otime(s[0]))}`, `since ${dia(otime(s[0]))}`) });
      const prev = s[s.indexOf(o) - 1];
      if (prev) { const r = ((o.value! - prev.value!) / ((otime(o) - otime(prev)) / (365.25 * DAY))); out.push({ value: n1(Math.abs(r)), unit: L(" mm/año", " mm/year"), label: L("ritmo reciente", "recent rate"), note: L("entre las dos últimas mediciones", "between the last two measurements") }); }
    }
    const i = atOrBefore(serie("condicion_inspeccion"), cur, otime);
    if (i) out.push({ value: String(i.value), unit: L(" de 5", " of 5"), label: L("condición en la última inspección", "condition at the latest inspection"), note: L("1 = muy buena · 5 = crítica", "1 = very good · 5 = critical") });
    return out;
  }
  if (kind === "urbano") {
    const s = serie("superficie_edificada_ha"); const o = atOrBefore(s, cur, otime); if (!o) return [];
    const b = s[0].value!, ch = ((o.value! - b) / Math.max(b, 0.01)) * 100;
    const y0 = new Date(otime(s[0])).getUTCFullYear();
    return [
      { value: n1(o.value!), unit: " ha", label: L("construidas en el área", "built up in the area"), note: o.uncertainty ? L(`± ${n1(o.uncertainty)} ha según la época del año`, `± ${n1(o.uncertainty)} ha depending on the season`) : undefined },
      { value: `${ch >= 0 ? "+" : "−"}${n1(Math.abs(ch))}`, unit: " %", tone: ch > 5 ? "t-loss" : "", label: ch >= 0 ? L(`más que en ${y0}`, `more than in ${y0}`) : L(`menos que en ${y0}`, `less than in ${y0}`), note: L("menos suelo donde el agua pueda infiltrarse", "less ground where water can soak in") },
    ];
  }
  if (kind === "quemado") {
    const s = serie("area_quemada_ha"); const o = atOrBefore(s, cur, otime); if (!o) return [];
    const upto = s.filter((x) => otime(x) <= otime(o)).reduce((t, x) => t + x.value!, 0);
    return [
      { value: n1(o.value!), unit: " ha", tone: o.value! > 1 ? "t-loss" : "", label: L("quemadas desde la imagen limpia anterior", "burned since the previous clean image"), note: fields(o.value!) },
      { value: n1(upto), unit: " ha", label: L(`quemadas en total desde ${dia(otime(s[0]))}`, `burned in total since ${dia(otime(s[0]))}`), note: L("suma de lo detectado entre imágenes; un mismo lugar puede volver a quemarse", "sum of what was detected between images; the same place can burn again") },
    ];
  }
  if (kind === "radar") {
    const s = serie("agua_radar_ha"); const o = atOrBefore(s, cur, otime); if (!o) return [];
    const b = s[0].value!, d = o.value! - b;
    return [
      { value: n1(o.value!), unit: " ha", label: L("con agua según el radar", "with water according to radar"), note: L("el radar ve a través de las nubes", "radar sees through clouds") },
      { value: `${d >= 0 ? "+" : "−"}${n1(Math.abs(d))}`, unit: " ha", tone: d > 0.1 * Math.max(b, 1) ? "t-gain" : "", label: d >= 0 ? L("más agua", "more water") : L("menos agua", "less water"), note: L(`frente a ${dia(otime(s[0]))}`, `compared with ${dia(otime(s[0]))}`) },
    ];
  }
  return [];
}

function mainSeries(kind: Kind, obs: Observation[], coast: Coast | null): { t: number; v: number }[] {
  if (kind === "costa") return (coast?.series ?? []).filter((p) => p.cambio_medio_m != null).map((p) => ({ t: toTs(p.fecha), v: p.cambio_medio_m! }));
  const v = kind === "agro" ? "ndvi_medio" : kind === "agua" ? "agua_ha" : kind === "radar" ? "agua_radar_ha" : kind === "quemado" ? "area_quemada_ha" : kind === "suelo" ? "suelo_desnudo_pct" : kind === "infra" ? "desplazamiento_vertical_mm" : kind === "urbano" ? "superficie_edificada_ha" : null;
  return v ? obs.filter((o) => o.variable === v && o.valid && o.value != null).map((o) => ({ t: otime(o), v: kind === "infra" ? -o.value! : o.value! })) : [];
}

function storyAt(kind: Kind, cur: number, obs: Observation[], coast: Coast | null, a: Area): { headline: string; sub: string } {
  const when = mes(cur);
  const cap = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);
  const neg = (v: string) => v.startsWith("−");
  const abs = (v: string) => v.replace("+", "").replace("−", "");
  if (kind === "costa" && coast?.series.length) {
    const s = atOrBefore(coast.series, cur, (p) => toTs(p.fecha));
    const base = new Date(toTs(coast.series[0].fecha)).getUTCFullYear();
    if (s && s.cambio_medio_m != null && s !== coast.series[0]) {
      const m = n1(Math.abs(s.cambio_medio_m)), inland = s.cambio_medio_m >= 0;
      const rate = coast.tasa_m_anio != null ? L(` · ritmo de ${n1(coast.tasa_m_anio)} m por año`, ` · rate of ${n1(coast.tasa_m_anio)} m per year`) : "";
      return {
        headline: coast.con_signo
          ? L(`En ${when} la orilla estaba ${m} m ${inland ? "más adentro" : "más afuera"} que en ${base}`, `In ${when} the shoreline was ${m} m ${inland ? "further inland" : "further out"} than in ${base}`)
          : L(`En ${when} la orilla se había movido ${m} m desde ${base}`, `In ${when} the shoreline had moved ${m} m since ${base}`),
        sub: L(`Promedio de ${s.perfiles} perfiles a lo largo de ${fmtNum(coast.longitud_km ?? 0, 2)} km de costa${rate} · imágenes Sentinel-2`, `Average of ${s.perfiles} profiles along ${fmtNum(coast.longitud_km ?? 0, 2)} km of coast${rate} · Sentinel-2 images`),
      };
    }
    const start = cap(mes(toTs(coast.series[0].fecha)));
    return { headline: L(`${start}: así estaba la orilla al empezar`, `${start}: this is where the shoreline started`), sub: L("Esta es la línea con la que se comparan los años siguientes", "This is the line the following years are compared against") };
  }
  const nums = numbersAt(kind, obs, cur, coast);
  if (kind === "agro" && nums.length) {
    const pct = nums[1].unit?.trim() === "%";
    const amount = `${abs(nums[1].value)}${pct ? " %" : L(" puntos", " points")}`;
    return {
      headline: L(`En ${when} ${vegWord(a)} tenía un verdor de ${nums[0].value}, ${amount} ${neg(nums[1].value) ? "menos" : "más"} que al empezar`,
        `In ${when} ${vegWord(a)} had a greenness of ${nums[0].value}, ${amount} ${neg(nums[1].value) ? "less" : "more"} than at the start`),
      sub: L("Índice de vegetación calculado con imágenes Sentinel-2, sin nubes ni sombras", "Vegetation index computed from Sentinel-2 images, without clouds or shadows"),
    };
  }
  if (kind === "agua" && nums.length) return {
    headline: L(`En ${when} el agua cubría ${nums[0].value} ha del área`, `In ${when} water covered ${nums[0].value} ha of the area`),
    sub: L(`${abs(nums[1].value)} ha ${neg(nums[1].value) ? "menos" : "más"} que en la primera imagen · solo se cuentan escenas casi sin nubes`, `${abs(nums[1].value)} ha ${neg(nums[1].value) ? "less" : "more"} than in the first image · only nearly cloud-free scenes are counted`),
  };
  if (kind === "suelo" && nums.length) return {
    headline: L(`En ${when} el ${nums[0].value} % del área tenía el suelo al descubierto`, `In ${when} ${nums[0].value} % of the area had bare ground`),
    sub: L(`${abs(nums[1].value)} puntos ${neg(nums[1].value) ? "menos" : "más"} que en la primera imagen · índice de suelo desnudo con Sentinel-2`, `${abs(nums[1].value)} points ${neg(nums[1].value) ? "less" : "more"} than in the first image · bare soil index from Sentinel-2`),
  };
  if (kind === "infra" && nums.length) {
    const down = infraDown(obs, cur);
    return {
      headline: L(`En ${when} el terraplén había ${down ? "bajado" : "subido"} ${nums[0].value} mm`, `In ${when} the embankment had ${down ? "sunk" : "risen"} ${nums[0].value} mm`),
      sub: a.is_simulated ? L("Registros de ejemplo, no describen el estado real del puente", "Example records; they do not describe the real state of the bridge") : L("Nivelación de precisión e inspecciones", "Precision levelling and inspections"),
    };
  }
  if (kind === "quemado" && nums.length) return {
    headline: L(`En ${when} se detectaron ${nums[0].value} ha quemadas frente a la imagen anterior`, `In ${when} ${nums[0].value} ha were detected as burned against the previous image`),
    sub: L("Índice de quema (dNBR) con Sentinel-2. Es una regla conservadora: puede pasar por alto quemas pequeñas o que ya reverdecieron.", "Burn index (dNBR) from Sentinel-2. It is a conservative rule: it can miss small burns or ones that already regreened."),
  };
  if (kind === "radar" && nums.length) return {
    headline: L(`En ${when} el radar vio agua en ${nums[0].value} ha del área`, `In ${when} radar saw water on ${nums[0].value} ha of the area`),
    sub: L("Sentinel-1 ve a través de las nubes. El mar con viento y el agua bajo vegetación pueden no verse como agua.", "Sentinel-1 sees through clouds. Windy sea and water under vegetation may not show as water."),
  };
  if (kind === "urbano" && nums.length) return {
    headline: L(`En ${when} había unas ${nums[0].value} ha construidas en el área, ${abs(nums[1].value)} % ${neg(nums[1].value) ? "menos" : "más"} que al empezar`, `In ${when} there were about ${nums[0].value} ha built up in the area, ${abs(nums[1].value)} % ${neg(nums[1].value) ? "less" : "more"} than at the start`),
    sub: a.is_simulated ? L("Registros de ejemplo, no describen el estado real del arroyo", "Example records; they do not describe the real state of the stream") : L("Superficie construida estimada con imágenes de satélite", "Built-up area estimated from satellite images"),
  };
  return { headline: a.name, sub: `${L("Fecha seleccionada", "Selected date")}: ${dia(cur)}` };
}

function infraDown(obs: Observation[], cur: number) {
  const o = atOrBefore(obs.filter((x) => x.variable === "desplazamiento_vertical_mm" && x.valid && x.value != null), cur, otime);
  return !!o && o.value! < 0;
}

/* ------------------------------------------------------------------ evolución del fenómeno, año por año */

/** Debajo de las dos vistas y con el ancho de ambas. En la orilla: una curva por año a lo largo de la costa, como en
 *  los estudios de erosión. En los demás indicadores: el valor de cada imagen y la mediana de cada año. */
function EvolutionPanel({ kind, obs, coast, cur }: { kind: Kind; obs: Observation[]; coast: Coast | null; cur: number }) {
  const prof = useMemo(() => (kind === "costa" ? profilesByYear(coast as CoastInput | null) : null), [kind, coast]);
  const pts = useMemo(() => mainSeries(kind, obs, coast), [kind, obs, coast]);
  const m = META[kind];
  if (prof && prof.years.length >= 2) return <Panel wide title={L("Evolución de la orilla, año por año", "Shoreline evolution, year by year")}
    meta={L(`${prof.years[0].year}–${prof.years[prof.years.length - 1].year} · ${prof.x.length} perfiles cada ${prof.spacing} m`, `${prof.years[0].year}–${prof.years[prof.years.length - 1].year} · ${prof.x.length} profiles every ${prof.spacing} m`)}>
    <ProfileChart p={prof} curYear={new Date(cur).getUTCFullYear()} />
    <p className="evo-note">{prof.signed
      ? L(`Cada curva es la posición de la orilla en ese año respecto de la línea del ${dia(toTs(prof.base!))}, medida en cada perfil (mediana de las imágenes del año). Arriba es hacia el mar: si la curva de un año queda por debajo de la anterior, la orilla entró en tierra. Diferencias menores de 10 a 15 m pueden deberse a la marea o al oleaje.`,
        `Each curve is the shoreline position in that year relative to the line of ${dia(toTs(prof.base!))}, measured at each profile (median of the year's images). Up is towards the sea: if a year's curve lies below the previous one, the shoreline moved inland. Differences under 10 to 15 m may be due to tide or waves.`)
      : L("No se pudo saber de qué lado está el mar (el modelo de elevación no lo distingue), así que la gráfica muestra la distancia a la línea base sin decir si es avance o retroceso.", "It was not possible to tell which side the sea is on (the elevation model does not distinguish it), so the chart shows the distance to the baseline without saying whether it is advance or retreat.")}</p>
  </Panel>;
  if (!m || pts.length < 3) return null;
  const label = L(m.label[0], m.label[1]);
  return <Panel wide title={L(`Evolución: ${label}`, `Evolution: ${label}`)} meta={L(`${pts.length} mediciones`, `${pts.length} measurements`)}>
    <TimeChart pts={pts} unit={m.unit.trim()} dec={m.dec} label={label} cur={cur} />
    <p className="evo-note">{L("Cada punto es una imagen. La línea une la mediana de cada año y la barra vertical va del valor más bajo al más alto de ese año, así se ve la tendencia sin que una sola imagen la distorsione.", "Each dot is one image. The line joins each year's median and the vertical bar goes from the lowest to the highest value of that year, so the trend shows without a single image distorting it.")}</p>
  </Panel>;
}

/** Número con a lo sumo `d` decimales (fmtNum cuenta cifras significativas, no decimales). */
const fx = (v: number, d: number) => v.toLocaleString(LOC, { maximumFractionDigits: d });
const CH = 330, PAD = { l: 64, r: 16, t: 14, b: 44 };
/** Ancho real del dibujo, para que los textos de la gráfica se lean igual en el celular que en el computador. */
function useChartWidth(): [React.RefObject<HTMLDivElement>, number] {
  const ref = useRef<HTMLDivElement>(null);
  const [w, setW] = useState(1000);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const ro = new ResizeObserver(([e]) => setW(Math.round(Math.max(340, Math.min(1000, e.contentRect.width)))));
    ro.observe(el);
    return () => ro.disconnect();
  }, []);
  return [ref, w];
}
function niceTicks(lo: number, hi: number, n = 5) {
  const span = hi - lo || 1, raw = span / n, mag = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 2.5, 5, 10].map((f) => f * mag).find((s) => span / s <= n + 1) ?? mag * 10;
  const out: number[] = [];
  for (let v = Math.ceil(lo / step) * step; v <= hi + 1e-9; v += step) out.push(Math.round(v * 1e6) / 1e6);
  return out;
}

function ProfileChart({ p, curYear }: { p: Profiles; curYear: number }) {
  const [box, CW] = useChartWidth();
  const [hover, setHover] = useState<number | null>(null);
  // Año fijado con un toque (celular) o con Enter/espacio; el cursor encima tiene prioridad.
  const [pinned, setPinned] = useState<number | null>(null);
  // Escala real: un metro hacia el mar mide lo mismo que un metro a lo largo de la costa.
  const ex = 1;
  const vals = p.years.flatMap((y) => y.y).filter((v): v is number => v != null);
  const x1 = p.x[p.x.length - 1] + p.spacing / 2;
  const pw = CW - PAD.l - PAD.r;
  const { lo, hi, h, clipped } = plotFrame(vals, x1, ex, pw);
  const CH = h + PAD.t + PAD.b;
  const X = (v: number) => PAD.l + (v / x1) * pw;
  const Y = (v: number) => PAD.t + (1 - (v - lo) / (hi - lo)) * h;
  const xt = niceTicks(0, x1, CW < 600 ? 4 : 8), yt = niceTicks(lo, hi, 5);
  const last = p.years[p.years.length - 1].year;
  // El último año siempre va resaltado; el año de la fecha elegida, solo si es otro.
  const focus = hover ?? pinned ?? (curYear !== last && p.years.some((y) => y.year === curYear) ? curYear : null);
  const path = (ys: (number | null)[]) => ys.map((v, i) => v == null ? "" : `${i && ys[i - 1] != null ? "L" : "M"}${X(p.x[i]).toFixed(1)},${Y(v).toFixed(1)}`).join("");
  const col = (i: number, year: number) => (year === last ? "var(--ink)" : yearColor(i, p.years.length));
  return <div className="evo" ref={box}>
    <p className="evo-scale">{L("Escala real: la distancia hacia el mar y la distancia a lo largo de la costa se dibujan igual, como en un plano.", "True scale: distance towards the sea and distance along the coast are drawn the same, as on a map.")}</p>
    <svg viewBox={`0 0 ${CW} ${CH}`} role="img" aria-label={L(`Posición de la orilla por año, de ${p.years[0].year} a ${last}`, `Shoreline position by year, ${p.years[0].year} to ${last}`)}>
      {yt.map((v) => <g key={v}><line x1={PAD.l} x2={CW - PAD.r} y1={Y(v)} y2={Y(v)} className="evo-grid" />
        <text x={PAD.l - 8} y={Y(v) + 4} textAnchor="end" className="evo-tick">{fx(v, 0)}</text></g>)}
      {xt.map((v) => <text key={v} x={X(v)} y={CH - PAD.b + 18} textAnchor="middle" className="evo-tick">{fx(v, 0)}</text>)}
      <line x1={PAD.l} x2={CW - PAD.r} y1={Y(0)} y2={Y(0)} className="evo-zero" />
      <text x={CW - PAD.r} y={Y(0) - 6} textAnchor="end" className="evo-tick">{L(`línea base (${p.base?.slice(0, 4)})`, `baseline (${p.base?.slice(0, 4)})`)}</text>
      <text x={14} y={PAD.t + (CH - PAD.t - PAD.b) / 2} transform={`rotate(-90 14 ${PAD.t + (CH - PAD.t - PAD.b) / 2})`} textAnchor="middle" className="evo-axis">{p.signed ? L("m · arriba = hacia el mar", "m · up = seaward") : L("distancia (m)", "distance (m)")}</text>
      <text x={PAD.l + (CW - PAD.l - PAD.r) / 2} y={CH - 6} textAnchor="middle" className="evo-axis">{L("Distancia a lo largo de la costa (m)", "Distance along the coast (m)")}</text>
      <clipPath id="evo-clip"><rect x={PAD.l} y={PAD.t} width={CW - PAD.l - PAD.r} height={CH - PAD.t - PAD.b} /></clipPath>
      <g clipPath="url(#evo-clip)">{p.years.map((y, i) => <path key={y.year} d={path(y.y)} fill="none" stroke={col(i, y.year)}
        strokeWidth={y.year === last ? 3 : focus === y.year ? 2.8 : 1.6} strokeLinejoin="round"
        opacity={focus != null && focus !== y.year && y.year !== last ? 0.3 : 1}><title>{`${y.year} · ${y.n} ${L("imágenes", "images")}`}</title></path>)}</g>
    </svg>
    <p className="evo-hint">{L("Pase el cursor por un año para resaltar su curva (en el celular, tóquelo).", "Hover over a year to highlight its curve (on a phone, tap it).")}</p>
    <div className="evo-legend" role="group" aria-label={L("Años: resaltar una curva", "Years: highlight a curve")}>{p.years.map((y, i) =>
      <button key={y.year} type="button" className={`evo-year${focus === y.year ? " on" : ""}${y.year === last ? " last" : ""}`}
        aria-pressed={pinned === y.year} title={`${y.year} · ${y.n} ${L(y.n === 1 ? "imagen" : "imágenes", y.n === 1 ? "image" : "images")}`}
        onMouseEnter={() => setHover(y.year)} onMouseLeave={() => setHover(null)} onFocus={() => setHover(y.year)} onBlur={() => setHover(null)}
        onClick={() => setPinned(pinned === y.year ? null : y.year)}>
        <i style={{ background: col(i, y.year) }} aria-hidden />{y.year}</button>)}</div>
    {clipped && <p className="evo-note">{L("Algunos perfiles se salen del marco: suele pasar junto a la boca de un río o una obra, donde la orilla cambia mucho de un año a otro.", "Some profiles go beyond the frame: this usually happens next to a river mouth or a structure, where the shoreline changes a lot from year to year.")}</p>}
  </div>;
}

function TimeChart({ pts, unit, dec, label, cur }: { pts: { t: number; v: number }[]; unit: string; dec: number; label: string; cur: number }) {
  const [box, CW] = useChartWidth();
  const ys = yearly(pts);
  const vs = pts.map((p) => p.v);
  let lo = Math.min(...vs), hi = Math.max(...vs);
  const pad = (hi - lo) * 0.1 || Math.abs(hi) * 0.1 || 1; lo -= pad; hi += pad;
  const t0 = Date.UTC(ys[0].year, 0, 1), t1 = Date.UTC(ys[ys.length - 1].year + 1, 0, 1);
  const X = (t: number) => PAD.l + ((t - t0) / (t1 - t0)) * (CW - PAD.l - PAD.r);
  const Y = (v: number) => PAD.t + (1 - (v - lo) / (hi - lo)) * (CH - PAD.t - PAD.b);
  const mid = (y: number) => Date.UTC(y, 6, 1);
  const f = (v: number) => fx(v, dec);
  return <div className="evo" ref={box}>
    <svg viewBox={`0 0 ${CW} ${CH}`} role="img" aria-label={L(`${label} por año`, `${label} by year`)}>
      {niceTicks(lo, hi, 5).map((v) => <g key={v}><line x1={PAD.l} x2={CW - PAD.r} y1={Y(v)} y2={Y(v)} className="evo-grid" />
        <text x={PAD.l - 8} y={Y(v) + 4} textAnchor="end" className="evo-tick">{f(v)}</text></g>)}
      {ys.map((y) => <text key={y.year} x={X(mid(y.year))} y={CH - PAD.b + 18} textAnchor="middle" className="evo-tick">{y.year}</text>)}
      <text x={14} y={PAD.t + (CH - PAD.t - PAD.b) / 2} transform={`rotate(-90 14 ${PAD.t + (CH - PAD.t - PAD.b) / 2})`} textAnchor="middle" className="evo-axis">{unit || label}</text>
      {cur >= t0 && cur <= t1 && <line x1={X(cur)} x2={X(cur)} y1={PAD.t} y2={CH - PAD.b} className="evo-cur" />}
      {pts.map((p, i) => <circle key={i} cx={X(p.t)} cy={Y(p.v)} r={2.6} className="evo-dot"><title>{`${dia(p.t)}: ${f(p.v)} ${unit}`}</title></circle>)}
      {ys.map((y) => <line key={y.year} x1={X(mid(y.year))} x2={X(mid(y.year))} y1={Y(y.lo)} y2={Y(y.hi)} className="evo-range" />)}
      <path d={ys.map((y, i) => `${i ? "L" : "M"}${X(mid(y.year)).toFixed(1)},${Y(y.med).toFixed(1)}`).join("")} className="evo-med" />
      {ys.map((y) => <circle key={y.year} cx={X(mid(y.year))} cy={Y(y.med)} r={5} className="evo-medp"><title>{`${y.year}: ${L("mediana", "median")} ${f(y.med)} ${unit} · ${y.n} ${L("imágenes", "images")}`}</title></circle>)}
    </svg>
  </div>;
}
