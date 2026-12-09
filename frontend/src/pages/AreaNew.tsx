import { L } from "../i18n";
import { FormEvent, useEffect, useMemo, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { api } from "../api";
import MapView, { DrawMode } from "../components/MapView";
import { Card, Field, SourceBadge, useNotice, HelpLink } from "../components/ui";
import { useAuth } from "../context";
import { useAsync } from "../hooks";
import { CATEGORY, DOMAIN } from "../labels";
import { parseCoordsList } from "../geomUtils";
import type { Area, Geometry, Indicator, Source } from "../types";
import type { LooseList } from "./NewSites";

const BASE_IND = ["GEN-SUPERFICIE", "GEN-LONGITUD", "CAL-DIAS-ULTIMA-OBS", "CAL-PROPORCION-VALIDA"];

type Overlap = { id: string; code: string; name: string; cubre_nueva_pct: number; cubre_existente_pct: number };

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
  // Fotos de «sitio nuevo» desde OBSERVAR: el mapa se centra en ellas con el polígono propuesto.
  const [sp] = useSearchParams();
  const capIds = useMemo(() => (sp.get("capturas") ?? "").split(",").filter(Boolean), [sp]);
  const [capCount, setCapCount] = useState(0);
  useEffect(() => {
    if (!capIds.length) return;
    api.get<LooseList>("/field-captures/loose").then((r) => {
      const g = r.grupos.find((x) => x.capturas.some((c) => capIds.includes(c.id)));
      if (!g) return;
      setGeom(g.poligono_propuesto);
      setFly({ lon: g.centro[0], lat: g.centro[1] });
      setCapCount(g.capturas.filter((c) => capIds.includes(c.id)).length);
    }).catch((e) => notice.err((e as Error).message));
  }, [capIds]); // eslint-disable-line react-hooks/exhaustive-deps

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
      notice.ok(L(`Geometría creada con ${pts.length} vértice(s)`, `Geometry created with ${pts.length} vertex(es)`));
    } catch (e) { notice.err((e as Error).message); }
  };
  const importFile = async (file: File) => {
    try {
      const gj = JSON.parse(await file.text());
      const feats = gj.type === "FeatureCollection" ? gj.features : [gj.type === "Feature" ? gj : { type: "Feature", geometry: gj }];
      if (feats.length > 1) {
        if (!confirm(L(`El archivo contiene ${feats.length} entidades. ¿Crear ${feats.length} áreas de dominio «${DOMAIN[f.domain]}»?`, `The file has ${feats.length} features. Create ${feats.length} areas in the “${DOMAIN[f.domain]}” domain?`))) return;
        const r = await api.post<Area[]>("/areas/import", { geojson: gj, domain: f.domain });
        notice.ok(L(`${r.length} áreas importadas`, `${r.length} areas imported`)); nav("/areas"); return;
      }
      setGeom(feats[0].geometry);
      if (!f.name && feats[0].properties?.name) setF({ ...f, name: feats[0].properties.name });
      notice.ok(L("Geometría importada desde GeoJSON", "Geometry imported from GeoJSON"));
    } catch (e) { notice.err(`${L("No se pudo leer el GeoJSON", "Could not read the GeoJSON")}: ${(e as Error).message}`); }
  };
  const overlays = useMemo(() => (geom ? [{ id: "new", geometry: geom, color: "#38bdf8", label: L("Área nueva", "New area") }] : []), [geom]);
  const bbox = useMemo(() => { if (!geom) return null; const c = JSON.stringify(geom.coordinates).match(/-?\d+\.?\d*/g)!.map(Number); const xs = c.filter((_, i) => i % 2 === 0), ys = c.filter((_, i) => i % 2 === 1); return [Math.min(...xs), Math.min(...ys), Math.max(...xs), Math.max(...ys)]; }, [geom]);

  const [overlaps, setOverlaps] = useState<Overlap[] | null>(null);
  const addToExisting = async (id: string) => {
    setBusy(true);
    try { await api.post("/field-captures/loose/assign", { ids: capIds, area_id: id }); nav(`/areas/${id}`); }
    catch (x) { notice.err((x as Error).message); } finally { setBusy(false); }
  };
  const submit = async (e: FormEvent | null, force = false) => {
    e?.preventDefault();
    if (!geom) { notice.err(L("Delimite el área en el mapa, por coordenadas o con un GeoJSON", "Outline the area on the map, with coordinates or with a GeoJSON file")); return; }
    setBusy(true);
    try {
      if (!force) {
        // Antes de crear, se avisa si ya hay un área sobre el mismo lugar.
        const ov = await api.post<Overlap[]>("/areas/superpuestas", { geometry: geom }).catch(() => []);
        if (ov.length) { setOverlaps(ov); return; }
      }
      setOverlaps(null);
      const body = { ...f, geometry: geom, indicators: inds, source_codes: srcs, periodicity_days: f.periodicity_days ? +f.periodicity_days : null,
        monitoring_start: f.monitoring_start || null, monitoring_end: f.monitoring_end || null };
      const a = await api.post<Area>("/areas", body);
      if (capIds.length) await api.post("/field-captures/loose/assign", { ids: capIds, area_id: a.id });
      nav(`/areas/${a.id}`);
    } catch (x) { notice.err((x as Error).message); } finally { setBusy(false); }
  };
  if (!canWrite) return <div className="page"><p>{L("Su rol no permite crear áreas.", "Your role cannot create areas.")}</p></div>;
  const set = (k: keyof typeof f) => (e: { target: { value: string } }) => setF({ ...f, [k]: e.target.value });

  return <form className="page" onSubmit={(e) => submit(e)}>
    {overlaps && <div className="install-help" role="dialog" aria-modal="true" aria-labelledby="ov-h" onClick={() => setOverlaps(null)}>
      <div className="install-card ov-card" onClick={(e) => e.stopPropagation()}>
        <h2 id="ov-h">{overlaps.length === 1 ? L("Ya existe un área sobre este lugar", "An area already exists on this place") : L(`Ya existen ${overlaps.length} áreas sobre este lugar`, `${overlaps.length} areas already exist on this place`)}</h2>
        <p className="small muted">{L("Si crea otra, las fotos y los análisis de este sitio quedarán repartidos y ningún expediente tendrá la historia completa.", "If you create another one, the photos and analyses of this site will be split and no case file will have the full history.")}</p>
        <ul className="ov-list">{overlaps.map((o) => <li key={o.id}>
          <div><b>{o.name}</b> <span className="mono small">{o.code}</span><br /><small className="muted">{L(`Cubre el ${o.cubre_nueva_pct} % de la nueva área`, `Covers ${o.cubre_nueva_pct} % of the new area`)}</small></div>
          <div className="row gap">
            {capIds.length > 0 && <button type="button" className="btn primary sm" disabled={busy} onClick={() => addToExisting(o.id)}>{capIds.length === 1 ? L("Agregar mi foto a esta área", "Add my photo to this area") : L(`Agregar mis ${capIds.length} fotos a esta área`, `Add my ${capIds.length} photos to this area`)}</button>}
            <a className="btn sm" href={`/areas/${o.id}`}>{L("Ver área", "View area")}</a>
          </div>
        </li>)}</ul>
        <div className="row gap between">
          <button type="button" className="btn" onClick={() => setOverlaps(null)}>{L("Cancelar", "Cancel")}</button>
          <button type="button" className="btn" disabled={busy} onClick={() => submit(null, true)}>{L("Crear de todos modos", "Create anyway")}</button>
        </div>
      </div>
    </div>}
    <div className="page-h row between"><h1>{L("Nueva área de monitoreo", "New monitoring area")}<HelpLink to="crear-area" label={L("crear un área", "create an area")} /></h1><button className="btn primary" disabled={busy}>{busy ? L("Guardando…", "Saving…") : L("Guardar área", "Save area")}</button></div>
    {notice.node}
    {capCount > 0 && <p className="ns-banner">{L(`Área a partir de ${capCount} foto(s) de campo. El polígono propuesto cubre 100 m alrededor de las fotos: ajústelo o redibújelo para que cubra lo que se observa. Al guardar, las fotos quedan como primeras observaciones del área.`, `Area from ${capCount} field photo(s). The proposed polygon covers 100 m around the photos: adjust or redraw it so it covers what is being observed. When you save, the photos become the area’s first observations.`)}</p>}
    <div className="grid-new">
      <div>
        <Card title={L("1. Ubicar y delimitar", "1. Locate and outline")}>
          <div className="row gap wrap">
            <input value={place} onChange={(e) => setPlace(e.target.value)} placeholder={L("País, ciudad, dirección o «lat, lon»", "Country, city, address or “lat, lon”")} aria-label={L("Buscar lugar", "Search place")} onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); findPlace(); } }} />
            <button type="button" className="btn" onClick={findPlace}>{L("Buscar", "Search")}</button>
            {places.length > 1 && <select onChange={(e) => setFly({ ...places[+e.target.value] })} aria-label={L("Resultados", "Results")}>{places.map((p, i) => <option key={i} value={i}>{p.name}</option>)}</select>}
          </div>
          <div className="row gap wrap tools">
            <span className="small muted">{L("Dibujar:", "Draw:")}</span>
            {([["point", L("Punto", "Point")], ["line", L("Corredor / línea", "Corridor / line")], ["polygon", L("Polígono", "Polygon")], ["rectangle", L("Rectángulo", "Rectangle")]] as const).map(([m, l]) =>
              <button type="button" key={m} className={`btn sm ${mode === m ? "primary" : ""}`} onClick={() => setMode(mode === m ? null : m)}>{l}</button>)}
            {geom && <button type="button" className="btn sm" onClick={() => setGeom(null)}>{L("Borrar geometría", "Clear geometry")}</button>}
            <label className="btn sm">{L("Importar GeoJSON", "Import GeoJSON")}<input type="file" accept=".geojson,.json,application/geo+json" hidden onChange={(e) => e.target.files?.[0] && importFile(e.target.files[0])} /></label>
          </div>
          <MapView height={420} overlays={overlays} flyTo={fly} fitBbox={bbox}
            draw={{ mode, onComplete: (g) => { setGeom(g); setMode(null); }, onCancel: () => setMode(null) }} />
          <details className="coords">
            <summary>{L("Introducir coordenadas (latitud, longitud)", "Enter coordinates (latitude, longitude)")}</summary>
            <textarea rows={4} value={coordText} onChange={(e) => setCoordText(e.target.value)} placeholder={L("10.9878, -74.7889\n(1 línea = punto, 2 = línea, ≥3 = polígono)", "10.9878, -74.7889\n(1 line = point, 2 = line, ≥3 = polygon)")} />
            <button type="button" className="btn sm" onClick={fromCoords}>{L("Crear geometría", "Create geometry")}</button>
          </details>
          <p className="small muted">{geom ? L(`Geometría: ${geom.type} (WGS 84). Las superficies y longitudes se calculan sobre el elipsoide al guardar.`, `Geometry: ${geom.type} (WGS 84). Areas and lengths are computed on the ellipsoid when saving.`) : L("Sin geometría todavía.", "No geometry yet.")}</p>
        </Card>
      </div>
      <div>
        <Card title={L("2. Metadatos", "2. Metadata")}>
          <Field label={L("Nombre *", "Name *")}><input required minLength={2} value={f.name} onChange={set("name")} /></Field>
          <div className="row gap">
            <Field label={L("Categoría de observación *", "Observation category *")}><select value={f.domain} onChange={set("domain")}>{Object.entries(DOMAIN).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></Field>
            <Field label={L("Tipo de observación", "Observation type")}><input value={f.observation_type} onChange={set("observation_type")} placeholder={L("p. ej., talud, puente, playa", "e.g. slope, bridge, beach")} /></Field>
          </div>
          <div className="row gap">
            <Field label={L("País", "Country")}><input value={f.country} onChange={set("country")} /></Field>
            <Field label={L("Localización administrativa", "Administrative location")}><input value={f.admin_location} onChange={set("admin_location")} /></Field>
          </div>
          <div className="row gap">
            <Field label={L("Responsable", "Owner")}><input value={f.responsible} onChange={set("responsible")} /></Field>
            <Field label={L("Periodicidad deseada (días)", "Desired frequency (days)")} hint={L("Se usa para detectar falta de datos", "Used to detect missing data")}><input type="number" min={1} value={f.periodicity_days} onChange={set("periodicity_days")} /></Field>
          </div>
          <div className="row gap">
            <Field label={L("Inicio del monitoreo", "Monitoring start")}><input type="date" value={f.monitoring_start} onChange={set("monitoring_start")} /></Field>
            <Field label={L("Fin del monitoreo", "Monitoring end")}><input type="date" value={f.monitoring_end} onChange={set("monitoring_end")} /></Field>
          </div>
          <Field label={L("Finalidad", "Purpose")}><textarea rows={2} value={f.purpose} onChange={set("purpose")} /></Field>
        </Card>
        <Card title={L("3. Fuentes de datos y disponibilidad", "3. Data sources and availability")}>
          {sources.data?.map((s) => <label key={s.code} className="src-pick">
            <input type="checkbox" checked={srcs.includes(s.code)} onChange={(e) => setSrcs(e.target.checked ? [...srcs, s.code] : srcs.filter((x) => x !== s.code))} />
            <div><b>{s.name}</b> <SourceBadge s={s.last_status} /><div className="small muted">{s.spatial_resolution} · {s.update_frequency} · {s.limitations}</div></div>
          </label>)}
        </Card>
        <Card title={L("4. Indicadores aplicables", "4. Applicable indicators")}>
          {cat.data?.indicators.filter((i) => i.implemented).map((i) => <label key={i.code} className="ind-pick">
            <input type="checkbox" checked={inds.includes(i.code)} onChange={(e) => setInds(e.target.checked ? [...inds, i.code] : inds.filter((x) => x !== i.code))} />
            <span><b>{i.name}</b> <small className="muted">{i.code} · {CATEGORY[i.category]} · {i.unit}</small></span>
          </label>)}
        </Card>
      </div>
    </div>
  </form>;
}
