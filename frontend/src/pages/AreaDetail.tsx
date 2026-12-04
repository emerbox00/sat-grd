import { FormEvent, useEffect, useMemo, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api, evidenceUrl } from "../api";
import { HistoryChart, SeriesChart } from "../components/Charts";
import EnvironmentTab from "../components/Environment";
import TimelineTab from "../components/Timeline";
import ImageCompare from "../components/ImageCompare";
import MapView, { DrawMode, ImageOverlay } from "../components/MapView";
import { AlertStatusBadge, Card, Empty, ErrorBox, Field, Help, LevelBadge, Loading, PlanStatusBadge, ResultBadge, SimBadge, Tabs, useNotice } from "../components/ui";
import { useAuth, useRefresh, useTime } from "../context";
import { useAsync } from "../hooks";
import { ALERT_TYPE, CATEGORY, DOMAIN, INTEGRITY, LEVEL, NATURE, OBS_KIND, OPERATOR, ORIGIN, QUALITY, fmtDate, fmtNum, toTs } from "../labels";
import type { Alert, Area, Geometry, Indicator, IndicatorResult, Observation, Plan, Rule, VariableSeries } from "../types";

const VARIABLES: [string, string, string][] = [
  ["desplazamiento_vertical_mm", "mm", "Desplazamiento vertical (GNSS, nivelación, InSAR externo)"],
  ["ndvi_medio", "adimensional", "NDVI medio de la parcela"],
  ["condicion_inspeccion", "1-5", "Condición asignada en inspección"],
  ["superficie_edificada_ha", "ha", "Superficie edificada"],
  ["linea_costa", "", "Línea de costa o margen (geometría lineal)"],
  ["zona_afectada", "", "Zona afectada (polígono)"],
  ["superficie_agua", "", "Superficie de agua (polígono)"],
];

export default function AreaDetail() {
  const { id } = useParams();
  const area = useAsync(() => api.get<Area>(`/areas/${id}`), [id]);
  const cat = useAsync(() => api.get<{ indicators: Indicator[] }>("/catalog/indicators"), []);
  if (area.error) return <ErrorBox error={area.error} onRetry={area.reload} />;
  if (!area.data || !cat.data) return <Loading />;
  const a = area.data;
  const catIdx = Object.fromEntries(cat.data.indicators.map((i) => [i.code, i]));
  return <div className="page">
    <div className="page-h">
      <p className="crumbs"><Link to="/areas">Áreas</Link> / {a.code}</p>
      <h1>{a.name} <SimBadge show={a.is_simulated} /></h1>
      <p className="muted">{DOMAIN[a.domain]} · {a.geometry_type} · {a.observation_type || "sin tipo"} · {a.stats?.observaciones ?? 0} observaciones · {a.stats?.alertas_activas ?? 0} alertas activas</p>
    </div>
    <Tabs initial={(a.stats?.observaciones ?? 0) > 0 ? "linea" : "ficha"} tabs={[
      { id: "linea", label: "Línea de tiempo", content: () => <TimelineTab a={a} /> },
      { id: "ficha", label: "Ficha técnica", content: () => <Ficha a={a} onChange={area.reload} cat={catIdx} /> },
      { id: "obs", label: "Observaciones y línea de tiempo", content: () => <Observations a={a} onChange={area.reload} /> },
      { id: "env", label: "Clima y relieve", content: () => <EnvironmentTab a={a} /> },
      { id: "cmp", label: "Comparar fechas", content: () => <Compare a={a} /> },
      { id: "ind", label: "Indicadores", content: () => <Indicators a={a} cat={catIdx} /> },
      { id: "rules", label: "Umbrales y reglas", content: () => <Rules a={a} cat={catIdx} /> },
      { id: "alerts", label: "Alertas y planes", content: () => <AreaAlerts a={a} /> },
      { id: "hist", label: "Historial", content: () => <History a={a} /> },
      { id: "exp", label: "Informes y exportación", content: () => <Exports a={a} /> },
    ]} />
  </div>;
}

