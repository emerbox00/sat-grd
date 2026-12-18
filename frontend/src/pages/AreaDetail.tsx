import { L } from "../i18n";
import { FormEvent, useEffect, useMemo, useState } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { api, evidenceUrl } from "../api";
import { HistoryChart, SeriesChart } from "../components/Charts";
import EnvironmentTab from "../components/Environment";
import Participants from "../components/Participants";
import TimelineTab from "../components/Timeline";
import ImageCompare from "../components/ImageCompare";
import AreaTools, { ToolCard, ToolsSummary } from "../components/Monitor";
import { FileCheck2 } from "lucide-react";
import MapView, { DrawMode, ImageOverlay } from "../components/MapView";
import { AlertStatusBadge, Card, Empty, ErrorBox, Field, Help, LevelBadge, Loading, ResultBadge, SimBadge, Tabs, useNotice, InfoTip } from "../components/ui";
import { useAuth, useRefresh, useTime } from "../context";
import { archiveArea, deleteArea, isOwner } from "../areaActions";
import { useAsync } from "../hooks";
import { DomainIcon, DomainPicker } from "../domains";
import HazardPicker, { HazardTags } from "../components/HazardPicker";
import ReportView, { type Report } from "../components/ReportView";
import { EventsTab, NoticesTab, RiskMapTab } from "../components/AreaRisk";
import { ALERT_TYPE, CATEGORY, DOMAIN, INTEGRITY, LEVEL, NATURE, OBS_KIND, OPERATOR, ORIGIN, QUALITY, fmtDate, fmtNum, toTs } from "../labels";
import type { Alert, Area, Geometry, Indicator, IndicatorResult, Observation, Rule, VariableSeries } from "../types";

const VARIABLES: [string, string, string][] = [
  ["desplazamiento_vertical_mm", "mm", L("Desplazamiento vertical (GNSS, nivelación, InSAR externo)", "Vertical displacement (GNSS, levelling, external InSAR)")],
  ["ndvi_medio", "adimensional", L("NDVI medio de la parcela", "Mean NDVI of the plot")],
  ["condicion_inspeccion", "1-5", L("Condición asignada en inspección", "Condition assigned at inspection")],
  ["superficie_edificada_ha", "ha", L("Superficie edificada", "Built-up area")],
  ["linea_costa", "", L("Línea de costa o margen (geometría lineal)", "Shoreline or bank (line geometry)")],
  ["zona_afectada", "", L("Zona afectada (polígono)", "Affected zone (polygon)")],
  ["superficie_agua", "", L("Superficie de agua (polígono)", "Water surface (polygon)")],
];

const GEOM: Record<string, string> = { Polygon: L("Polígono", "Polygon"), MultiPolygon: L("Varios polígonos", "Multipolygon"), LineString: L("Línea", "Line"), MultiLineString: L("Varias líneas", "Multiline"), Point: L("Punto", "Point") };

export default function AreaDetail() {
  const { id } = useParams();
  // «Editar» desde la lista de áreas abre la ficha técnica ya en modo de edición.
  const [params] = useSearchParams();
  const editing = params.get("editar") === "1";
  const area = useAsync(() => api.get<Area>(`/areas/${id}`), [id]);
  const cat = useAsync(() => api.get<{ indicators: Indicator[] }>("/catalog/indicators"), []);
  if (area.error) return <ErrorBox error={area.error} onRetry={area.reload} />;
  if (!area.data || !cat.data) return <Loading />;
  const a = area.data;
  const catIdx = Object.fromEntries(cat.data.indicators.map((i) => [i.code, i]));
  return <div className="page">
    <div className="page-h">
      <p className="crumbs"><Link to="/areas">{L("Áreas", "Areas")}</Link> / {a.code}</p>
      <h1>{a.name} <SimBadge show={a.is_simulated} /></h1>
      {a.hazards && a.hazards.length > 0 && <p className="hz-head"><HazardTags codes={a.hazards} /></p>}
      <p className="muted">{DOMAIN[a.domain]} · {GEOM[a.geometry_type] ?? a.geometry_type} · {a.observation_type || L("sin tipo", "no type")} · {a.stats?.observaciones ?? 0} {L("observaciones", "observations")} · {a.stats?.alertas_activas ?? 0} {L("alertas activas", "active alerts")}</p>
    </div>
    <Tabs initial={editing ? "ficha" : (a.stats?.observaciones ?? 0) > 0 ? "linea" : "ficha"} tabs={[
      { id: "linea", label: L("Línea de tiempo", "Timeline"), content: () => <><ToolsSummary a={a} /><TimelineTab a={a} footer={<AreaTools a={a} expediente={<ExpedienteBar a={a} />} />} /></> },
      { id: "informe", label: L("Informe", "Report"), content: () => <ReportTab a={a} cat={catIdx} /> },
      { id: "mapa", label: L("Mapa de riesgo", "Risk map"), content: () => <RiskMapTab a={a} /> },
      { id: "avisos", label: L("Avisos", "Notices"), content: () => <NoticesTab a={a} /> },
      { id: "eventos", label: L("Eventos ocurridos", "Past events"), content: () => <EventsTab a={a} /> },
      { id: "gente", label: L("Participantes", "Participants"), content: () => <Participants a={a} /> },
      { id: "ficha", label: L("Ficha técnica", "Profile"), content: () => <Ficha a={a} onChange={area.reload} cat={catIdx} startEdit={editing} /> },
      { id: "obs", label: L("Registros", "Records"), content: () => <Observations a={a} onChange={area.reload} /> },
      { id: "env", label: L("Clima y relieve", "Climate and relief"), content: () => <EnvironmentTab a={a} /> },
      { id: "cmp", label: L("Comparar fechas", "Compare dates"), content: () => <Compare a={a} /> },
      { id: "ind", label: L("Indicadores", "Indicators"), content: () => <Indicators a={a} cat={catIdx} /> },
      { id: "rules", label: L("Umbrales y reglas", "Thresholds and rules"), content: () => <Rules a={a} cat={catIdx} /> },
      { id: "alerts", label: L("Alertas", "Alerts"), content: () => <AreaAlerts a={a} /> },
      { id: "hist", label: L("Historial", "History"), content: () => <History a={a} /> },
      { id: "exp", label: L("Expediente", "Case file"), content: () => <Exports a={a} /> },
    ]} />
  </div>;
}

