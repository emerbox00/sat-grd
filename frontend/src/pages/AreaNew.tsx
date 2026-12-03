import { FormEvent, useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "../api";
import MapView, { DrawMode } from "../components/MapView";
import { Card, Field, SourceBadge, useNotice } from "../components/ui";
import { useAuth } from "../context";
import { useAsync } from "../hooks";
import { CATEGORY, DOMAIN } from "../labels";
import { parseCoordsList } from "../geomUtils";
import type { Area, Geometry, Indicator, Source } from "../types";

const BASE_IND = ["GEN-SUPERFICIE", "GEN-LONGITUD", "CAL-DIAS-ULTIMA-OBS", "CAL-PROPORCION-VALIDA"];

export default function AreaNew() {
  const nav = useNavigate();
  const { canWrite } = useAuth();
  const notice = useNotice();
  const cat = useAsync(() => api.get<{ indicators: Indicator[] }>("/catalog/indicators"), []);
  const sources = useAsync(() => api.get<Source[]>("/sources"), []);
  const [mode, setMode] = useState<DrawMode>(null);
  const [geom, setGeom] = useState<Geometry | null>(null);
  const [fly, setFly] = useState<{ lat: number; lon: number; bbox?: number[] | null } | null>(null);
  const [place, setPlace] = useState("");
  const [places, setPlaces] = useState<{ name: string; lat: number; lon: number; bbox: number[] | null }[]>([]);
  const [coordText, setCoordText] = useState("");
  const [f, setF] = useState({ name: "", domain: "infraestructura", observation_type: "", country: "", admin_location: "", responsible: "", purpose: "", periodicity_days: "", monitoring_start: "", monitoring_end: "", description: "" });
  const [inds, setInds] = useState<string[]>([]);
  const [srcs, setSrcs] = useState<string[]>(["manual"]);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!cat.data) return;
    const dom = cat.data.indicators.filter((i) => i.implemented && i.domain === f.domain).map((i) => i.code);
    setInds([...BASE_IND, ...dom]);
  }, [f.domain, cat.data]);

  const findPlace = async () => {
    notice.clear();
    try { const r = await api.get<typeof places>(`/geocode?q=${encodeURIComponent(place)}`); setPlaces(r); if (r[0]) setFly({ ...r[0] }); }
    catch (e) { notice.err((e as Error).message); }
  };
  const fromCoords = () => {
    try {
      const pts = parseCoordsList(coordText);
      if (pts.length === 1) setGeom({ type: "Point", coordinates: pts[0] });
      else if (pts.length === 2) setGeom({ type: "LineString", coordinates: pts });
      else setGeom({ type: "Polygon", coordinates: [[...pts, pts[0]]] });
      setFly({ lon: pts[0][0], lat: pts[0][1] });
      notice.ok(`Geometría creada con ${pts.length} vértice(s)`);
    } catch (e) { notice.err((e as Error).message); }
  };
  const importFile = async (file: File) => {
    try {
      const gj = JSON.parse(await file.text());
      const feats = gj.type === "FeatureCollection" ? gj.features : [gj.type === "Feature" ? gj : { type: "Feature", geometry: gj }];
      if (feats.length > 1) {
        if (!confirm(`El archivo contiene ${feats.length} entidades. ¿Crear ${feats.length} áreas de dominio «${DOMAIN[f.domain]}»?`)) return;
        const r = await api.post<Area[]>("/areas/import", { geojson: gj, domain: f.domain });
        notice.ok(`${r.length} áreas importadas`); nav("/areas"); return;
      }
      setGeom(feats[0].geometry);
      if (!f.name && feats[0].properties?.name) setF({ ...f, name: feats[0].properties.name });
      notice.ok("Geometría importada desde GeoJSON");
    } catch (e) { notice.err(`No se pudo leer el GeoJSON: ${(e as Error).message}`); }
  };
  const overlays = useMemo(() => (geom ? [{ id: "new", geometry: geom, color: "#0b5cad", label: "Área nueva" }] : []), [geom]);
  const bbox = useMemo(() => { if (!geom) return null; const c = JSON.stringify(geom.coordinates).match(/-?\d+\.?\d*/g)!.map(Number); const xs = c.filter((_, i) => i % 2 === 0), ys = c.filter((_, i) => i % 2 === 1); return [Math.min(...xs), Math.min(...ys), Math.max(...xs), Math.max(...ys)]; }, [geom]);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (!geom) { notice.err("Delimite el área en el mapa, por coordenadas o con un GeoJSON"); return; }
    setBusy(true);
    try {
      const body = { ...f, geometry: geom, indicators: inds, source_codes: srcs, periodicity_days: f.periodicity_days ? +f.periodicity_days : null,
        monitoring_start: f.monitoring_start || null, monitoring_end: f.monitoring_end || null };
      const a = await api.post<Area>("/areas", body);
      nav(`/areas/${a.id}`);
    } catch (x) { notice.err((x as Error).message); } finally { setBusy(false); }
  };
  if (!canWrite) return <div className="page"><p>Su rol no permite crear áreas.</p></div>;
  const set = (k: keyof typeof f) => (e: { target: { value: string } }) => setF({ ...f, [k]: e.target.value });

  return <form className="page" onSubmit={submit}>
    <div className="page-h row between"><h1>Nueva área de monitoreo</h1><button className="btn primary" disabled={busy}>{busy ? "Guardando…" : "Guardar área"}</button></div>
    {notice.node}
    <div className="grid-new">
      <div>
        <Card title="1. Ubicar y delimitar">
          <div className="row gap wrap">
            <input value={place} onChange={(e) => setPlace(e.target.value)} placeholder="País, ciudad, dirección o «lat, lon»" aria-label="Buscar lugar" onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); findPlace(); } }} />
            <button type="button" className="btn" onClick={findPlace}>Buscar</button>
            {places.length > 1 && <select onChange={(e) => setFly({ ...places[+e.target.value] })} aria-label="Resultados">{places.map((p, i) => <option key={i} value={i}>{p.name}</option>)}</select>}
          </div>
          <div className="row gap wrap tools">
            <span className="small muted">Dibujar:</span>
            {([["point", "Punto"], ["line", "Corredor / línea"], ["polygon", "Polígono"], ["rectangle", "Rectángulo"]] as const).map(([m, l]) =>
              <button type="button" key={m} className={`btn sm ${mode === m ? "primary" : ""}`} onClick={() => setMode(mode === m ? null : m)}>{l}</button>)}
            {geom && <button type="button" className="btn sm" onClick={() => setGeom(null)}>Borrar geometría</button>}
            <label className="btn sm">Importar GeoJSON<input type="file" accept=".geojson,.json,application/geo+json" hidden onChange={(e) => e.target.files?.[0] && importFile(e.target.files[0])} /></label>
          </div>
          <MapView height={420} overlays={overlays} flyTo={fly} fitBbox={bbox}
            draw={{ mode, onComplete: (g) => { setGeom(g); setMode(null); }, onCancel: () => setMode(null) }} />
          <details className="coords">
            <summary>Introducir coordenadas (latitud, longitud)</summary>
            <textarea rows={4} value={coordText} onChange={(e) => setCoordText(e.target.value)} placeholder={"10.9878, -74.7889\n(1 línea = punto, 2 = línea, ≥3 = polígono)"} />
            <button type="button" className="btn sm" onClick={fromCoords}>Crear geometría</button>
          </details>
          <p className="small muted">{geom ? `Geometría: ${geom.type} (WGS 84). Las superficies y longitudes se calculan sobre el elipsoide al guardar.` : "Sin geometría todavía."}</p>
        </Card>
      </div>
      <div>
        <Card title="2. Metadatos">
          <Field label="Nombre *"><input required minLength={2} value={f.name} onChange={set("name")} /></Field>
          <div className="row gap">
            <Field label="Categoría de observación *"><select value={f.domain} onChange={set("domain")}>{Object.entries(DOMAIN).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></Field>
            <Field label="Tipo de observación"><input value={f.observation_type} onChange={set("observation_type")} placeholder="p. ej., talud, puente, playa" /></Field>
          </div>
          <div className="row gap">
            <Field label="País"><input value={f.country} onChange={set("country")} /></Field>
            <Field label="Localización administrativa"><input value={f.admin_location} onChange={set("admin_location")} /></Field>
          </div>
          <div className="row gap">
            <Field label="Responsable"><input value={f.responsible} onChange={set("responsible")} /></Field>
            <Field label="Periodicidad deseada (días)" hint="Se usa para detectar falta de datos"><input type="number" min={1} value={f.periodicity_days} onChange={set("periodicity_days")} /></Field>
          </div>
          <div className="row gap">
            <Field label="Inicio del monitoreo"><input type="date" value={f.monitoring_start} onChange={set("monitoring_start")} /></Field>
            <Field label="Fin del monitoreo"><input type="date" value={f.monitoring_end} onChange={set("monitoring_end")} /></Field>
          </div>
          <Field label="Finalidad"><textarea rows={2} value={f.purpose} onChange={set("purpose")} /></Field>
        </Card>
        <Card title="3. Fuentes de datos y disponibilidad">
          {sources.data?.map((s) => <label key={s.code} className="src-pick">
            <input type="checkbox" checked={srcs.includes(s.code)} onChange={(e) => setSrcs(e.target.checked ? [...srcs, s.code] : srcs.filter((x) => x !== s.code))} />
            <div><b>{s.name}</b> <SourceBadge s={s.last_status} /><div className="small muted">{s.spatial_resolution} · {s.update_frequency} · {s.limitations}</div></div>
          </label>)}
        </Card>
        <Card title="4. Indicadores aplicables">
          {cat.data?.indicators.filter((i) => i.implemented).map((i) => <label key={i.code} className="ind-pick">
            <input type="checkbox" checked={inds.includes(i.code)} onChange={(e) => setInds(e.target.checked ? [...inds, i.code] : inds.filter((x) => x !== i.code))} />
            <span><b>{i.name}</b> <small className="muted">{i.code} · {CATEGORY[i.category]} · {i.unit}</small></span>
          </label>)}
        </Card>
      </div>
    </div>
  </form>;
}