function Ficha({ a, onChange, cat }: { a: Area; onChange: () => void; cat: Record<string, Indicator> }) {
  const { canWrite, user } = useAuth();
  const nav = useNavigate();
  const notice = useNotice();
  const [edit, setEdit] = useState(false);
  const [mode, setMode] = useState<DrawMode>(null);
  const [f, setF] = useState({ name: a.name, responsible: a.responsible, purpose: a.purpose, periodicity_days: a.periodicity_days ?? "", country: a.country, admin_location: a.admin_location, observation_type: a.observation_type });
  const save = async (body: Record<string, unknown>) => {
    try { await api.patch(`/areas/${a.id}`, body); notice.ok("Cambios guardados y registrados en el historial"); setEdit(false); onChange(); }
    catch (e) { notice.err((e as Error).message); }
  };
  const m = a.metrics;
  return <div className="grid-2">
    <div>
      {notice.node}
      <Card title="Identificación" actions={canWrite && <button className="btn sm" onClick={() => setEdit(!edit)}>{edit ? "Cancelar" : "Editar metadatos"}</button>}>
        {edit ? <form onSubmit={(e) => { e.preventDefault(); save({ ...f, periodicity_days: f.periodicity_days ? +f.periodicity_days : null }); }}>
          {(["name", "observation_type", "country", "admin_location", "responsible"] as const).map((k) =>
            <Field key={k} label={{ name: "Nombre", observation_type: "Tipo de observación", country: "País", admin_location: "Localización administrativa", responsible: "Responsable" }[k]}>
              <input value={f[k]} onChange={(e) => setF({ ...f, [k]: e.target.value })} /></Field>)}
          <Field label="Periodicidad (días)"><input type="number" value={f.periodicity_days} onChange={(e) => setF({ ...f, periodicity_days: e.target.value })} /></Field>
          <Field label="Finalidad"><textarea value={f.purpose} onChange={(e) => setF({ ...f, purpose: e.target.value })} /></Field>
          <button className="btn primary">Guardar</button>
        </form> : <dl className="dl">
          <dt>Identificador</dt><dd><code>{a.id}</code> · {a.code}</dd>
          <dt>Dominio</dt><dd>{DOMAIN[a.domain]}</dd>
          <dt>Localización</dt><dd>{[a.country, a.admin_location].filter(Boolean).join(" · ") || "—"}</dd>
          <dt>Responsable</dt><dd>{a.responsible || "—"}</dd>
          <dt>Finalidad</dt><dd>{a.purpose || "—"}</dd>
          <dt>Periodicidad</dt><dd>{a.periodicity_days ? `${a.periodicity_days} días` : "no definida"}</dd>
          <dt>Monitoreo</dt><dd>{fmtDate(a.monitoring_start)} → {fmtDate(a.monitoring_end)}</dd>
          <dt>Creada</dt><dd>{fmtDate(a.created_at, true)}</dd>
          <dt>Fuentes</dt><dd>{a.source_codes.join(", ")}</dd>
        </dl>}
      </Card>
      <Card title={<>Geometría y medidas <Help text="Superficie, perímetro y longitud geodésicos sobre el elipsoide WGS 84. Las distancias entre geometrías usan el CRS métrico indicado." /></>}>
        <dl className="dl">
          <dt>Tipo / CRS</dt><dd>{a.geometry_type} · {a.crs}</dd>
          <dt>CRS métrico</dt><dd><code>{a.metric_crs}</code></dd>
          {m && m.area_m2 > 0 && <><dt>Superficie</dt><dd>{fmtNum(m.area_m2 / 1e4, 6)} ha ({fmtNum(m.area_m2, 7)} m²)</dd><dt>Perímetro</dt><dd>{fmtNum(m.perimeter_m, 6)} m</dd></>}
          {m && m.length_m > 0 && <><dt>Longitud</dt><dd>{fmtNum(m.length_m, 6)} m</dd></>}
          <dt>Extensión</dt><dd className="small">{a.bbox.map((v) => v.toFixed(5)).join(", ")} (O, S, E, N)</dd>
        </dl>
        <h4>Línea base</h4>
        {Object.keys(a.baseline).length === 0 ? <p className="small muted">No fijada: se usa la primera observación válida de cada variable. Puede fijarla desde la pestaña Observaciones.</p> :
          <ul className="plain small">{Object.entries(a.baseline).map(([v, o]) => <li key={v}>{v}: observación <code>{o.slice(0, 8)}</code></li>)}</ul>}
        <h4>Indicadores activos</h4>
        <ul className="plain small">{a.indicators.map((c) => <li key={c}>{cat[c]?.name ?? c} <span className="muted">({c})</span></li>)}</ul>
      </Card>
      <Availability a={a} />
      {user?.role === "admin" && <button className="btn danger sm" onClick={async () => { if (confirm("¿Archivar el área? Dejará de mostrarse, pero se conserva su historial.")) { await api.del(`/areas/${a.id}`); nav("/areas"); } }}>Archivar área</button>}
    </div>
    <Card title="Mapa del área" actions={canWrite && <div className="row gap">
      {([["polygon", "Redibujar polígono"], ["line", "Redibujar línea"], ["point", "Mover punto"]] as const).map(([k, l]) =>
        <button key={k} className={`btn sm ${mode === k ? "primary" : ""}`} onClick={() => setMode(mode === k ? null : k)}>{l}</button>)}</div>}>
      <MapView areas={[a]} fitBbox={a.bbox} height={460}
        draw={{ mode, onCancel: () => setMode(null), onComplete: (g: Geometry) => { setMode(null); if (confirm("¿Reemplazar la geometría del área? La anterior queda en el historial.")) save({ geometry: g }); } }} />
    </Card>
  </div>;
}

type Scene = { id: string; fecha: string; nubosidad: number | null; plataforma: string | null };
function Availability({ a }: { a: Area }) {
  const today = new Date().toISOString().slice(0, 10);
  const [from, setFrom] = useState(new Date(Date.now() - 60 * 864e5).toISOString().slice(0, 10));
  const [to, setTo] = useState(today);
  const [res, setRes] = useState<{ n: number; items: Scene[]; fuente: string } | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const search = async () => {
    setBusy(true); setErr(null);
    try { setRes(await api.get(`/sources/copernicus/search?area_id=${a.id}&date_from=${from}&date_to=${to}`)); }
    catch (e) { setErr((e as Error).message); setRes(null); } finally { setBusy(false); }
  };
  return <Card title={<>Disponibilidad de escenas Sentinel-2 L2A <Help text="Consulta en vivo al catálogo STAC de Copernicus Data Space sobre la extensión del área. Fase 1: solo catálogo; la descarga y el procesamiento llegan en la Fase 2." /></>}>
    <div className="row gap wrap">
      <input type="date" value={from} max={to} onChange={(e) => setFrom(e.target.value)} aria-label="Desde" />
      <input type="date" value={to} max={today} onChange={(e) => setTo(e.target.value)} aria-label="Hasta" />
      <button className="btn sm" onClick={search} disabled={busy}>{busy ? "Consultando…" : "Consultar catálogo"}</button>
    </div>
    {err && <ErrorBox error={err} />}
    {res && (res.n === 0 ? <p className="muted small">El catálogo no devolvió escenas para ese periodo.</p> :
      <table className="tbl compact"><thead><tr><th>Adquisición (UTC)</th><th>Nubosidad</th><th>Plataforma</th><th>Producto</th></tr></thead>
        <tbody>{res.items.map((s) => <tr key={s.id}><td className="nowrap">{fmtDate(s.fecha, true)}</td>
          <td>{s.nubosidad != null ? `${fmtNum(s.nubosidad, 3)} %` : "—"}</td><td>{s.plataforma ?? "—"}</td><td className="small"><code className="wrap">{s.id}</code></td></tr>)}</tbody></table>)}
    {res && <p className="small muted">Fuente: {res.fuente}. Se muestran hasta 20 escenas. Resolución nominal 10/20/60 m según banda.</p>}
  </Card>;
}