function Ficha({ a, onChange, cat, startEdit = false }: { a: Area; onChange: () => void; cat: Record<string, Indicator>; startEdit?: boolean }) {
  const { canWrite, user } = useAuth();
  const nav = useNavigate();
  const notice = useNotice();
  const { canWrite: cw } = useAuth();
  const [edit, setEdit] = useState(startEdit && cw);
  const [mode, setMode] = useState<DrawMode>(null);
  // Archivar y eliminar: solo quien creó el área.
  const owner = isOwner(a, user?.id);
  const [hz, setHz] = useState<string[]>(a.hazards ?? []);
  const [f, setF] = useState({ domain: a.domain, name: a.name, responsible: a.responsible, purpose: a.purpose, periodicity_days: a.periodicity_days ?? "", country: a.country, admin_location: a.admin_location, observation_type: a.observation_type });
  const save = async (body: Record<string, unknown>) => {
    try {
      const r = await api.patch<Area>(`/areas/${a.id}`, body);
      const act = r.activacion;
      const extra = !act ? "" : act.lanzado ? L(" Se lanzó el análisis del pasado con lo que piden las amenazas; su avance se ve en «Analizar el pasado».", " The past analysis for the chosen hazards was started; see its progress under “Analyse the past”.")
        : act.ocupada ? L(" Ya hay un análisis en curso: cuando termine, lance el de las amenazas nuevas desde «Analizar el pasado».", " An analysis is already running: when it ends, start the one for the new hazards from “Analyse the past”.")
        : act.area_grande ? L(" El área es demasiado grande para analizar imágenes automáticamente.", " The area is too large to analyse imagery automatically.") : "";
      notice.ok(L("Cambios guardados y registrados en el historial.", "Changes saved and recorded in the history.") + extra); setEdit(false); onChange();
    }
    catch (e) { notice.err((e as Error).message); }
  };
  const m = a.metrics;
  return <div className="grid-2">
    <div>
      {notice.node}
      <Card title={L("Identificación", "Identification")} actions={canWrite && <button className="btn sm" onClick={() => setEdit(!edit)}>{edit ? L("Cancelar", "Cancel") : L("Editar metadatos", "Edit metadata")}</button>}>
        {edit ? <form onSubmit={(e) => { e.preventDefault(); save({ ...f, hazards: hz, periodicity_days: f.periodicity_days ? +f.periodicity_days : null }); }}>
          <DomainPicker label={L("Dominio: dónde se ubica lo que se observa", "Domain: where what you observe belongs")} value={f.domain} onChange={(d) => { setF({ ...f, domain: d }); if (d !== f.domain) setHz([]); }} />
          <HazardPicker domain={f.domain} value={hz} onChange={setHz} />
          {f.domain !== a.domain && <p className="small muted">{L("Al cambiar el dominio se agregan los indicadores del nuevo; los que ya tenía se conservan para no perder su serie. El cambio queda en el historial.", "Changing the domain adds the new domain's indicators; the existing ones are kept so their series is not lost. The change is recorded in the history.")}</p>}
          {(["name", "observation_type", "country", "admin_location", "responsible"] as const).map((k) =>
            <Field key={k} label={{ name: L("Nombre", "Name"), observation_type: L("Tipo de observación", "Observation type"), country: L("País", "Country"), admin_location: L("Localización administrativa", "Administrative location"), responsible: L("Responsable", "Owner") }[k]}>
              <input value={f[k]} onChange={(e) => setF({ ...f, [k]: e.target.value })} /></Field>)}
          <Field label={L("Periodicidad (días)", "Frequency (days)")}><input type="number" value={f.periodicity_days} onChange={(e) => setF({ ...f, periodicity_days: e.target.value })} /></Field>
          <Field label={L("Finalidad", "Purpose")}><textarea value={f.purpose} onChange={(e) => setF({ ...f, purpose: e.target.value })} /></Field>
          <button className="btn primary">{L("Guardar", "Save")}</button>
        </form> : <dl className="dl">
          <dt>{L("Identificador", "Identifier")}</dt><dd><code>{a.id}</code> · {a.code}</dd>
          <dt>{L("Dominio", "Domain")}</dt><dd><DomainIcon domain={a.domain} /> {DOMAIN[a.domain]}</dd>
          <dt>{L("Amenazas", "Hazards")}</dt><dd>{a.hazards?.length ? <HazardTags codes={a.hazards} /> : <span className="muted">{L("sin elegir", "not chosen")}{canWrite && <> · <button type="button" className="link" onClick={() => setEdit(true)}>{L("elegir", "choose")}</button></>}</span>}</dd>
          <dt>{L("Localización", "Location")}</dt><dd>{[a.country, a.admin_location].filter(Boolean).join(" · ") || "—"}</dd>
          <dt>{L("Responsable", "Owner")}</dt><dd>{a.responsible || "—"}</dd>
          <dt>{L("Finalidad", "Purpose")}</dt><dd>{a.purpose || "—"}</dd>
          <dt>{L("Periodicidad", "Frequency")}</dt><dd>{a.periodicity_days ? `${a.periodicity_days} ${L("días", "days")}` : L("no definida", "not set")}</dd>
          <dt>{L("Monitoreo", "Monitoring")}</dt><dd>{fmtDate(a.monitoring_start)} → {fmtDate(a.monitoring_end)}</dd>
          <dt>{L("Creada", "Created")}</dt><dd>{fmtDate(a.created_at, true)}</dd>
          <dt>{L("Fuentes", "Sources")}</dt><dd>{a.source_codes.join(", ")}</dd>
        </dl>}
      </Card>
      <Card title={<>{L("Geometría y medidas", "Geometry and measurements")} <Help text={L("Superficie, perímetro y longitud geodésicos sobre el elipsoide WGS 84. Las distancias entre geometrías usan el CRS métrico indicado.", "Geodesic area, perimeter and length on the WGS 84 ellipsoid. Distances between geometries use the metric CRS shown.")} /></>}>
        <dl className="dl">
          <dt>{L("Tipo / CRS", "Type / CRS")}</dt><dd>{a.geometry_type} · {a.crs}</dd>
          <dt>{L("CRS métrico", "Metric CRS")}</dt><dd><code>{a.metric_crs}</code></dd>
          {m && m.area_m2 > 0 && <><dt>{L("Superficie", "Area")}</dt><dd>{fmtNum(m.area_m2 / 1e4, 6)} ha ({fmtNum(m.area_m2, 7)} m²)</dd><dt>{L("Perímetro", "Perimeter")}</dt><dd>{fmtNum(m.perimeter_m, 6)} m</dd></>}
          {m && m.length_m > 0 && <><dt>{L("Longitud", "Length")}</dt><dd>{fmtNum(m.length_m, 6)} m</dd></>}
          <dt>{L("Extensión", "Extent")}</dt><dd className="small">{a.bbox.map((v) => v.toFixed(5)).join(", ")} {L("(O, S, E, N)", "(W, S, E, N)")}</dd>
        </dl>
        <h4>{L("Línea base", "Baseline")}</h4>
        {Object.keys(a.baseline).length === 0 ? <p className="small muted">{L("No fijada: se usa la primera observación válida de cada variable. Puede fijarla desde la pestaña Observaciones.", "Not set: the first valid observation of each variable is used. You can set it from the Observations tab.")}</p> :
          <ul className="plain small">{Object.entries(a.baseline).map(([v, o]) => <li key={v}>{v}: {L("observación", "observation")} <code>{o.slice(0, 8)}</code></li>)}</ul>}
        <h4>{L("Indicadores activos", "Active indicators")}</h4>
        <ul className="plain small">{a.indicators.map((c) => <li key={c}>{cat[c]?.name ?? c} <span className="muted">({c})</span></li>)}</ul>
      </Card>
      <Availability a={a} />
      {owner && <div className="row gap owner-actions">
        <button type="button" className="btn sm" onClick={async () => { try { if (await archiveArea(a)) nav("/areas"); } catch (e) { notice.err((e as Error).message); } }}>{L("Archivar área", "Archive area")}</button>
        <button type="button" className="btn danger sm" onClick={async () => { try { if (await deleteArea(a)) nav("/areas"); } catch (e) { notice.err((e as Error).message); } }}>{L("Eliminar área", "Delete area")}</button>
      </div>}
    </div>
    <Card title={L("Mapa del área", "Area map")} actions={canWrite && <div className="row gap">
      {([["polygon", L("Redibujar polígono", "Redraw polygon")], ["line", L("Redibujar línea", "Redraw line")], ["point", L("Mover punto", "Move point")]] as const).map(([k, l]) =>
        <button key={k} className={`btn sm ${mode === k ? "primary" : ""}`} onClick={() => setMode(mode === k ? null : k)}>{l}</button>)}</div>}>
      <MapView areas={[a]} fitBbox={a.bbox} height={460}
        draw={{ mode, onCancel: () => setMode(null), onComplete: (g: Geometry) => { setMode(null); if (confirm(L("¿Reemplazar la geometría del área? La anterior queda en el historial.", "Replace the area geometry? The previous one stays in the history."))) save({ geometry: g }); } }} />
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
  return <Card title={<>{L("Disponibilidad de escenas Sentinel-2 L2A", "Sentinel-2 L2A scene availability")} <Help text={L("Consulta en vivo al catálogo STAC de Copernicus Data Space sobre la extensión del área. Fase 1: solo catálogo; la descarga y el procesamiento llegan en la Fase 2.", "Live query to the Copernicus Data Space STAC catalog over the area extent. This view lists scenes only; the past analysis tab processes them.")} /></>}>
    <div className="row gap wrap">
      <input type="date" value={from} max={to} onChange={(e) => setFrom(e.target.value)} aria-label={L("Desde", "From")} />
      <input type="date" value={to} max={today} onChange={(e) => setTo(e.target.value)} aria-label={L("Hasta", "To")} />
      <button className="btn sm" onClick={search} disabled={busy}>{busy ? L("Consultando…", "Querying…") : L("Consultar catálogo", "Query catalog")}</button>
    </div>
    {err && <ErrorBox error={err} />}
    {res && (res.n === 0 ? <p className="muted small">{L("El catálogo no devolvió escenas para ese periodo.", "The catalog returned no scenes for that period.")}</p> :
      <table className="tbl compact"><thead><tr><th>{L("Adquisición (UTC)", "Acquisition (UTC)")}</th><th>{L("Nubosidad", "Cloud cover")}</th><th>{L("Plataforma", "Platform")}</th><th>{L("Producto", "Product")}</th></tr></thead>
        <tbody>{res.items.map((s) => <tr key={s.id}><td className="nowrap">{fmtDate(s.fecha, true)}</td>
          <td>{s.nubosidad != null ? `${fmtNum(s.nubosidad, 3)} %` : "—"}</td><td>{s.plataforma ?? "—"}</td><td className="small"><code className="wrap">{s.id}</code></td></tr>)}</tbody></table>)}
    {res && <p className="small muted">{L(L("Fuente", "Source"), "Source")}: {res.fuente}. {L("Se muestran hasta 20 escenas. Resolución nominal 10/20/60 m según banda.", "Up to 20 scenes are shown. Nominal resolution 10/20/60 m by band.")}</p>}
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
      notice.ok(`${correcting ? L("Corrección registrada como versión ", "Correction recorded as version ") + r.observation.version : L("Observación registrada", "Observation recorded")}. ${r.alerts.length ? `${L(L("Alertas", "Alerts"), "Alerts")}: ${r.alerts.map((x) => `${x.code} (${LEVEL[x.level]})`).join(", ")}` : L("Sin alertas nuevas.", "No new alerts.")}`);
      setF({ ...emptyObs }); setGeom(null); setFile(null); setCorrecting(null); setOpen(false);
      obs.reload(); onChange(); bump();
    } catch (x) { notice.err((x as Error).message); } finally { setBusy(false); }
  };
  const importCsv = async (file: File) => {
    try { const r = await api.upload<{ importadas: number; alerts: unknown[] }>(`/areas/${a.id}/observations/import-csv`, file); notice.ok(L(`${r.importadas} filas importadas; ${r.alerts.length} alertas afectadas`, `${r.importadas} rows imported; ${r.alerts.length} alerts affected`)); obs.reload(); onChange(); bump(); }
    catch (e) { notice.err((e as Error).message); }
  };
  const setBaseline = async (o: Observation) => {
    try { await api.put(`/areas/${a.id}/baseline`, { variable: o.variable, observation_id: o.id }); notice.ok(L(`Línea base de «${o.variable}» fijada en ${fmtDate(o.acquisition_date)}`, `Baseline for “${o.variable}” set at ${fmtDate(o.acquisition_date)}`)); onChange(); }
    catch (e) { notice.err((e as Error).message); }
  };
  const list = (obs.data ?? []).filter((o) => inRange(o.acquisition_date));
  const set = (k: keyof typeof f) => (e: { target: { value: string } }) => setF({ ...f, [k]: e.target.value });
  const preview = useMemo(() => (geom ? [{ id: "g", geometry: geom, color: "#38bdf8" }] : []), [geom]);

  return <div>
    {notice.node}
    <div className="row between wrap">
      <label className="chk"><input type="checkbox" checked={sup} onChange={(e) => setSup(e.target.checked)} /> {L("Mostrar versiones reemplazadas", "Show replaced versions")}</label>
      {canWrite && <div className="row gap">
        <label className="btn sm">{L("Importar CSV", "Import CSV")}<input type="file" accept=".csv,text/csv" hidden onChange={(e) => e.target.files?.[0] && importCsv(e.target.files[0])} /></label>
        <Help text={L("Columnas: fecha_adquisicion, variable, valor (obligatorias); unidad, tipo, calidad, incertidumbre, nubosidad_pct, resolucion_m, naturaleza, metodo, notas, fuente. Si una fila falla no se importa ninguna.", "Columns: fecha_adquisicion, variable, valor (required); unidad, tipo, calidad, incertidumbre, nubosidad_pct, resolucion_m, naturaleza, metodo, notas, fuente. If one row fails, none are imported.")} />
        <button className="btn primary sm" onClick={() => { setOpen(!open); setCorrecting(null); setF({ ...emptyObs }); setGeom(null); }}>{open ? L("Cerrar formulario", "Close form") : L("+ Registrar observación", "+ Record observation")}</button>
      </div>}
    </div>
    {open && <Card title={correcting ? L(`Corregir observación (se creará la versión ${correcting.version + 1}; la original se conserva)`, `Correct observation (version ${correcting.version + 1} will be created; the original is kept)`) : L("Nueva observación", "New observation")}>
      <form onSubmit={submit} className="grid-2">
        <div>
          <div className="row gap">
            <Field label={L("Tipo", "Type")}><select value={f.kind} onChange={set("kind")}>{Object.entries(OBS_KIND).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></Field>
            <Field label={L("Variable *", "Variable *")} hint={L("minúsculas y _", "lowercase and _")}><input list="vars" required value={f.variable} onChange={(e) => { const v = VARIABLES.find((x) => x[0] === e.target.value); setF({ ...f, variable: e.target.value, unit: v ? v[1] : f.unit }); }} />
              <datalist id="vars">{VARIABLES.map(([v, , d]) => <option key={v} value={v}>{d}</option>)}</datalist></Field>
          </div>
          <div className="row gap">
            <Field label={L("Valor", "Value")}><input type="number" step="any" value={f.value} onChange={set("value")} /></Field>
            <Field label={L("Unidad", "Unit")}><input value={f.unit} onChange={set("unit")} /></Field>
            <Field label={L("Incertidumbre (±)", "Uncertainty (±)")} info={<InfoTip term="incertidumbre" />}><input type="number" step="any" min={0} value={f.uncertainty} onChange={set("uncertainty")} /></Field>
          </div>
          <div className="row gap">
            <Field label={L("Fecha de adquisición *", "Acquisition date *")} hint={L("Fecha de la toma, no del procesamiento (UTC)", "Date the data was taken, not processed (UTC)")}><input type="datetime-local" required value={f.acquisition_date} onChange={set("acquisition_date")} /></Field>
            <Field label={L("Calidad", "Quality")}><select value={f.quality} onChange={set("quality")}>{Object.entries(QUALITY).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></Field>
          </div>
          <div className="row gap">
            <Field label={L("Nubosidad (%)", "Cloud cover (%)")}><input type="number" min={0} max={100} value={f.cloud_cover_pct} onChange={set("cloud_cover_pct")} /></Field>
            <Field label={L("Resolución (m)", "Resolution (m)")}><input type="number" step="any" min={0} value={f.spatial_resolution_m} onChange={set("spatial_resolution_m")} /></Field>
            <Field label={L("Naturaleza", "Nature")}><select value={f.nature} onChange={set("nature")}>{Object.entries(NATURE).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></Field>
          </div>
          <Field label={L("Fuente", "Source")}><select value={f.source_code} onChange={set("source_code")}>{["manual", "gnss_topo", "copernicus_stac"].map((s) => <option key={s}>{s}</option>)}</select></Field>
          <Field label={L("Método", "Method")}><input value={f.method} onChange={set("method")} placeholder={L("p. ej., GNSS estático, digitalización", "e.g. static GNSS, digitizing")} /></Field>
          <Field label={L("Notas", "Notes")}><textarea rows={2} value={f.notes} onChange={set("notes")} /></Field>
          <Field label={L("Archivo de evidencia (imagen, PDF, CSV)", "Evidence file (image, PDF, CSV)")}><input type="file" accept="image/png,image/jpeg,image/webp,image/tiff,application/pdf,text/csv" onChange={(e) => setFile(e.target.files?.[0] ?? null)} /></Field>
          <label className="chk"><input type="checkbox" checked={f.useBounds} onChange={(e) => setF({ ...f, useBounds: e.target.checked })} /> {L("Georreferenciar la imagen con la extensión del área", "Georeference the image with the area extent")}</label>
          <button className="btn primary" disabled={busy}>{busy ? L("Guardando…", "Saving…") : correcting ? L("Guardar corrección", "Save correction") : L("Registrar", "Record")}</button>
        </div>
        <div>
          <p className="small muted">{L("Geometría opcional (línea de costa, zona afectada, superficie de agua…)", "Optional geometry (shoreline, affected zone, water surface…)")}</p>
          <div className="row gap">{([["line", L("Línea", "Line")], ["polygon", L("Polígono", "Polygon")], ["point", L("Punto", "Point")]] as const).map(([k, l]) => <button type="button" key={k} className={`btn sm ${mode === k ? "primary" : ""}`} onClick={() => setMode(mode === k ? null : k)}>{l}</button>)}
            {geom && <button type="button" className="btn sm" onClick={() => setGeom(null)}>{L("Quitar", "Remove")}</button>}</div>
          <MapView areas={[a]} overlays={preview} fitBbox={a.bbox} height={340} draw={{ mode, onComplete: (g) => { setGeom(g); setMode(null); }, onCancel: () => setMode(null) }} />
        </div>
      </form>
    </Card>}
    {obs.error ? <ErrorBox error={obs.error} onRetry={obs.reload} /> : obs.loading ? <Loading /> : list.length === 0 ? <Empty>{obs.data?.length ? L("Sin observaciones en la ventana temporal seleccionada.", "No observations in the selected time window.") : L("Sin observaciones registradas.", "No recorded observations.")} {L("Registre al menos dos con fechas distintas para comparar.", "Record at least two with different dates to compare.")}</Empty> :
      <ol className="timeline">{list.slice().reverse().map((o) => <li key={o.id} className={`${o.superseded ? "superseded" : ""} ${o.valid ? "" : "invalid"}`}>
        <div className="t-date">{fmtDate(o.acquisition_date, true)}<small>{L("captura", "capture")}{o.origin === "captura_campo" ? L(" declarada por el teléfono", " declared by the phone") : ""}</small><small>{L("recibida", "received")} {fmtDate(o.received_at, true)}</small></div>
        <div className="t-body">
          <div className="row gap wrap"><b>{OBS_KIND[o.kind]}</b> · <code>{o.variable}</code>{o.value !== null && <> = <b>{fmtNum(o.value, 6)}</b> {o.unit}{o.uncertainty !== null && ` ± ${fmtNum(o.uncertainty)}`}</>}
            {o.geometry && <span className="badge">{o.geometry.type}</span>}<SimBadge show={o.is_simulated} />
            {a.baseline[o.variable] === o.id && <span className="badge badge-base">{L("Línea base", "Baseline")}</span>}
            {o.superseded && <span className="badge">{L("Reemplazada", "Replaced")} (v{o.version})</span>}
            {!o.valid && <span className="badge badge-rs-datos_insuficientes" title={o.invalid_reason ?? ""}>{L("Excluida", "Excluded")}: {o.invalid_reason}</span>}</div>
          {o.integrity_flags?.length > 0 && <div className="small"><span className="badge badge-int-bad">✘ {L("Integridad", "Integrity")}</span> {o.integrity_flags.map((f) => INTEGRITY[f] ?? f).join("; ")}</div>}
          <div className="small muted">{L("Origen", "Origin")} {ORIGIN[o.origin] ?? o.origin}{o.gps_accuracy_m != null && ` · GPS ±${Math.round(o.gps_accuracy_m)} m`} · {L("Calidad", "Quality")} {QUALITY[o.quality]} · {NATURE[o.nature]} · {L("fuente", "source")} {o.source_code}{o.cloud_cover_pct != null && ` · ${L("nubes", "clouds")} ${o.cloud_cover_pct}%`}{o.spatial_resolution_m != null && ` · res. ${o.spatial_resolution_m} m`}{o.method && ` · ${o.method}`} · v{o.version}</div>
          {o.notes && <div className="small">{o.notes}</div>}
          {o.evidence.length > 0 && <div className="small">{L("Evidencia", "Evidence")}: {o.evidence.map((e) => <span key={e.id}><EvidenceLink id={e.id} name={e.filename} /><code title={e.sha256}>{e.sha256.slice(0, 12)}…</code>{" "}
            {e.hash_match === true && <span className="badge badge-int-ok" title={L("El servidor recalculó el hash y coincide con el del teléfono", "The server recomputed the hash and it matches the phone’s")}>✔ {L("hash del teléfono", "phone hash")}</span>}
            {e.hash_match === false && <span className="badge badge-int-bad">✘ {L("hash distinto al del teléfono", "hash differs from the phone’s")}</span>} </span>)}</div>}
          {canWrite && !o.superseded && <div className="row gap">
            <button className="btn xs" onClick={() => startCorrect(o)}>{L("Corregir", "Correct")}</button>
            {a.baseline[o.variable] !== o.id && o.valid && <button className="btn xs" onClick={() => setBaseline(o)}>{L("Fijar como línea base", "Set as baseline")}</button>}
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
  if (list.length < 2) return <Empty>{L(`Se necesitan al menos dos observaciones vigentes para comparar. Hay ${list.length}.`, `At least two current observations are needed to compare. There are ${list.length}.`)}</Empty>;
  const imgA = oa?.evidence.find((e) => e.content_type.startsWith("image/"));
  const imgB = ob?.evidence.find((e) => e.content_type.startsWith("image/"));
  const label = (o: Observation) => `${fmtDate(o.acquisition_date)} · ${o.variable}${o.value !== null ? ` = ${fmtNum(o.value)}` : o.geometry ? ` (${o.geometry.type})` : ""}${o.evidence.length ? " · 🖼" : ""}`;
  return <div className="grid-2">
    <div>
      <Card title={L("Selección de fechas", "Date selection")}>
        <div className="row gap">
          <Field label={L("A (antes)", "A (before)")}><select value={ia} onChange={(e) => setIa(e.target.value)}>{list.map((o) => <option key={o.id} value={o.id}>{label(o)}</option>)}</select></Field>
          <Field label={L("B (después)", "B (after)")}><select value={ib} onChange={(e) => setIb(e.target.value)}>{list.map((o) => <option key={o.id} value={o.id}>{label(o)}</option>)}</select></Field>
        </div>
        {err && <ErrorBox error={err} />}
        {res && <>
          <dl className="dl">
            <dt>{L("Intervalo", "Interval")}</dt><dd>{fmtDate(res.fecha_a)} → {fmtDate(res.fecha_b)} ({fmtNum(res.dias)} {L("días", "days")})</dd>
            {res.diferencia !== undefined && <><dt>{L("Diferencia B − A", "Difference B − A")}</dt><dd><b>{fmtNum(res.diferencia, 6)} {res.unidad}</b>{res.incertidumbre_diferencia !== undefined && ` ± ${fmtNum(res.incertidumbre_diferencia)}`} ({fmtNum(res.valor_a)} → {fmtNum(res.valor_b)})</dd></>}
            {res.geometria?.tipo === "poligonos" && <><dt>{L("Superficie", "Area")}</dt><dd>{fmtNum(+res.geometria.area_a_ha)} → {fmtNum(+res.geometria.area_b_ha)} ha (Δ {fmtNum(+res.geometria.diferencia_ha)} ha; {L("ganada", "gained")} {fmtNum(+res.geometria.ganada_ha)}, {L("perdida", "lost")} {fmtNum(+res.geometria.perdida_ha)})</dd></>}
            {res.geometria?.tipo === "lineas" && <><dt>{L("Desplazamiento de línea", "Line displacement")}</dt><dd>{L("media", "mean")} {fmtNum(+res.geometria.mean_m)} m · {L("máx.", "max.")} {fmtNum(+res.geometria.max_m)} m · σ {fmtNum(+res.geometria.std_m)} m ({res.geometria.samples} {L("muestras", "samples")}, {res.geometria.crs_metrico})</dd></>}
          </dl>
          {res.advertencias.length > 0 ? <div className="warn"><b>{L("Limitaciones de esta comparación:", "Limitations of this comparison:")}</b><ul>{res.advertencias.map((w, i) => <li key={i}>{w}</li>)}</ul></div>
            : <p className="small muted">{L("Sin advertencias automáticas. Revise igualmente marea, iluminación y geometría de adquisición.", "No automatic warnings. Still check tide, lighting and acquisition geometry.")}</p>}
        </>}
      </Card>
      {imgA && imgB && oa && ob && <Card title={L("Comparación visual de imágenes", "Visual image comparison")}><ImageCompare a={imgA.id} b={imgB.id} labelA={fmtDate(oa.acquisition_date)} labelB={fmtDate(ob.acquisition_date)} /></Card>}
      {(!imgA || !imgB) && <p className="small muted">{L("La comparación de imágenes requiere una imagen adjunta en ambas observaciones.", "The image comparison needs an attached image in both observations.")}</p>}
    </div>
    <Card title={L("Superposición en el mapa", "Map overlay")} actions={imgs.length > 1 && <label className="row gap small">{L("Opacidad B", "B opacity")} <input type="range" min={0} max={1} step={0.05} value={op} onChange={(e) => setOp(+e.target.value)} /></label>}>
      <MapView areas={[a]} overlays={overlays} images={imgs} fitBbox={a.bbox} height={460} />
      <p className="small muted"><span className="sw" style={{ background: "#f59e0b" }} /> {L("A (antes)", "A (before)")} · <span className="sw" style={{ background: "#38bdf8" }} /> {L("B (después)", "B (after)")}</p>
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
    try { const r = await api.post<{ alerts: { code: string }[] }>(`/areas/${a.id}/analysis`); notice.ok(`${L("Análisis ejecutado. Alertas nuevas o actualizadas", "Analysis run. New or updated alerts")}: ${r.alerts.length ? r.alerts.map((x) => x.code).join(", ") : L("ninguna", "none")}`); res.reload(); bump(); }
    catch (e) { notice.err((e as Error).message); }
  };
  return <div>
    {notice.node}
    {res.data && <LandslideCard results={res.data} />}
    <div className="row between"><p className="muted small">{L("Último cálculo", "Latest calculation")}: {res.data?.[0] ? fmtDate(res.data[0].computed_at, true) : "—"}. {L("Cada valor enlaza con sus observaciones de origen.", "Each value links to its source observations.")}</p>
      {canWrite && <button className="btn primary sm" onClick={run}>{L("Ejecutar análisis", "Run analysis")}</button>}</div>
    {res.loading ? <Loading /> : !res.data?.length ? <Empty>{L("Sin resultados. Ejecute el análisis.", "No results. Run the analysis.")}</Empty> :
      <table className="tbl">
        <thead><tr><th>{L("Indicador", "Indicator")}</th><th>{L("Clase", "Class")}</th><th>{L("Estado", "Status")}</th><th>{L("Valor", "Value")}<InfoTip term="incertidumbre" /></th><th>{L("Referencia", "Reference")}<InfoTip term="referencia" /></th><th>{L("Naturaleza", "Nature")}</th><th>{L("Medido", "Measured")}</th><th>{L("Método", "Method")}</th><th /></tr></thead>
        <tbody>{res.data.map((r) => { const i = cat[r.indicator_code]; return [
          <tr key={r.id}>
            <td><b>{i?.name ?? r.indicator_code}</b><div className="small muted">{r.indicator_code}</div></td>
            <td className="small">{i ? CATEGORY[i.category] : ""}</td>
            <td><ResultBadge s={r.status} /></td>
            <td>{r.value !== null ? <><b>{fmtNum(r.value, 5)}</b> {r.unit}{r.uncertainty !== null && <span className="muted"> ± {fmtNum(r.uncertainty, 3)}</span>}</> : "—"}</td>
            <td>{fmtNum(r.reference_value)}</td><td className="small">{r.status === "datos_insuficientes" || r.status === "no_aplica" ? "—" : NATURE[r.nature]}</td><td className="small">{fmtDate(r.measured_at)}</td>
            <td className="small"><code>{r.method_version}</code></td>
            <td><button className="btn xs" onClick={() => setOpen(open === r.indicator_code ? null : r.indicator_code)}>{open === r.indicator_code ? L("Cerrar", "Close") : L("Detalle", "Detail")}</button></td>
          </tr>,
          open === r.indicator_code && <tr key={r.id + "d"} className="detail"><td colSpan={9}>
            <div className="grid-2">
              <div className="small">
                {i && <><p><b>{L("Fórmula:", "Formula:")}</b> {i.formula}</p><p><b>{L("Método:", "Method:")}</b> {i.method} · <b>{L("Fuente:", "Source:")}</b> {i.source}</p><p><b>{L("Incertidumbre:", "Uncertainty:")}</b> {i.uncertainty}</p><p><b>{L("Limitaciones:", "Limitations:")}</b> {i.limitations}</p><p><b>{L("Requisitos:", "Requirements:")}</b> {i.requirements}</p></>}
                {typeof r.details.resumen === "string" && <p className="det-sum">{r.details.resumen as string}</p>}
                {typeof r.details.motivo === "string" && <p className="det-sum">{r.details.motivo as string}</p>}
                {Object.keys(r.details).length > 0 && <pre className="json">{JSON.stringify(r.details, null, 2)}</pre>}
                <p><b>{L("Observaciones de origen:", "Source observations:")}</b> {r.input_observation_ids.map((x) => <code key={x}>{x.slice(0, 8)} </code>)}</p>
              </div>
              <div><h4>{L("Evolución del indicador", "Indicator evolution")}</h4>{hist.loading ? <Loading /> : <HistoryChart unit={r.unit} rows={(hist.data ?? []).filter((h) => h.measured_at).map((h) => ({ t: toTs(h.measured_at!), v: h.value }))} />}</div>
            </div>
          </td></tr>,
        ]; })}</tbody>
      </table>}
    <h3 style={{ margin: "18px 0 10px" }}>{L("Series temporales", "Time series")}</h3>
    {vars.data?.filter((v) => v.numeric).length === 0 && <p className="muted">{L("No hay variables numéricas.", "There are no numeric variables.")}</p>}
    <div className="grid-2">{vars.data?.filter((v) => v.numeric).map((v) => {
      const rule = rules.data?.find((r) => r.enabled && cat[r.indicator_code]?.variable === v.variable && cat[r.indicator_code]?.algorithm === "last_value");
      return <Card key={v.variable} title={`${v.variable} (${v.unit || "—"}) · ${v.points.length} ${L("valores", "values")}`}><SeriesChart s={v} baselineId={a.baseline[v.variable]} threshold={rule?.threshold} inRange={inRange} /></Card>;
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
    try { await api.post(`/areas/${a.id}/rules`, body ?? { ...f, threshold: Number(f.threshold) }); notice.ok(L("Regla guardada. Se aplicará en el próximo análisis u observación.", "Rule saved. It will apply at the next analysis or observation.")); setF(blank); rules.reload(); }
    catch (x) { notice.err((x as Error).message); }
  };
  const set = (k: keyof typeof f) => (e: { target: { value: string } }) => setF({ ...f, [k]: e.target.value });
  return <div className="grid-2">
    <div>
      {notice.node}
      <Card title={L("Reglas de alerta configuradas", "Configured alert rules")}>
        {rules.data?.length === 0 ? <Empty>{L("Sin reglas. Las alertas solo se generan a partir de reglas explícitas.", "No rules. Alerts are only generated from explicit rules.")}</Empty> :
          <table className="tbl compact"><thead><tr><th>{L("Regla", "Rule")}</th><th>{L("Condición", "Condition")}</th><th>{L(L("Nivel", "Level"), "Level")}</th><th>{L("Tipo", "Type")}</th><th>{L("Estado", "Status")}</th><th /></tr></thead>
            <tbody>{rules.data?.map((r) => <tr key={r.id} className={r.enabled ? "" : "muted"}>
              <td>{r.name}</td><td><code>{r.indicator_code}</code> {OPERATOR[r.operator]} {r.threshold} {cat[r.indicator_code]?.unit}</td>
              <td><LevelBadge level={r.level} /></td><td className="small">{ALERT_TYPE[r.alert_type] ?? r.alert_type}</td><td>{r.enabled ? L("Activa", "Active") : L("Desactivada", "Disabled")}</td>
              <td>{canWrite && r.enabled && <button className="btn xs" onClick={async () => { await api.del(`/rules/${r.id}`); rules.reload(); }}>{L("Desactivar", "Disable")}</button>}</td>
            </tr>)}</tbody></table>}
      </Card>
      {sug.data && sug.data.length > 0 && <Card title={L("Reglas sugeridas por el catálogo", "Rules suggested by the catalog")}>
        <p className="small muted">{sug.data[0].nota}.</p>
        <ul className="plain">{sug.data.map((s) => <li key={s.indicator_code} className="row between">
          <span><b>{s.indicator_name}</b> {OPERATOR[s.operator]} {s.threshold} {s.unit} → <LevelBadge level={s.level} /></span>
          {canWrite && <button className="btn xs" onClick={() => add(undefined, { name: `${s.indicator_name} ${OPERATOR[s.operator]} ${s.threshold}`, indicator_code: s.indicator_code, operator: s.operator, threshold: s.threshold, level: s.level, alert_type: s.alert_type })}>{L("Aplicar", "Apply")}</button>}
        </li>)}</ul>
      </Card>}
    </div>
    {canWrite && <Card title={L("Nueva regla", "New rule")}>
      <form onSubmit={add}>
        <Field label={L("Nombre *", "Name *")}><input required minLength={2} value={f.name} onChange={set("name")} /></Field>
        <Field label={L("Indicador *", "Indicator *")}><select value={f.indicator_code} onChange={set("indicator_code")}>{a.indicators.map((c) => <option key={c} value={c}>{cat[c]?.name ?? c} ({cat[c]?.unit})</option>)}</select></Field>
        <div className="row gap">
          <Field label={L("Operador", "Operator")}><select value={f.operator} onChange={set("operator")}>{Object.entries(OPERATOR).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></Field>
          <Field label={`${L("Umbral *", "Threshold *")} (${cat[f.indicator_code]?.unit ?? ""})`} info={<InfoTip term="umbral" />}><input type="number" step="any" required value={f.threshold} onChange={set("threshold")} /></Field>
          <Field label={L("Nivel", "Level")}><select value={f.level} onChange={set("level")}>{Object.entries(LEVEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></Field>
        </div>
        <Field label={L("Tipo de alerta", "Alert type")}><select value={f.alert_type} onChange={set("alert_type")}>{Object.entries(ALERT_TYPE).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></Field>
        <Field label={L("Acción recomendada", "Recommended action")} hint={L("Si se deja vacía, se recomienda inspección o estudio especializado", "If left empty, inspection or a specialized study is recommended")}><textarea rows={2} value={f.recommended_action} onChange={set("recommended_action")} /></Field>
        <button className="btn primary">{L("Guardar regla", "Save rule")}</button>
      </form>
    </Card>}
  </div>;
}

function AreaAlerts({ a }: { a: Area }) {
  const alerts = useAsync(() => api.get<Alert[]>(`/alerts?area_id=${a.id}`), [a.id]);
  return <Card title={L("Alertas", "Alerts")}>
    {alerts.data?.length === 0 ? <Empty>{L("Sin alertas.", "No alerts.")}</Empty> : <ul className="plain">{alerts.data?.map((x) => <li key={x.id}>
      <Link to={`/alertas/${x.id}`} className="mini-alert"><LevelBadge level={x.level} /> <AlertStatusBadge s={x.status} /> <b>{x.code}</b> {x.title}<br /><small className="muted">{fmtDate(x.created_at, true)} · {ALERT_TYPE[x.alert_type]}</small></Link></li>)}</ul>}
  </Card>;
}

function History({ a }: { a: Area }) {
  const h = useAsync(() => api.get<{ at: string; tipo: string; usuario: string; accion: string; entidad: string; detalle: unknown }[]>(`/areas/${a.id}/history`), [a.id]);
  if (h.loading) return <Loading />;
  return <table className="tbl compact">
    <thead><tr><th>{L("Fecha (UTC)", "Date (UTC)")}</th><th>{L("Tipo", "Type")}</th><th>{L("Acción", "Action")}</th><th>{L("Usuario", "User")}</th><th>{L("Detalle", "Detail")}</th></tr></thead>
    <tbody>{h.data?.map((e, i) => <tr key={i}><td className="nowrap">{fmtDate(e.at, true)}</td><td>{e.tipo}</td><td>{e.accion}</td><td>{e.usuario}</td>
      <td className="small"><code className="wrap">{typeof e.detalle === "string" ? e.detalle : JSON.stringify(e.detalle).slice(0, 220)}</code></td></tr>)}</tbody>
  </table>;
}

interface Pub { slug: string; generado_en: string; registros: number; evidencias: number; publicado_en: string; publicado_por: string; nota: string; retirado_en: string | null; motivo_retiro?: string }

/** Exportar y publicar desde la línea de tiempo el expediente firmado que se comprueba en VERIFICAR. */
function ExpedienteBar({ a }: { a: Area }) {
  const { canWrite } = useAuth();
  const notice = useNotice();
  const [busy, setBusy] = useState(false);
  const [open, setOpen] = useState(false);
  const [ok, setOk] = useState(false);
  const [note, setNote] = useState("");
  const pubs = useAsync(() => api.get<Pub[]>(`/areas/${a.id}/publicaciones`), [a.id]);
  const link = (slug: string) => `${location.origin}/verificador.html?expediente=${encodeURIComponent(slug)}`;
  const dl = async () => {
    setBusy(true);
    try { await api.download(`/areas/${a.id}/expediente.zip`, `${a.code}_expediente.zip`); }
    catch (e) { notice.err((e as Error).message); } finally { setBusy(false); }
  };
  const publish = async () => {
    setBusy(true);
    try {
      const p = await api.post<Pub>(`/areas/${a.id}/publicaciones`, { confirmo_revision: ok, nota: note });
      notice.ok(L(`Publicado como ${p.slug}. Cualquier persona puede verificarlo con el enlace.`, `Published as ${p.slug}. Anyone can verify it with the link.`));
      setOpen(false); setOk(false); setNote(""); pubs.reload();
    } catch (e) { notice.err((e as Error).message); } finally { setBusy(false); }
  };
  const withdraw = async (slug: string) => {
    const motivo = prompt(L("¿Por qué se retira? Queda registrado y se muestra a quien abra el enlace.", "Why is it being withdrawn? It is recorded and shown to anyone who opens the link."));
    if (!motivo || motivo.trim().length < 3) return;
    try { await api.post(`/publicaciones/${encodeURIComponent(slug)}/retirar`, { motivo }); pubs.reload(); }
    catch (e) { notice.err((e as Error).message); }
  };
  const active = (pubs.data ?? []).filter((p) => !p.retirado_en);
  return <ToolCard icon={<FileCheck2 size={18} />} title={<>{L("Expediente firmado", "Signed case file")}<InfoTip term="firma" /></>}
    status={active.length ? L(`${active.length} publicado${active.length > 1 ? "s" : ""}`, `${active.length} published`) : L("Sin publicar", "Not published")} tone={active.length ? "ok" : "off"}
    actions={<>
      {canWrite && <button className="btn sm primary" disabled={busy} onClick={() => setOpen(!open)} aria-expanded={open}>{L("Publicar en VERIFICAR", "Publish to VERIFY")}</button>}
      <button className="btn sm" disabled={busy} onClick={dl}>{busy ? L("Preparando…", "Preparing…") : L("Descargar ZIP", "Download ZIP")}</button>
      <a className="btn sm ghost" href="/verificador.html">{L("Abrir VERIFICAR", "Open VERIFY")}</a>
    </>}>
    <p>{L("Reúne la línea de tiempo, las imágenes, las fotos de campo, las cifras, el timelapse y las inspecciones, con la cadena de registros y la firma. Cualquiera lo comprueba en VERIFICAR, sin cuenta.", "It gathers the timeline, images, field photos, figures, timelapse and inspections, with the chain of records and the signature. Anyone checks it in VERIFY, without an account.")}</p>
    {notice.node}
    {open && <div className="exp-pub">
      <p className="small">{L("Publicar guarda una copia congelada del expediente tal como está ahora y la deja pública: aparece en el listado de VERIFICAR y cualquiera puede descargarla y comprobarla, sin cuenta. Los datos que lleguen después no cambian esta copia.", "Publishing stores a frozen copy of the case file as it is now and makes it public: it appears in the VERIFY list and anyone can download and check it, without an account. Data that arrives later does not change this copy.")}</p>
      <label className="chk"><input type="checkbox" checked={ok} onChange={(e) => setOk(e.target.checked)} /> {L("Revisé las fotos, las notas y la ubicación: no muestran personas identificables ni información que no deba ser pública.", "I reviewed the photos, notes and location: they show no identifiable people or information that should not be public.")}</label>
      <input value={note} maxLength={500} onChange={(e) => setNote(e.target.value)} placeholder={L("Nota opcional (para qué se publica)", "Optional note (why it is published)")} aria-label={L("Nota", "Note")} />
      <div className="row gap"><button className="btn primary" disabled={!ok || busy} onClick={publish}>{busy ? L("Publicando…", "Publishing…") : L("Publicar", "Publish")}</button>
        <button className="btn" onClick={() => setOpen(false)}>{L("Cancelar", "Cancel")}</button></div>
    </div>}
    {(pubs.data?.length ?? 0) > 0 && <div className="exp-list">
      <h4>{L("Publicados", "Published")} ({active.length})</h4>
      <ul className="plain small">{pubs.data!.map((p) => <li key={p.slug} className={p.retirado_en ? "muted" : ""}>
        <code>{p.slug}</code> · {fmtDate(p.publicado_en, true)} · {p.registros} {L("registros", "records")} · {p.publicado_por}
        {p.nota && <> · {p.nota}</>}
        {p.retirado_en ? <> · <b>{L("retirado", "withdrawn")}</b>{p.motivo_retiro && `: ${p.motivo_retiro}`}</> : <>
          {" "}<a href={link(p.slug)}>{L("verificar", "verify")}</a>
          {" · "}<button className="link" onClick={() => navigator.clipboard?.writeText(link(p.slug)).then(() => notice.ok(L("Enlace copiado", "Link copied")))}>{L("copiar enlace", "copy link")}</button>
          {canWrite && <>{" · "}<button className="link" onClick={() => withdraw(p.slug)}>{L("retirar", "withdraw")}</button></>}
        </>}
      </li>)}</ul>
    </div>}
  </ToolCard>;
}

/** Lo que la comunidad solicita: va firmado dentro del expediente (sección 16). */
function Petition({ a }: { a: Area }) {
  const { canWrite } = useAuth();
  const notice = useNotice();
  const [text, setText] = useState(a.petition ?? "");
  const [busy, setBusy] = useState(false);
  const save = async () => {
    setBusy(true);
    try { await api.patch(`/areas/${a.id}`, { petition: text }); notice.ok(L("Solicitud guardada. Entrará en el próximo expediente que se exporte o publique.", "Request saved. It will go into the next case file exported or published.")); }
    catch (e) { notice.err((e as Error).message); } finally { setBusy(false); }
  };
  return <Card title={L("Lo que se solicita", "What is being requested")}>
    {notice.node}
    <p className="small muted">{L("Escriba lo que la comunidad pide a la entidad que reciba el expediente: una inspección técnica, una visita, una respuesta por escrito. Va firmado dentro del expediente.", "Write what the community asks of the body receiving the case file: a technical inspection, a visit, a written answer. It is signed inside the case file.")}</p>
    <textarea rows={5} value={text} maxLength={5000} disabled={!canWrite} onChange={(e) => setText(e.target.value)}
      placeholder={L("Ej.: Solicitamos a la autoridad ambiental una visita técnica al borde norte de la ciénaga y una respuesta por escrito sobre las medidas previstas.", "E.g. We ask the environmental authority for a technical visit to the northern edge of the wetland and a written answer about the planned measures.")}
      aria-label={L("Lo que se solicita", "What is being requested")} style={{ width: "100%" }} />
    {canWrite && <button className="btn primary sm" disabled={busy || text === (a.petition ?? "")} onClick={save}>{L("Guardar", "Save")}</button>}
  </Card>;
}

export function Exports({ a }: { a: Area }) {
  const { isGuest } = useAuth();
  const notice = useNotice();
  const [busy, setBusy] = useState(false);
  const dl = (p: string, n: string) => { setBusy(true); return api.download(p, n).catch((e) => notice.err(e.message)).finally(() => setBusy(false)); };
  if (isGuest) return <Card title={L("Expediente del área", "Area case file")}>
    <p>{L("Los expedientes publicados se abren, se comprueban y se descargan en VERIFICAR, sin cuenta.", "Published case files are opened, checked and downloaded in VERIFY, with no account.")}</p>
    <a className="btn primary" href="/verificador.html">{L("Abrir VERIFICAR", "Open VERIFY")}</a>
  </Card>;
  return <div className="stack">
    <Card title={L("Expediente del área", "Area case file")}>
      {notice.node}
      <p>{L("El expediente es el documento que se presenta ante una entidad. Reúne en 17 secciones el resumen para quien decide, el mapa, la cronología, el antes y el ahora con imágenes de satélite, las fotos de campo, las mediciones, las alertas, lo que hay en riesgo, la lluvia y el relieve, la participación de la comunidad, las fuentes, las limitaciones, la cadena de custodia, cómo verificarlo, el sello de tiempo, lo que se solicita y los anexos de datos.", "The case file is the document presented to an authority. In 17 sections it brings together the summary for decision-makers, the map, the chronology, before and now with satellite images, the field photos, the measurements, the alerts, what is at risk, rainfall and terrain, community participation, sources, limitations, chain of custody, how to verify it, the timestamp, what is being requested and the data annexes.")}</p>
      <div className="row gap wrap">
        <button className="btn primary" disabled={busy} onClick={() => dl(`/areas/${a.id}/expediente.zip`, `${a.code}_expediente.zip`)}>{busy ? L("Preparando…", "Preparing…") : L("Expediente completo (ZIP)", "Full case file (ZIP)")}</button>
        <button className="btn" disabled={busy} onClick={() => dl(`/areas/${a.id}/expediente.pdf`, `${a.code}_expediente.pdf`)}>{L("Solo el PDF", "PDF only")}</button>
        <button className="btn" disabled={busy} onClick={() => dl(`/areas/${a.id}/expediente.json`, `${a.code}_expediente.json`)}>{L("Solo el JSON firmado", "Signed JSON only")}</button>
        <a className="btn" href="/verificador.html" target="_blank" rel="noopener">{L("Abrir VERIFICAR", "Open VERIFY")}</a>
      </div>
      <p className="small muted">{L("El ZIP lleva el PDF, el JSON firmado, su sello de tiempo (OpenTimestamps), los datos en CSV y GeoJSON, y todas las fotos e imágenes originales. Prepararlo puede tardar unos segundos porque consulta OpenStreetMap, la lluvia y el relieve.", "The ZIP holds the PDF, the signed JSON, its timestamp (OpenTimestamps), the data in CSV and GeoJSON, and all the original photos and images. Preparing it may take a few seconds because it queries OpenStreetMap, rainfall and terrain.")}</p>
    </Card>
    <Petition a={a} />
    <Card title={L("Datos sueltos", "Individual datasets")}>
      <div className="row gap wrap">
        <button className="btn sm" onClick={() => dl(`/areas/${a.id}/export/observations.csv`, `${a.code}_observaciones.csv`)}>{L("Observaciones (CSV)", "Observations (CSV)")}</button>
        <button className="btn sm" onClick={() => dl(`/areas/${a.id}/export/indicators.csv`, `${a.code}_indicadores.csv`)}>{L("Indicadores (CSV)", "Indicators (CSV)")}</button>
        <button className="btn sm" onClick={() => dl(`/areas/${a.id}/export/alerts.csv`, `${a.code}_alertas.csv`)}>{L("Alertas (CSV)", "Alerts (CSV)")}</button>
        <button className="btn sm" onClick={() => dl(`/areas/${a.id}/export/geojson`, `${a.code}.geojson`)}>{L("Geometrías (GeoJSON)", "Geometries (GeoJSON)")}</button>
      </div>
    </Card>
  </div>;
}

/** Resumen de las condiciones favorables a deslizamiento, en palabras. Solo aparece si el área sigue la lluvia. */
function LandslideCard({ results }: { results: IndicatorResult[] }) {
  const by = Object.fromEntries(results.map((r) => [r.indicator_code, r]));
  const rain = by["GEO-LLUVIA-ACUM"], slope = by["GEO-PENDIENTE"], sig = by["GEO-SENALES-CAMPO"];
  if (!rain && !sig) return null;
  const reasons: string[] = [];
  if (rain?.status === "ok" && (rain.value ?? 0) >= 1) reasons.push(L(`llueve más de lo habitual aquí (${fmtNum(rain.value, 2)} veces lo que es alto)`, `more rain than usual here (${fmtNum(rain.value, 2)} times what counts as high)`));
  if (sig?.status === "ok" && (sig.value ?? 0) >= 1) reasons.push(L(`la gente reportó ${sig.value} ${sig.value === 1 ? "señal" : "señales"} en campo`, `people reported ${sig.value} ${sig.value === 1 ? "sign" : "signs"} in the field`));
  const fc = rain?.status === "ok" ? (rain.details.pronostico_veces_umbral_3d as number | null | undefined) : null;
  const flat = rain?.status === "no_aplica";
  const lvl = flat ? "plano" : reasons.length ? "favorable" : rain?.status === "ok" ? "normal" : "sin_dato";
  const head = { plano: L("Terreno casi plano: no se esperan deslizamientos por lluvia", "Almost flat ground: no rain-triggered landslides expected"),
    favorable: L("Condiciones favorables a deslizamiento", "Conditions favourable to landslides"),
    normal: L("Sin condiciones favorables a deslizamiento por ahora", "No conditions favourable to landslides for now"),
    sin_dato: L("Condiciones de deslizamiento: todavía sin datos", "Landslide conditions: no data yet") }[lvl];
  return <div className={`ls-card ls-${lvl}`}>
    <b>{head}</b>
    {reasons.length > 0 && <p>{L("Porque ", "Because ")}{reasons.join(L(" y ", " and "))}.</p>}
    {slope?.status === "ok" && <p className="small">{L(`Pendiente media ${fmtNum(slope.value, 3)}°, máxima ${slope.details.max_grados}°.`, `Mean slope ${fmtNum(slope.value, 3)}°, maximum ${slope.details.max_grados}°.`)}
      {rain?.status === "ok" && <> {L(`Lluvia de los últimos días hasta el ${rain.details.hasta ?? "—"}.`, `Rain of recent days up to ${rain.details.hasta ?? "—"}.`)}</>}</p>}
    {fc != null && fc >= 1 && lvl !== "plano" && <p className="small">{L("Si se cumple el pronóstico de hoy y mañana, la lluvia de 3 días superaría lo que es alto aquí.", "If today's and tomorrow's forecast holds, 3-day rain would exceed what counts as high here.")}</p>}
    <p className="small muted">{L("No es un pronóstico de deslizamiento: combina pendiente, lluvia y lo que reporta la gente. Las alertas oficiales son del Servicio Geológico Colombiano, el IDEAM y la UNGRD.", "This is not a landslide forecast: it combines slope, rain and what people report. Official warnings come from the Colombian Geological Survey, IDEAM and UNGRD.")}</p>
  </div>;
}

/** Informe de cinco partes armado por reglas con los datos del área, y la nota humana que lo acompaña. */
function ReportTab({ a, cat }: { a: Area; cat: Record<string, Indicator> }) {
  const { canWrite } = useAuth();
  const notice = useNotice();
  const rep = useAsync(() => api.get<Report>(`/areas/${a.id}/informe`), [a.id]);
  const [note, setNote] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const names = Object.fromEntries(Object.values(cat).map((i) => [i.code, i.name]));
  const save = async () => {
    setBusy(true);
    try { await api.put(`/areas/${a.id}/informe/nota`, { texto: note ?? "" }); notice.ok(L("Nota guardada. Irá en el próximo expediente.", "Note saved. It will go into the next case file.")); setNote(null); rep.reload(); }
    catch (e) { notice.err((e as Error).message); } finally { setBusy(false); }
  };
  if (rep.error) return <ErrorBox error={rep.error} onRetry={rep.reload} />;
  if (!rep.data) return <Loading />;
  const hum = rep.data.redaccion_humana;
  return <div className="report-tab">
    {notice.node}
    <p className="small muted">{L("Este informe se arma con reglas fijas a partir de los indicadores, las observaciones, las alertas y la exposición del área. Cada párrafo muestra los códigos de los indicadores de los que sale. Es el mismo texto que va firmado dentro del expediente.", "This report is built with fixed rules from the area's indicators, observations, alerts and exposure. Each paragraph shows the codes of the indicators it comes from. It is the same text that goes signed inside the case file.")}</p>
    <ReportView r={rep.data} names={names} />
    {canWrite && <Card title={L("Nota propia para el expediente", "Your own note for the case file")}>
      <p className="small muted">{L("Agregue lo que los datos no dicen: lo que pidió la comunidad, lo que vio en la visita, a quién se avisó. Va al expediente separada del informe automático y con su nombre.", "Add what the data does not say: what the community asked for, what you saw on the visit, who was notified. It goes into the case file apart from the automatic report and with your name.")}</p>
      <textarea rows={4} maxLength={6000} value={note ?? hum?.texto ?? ""} onChange={(e) => setNote(e.target.value)} aria-label={L("Nota propia", "Your note")} style={{ width: "100%" }} />
      <div className="row gap"><button className="btn primary sm" disabled={busy || note === null} onClick={save}>{busy ? L("Guardando…", "Saving…") : L("Guardar nota", "Save note")}</button>
        {note !== null && <button className="btn sm" onClick={() => setNote(null)}>{L("Descartar cambios", "Discard changes")}</button>}</div>
    </Card>}
  </div>;
}
