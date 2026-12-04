import { ChevronLeft, ChevronRight, Pause, Play, Satellite, Camera, Ruler, TriangleAlert } from "lucide-react";
import { KeyboardEvent, PointerEvent, useEffect, useMemo, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { api, evidenceUrl } from "../api";
import { useAsync } from "../hooks";
import { fmtNum, toTs } from "../labels";
import type { Alert, Area, Geometry, Observation } from "../types";
import HistoryCard from "./History";
import { Empty, ErrorBox, Loading } from "./ui";

/* ------------------------------------------------------------------ tipos y utilidades */

interface CoastPoint { fecha: string; observacion_id: string; perfiles: number; punto_max?: number[] | null; cambio_medio_m?: number; area_neta_ha?: number | null; pct_perfiles_retroceso?: number | null; retroceso_max_m?: number | null }
interface Coast { estado: string; lado_mar?: "izquierda" | "derecha" | null; con_signo?: boolean; perfiles?: number; longitud_km?: number; tasa_m_anio?: number | null; series: CoastPoint[]; metodo?: string; limitaciones?: string }
type Kind = "costa" | "agro" | "agua" | "suelo" | "infra" | "urbano" | "general";
const KIND_LABEL: Record<Kind, string> = { costa: "Orilla", agro: "Verdor", agua: "Agua", suelo: "Suelo desnudo", infra: "Terraplén", urbano: "Construcción", general: "Datos" };
type Lane = "satelite" | "campo" | "medicion" | "alerta";

const DAY = 86400000;
const CANCHA_HA = 0.714; // cancha de fútbol de 105 × 68 m
const mes = (t: number) => new Date(t).toLocaleDateString("es", { month: "long", year: "numeric", timeZone: "UTC" });
const dia = (t: number) => new Date(t).toLocaleDateString("es", { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" });
const n1 = (v: number) => fmtNum(Math.round(v * 10) / 10, 3);

function laneOf(o: Observation): Lane {
  if (o.kind === "captura_campo" || o.origin === "captura_campo") return "campo";
  if (o.origin === "sentinel2" || (o.evidence.length > 0 && o.image_bounds)) return "satelite";
  return "medicion";
}
function kindsOf(obs: Observation[]): Kind[] {
  const v = new Set(obs.map((o) => o.variable));
  const out: Kind[] = [];
  if (v.has("linea_costa")) out.push("costa");
  if (v.has("ndvi_medio")) out.push("agro");
  if (v.has("agua_ha")) out.push("agua");
  if (v.has("suelo_desnudo_pct")) out.push("suelo");
  if (v.has("desplazamiento_vertical_mm") || v.has("condicion_inspeccion")) out.push("infra");
  if (v.has("superficie_edificada_ha")) out.push("urbano");
  return out.length ? out : ["general"];
}
/** Variables que pertenecen a cada capa, para que la pista solo marque sus fechas. */
const KIND_VARS: Partial<Record<Kind, string[]>> = { costa: ["linea_costa"], agro: ["ndvi_medio"], agua: ["agua_ha"], suelo: ["suelo_desnudo_pct"] };
const vegWord = (a: Area) => (a.domain === "agricultura" ? "el cultivo" : "la vegetación");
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

export default function TimelineTab({ a }: { a: Area }) {
  const obsQ = useAsync(() => api.get<Observation[]>(`/areas/${a.id}/observations`), [a.id]);
  const alertsQ = useAsync(() => api.get<Alert[]>(`/alerts?area_id=${a.id}`), [a.id]);
  const all = useMemo(() => (obsQ.data ?? []).filter((o) => !o.superseded).sort((x, y) => otime(x) - otime(y)), [obsQ.data]);
  const kinds = kindsOf(all);
  const [picked, setPicked] = useState<Kind | null>(null);
  const kind = picked && kinds.includes(picked) ? picked : kinds[0];
  // Con varias capas, la pista y las fotos se limitan a las fechas de la capa elegida (las fotos de campo siempre se ven).
  const obs = useMemo(() => {
    const vars = kinds.length > 1 ? KIND_VARS[kind] : undefined;
    return vars ? all.filter((o) => vars.includes(o.variable) || laneOf(o) === "campo") : all;
  }, [all, kind, kinds.length]);
  const hasCoast = kinds.includes("costa");
  const coastQ = useAsync(() => (hasCoast ? api.get<Coast>(`/areas/${a.id}/linea-costa`) : Promise.resolve(null)), [a.id, hasCoast, all.length]);
  const alerts = alertsQ.data ?? [];

  const events = useMemo(() => {
    const ev: { t: number; lane: Lane; id: string; label: string }[] = obs.map((o) => ({ t: otime(o), lane: laneOf(o), id: o.id, label: o.variable }));
    for (const al of alerts) ev.push({ t: toTs(al.created_at), lane: "alerta", id: al.id, label: al.title });
    return ev.sort((x, y) => x.t - y.t);
  }, [obs, alerts]);
  const keys = useMemo(() => Array.from(new Set(events.filter((e) => e.lane !== "alerta").map((e) => Math.round(e.t / DAY) * DAY))).sort((x, y) => x - y), [events]);
  const [cur, setCur] = useState<number | null>(null);
  const [playing, setPlaying] = useState(false);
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

  if (obsQ.error) return <ErrorBox error={obsQ.error} onRetry={obsQ.reload} />;
  if (!obsQ.data || alertsQ.loading || (kind === "costa" && coastQ.loading)) return <Loading />;
  if (!keys.length || cur === null) return <div className="tl">
    <Empty>Esta área todavía no tiene observaciones. Puede pedir que el sistema revise las imágenes de satélite de años anteriores, o esperar al primer registro de campo.</Empty>
    <HistoryCard a={a} onDone={() => { obsQ.reload(); alertsQ.reload(); }} />
  </div>;

  const step = (dir: -1 | 1) => {
    setPlaying(false);
    const i = keys.findIndex((k) => k >= cur);
    const j = Math.max(0, Math.min(keys.length - 1, (keys[i] === cur ? i : dir > 0 ? i - 1 : i) + dir));
    setCur(keys[j]);
  };
  const series = mainSeries(kind, obs, coastQ.data ?? null);
  const story = storyAt(kind, cur, obs, coastQ.data ?? null, a);
  return <div className="tl">
    {kinds.length > 1 && <nav className="tl-layers" aria-label="Qué mirar">
      {kinds.map((k) => <button key={k} className={k === kind ? "on" : ""} aria-pressed={k === kind} onClick={() => { setPicked(k); setCur(null); }}>{KIND_LABEL[k]}</button>)}
    </nav>}
    <header className="tl-story">
      <h2>{story.headline}</h2>
      <p>{story.sub}</p>
    </header>
    <Track keys={keys} events={events} cur={cur} setCur={(t) => { setPlaying(false); setCur(t); }} series={series}
      alerts={alerts} playing={playing} onPlay={() => { if (cur === keys[keys.length - 1]) setCur(keys[0]); setPlaying(!playing); }} onStep={step} />
    <div className="tl-grid">
      <SatellitePanel obs={satObs(all, obs)} cur={cur} />
      <FieldPanel obs={obs} cur={cur} />
      <VectorPanel kind={kind} obs={obs} cur={cur} coast={coastQ.data ?? null} a={a} />
      <NumbersPanel kind={kind} obs={obs} cur={cur} coast={coastQ.data ?? null} />
    </div>
    <HistoryCard a={a} compact onDone={() => { obsQ.reload(); alertsQ.reload(); coastQ.reload(); }} />
    <footer className="tl-foot">
      Fuentes: {Array.from(new Set(obs.map((o) => o.origin === "sentinel2" ? "Sentinel-2 (Copernicus)" : o.origin === "captura_campo" ? "fotos de campo verificadas" : o.is_simulated ? "registros de ejemplo" : "registros técnicos"))).join(" · ")} · cada dato queda en el registro encadenado del área.
      {coastQ.data?.limitaciones && <span className="muted"> {coastQ.data.limitaciones}</span>}
    </footer>
  </div>;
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
    { id: "satelite", label: "Satélite", icon: <Satellite size={13} /> },
    { id: "campo", label: "Fotos de campo", icon: <Camera size={13} /> },
    { id: "medicion", label: "Mediciones", icon: <Ruler size={13} /> },
    { id: "alerta", label: "Alertas", icon: <TriangleAlert size={13} /> },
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
      <button className="btn icon" onClick={onPlay} aria-label={playing ? "Pausar" : "Reproducir"}>{playing ? <Pause size={18} /> : <Play size={18} />}</button>
      <button className="btn icon" onClick={() => onStep(-1)} aria-label="Fecha anterior"><ChevronLeft size={18} /></button>
      <button className="btn icon" onClick={() => onStep(1)} aria-label="Fecha siguiente"><ChevronRight size={18} /></button>
      <span className="tl-date mono">{dia(cur)}</span>
      <span className="tl-hint">Arrastre el cursor o use ← →</span>
    </div>
    <div className="tl-rail" ref={ref} tabIndex={0} role="slider" aria-label="Fecha seleccionada"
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
      <div className="tl-cursor" style={{ left: `${x(cur)}%` }}><span className="mono">{dia(cur)}</span></div>
    </div>
  </section>;
}

/* ------------------------------------------------------------------ paneles */

function Panel({ title, meta, children, note }: { title: string; meta?: string; note?: string; children: React.ReactNode }) {
  return <section className="card tl-panel">
    <header className="card-h"><h3>{title}</h3>{meta && <span className="tl-meta mono">{meta}</span>}</header>
    {note && <p className="tl-note">{note}</p>}
    <div className="tl-panel-b">{children}</div>
  </section>;
}

function gapNote(t: number, cur: number, what: string) {
  const d = Math.round((cur - t) / DAY);
  if (Math.abs(d) < 2) return undefined;
  return d > 0 ? `${what} más cercano: ${dia(t)}, ${d} días antes de la fecha elegida.` : `${what} más cercano: ${dia(t)}, ${-d} días después.`;
}

function useImage(id: string | undefined) {
  const [src, setSrc] = useState<string | null>(null);
  useEffect(() => { let ok = true; setSrc(null); if (id) evidenceUrl(id).then((u) => ok && setSrc(u)).catch(() => {}); return () => { ok = false; }; }, [id]);
  return src;
}

function SatellitePanel({ obs, cur }: { obs: Observation[]; cur: number }) {
  const sat = obs.filter((o) => laneOf(o) === "satelite" && o.evidence.some((e) => e.content_type.startsWith("image/")));
  const o = atOrBefore(sat, cur, otime) ?? sat[0] ?? null;
  const src = useImage(o?.evidence.find((e) => e.content_type.startsWith("image/"))?.id);
  if (!o) return <Panel title="Vista satelital"><Empty>Esta área todavía no tiene imágenes de satélite guardadas.</Empty></Panel>;
  const base = sat[0];
  const b = o.image_bounds;
  const proj = (g: Geometry | null) => (g && g.type === "LineString" && b ? (g.coordinates as number[][]).map(([lon, lat]) => `${((lon - b[0]) / (b[2] - b[0])) * 100},${((b[3] - lat) / (b[3] - b[1])) * 100}`).join(" ") : null);
  return <Panel title="Vista satelital" meta={`${o.origin === "sentinel2" ? "Sentinel-2" : "Imagen"} · ${dia(otime(o))}`} note={gapNote(otime(o), cur, "Imagen")}>
    <div className="tl-sat"><div className="tl-sat-in">
      {src ? <img src={src} alt={`Imagen satelital del ${dia(otime(o))}`} /> : <div className="tl-ph"><span className="spinner" /></div>}
      {src && <svg viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden>
        {base && base !== o && proj(base.geometry) && <polyline className="l-base" points={proj(base.geometry)!} vectorEffect="non-scaling-stroke" />}
        {proj(o.geometry) && <polyline className="l-cur" points={proj(o.geometry)!} vectorEffect="non-scaling-stroke" />}
      </svg>}
      <div className="tl-legend"><span><i className="sw-cur" />orilla en {new Date(otime(o)).getUTCFullYear()}</span>{base && base !== o && <span><i className="sw-base" />orilla en {new Date(otime(base)).getUTCFullYear()}</span>}</div>
    </div></div>
  </Panel>;
}

function FieldPanel({ obs, cur }: { obs: Observation[]; cur: number }) {
  const caps = obs.filter((o) => laneOf(o) === "campo" && o.evidence.length);
  const o = atOrBefore(caps, cur, otime) ?? nearest(caps, cur, otime);
  const ev = o?.evidence.find((e) => e.content_type.startsWith("image/"));
  const src = useImage(ev?.id);
  if (!o || !ev) return <Panel title="Fotos de campo"><Empty>Todavía no hay fotos tomadas en el sitio. <Link to="/captura" className="btn sm">Tomar una foto</Link></Empty></Panel>;
  const p = o.geometry?.type === "Point" ? (o.geometry.coordinates as number[]) : null;
  return <Panel title="Fotos de campo" meta={dia(otime(o))} note={gapNote(otime(o), cur, "Foto")}>
    <div className="tl-photo">
      {src ? <img src={src} alt={o.notes || "Foto de campo"} /> : <div className="tl-ph"><span className="spinner" /></div>}
      <dl>
        {o.notes && <><dt>Nota</dt><dd>{o.notes}</dd></>}
        {p && <><dt>Ubicación declarada</dt><dd className="mono">{p[1].toFixed(5)}, {p[0].toFixed(5)}{o.gps_accuracy_m != null && ` · ±${Math.round(o.gps_accuracy_m)} m`}</dd></>}
        <dt>Huella de la foto</dt><dd className="mono">{ev.sha256.slice(0, 8)}…{ev.sha256.slice(-6)} {ev.hash_match === true && <span className="badge badge-ok">✓ coincide</span>}{ev.hash_match === false && <span className="badge badge-src-error">✗ no coincide</span>}</dd>
      </dl>
    </div>
  </Panel>;
}

/* ------------------------------------------------------------------ vista gráfica en vectores */

function VectorPanel({ kind, obs, cur, coast, a }: { kind: Kind; obs: Observation[]; cur: number; coast: Coast | null; a: Area }) {
  const title = "Vista gráfica";
  if (kind === "costa") return <Panel title={title} meta="esquema a escala"><CoastVector obs={obs} cur={cur} coast={coast} a={a} /></Panel>;
  if (kind === "agro") return <Panel title={title} meta={a.domain === "agricultura" ? "verdor del cultivo" : "verdor del área"}><AgroVector obs={obs} cur={cur} a={a} /></Panel>;
  if (kind === "agua") return <Panel title={title} meta="1 cuadro = 1 % del área"><FractionVector obs={obs} cur={cur} a={a} variable="agua_ha" /></Panel>;
  if (kind === "suelo") return <Panel title={title} meta="1 cuadro = 1 % del área"><FractionVector obs={obs} cur={cur} a={a} variable="suelo_desnudo_pct" /></Panel>;
  if (kind === "infra") return <Panel title={title} meta="perfil del terraplén"><InfraVector obs={obs} cur={cur} /></Panel>;
  if (kind === "urbano") return <Panel title={title} meta="1 cuadro = 1 ha"><UrbanVector obs={obs} cur={cur} a={a} /></Panel>;
  return <Panel title={title}><Empty>No hay una vista gráfica para este tipo de dato todavía.</Empty></Panel>;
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

function CoastVector({ obs, cur, coast, a }: { obs: Observation[]; cur: number; coast: Coast | null; a: Area }) {
  const lines = obs.filter((o) => o.variable === "linea_costa" && o.geometry?.type === "LineString" && o.valid);
  if (lines.length === 0) return <Empty>Sin líneas de costa registradas.</Empty>;
  const base = lines[0], o = atOrBefore(lines, cur, otime) ?? base;
  const W = 600, H = 400;
  const pr = localProj(a.bbox, W, H);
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
  const target = (W * 0.22) / pr.s; const unit = [50, 100, 200, 250, 500, 1000, 2000].reduce((b, u) => (Math.abs(u - target) < Math.abs(b - target) ? u : b), 500);
  const pts = (p: number[][]) => p.map((q) => q.join(",")).join(" ");
  const pm = s?.punto_max && o !== base ? s.punto_max : null;
  const pmXY = pm ? pr.p(pm) : null;
  // Recuadro ampliado (unos 500 m) alrededor del punto más afectado, para que el cambio se vea.
  const inset = pm ? (() => {
    const d = 0.0024, ib = [pm[0] - d, pm[1] - d, pm[0] + d, pm[1] + d], IW = 210;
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
      <text x={10} y={20} className="v-label">Zona más afectada</text>
      <text x={10} y={38} className="v-label strong">la orilla entró {n1(s!.retroceso_max_m ?? 0)} m</text>
      <g transform={`translate(10 ${IW - 14})`} className="v-scale"><line x1={0} x2={bar} y1={0} y2={0} /><text x={bar / 2} y={-6} textAnchor="middle">100 m</text></g>
    </g>;
  })() : null;
  return <figure className="vec">
    <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label="Esquema de la orilla en la fecha elegida frente a la línea base">
      <rect x={bx0} y={by0} width={bx1 - bx0} height={by1 - by0} className="v-land" />
      {seaCorners.length > 0 && <polygon points={pts(seaPts)} className="v-sea" />}
      <polygon points={pts(between)} className={ha != null && ha < 0 ? "v-gain" : "v-loss"} />
      <polyline points={pts(pb)} className="v-base" />
      <polyline points={pts(pc)} className="v-cur" />
      {pmXY && <g className="v-focus"><circle cx={pmXY[0]} cy={pmXY[1]} r={14} /><line x1={pmXY[0] + 10} y1={pmXY[1] + 10} x2={W - 222} y2={H - 222} /></g>}
      {seaCorners.length > 0 && <text x={seaCorners[0][0] + (seaCorners[0][0] < W / 2 ? 18 : -18)} y={seaCorners[0][1] + (seaCorners[0][1] < H / 2 ? 30 : -18)} className="v-label sea" textAnchor={seaCorners[0][0] < W / 2 ? "start" : "end"}>{/litoral|costa|playa/i.test(a.name) ? "Mar Caribe" : "Agua"}</text>}
      <text x={bx1 - 16} y={by0 + 64} className="v-label land" textAnchor="end">Tierra firme</text>
      <g transform={`translate(${bx1 - 28} ${by0 + 22})`} className="v-north"><path d="M0 -12 L7 8 L0 3 L-7 8 Z" /><text y={24} textAnchor="middle">N</text></g>
      {inset}
      <g transform={`translate(${bx0 + 16} ${by1 - 18})`} className="v-scale"><line x1={0} x2={unit * pr.s} y1={0} y2={0} /><line x1={0} x2={0} y1={-5} y2={5} /><line x1={unit * pr.s} x2={unit * pr.s} y1={-5} y2={5} /><text x={(unit * pr.s) / 2} y={-8} textAnchor="middle">{unit >= 1000 ? `${unit / 1000} km` : `${unit} m`}</text></g>
    </svg>
    <figcaption>
      <span><i className="sw-base" />Orilla en {new Date(otime(base)).getUTCFullYear()} (inicio)</span>
      <span><i className="sw-cur" />Orilla en {dia(otime(o))}</span>
      {ha != null && Math.abs(ha) >= 0.05 && o !== base && <span><i className={ha < 0 ? "sw-gain" : "sw-loss"} />{ha >= 0 ? `Tierra que se llevó el mar: ≈ ${n1(ha)} ha` : `Tierra ganada al mar: ≈ ${n1(-ha)} ha`}</span>}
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

function AgroVector({ obs, cur, a }: { obs: Observation[]; cur: number; a: Area }) {
  const s = obs.filter((o) => o.variable === "ndvi_medio" && o.valid && o.value != null);
  const o = atOrBefore(s, cur, otime);
  if (!o) return <Empty>Sin mediciones de verdor antes de esta fecha.</Empty>;
  const W = 600, H = 400, pr = localProj(a.bbox, W, H - 70);
  const ring = (a.geometry.coordinates as number[][][])[0].map(pr.p);
  const v = o.value!;
  const rows: JSX.Element[] = [];
  const [bx0, by0, bx1, by1] = pr.box;
  for (let y = by0 + 8; y < by1; y += 14) rows.push(<line key={y} x1={bx0} x2={bx1} y1={y} y2={y} />);
  const gx = (k: number) => 40 + ((k - 0.2) / 0.7) * (W - 80);
  return <figure className="vec">
    <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={`Bloque coloreado según su verdor: ${fmtNum(v, 2)}`}>
      <defs><clipPath id="agro-clip"><polygon points={ring.map((q) => q.join(",")).join(" ")} /></clipPath>
        <linearGradient id="agro-scale">{[0.2, 0.45, 0.65, 0.85].map((k, i) => <stop key={k} offset={`${(i / 3) * 100}%`} stopColor={ndviColor(k)} />)}</linearGradient></defs>
      <rect x={0} y={0} width={W} height={H - 70} className="v-land" />
      <g clipPath="url(#agro-clip)"><rect x={bx0} y={by0} width={bx1 - bx0} height={by1 - by0} fill={ndviColor(v)} />{a.domain === "agricultura" && <g className="v-rows">{rows}</g>}</g>
      <polygon points={ring.map((q) => q.join(",")).join(" ")} className="v-outline" />
      <g transform={`translate(0 ${H - 52})`}>
        <rect x={40} y={10} width={W - 80} height={12} rx={6} fill="url(#agro-scale)" />
        <text x={40} y={42} className="v-label">Suelo, agua o planta débil</text><text x={W - 40} y={42} textAnchor="end" className="v-label">Vegetación vigorosa</text>
        <g transform={`translate(${gx(Math.max(0.2, Math.min(0.9, v)))} 16)`} className="v-marker"><circle r={9} /><text y={-14} textAnchor="middle">{fmtNum(v, 2)}</text></g>
      </g>
    </svg>
    <figcaption><span>Escena del {dia(otime(o))} · {o.cloud_cover_pct ? `${Math.round(o.cloud_cover_pct)} % del área con nubes (no se cuentan)` : "área sin nubes"}</span></figcaption>
  </figure>;
}

function InfraVector({ obs, cur }: { obs: Observation[]; cur: number }) {
  const d = obs.filter((o) => o.variable === "desplazamiento_vertical_mm" && o.valid && o.value != null);
  const insp = obs.filter((o) => o.variable === "condicion_inspeccion" && o.value != null);
  const o = atOrBefore(d, cur, otime), i = atOrBefore(insp, cur, otime);
  if (!o && !i) return <Empty>Sin mediciones antes de esta fecha.</Empty>;
  const mm = o?.value ?? 0, EX = 400; // exageración vertical
  const drop = Math.min(80, Math.abs(mm) * EX / 100);
  const W = 600, H = 400;
  const cond = i?.value ?? null;
  const condTxt = cond == null ? "sin inspección" : ["", "muy buena", "buena", "regular", "deficiente", "crítica"][Math.round(cond)] ?? String(cond);
  return <figure className="vec">
    <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label="Perfil del terraplén de acceso con el asentamiento exagerado">
      <rect x={0} y={0} width={W} height={H} className="v-sky" />
      <rect x={0} y={300} width={W} height={100} className="v-land" />
      <rect x={330} y={260} width={W - 330} height={140} className="v-sea" />
      <text x={W - 20} y={385} textAnchor="end" className="v-label sea">Río Magdalena</text>
      <polygon points={`40,300 120,${170 + drop} 330,${170 + drop * 0.6} 330,300`} className="v-fill" />
      <line x1={110} x2={330} y1={170} y2={170} className="v-base" />
      <line x1={120} x2={330} y1={170 + drop} y2={170 + drop * 0.6} className="v-cur" />
      <rect x={330} y={160} width={W - 330} height={12} className="v-deck" />
      {[400, 480].map((x) => <rect key={x} x={x} y={172} width={14} height={110} className="v-deck" />)}
      <g className="v-dim"><line x1={90} x2={90} y1={170} y2={170 + drop} /><text x={84} y={170 + drop / 2 + 4} textAnchor="end">{fmtNum(mm, 3)} mm</text></g>
      <text x={40} y={40} className="v-label">Terraplén de acceso · altura de 2018 (línea punteada)</text>
      <text x={40} y={60} className="v-label muted">El hundimiento se dibuja {EX} veces más grande para que se vea</text>
    </svg>
    <figcaption><span>Última inspección: <b>{condTxt}</b>{i && ` (${dia(otime(i))})`}</span></figcaption>
  </figure>;
}

/** Cuadrícula de 100 cuadros: cada uno es el 1 % del área. Sirve para agua y para suelo desnudo. */
function FractionVector({ obs, cur, a, variable }: { obs: Observation[]; cur: number; a: Area; variable: "agua_ha" | "suelo_desnudo_pct" }) {
  const s = obs.filter((o) => o.variable === variable && o.valid && o.value != null);
  const o = atOrBefore(s, cur, otime);
  if (!o) return <Empty>Sin mediciones antes de esta fecha.</Empty>;
  const total = polyAreaHa(a.geometry);
  const pct = variable === "agua_ha" ? (100 * o.value!) / Math.max(total, 0.01) : o.value!;
  const basePct = variable === "agua_ha" ? (100 * s[0].value!) / Math.max(total, 0.01) : s[0].value!;
  const on = Math.max(0, Math.min(100, Math.round(pct))), was = Math.max(0, Math.min(100, Math.round(basePct)));
  const cls = variable === "agua_ha" ? "v-water" : "v-bare";
  const cell = 34, gap = 4;
  return <figure className="vec">
    <svg viewBox={`0 0 ${10 * (cell + gap) + 16} ${10 * (cell + gap) + 16}`} role="img" aria-label={`${on} de cada 100 partes del área: ${variable === "agua_ha" ? "agua" : "suelo desnudo"}`}>
      {Array.from({ length: 100 }, (_, k) => {
        const lit = k < on, gone = !lit && k < was;
        return <rect key={k} x={8 + (k % 10) * (cell + gap)} y={8 + Math.floor(k / 10) * (cell + gap)} width={cell} height={cell} rx={4}
          className={lit ? cls : gone ? "v-was" : "v-rest"} />;
      })}
    </svg>
    <figcaption>
      <span><i className={variable === "agua_ha" ? "sw-water" : "sw-bare"} />{on} de cada 100 partes {variable === "agua_ha" ? "cubiertas de agua" : "sin vegetación"}</span>
      {was > on && <span><i className="sw-was" />{was - on} partes que lo estaban en {new Date(otime(s[0])).getUTCFullYear()}</span>}
      <span>Escena del {dia(otime(o))}</span>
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
  if (!o) return <Empty>Sin mediciones antes de esta fecha.</Empty>;
  const total = Math.max(1, Math.round(polyAreaHa(a.geometry)));
  const built = Math.round(o.value!);
  const flood = atOrBefore(obs.filter((x) => x.variable === "zona_afectada"), cur, otime);
  const cols = 14, cell = 30, gap = 4;
  return <figure className="vec">
    <svg viewBox={`0 0 600 ${Math.ceil(total / cols) * (cell + gap) + 20}`} role="img" aria-label={`${built} de ${total} hectáreas construidas`}>
      {Array.from({ length: total }, (_, k) => <rect key={k} x={20 + (k % cols) * (cell + gap)} y={10 + Math.floor(k / cols) * (cell + gap)} width={cell} height={cell} rx={4}
        className={k < built ? "v-built" : "v-green"} />)}
    </svg>
    <figcaption><span><i className="sw-built" />{built} ha construidas</span><span><i className="sw-green" />{total - built} ha sin construir</span>{flood && <span>Último anegamiento registrado: {dia(otime(flood))}</span>}</figcaption>
  </figure>;
}

/* ------------------------------------------------------------------ cifras y titulares */

function NumbersPanel({ kind, obs, cur, coast }: { kind: Kind; obs: Observation[]; cur: number; coast: Coast | null }) {
  const nums = numbersAt(kind, obs, cur, coast);
  return <Panel title="Lo que dicen los datos">
    {nums.length === 0 ? <Empty>Sin cifras para esta fecha.</Empty> : <div className="tl-nums">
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
      label: signed ? (s.cambio_medio_m >= 0 ? "retrocedió la orilla, en promedio" : "avanzó la orilla, en promedio") : "se movió la orilla, en promedio",
      note: `desde ${dia(toTs(coast.series[0].fecha))} · ${s.perfiles} perfiles cada 50 m` }];
    if (s.area_neta_ha != null && Math.abs(s.area_neta_ha) >= 0.05) out.push({ value: n1(Math.abs(s.area_neta_ha)), unit: " ha", tone: s.area_neta_ha > 0 ? "t-loss" : "t-gain",
      label: s.area_neta_ha > 0 ? "de tierra que se llevó el mar" : "de tierra ganada al mar", note: `como ${Math.max(1, Math.round(Math.abs(s.area_neta_ha) / CANCHA_HA))} canchas de fútbol` });
    if (s.pct_perfiles_retroceso != null) out.push({ value: String(s.pct_perfiles_retroceso), unit: " %", label: "de la costa retrocedió más de 10 m", note: s.retroceso_max_m ? `el punto más afectado: ${n1(s.retroceso_max_m)} m` : undefined });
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
      { value: fmtNum(v, 2), label: `verdor (NDVI): ${v >= 0.75 ? "vigoroso" : v >= 0.6 ? "moderado" : v >= 0.3 ? "bajo" : "casi sin vegetación"}`, note: "0 = suelo desnudo o agua · 1 = vegetación muy densa" },
      { value: `${ch >= 0 ? "+" : "−"}${rel ? n1(Math.abs(ch)) : fmtNum(Math.abs(ch), 2)}`, unit: rel ? " %" : " puntos", tone: rel && ch < -10 ? "t-loss" : "", label: `frente al inicio (${dia(otime(s[0]))})` },
      ...(prev ? [{ value: String(Math.round((otime(o) - otime(prev)) / DAY)), unit: " días", label: "desde la medición anterior" }] : []),
    ];
  }
  if (kind === "agua" || kind === "suelo") {
    const variable = kind === "agua" ? "agua_ha" : "suelo_desnudo_pct";
    const s = serie(variable); const o = atOrBefore(s, cur, otime); if (!o) return [];
    const b = s[0].value!, v = o.value!, d = v - b;
    const since = `frente a ${dia(otime(s[0]))}`;
    if (kind === "agua") return [
      { value: n1(v), unit: " ha", label: "cubiertas de agua", note: `como ${Math.max(1, Math.round(v / CANCHA_HA))} canchas de fútbol` },
      { value: `${d >= 0 ? "+" : "−"}${n1(Math.abs(d))}`, unit: " ha", tone: Math.abs(d) > 0.05 * Math.max(b, 1) ? (d > 0 ? "t-gain" : "t-loss") : "", label: d >= 0 ? "más agua" : "menos agua", note: since },
    ];
    return [
      { value: n1(v), unit: " %", tone: v > 30 ? "t-loss" : "", label: "del área sin cubierta vegetal", note: "terreno expuesto: erosión, quema, cosecha u obra" },
      { value: `${d >= 0 ? "+" : "−"}${n1(Math.abs(d))}`, unit: " puntos", tone: d > 5 ? "t-loss" : d < -5 ? "t-gain" : "", label: d >= 0 ? "más suelo expuesto" : "menos suelo expuesto", note: since },
    ];
  }
  if (kind === "infra") {
    const s = serie("desplazamiento_vertical_mm"); const o = atOrBefore(s, cur, otime);
    const out: Num[] = [];
    if (o) {
      out.push({ value: n1(Math.abs(o.value!)), unit: " mm", tone: Math.abs(o.value!) > 20 ? "t-loss" : "", label: o.value! < 0 ? "ha bajado el terraplén" : "ha subido el terraplén", note: `desde ${dia(otime(s[0]))}` });
      const prev = s[s.indexOf(o) - 1];
      if (prev) { const r = ((o.value! - prev.value!) / ((otime(o) - otime(prev)) / (365.25 * DAY))); out.push({ value: n1(Math.abs(r)), unit: " mm/año", label: "ritmo reciente", note: "entre las dos últimas mediciones" }); }
    }
    const i = atOrBefore(serie("condicion_inspeccion"), cur, otime);
    if (i) out.push({ value: String(i.value), unit: " de 5", label: "condición en la última inspección", note: "1 = muy buena · 5 = crítica" });
    return out;
  }
  if (kind === "urbano") {
    const s = serie("superficie_edificada_ha"); const o = atOrBefore(s, cur, otime); if (!o) return [];
    const b = s[0].value!;
    return [
      { value: n1(o.value!), unit: " ha", label: "construidas en la microcuenca" },
      { value: `+${n1(((o.value! - b) / b) * 100)}`, unit: " %", tone: "t-loss", label: `más que en ${new Date(otime(s[0])).getUTCFullYear()}`, note: "menos suelo donde el agua pueda infiltrarse" },
    ];
  }
  return [];
}

function mainSeries(kind: Kind, obs: Observation[], coast: Coast | null): { t: number; v: number }[] {
  if (kind === "costa") return (coast?.series ?? []).filter((p) => p.cambio_medio_m != null).map((p) => ({ t: toTs(p.fecha), v: p.cambio_medio_m! }));
  const v = kind === "agro" ? "ndvi_medio" : kind === "agua" ? "agua_ha" : kind === "suelo" ? "suelo_desnudo_pct" : kind === "infra" ? "desplazamiento_vertical_mm" : kind === "urbano" ? "superficie_edificada_ha" : null;
  return v ? obs.filter((o) => o.variable === v && o.valid && o.value != null).map((o) => ({ t: otime(o), v: kind === "infra" ? -o.value! : o.value! })) : [];
}

function storyAt(kind: Kind, cur: number, obs: Observation[], coast: Coast | null, a: Area): { headline: string; sub: string } {
  const when = mes(cur);
  const cap = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);
  if (kind === "costa" && coast?.series.length) {
    const s = atOrBefore(coast.series, cur, (p) => toTs(p.fecha));
    const base = new Date(toTs(coast.series[0].fecha)).getUTCFullYear();
    if (s && s.cambio_medio_m != null && s !== coast.series[0]) {
      const m = Math.abs(s.cambio_medio_m);
      return {
        headline: coast.con_signo ? `En ${when} la orilla estaba ${n1(m)} m ${s.cambio_medio_m >= 0 ? "más adentro" : "más afuera"} que en ${base}` : `En ${when} la orilla se había movido ${n1(m)} m desde ${base}`,
        sub: `Promedio de ${s.perfiles} perfiles a lo largo de ${fmtNum(coast.longitud_km ?? 0, 2)} km de costa${coast.tasa_m_anio != null ? ` · ritmo de ${n1(coast.tasa_m_anio)} m por año` : ""} · imágenes Sentinel-2`,
      };
    }
    return { headline: `${cap(mes(toTs(coast.series[0].fecha)))}: así estaba la orilla al empezar`, sub: "Esta es la línea con la que se comparan los años siguientes" };
  }
  const nums = numbersAt(kind, obs, cur, coast);
  if (kind === "agro" && nums.length) {
    const unit = nums[1].unit?.trim() === "%" ? " %" : " puntos";
    return { headline: `En ${when} ${vegWord(a)} tenía un verdor de ${nums[0].value}, ${nums[1].value.startsWith("−") ? `${nums[1].value.slice(1)}${unit} menos` : `${nums[1].value.replace("+", "")}${unit} más`} que al empezar`, sub: "Índice de vegetación calculado con imágenes Sentinel-2, sin nubes ni sombras" };
  }
  if (kind === "agua" && nums.length) return { headline: `En ${when} el agua cubría ${nums[0].value} ha del área`, sub: `${nums[1].value} ha ${nums[1].label.includes("más") ? "más" : "menos"} que en la primera imagen · solo se cuentan escenas casi sin nubes` };
  if (kind === "suelo" && nums.length) return { headline: `En ${when} el ${nums[0].value} % del área tenía el suelo al descubierto`, sub: `${nums[1].value.replace("+", "").replace("−", "")} puntos ${nums[1].label.startsWith("más") ? "más" : "menos"} que en la primera imagen · índice de suelo desnudo con Sentinel-2` };
  if (kind === "infra" && nums.length) return { headline: `En ${when} el terraplén había ${nums[0].label.includes("bajado") ? "bajado" : "subido"} ${nums[0].value} mm`, sub: a.is_simulated ? "Registros de ejemplo, no describen el estado real del puente" : "Nivelación de precisión e inspecciones" };
  if (kind === "urbano" && nums.length) return { headline: `En ${when} había ${nums[0].value} ha construidas en la microcuenca, ${nums[1].value.replace("+", "")} % más que al empezar`, sub: a.is_simulated ? "Registros de ejemplo, no describen el estado real del arroyo" : "Superficie construida estimada con imágenes de satélite" };
  return { headline: a.name, sub: `Fecha seleccionada: ${dia(cur)}` };
}