const emptyObs = { kind: "medicion", variable: "", value: "", unit: "", uncertainty: "", acquisition_date: "", quality: "aceptable", cloud_cover_pct: "", spatial_resolution_m: "", nature: "observacion_original", method: "", notes: "", source_code: "manual", useBounds: false };

function Observations({ a, onChange }: { a: Area; onChange: () => void }) {
  const { canWrite } = useAuth();
  const { bump } = useRefresh();
  const { inRange } = useTime();
  const notice = useNotice();
  const [sup, setSup] = useState(false);
  const obs = useAsync(() => api.get<Observation[]>(`/areas/${a.id}/observations?include_superseded=${sup}`), [a.id, sup]);
  const [f, setF] = useState({ ...emptyObs });
  const [geom, setGeom] = useState<Geometry | null>(null);
  const [mode, setMode] = useState<DrawMode>(null);
  const [file, setFile] = useState<File | null>(null);
  const [correcting, setCorrecting] = useState<Observation | null>(null);
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const num = (v: string) => (v === "" ? null : Number(v));

  const startCorrect = (o: Observation) => {
    setCorrecting(o); setOpen(true); setGeom(o.geometry);
    setF({ kind: o.kind, variable: o.variable, value: o.value?.toString() ?? "", unit: o.unit, uncertainty: o.uncertainty?.toString() ?? "", acquisition_date: o.acquisition_date.slice(0, 16), quality: o.quality, cloud_cover_pct: o.cloud_cover_pct?.toString() ?? "", spatial_resolution_m: o.spatial_resolution_m?.toString() ?? "", nature: o.nature, method: o.method, notes: o.notes, source_code: o.source_code ?? "manual", useBounds: !!o.image_bounds });
  };
  const submit = async (e: FormEvent) => {
    e.preventDefault(); setBusy(true); notice.clear();
    try {
      const body = { kind: f.kind, variable: f.variable.trim(), value: num(f.value), unit: f.unit, uncertainty: num(f.uncertainty), acquisition_date: f.acquisition_date,
        quality: f.quality, cloud_cover_pct: num(f.cloud_cover_pct), spatial_resolution_m: num(f.spatial_resolution_m), nature: f.nature, method: f.method,
        notes: f.notes, source_code: f.source_code, geometry: geom, image_bounds: f.useBounds ? a.bbox : null };
      const r = await api.post<{ observation: Observation; alerts: { code: string; level: string }[] }>(correcting ? `/observations/${correcting.id}/correct` : `/areas/${a.id}/observations`, body);
      if (file) await api.upload(`/observations/${r.observation.id}/evidence`, file);
      notice.ok(`${correcting ? "Corrección registrada como versión " + r.observation.version : "Observación registrada"}. ${r.alerts.length ? `Alertas: ${r.alerts.map((x) => `${x.code} (${LEVEL[x.level]})`).join(", ")}` : "Sin alertas nuevas."}`);
      setF({ ...emptyObs }); setGeom(null); setFile(null); setCorrecting(null); setOpen(false);
      obs.reload(); onChange(); bump();
    } catch (x) { notice.err((x as Error).message); } finally { setBusy(false); }
  };
  const importCsv = async (file: File) => {
    try { const r = await api.upload<{ importadas: number; alerts: unknown[] }>(`/areas/${a.id}/observations/import-csv`, file); notice.ok(`${r.importadas} filas importadas; ${r.alerts.length} alertas afectadas`); obs.reload(); onChange(); bump(); }
    catch (e) { notice.err((e as Error).message); }
  };
  const setBaseline = async (o: Observation) => {
    try { await api.put(`/areas/${a.id}/baseline`, { variable: o.variable, observation_id: o.id }); notice.ok(`Línea base de «${o.variable}» fijada en ${fmtDate(o.acquisition_date)}`); onChange(); }
    catch (e) { notice.err((e as Error).message); }
  };
  const list = (obs.data ?? []).filter((o) => inRange(o.acquisition_date));
  const set = (k: keyof typeof f) => (e: { target: { value: string } }) => setF({ ...f, [k]: e.target.value });
  const preview = useMemo(() => (geom ? [{ id: "g", geometry: geom, color: "#38bdf8" }] : []), [geom]);

  return <div>
    {notice.node}
    <div className="row between wrap">
      <label className="chk"><input type="checkbox" checked={sup} onChange={(e) => setSup(e.target.checked)} /> Mostrar versiones reemplazadas</label>
      {canWrite && <div className="row gap">
        <label className="btn sm">Importar CSV<input type="file" accept=".csv,text/csv" hidden onChange={(e) => e.target.files?.[0] && importCsv(e.target.files[0])} /></label>
        <Help text="Columnas: fecha_adquisicion, variable, valor (obligatorias); unidad, tipo, calidad, incertidumbre, nubosidad_pct, resolucion_m, naturaleza, metodo, notas, fuente. Si una fila falla no se importa ninguna." />
        <button className="btn primary sm" onClick={() => { setOpen(!open); setCorrecting(null); setF({ ...emptyObs }); setGeom(null); }}>{open ? "Cerrar formulario" : "+ Registrar observación"}</button>
      </div>}
    </div>
    {open && <Card title={correcting ? `Corregir observación (se creará la versión ${correcting.version + 1}; la original se conserva)` : "Nueva observación"}>
      <form onSubmit={submit} className="grid-2">
        <div>
          <div className="row gap">
            <Field label="Tipo"><select value={f.kind} onChange={set("kind")}>{Object.entries(OBS_KIND).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></Field>
            <Field label="Variable *" hint="minúsculas y _"><input list="vars" required value={f.variable} onChange={(e) => { const v = VARIABLES.find((x) => x[0] === e.target.value); setF({ ...f, variable: e.target.value, unit: v ? v[1] : f.unit }); }} />
              <datalist id="vars">{VARIABLES.map(([v, , d]) => <option key={v} value={v}>{d}</option>)}</datalist></Field>
          </div>
          <div className="row gap">
            <Field label="Valor"><input type="number" step="any" value={f.value} onChange={set("value")} /></Field>
            <Field label="Unidad"><input value={f.unit} onChange={set("unit")} /></Field>
            <Field label="Incertidumbre (±)"><input type="number" step="any" min={0} value={f.uncertainty} onChange={set("uncertainty")} /></Field>
          </div>
          <div className="row gap">
            <Field label="Fecha de adquisición *" hint="Fecha de la toma, no del procesamiento (UTC)"><input type="datetime-local" required value={f.acquisition_date} onChange={set("acquisition_date")} /></Field>
            <Field label="Calidad"><select value={f.quality} onChange={set("quality")}>{Object.entries(QUALITY).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></Field>
          </div>
          <div className="row gap">
            <Field label="Nubosidad (%)"><input type="number" min={0} max={100} value={f.cloud_cover_pct} onChange={set("cloud_cover_pct")} /></Field>
            <Field label="Resolución (m)"><input type="number" step="any" min={0} value={f.spatial_resolution_m} onChange={set("spatial_resolution_m")} /></Field>
            <Field label="Naturaleza"><select value={f.nature} onChange={set("nature")}>{Object.entries(NATURE).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></Field>
          </div>
          <Field label="Fuente"><select value={f.source_code} onChange={set("source_code")}>{["manual", "gnss_topo", "copernicus_stac"].map((s) => <option key={s}>{s}</option>)}</select></Field>
          <Field label="Método"><input value={f.method} onChange={set("method")} placeholder="p. ej., GNSS estático, digitalización" /></Field>
          <Field label="Notas"><textarea rows={2} value={f.notes} onChange={set("notes")} /></Field>
          <Field label="Archivo de evidencia (imagen, PDF, CSV)"><input type="file" accept="image/png,image/jpeg,image/webp,image/tiff,application/pdf,text/csv" onChange={(e) => setFile(e.target.files?.[0] ?? null)} /></Field>
          <label className="chk"><input type="checkbox" checked={f.useBounds} onChange={(e) => setF({ ...f, useBounds: e.target.checked })} /> Georreferenciar la imagen con la extensión del área</label>
          <button className="btn primary" disabled={busy}>{busy ? "Guardando…" : correcting ? "Guardar corrección" : "Registrar"}</button>
        </div>
        <div>
          <p className="small muted">Geometría opcional (línea de costa, zona afectada, superficie de agua…)</p>
          <div className="row gap">{([["line", "Línea"], ["polygon", "Polígono"], ["point", "Punto"]] as const).map(([k, l]) => <button type="button" key={k} className={`btn sm ${mode === k ? "primary" : ""}`} onClick={() => setMode(mode === k ? null : k)}>{l}</button>)}
            {geom && <button type="button" className="btn sm" onClick={() => setGeom(null)}>Quitar</button>}</div>
          <MapView areas={[a]} overlays={preview} fitBbox={a.bbox} height={340} draw={{ mode, onComplete: (g) => { setGeom(g); setMode(null); }, onCancel: () => setMode(null) }} />
        </div>
      </form>
    </Card>}
    {obs.error ? <ErrorBox error={obs.error} onRetry={obs.reload} /> : obs.loading ? <Loading /> : list.length === 0 ? <Empty>Sin observaciones {obs.data?.length ? "en la ventana temporal seleccionada" : "registradas"}. Registre al menos dos con fechas distintas para comparar.</Empty> :
      <ol className="timeline">{list.slice().reverse().map((o) => <li key={o.id} className={`${o.superseded ? "superseded" : ""} ${o.valid ? "" : "invalid"}`}>
        <div className="t-date">{fmtDate(o.acquisition_date, true)}<small>captura{o.origin === "captura_campo" ? " declarada por el teléfono" : ""}</small><small>recibida {fmtDate(o.received_at, true)}</small></div>
        <div className="t-body">
          <div className="row gap wrap"><b>{OBS_KIND[o.kind]}</b> · <code>{o.variable}</code>{o.value !== null && <> = <b>{fmtNum(o.value, 6)}</b> {o.unit}{o.uncertainty !== null && ` ± ${fmtNum(o.uncertainty)}`}</>}
            {o.geometry && <span className="badge">{o.geometry.type}</span>}<SimBadge show={o.is_simulated} />
            {a.baseline[o.variable] === o.id && <span className="badge badge-base">Línea base</span>}
            {o.superseded && <span className="badge">Reemplazada (v{o.version})</span>}
            {!o.valid && <span className="badge badge-rs-datos_insuficientes" title={o.invalid_reason ?? ""}>Excluida: {o.invalid_reason}</span>}</div>
          {o.integrity_flags?.length > 0 && <div className="small"><span className="badge badge-int-bad">✘ Integridad</span> {o.integrity_flags.map((f) => INTEGRITY[f] ?? f).join("; ")}</div>}
          <div className="small muted">Origen {ORIGIN[o.origin] ?? o.origin}{o.gps_accuracy_m != null && ` · GPS ±${Math.round(o.gps_accuracy_m)} m`} · Calidad {QUALITY[o.quality]} · {NATURE[o.nature]} · fuente {o.source_code}{o.cloud_cover_pct != null && ` · nubes ${o.cloud_cover_pct}%`}{o.spatial_resolution_m != null && ` · res. ${o.spatial_resolution_m} m`}{o.method && ` · ${o.method}`} · v{o.version}</div>
          {o.notes && <div className="small">{o.notes}</div>}
          {o.evidence.length > 0 && <div className="small">Evidencia: {o.evidence.map((e) => <span key={e.id}><EvidenceLink id={e.id} name={e.filename} /><code title={e.sha256}>{e.sha256.slice(0, 12)}…</code>{" "}
            {e.hash_match === true && <span className="badge badge-int-ok" title="El servidor recalculó el hash y coincide con el del teléfono">✔ hash del teléfono</span>}
            {e.hash_match === false && <span className="badge badge-int-bad">✘ hash distinto al del teléfono</span>} </span>)}</div>}
          {canWrite && !o.superseded && <div className="row gap">
            <button className="btn xs" onClick={() => startCorrect(o)}>Corregir</button>
            {a.baseline[o.variable] !== o.id && o.valid && <button className="btn xs" onClick={() => setBaseline(o)}>Fijar como línea base</button>}
          </div>}
        </div>
      </li>)}</ol>}
  </div>;
}

export function EvidenceLink({ id, name }: { id: string; name: string }) {
  return <button className="link" onClick={async () => { const u = await evidenceUrl(id); window.open(u, "_blank"); }}>{name}</button>;
}

interface CompareResult {
  fecha_a: string; fecha_b: string; dias: number; variable_a: string; variable_b: string; advertencias: string[];
  valor_a?: number; valor_b?: number; diferencia?: number; unidad?: string; incertidumbre_diferencia?: number;
  geometria?: Record<string, number | string>; evidencias_a: string[]; evidencias_b: string[];
}

function Compare({ a }: { a: Area }) {
  const obs = useAsync(() => api.get<Observation[]>(`/areas/${a.id}/observations`), [a.id]);
  const [ia, setIa] = useState("");
  const [ib, setIb] = useState("");
  const [res, setRes] = useState<CompareResult | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [op, setOp] = useState(0.8);
  const [imgs, setImgs] = useState<ImageOverlay[]>([]);
  const list = obs.data ?? [];
  useEffect(() => {
    if (list.length < 2 || ia) return;
    // Por defecto se comparan la primera y la última observación de una misma variable.
    const byVar = new Map<string, Observation[]>();
    for (const o of list) byVar.set(o.variable, [...(byVar.get(o.variable) ?? []), o]);
    const pair = [...byVar.values()].find((v) => v.length >= 2) ?? list;
    setIa(pair[0].id); setIb(pair[pair.length - 1].id);
  }, [list.length]);
  useEffect(() => {
    if (!ia || !ib || ia === ib) { setRes(null); return; }
    setErr(null);
    api.get<CompareResult>(`/areas/${a.id}/compare?a=${ia}&b=${ib}`).then(setRes).catch((e) => setErr(e.message));
  }, [ia, ib]);
  const oa = list.find((o) => o.id === ia), ob = list.find((o) => o.id === ib);
  useEffect(() => {
    let alive = true;
    const pick = (o?: Observation) => o?.image_bounds && o.evidence.find((e) => e.content_type.startsWith("image/"));
    const ea = pick(oa), eb = pick(ob);
    Promise.all([ea ? evidenceUrl(ea.id) : null, eb ? evidenceUrl(eb.id) : null]).then(([ua, ub]) => {
      if (!alive) return;
      const out: ImageOverlay[] = [];
      if (ua && oa?.image_bounds) out.push({ id: `a${ia}`, url: ua, bounds: oa.image_bounds, opacity: 1 });
      if (ub && ob?.image_bounds) out.push({ id: `b${ib}`, url: ub, bounds: ob.image_bounds, opacity: op });
      setImgs(out);
    }).catch(() => setImgs([]));
    return () => { alive = false; };
  }, [ia, ib, op, obs.data]);
  const overlays = useMemo(() => [
    ...(oa?.geometry ? [{ id: "A", geometry: oa.geometry, color: "#f59e0b", label: `A · ${fmtDate(oa.acquisition_date)}` }] : []),
    ...(ob?.geometry ? [{ id: "B", geometry: ob.geometry, color: "#38bdf8", label: `B · ${fmtDate(ob.acquisition_date)}` }] : []),
  ], [oa, ob]);
  if (obs.loading) return <Loading />;
  if (obs.error) return <ErrorBox error={obs.error} onRetry={obs.reload} />;
  if (list.length < 2) return <Empty>Se necesitan al menos dos observaciones vigentes para comparar. Hay {list.length}.</Empty>;
  const imgA = oa?.evidence.find((e) => e.content_type.startsWith("image/"));
  const imgB = ob?.evidence.find((e) => e.content_type.startsWith("image/"));
  const label = (o: Observation) => `${fmtDate(o.acquisition_date)} · ${o.variable}${o.value !== null ? ` = ${fmtNum(o.value)}` : o.geometry ? ` (${o.geometry.type})` : ""}${o.evidence.length ? " · 🖼" : ""}`;
  return <div className="grid-2">
    <div>
      <Card title="Selección de fechas">
        <div className="row gap">
          <Field label="A (antes)"><select value={ia} onChange={(e) => setIa(e.target.value)}>{list.map((o) => <option key={o.id} value={o.id}>{label(o)}</option>)}</select></Field>
          <Field label="B (después)"><select value={ib} onChange={(e) => setIb(e.target.value)}>{list.map((o) => <option key={o.id} value={o.id}>{label(o)}</option>)}</select></Field>
        </div>
        {err && <ErrorBox error={err} />}
        {res && <>
          <dl className="dl">
            <dt>Intervalo</dt><dd>{fmtDate(res.fecha_a)} → {fmtDate(res.fecha_b)} ({fmtNum(res.dias)} días)</dd>
            {res.diferencia !== undefined && <><dt>Diferencia B − A</dt><dd><b>{fmtNum(res.diferencia, 6)} {res.unidad}</b>{res.incertidumbre_diferencia !== undefined && ` ± ${fmtNum(res.incertidumbre_diferencia)}`} ({fmtNum(res.valor_a)} → {fmtNum(res.valor_b)})</dd></>}
            {res.geometria?.tipo === "poligonos" && <><dt>Superficie</dt><dd>{fmtNum(+res.geometria.area_a_ha)} → {fmtNum(+res.geometria.area_b_ha)} ha (Δ {fmtNum(+res.geometria.diferencia_ha)} ha; ganada {fmtNum(+res.geometria.ganada_ha)}, perdida {fmtNum(+res.geometria.perdida_ha)})</dd></>}
            {res.geometria?.tipo === "lineas" && <><dt>Desplazamiento de línea</dt><dd>media {fmtNum(+res.geometria.mean_m)} m · máx. {fmtNum(+res.geometria.max_m)} m · σ {fmtNum(+res.geometria.std_m)} m ({res.geometria.samples} muestras, {res.geometria.crs_metrico})</dd></>}
          </dl>
          {res.advertencias.length > 0 ? <div className="warn"><b>Limitaciones de esta comparación:</b><ul>{res.advertencias.map((w, i) => <li key={i}>{w}</li>)}</ul></div>
            : <p className="small muted">Sin advertencias automáticas. Revise igualmente marea, iluminación y geometría de adquisición.</p>}
        </>}
      </Card>
      {imgA && imgB && oa && ob && <Card title="Comparación visual de imágenes"><ImageCompare a={imgA.id} b={imgB.id} labelA={fmtDate(oa.acquisition_date)} labelB={fmtDate(ob.acquisition_date)} /></Card>}
      {(!imgA || !imgB) && <p className="small muted">La comparación de imágenes requiere una imagen adjunta en ambas observaciones.</p>}
    </div>
    <Card title="Superposición en el mapa" actions={imgs.length > 1 && <label className="row gap small">Opacidad B <input type="range" min={0} max={1} step={0.05} value={op} onChange={(e) => setOp(+e.target.value)} /></label>}>
      <MapView areas={[a]} overlays={overlays} images={imgs} fitBbox={a.bbox} height={460} />
      <p className="small muted"><span className="sw" style={{ background: "#f59e0b" }} /> A (antes) · <span className="sw" style={{ background: "#38bdf8" }} /> B (después)</p>
    </Card>
  </div>;
}

function Indicators({ a, cat }: { a: Area; cat: Record<string, Indicator> }) {
  const { canWrite } = useAuth();
  const { bump } = useRefresh();
  const { inRange } = useTime();
  const notice = useNotice();
  const res = useAsync(() => api.get<IndicatorResult[]>(`/areas/${a.id}/indicators`), [a.id]);
  const vars = useAsync(() => api.get<VariableSeries[]>(`/areas/${a.id}/variables`), [a.id]);
  const rules = useAsync(() => api.get<Rule[]>(`/areas/${a.id}/rules`), [a.id]);
  const [open, setOpen] = useState<string | null>(null);
  const hist = useAsync(() => (open ? api.get<IndicatorResult[]>(`/areas/${a.id}/indicators/${open}/history`) : Promise.resolve([])), [open]);
  const run = async () => {
    try { const r = await api.post<{ alerts: { code: string }[] }>(`/areas/${a.id}/analysis`); notice.ok(`Análisis ejecutado. Alertas nuevas o actualizadas: ${r.alerts.length ? r.alerts.map((x) => x.code).join(", ") : "ninguna"}`); res.reload(); bump(); }
    catch (e) { notice.err((e as Error).message); }
  };
  return <div>
    {notice.node}
    <div className="row between"><p className="muted small">Último cálculo: {res.data?.[0] ? fmtDate(res.data[0].computed_at, true) : "—"}. Cada valor enlaza con sus observaciones de origen.</p>
      {canWrite && <button className="btn primary sm" onClick={run}>Ejecutar análisis</button>}</div>
    {res.loading ? <Loading /> : !res.data?.length ? <Empty>Sin resultados. Ejecute el análisis.</Empty> :
      <table className="tbl">
        <thead><tr><th>Indicador</th><th>Clase</th><th>Estado</th><th>Valor</th><th>Referencia</th><th>Naturaleza</th><th>Medido</th><th>Método</th><th /></tr></thead>
        <tbody>{res.data.map((r) => { const i = cat[r.indicator_code]; return [
          <tr key={r.id}>
            <td><b>{i?.name ?? r.indicator_code}</b><div className="small muted">{r.indicator_code}</div></td>
            <td className="small">{i ? CATEGORY[i.category] : ""}</td>
            <td><ResultBadge s={r.status} /></td>
            <td>{r.value !== null ? <><b>{fmtNum(r.value, 5)}</b> {r.unit}{r.uncertainty !== null && <span className="muted"> ± {fmtNum(r.uncertainty, 3)}</span>}</> : "—"}</td>
            <td>{fmtNum(r.reference_value)}</td><td className="small">{r.status === "datos_insuficientes" ? "—" : NATURE[r.nature]}</td><td className="small">{fmtDate(r.measured_at)}</td>
            <td className="small"><code>{r.method_version}</code></td>
            <td><button className="btn xs" onClick={() => setOpen(open === r.indicator_code ? null : r.indicator_code)}>{open === r.indicator_code ? "Cerrar" : "Detalle"}</button></td>
          </tr>,
          open === r.indicator_code && <tr key={r.id + "d"} className="detail"><td colSpan={9}>
            <div className="grid-2">
              <div className="small">
                {i && <><p><b>Fórmula:</b> {i.formula}</p><p><b>Método:</b> {i.method} · <b>Fuente:</b> {i.source}</p><p><b>Incertidumbre:</b> {i.uncertainty}</p><p><b>Limitaciones:</b> {i.limitations}</p><p><b>Requisitos:</b> {i.requirements}</p></>}
                {Object.keys(r.details).length > 0 && <pre className="json">{JSON.stringify(r.details, null, 2)}</pre>}
                <p><b>Observaciones de origen:</b> {r.input_observation_ids.map((x) => <code key={x}>{x.slice(0, 8)} </code>)}</p>
              </div>
              <div><h4>Evolución del indicador</h4>{hist.loading ? <Loading /> : <HistoryChart unit={r.unit} rows={(hist.data ?? []).filter((h) => h.measured_at).map((h) => ({ t: toTs(h.measured_at!), v: h.value }))} />}</div>
            </div>
          </td></tr>,
        ]; })}</tbody>
      </table>}
    <h3 style={{ margin: "18px 0 10px" }}>Series temporales</h3>
    {vars.data?.filter((v) => v.numeric).length === 0 && <p className="muted">No hay variables numéricas.</p>}
    <div className="grid-2">{vars.data?.filter((v) => v.numeric).map((v) => {
      const rule = rules.data?.find((r) => r.enabled && cat[r.indicator_code]?.variable === v.variable && cat[r.indicator_code]?.algorithm === "last_value");
      return <Card key={v.variable} title={`${v.variable} (${v.unit || "—"}) · ${v.points.length} valores`}><SeriesChart s={v} baselineId={a.baseline[v.variable]} threshold={rule?.threshold} inRange={inRange} /></Card>;
    })}</div>
  </div>;
}

function Rules({ a, cat }: { a: Area; cat: Record<string, Indicator> }) {
  const { canWrite } = useAuth();
  const notice = useNotice();
  const rules = useAsync(() => api.get<Rule[]>(`/areas/${a.id}/rules`), [a.id]);
  const sug = useAsync(() => api.get<{ indicator_code: string; indicator_name: string; unit: string; operator: string; threshold: number; level: string; alert_type: string; nota: string }[]>(`/areas/${a.id}/rules/suggested`), [a.id]);
  const blank = { name: "", indicator_code: a.indicators[0] ?? "", operator: "gt", threshold: "", level: "preventiva", alert_type: "umbral_superado", recommended_action: "" };
  const [f, setF] = useState(blank);
  const add = async (e?: FormEvent, body?: Record<string, unknown>) => {
    e?.preventDefault();
    try { await api.post(`/areas/${a.id}/rules`, body ?? { ...f, threshold: Number(f.threshold) }); notice.ok("Regla guardada. Se aplicará en el próximo análisis u observación."); setF(blank); rules.reload(); }
    catch (x) { notice.err((x as Error).message); }
  };
  const set = (k: keyof typeof f) => (e: { target: { value: string } }) => setF({ ...f, [k]: e.target.value });
  return <div className="grid-2">
    <div>
      {notice.node}
      <Card title="Reglas de alerta configuradas">
        {rules.data?.length === 0 ? <Empty>Sin reglas. Las alertas solo se generan a partir de reglas explícitas.</Empty> :
          <table className="tbl compact"><thead><tr><th>Regla</th><th>Condición</th><th>Nivel</th><th>Tipo</th><th>Estado</th><th /></tr></thead>
            <tbody>{rules.data?.map((r) => <tr key={r.id} className={r.enabled ? "" : "muted"}>
              <td>{r.name}</td><td><code>{r.indicator_code}</code> {OPERATOR[r.operator]} {r.threshold} {cat[r.indicator_code]?.unit}</td>
              <td><LevelBadge level={r.level} /></td><td className="small">{ALERT_TYPE[r.alert_type] ?? r.alert_type}</td><td>{r.enabled ? "Activa" : "Desactivada"}</td>
              <td>{canWrite && r.enabled && <button className="btn xs" onClick={async () => { await api.del(`/rules/${r.id}`); rules.reload(); }}>Desactivar</button>}</td>
            </tr>)}</tbody></table>}
      </Card>
      {sug.data && sug.data.length > 0 && <Card title="Reglas sugeridas por el catálogo">
        <p className="small muted">{sug.data[0].nota}.</p>
        <ul className="plain">{sug.data.map((s) => <li key={s.indicator_code} className="row between">
          <span><b>{s.indicator_name}</b> {OPERATOR[s.operator]} {s.threshold} {s.unit} → <LevelBadge level={s.level} /></span>
          {canWrite && <button className="btn xs" onClick={() => add(undefined, { name: `${s.indicator_name} ${OPERATOR[s.operator]} ${s.threshold}`, indicator_code: s.indicator_code, operator: s.operator, threshold: s.threshold, level: s.level, alert_type: s.alert_type })}>Aplicar</button>}
        </li>)}</ul>
      </Card>}
    </div>
    {canWrite && <Card title="Nueva regla">
      <form onSubmit={add}>
        <Field label="Nombre *"><input required minLength={2} value={f.name} onChange={set("name")} /></Field>
        <Field label="Indicador *"><select value={f.indicator_code} onChange={set("indicator_code")}>{a.indicators.map((c) => <option key={c} value={c}>{cat[c]?.name ?? c} ({cat[c]?.unit})</option>)}</select></Field>
        <div className="row gap">
          <Field label="Operador"><select value={f.operator} onChange={set("operator")}>{Object.entries(OPERATOR).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></Field>
          <Field label={`Umbral * (${cat[f.indicator_code]?.unit ?? ""})`}><input type="number" step="any" required value={f.threshold} onChange={set("threshold")} /></Field>
          <Field label="Nivel"><select value={f.level} onChange={set("level")}>{Object.entries(LEVEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></Field>
        </div>
        <Field label="Tipo de alerta"><select value={f.alert_type} onChange={set("alert_type")}>{Object.entries(ALERT_TYPE).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></Field>
        <Field label="Acción recomendada" hint="Si se deja vacía, se recomienda inspección o estudio especializado"><textarea rows={2} value={f.recommended_action} onChange={set("recommended_action")} /></Field>
        <button className="btn primary">Guardar regla</button>
      </form>
    </Card>}
  </div>;
}

function AreaAlerts({ a }: { a: Area }) {
  const alerts = useAsync(() => api.get<Alert[]>(`/alerts?area_id=${a.id}`), [a.id]);
  const plans = useAsync(() => api.get<Plan[]>(`/plans?area_id=${a.id}`), [a.id]);
  return <div className="grid-2">
    <Card title="Alertas">
      {alerts.data?.length === 0 ? <Empty>Sin alertas.</Empty> : <ul className="plain">{alerts.data?.map((x) => <li key={x.id}>
        <Link to={`/alertas/${x.id}`} className="mini-alert"><LevelBadge level={x.level} /> <AlertStatusBadge s={x.status} /> <b>{x.code}</b> {x.title}<br /><small className="muted">{fmtDate(x.created_at, true)} · {ALERT_TYPE[x.alert_type]}</small></Link></li>)}</ul>}
    </Card>
    <Card title="Planes de acción" actions={<Link className="btn sm" to={`/planes?nuevo=${a.id}`}>+ Plan sin alerta</Link>}>
      {plans.data?.length === 0 ? <Empty>Sin planes.</Empty> : <ul className="plain">{plans.data?.map((p) => <li key={p.id}>
        <Link to={`/planes/${p.id}`}><PlanStatusBadge s={p.status} /> <b>{p.code}</b> {p.title}</Link></li>)}</ul>}
    </Card>
  </div>;
}

function History({ a }: { a: Area }) {
  const h = useAsync(() => api.get<{ at: string; tipo: string; usuario: string; accion: string; entidad: string; detalle: unknown }[]>(`/areas/${a.id}/history`), [a.id]);
  if (h.loading) return <Loading />;
  return <table className="tbl compact">
    <thead><tr><th>Fecha (UTC)</th><th>Tipo</th><th>Acción</th><th>Usuario</th><th>Detalle</th></tr></thead>
    <tbody>{h.data?.map((e, i) => <tr key={i}><td className="nowrap">{fmtDate(e.at, true)}</td><td>{e.tipo}</td><td>{e.accion}</td><td>{e.usuario}</td>
      <td className="small"><code className="wrap">{typeof e.detalle === "string" ? e.detalle : JSON.stringify(e.detalle).slice(0, 220)}</code></td></tr>)}</tbody>
  </table>;
}

export function Exports({ a }: { a: Area }) {
  const notice = useNotice();
  const dl = (p: string, n: string) => api.download(p, n).catch((e) => notice.err(e.message));
  return <Card title="Informes y conjuntos de datos">
    {notice.node}
    <div className="row gap wrap">
      <button className="btn primary" onClick={() => dl(`/areas/${a.id}/report.pdf`, `${a.code}_informe.pdf`)}>Informe técnico (PDF)</button>
      <button className="btn" onClick={() => dl(`/areas/${a.id}/export/observations.csv`, `${a.code}_observaciones.csv`)}>Observaciones (CSV)</button>
      <button className="btn" onClick={() => dl(`/areas/${a.id}/export/indicators.csv`, `${a.code}_indicadores.csv`)}>Indicadores (CSV)</button>
      <button className="btn" onClick={() => dl(`/areas/${a.id}/export/alerts.csv`, `${a.code}_alertas.csv`)}>Alertas (CSV)</button>
      <button className="btn" onClick={() => dl(`/areas/${a.id}/export/geojson`, `${a.code}.geojson`)}>Geometrías (GeoJSON)</button>
    </div>
    <h4>Expediente verificable</h4>
    <div className="row gap wrap">
      <button className="btn primary" onClick={() => dl(`/areas/${a.id}/expediente.zip`, `${a.code}_expediente.zip`)}>Expediente completo (ZIP con evidencias)</button>
      <button className="btn" onClick={() => dl(`/areas/${a.id}/expediente.json`, `${a.code}_expediente.json`)}>Expediente (JSON firmado)</button>
      <button className="btn" onClick={() => dl(`/areas/${a.id}/expediente.pdf`, `${a.code}_expediente.pdf`)}>Expediente (PDF)</button>
      <a className="btn" href="/verificador.html" target="_blank" rel="noopener">Abrir el verificador público</a>
    </div>
    <p className="small muted">El expediente incluye cada observación con su hash, origen, fecha de captura, fecha de recepción e historial de versiones, en una cadena de registros firmada. Cualquiera puede comprobarlo en el verificador público, sin cuenta.</p>
    <p className="small muted">El PDF incluye identificación, periodo, fuentes, indicadores, cambios, gráficos, alertas, limitaciones, recomendaciones y planes. Toda cifra del CSV de indicadores lleva los identificadores de sus observaciones de origen y la versión del método.</p>
  </Card>;
}
