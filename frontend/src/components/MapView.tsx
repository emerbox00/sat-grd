import { L } from "../i18n";
import { DOMAIN } from "../labels";
import maplibregl, { GeoJSONSource, LngLatBoundsLike, Map as MLMap } from "maplibre-gl";
import "maplibre-gl/dist/maplibre-gl.css";
import { useEffect, useRef, useState } from "react";
import { useTheme } from "../theme";
import type { Alert, Area, Geometry } from "../types";

export type DrawMode = "point" | "line" | "polygon" | "rectangle" | null;
export interface Overlay { id: string; geometry: Geometry; color: string; label?: string }
export interface ImageOverlay { id: string; url: string; bounds: number[]; opacity: number }

const TILES = (import.meta.env.VITE_BASEMAP_TILES as string | undefined) || "https://tile.openstreetmap.org/{z}/{x}/{y}.png";
const ATTRIB = (import.meta.env.VITE_BASEMAP_ATTRIBUTION as string | undefined) || "© colaboradores de OpenStreetMap";
// Mapa satélite: mosaico anual sin nubes de Sentinel-2 (EOX), el mismo satélite que usa SAT-GRD.
const SAT_TILES = "https://tiles.maps.eox.at/wmts/1.0.0/s2cloudless-2024_3857/default/g/{z}/{y}/{x}.jpg";
const SAT_ATTRIB = '<a href="https://s2maps.eu" target="_blank" rel="noopener">Sentinel-2 cloudless – s2maps.eu</a> de EOX IT Services GmbH (contiene datos modificados de Copernicus Sentinel 2024)';
// Etiquetas sin clave de acceso: capas de referencia de Esri (vías; nombres de lugares y límites), transparentes.
const ROAD_TILES = ["https://server.arcgisonline.com/ArcGIS/rest/services/Reference/World_Transportation/MapServer/tile/{z}/{y}/{x}"];
const LABEL_TILES = ["https://server.arcgisonline.com/ArcGIS/rest/services/Reference/World_Boundaries_and_Places/MapServer/tile/{z}/{y}/{x}"];
const LABEL_ATTRIB = "Etiquetas © Esri y sus proveedores";
export type MapBase = "base" | "sat";
export const DOMAIN_COLOR: Record<string, string> = {
  infraestructura: "#a78bfa", geodinamica: "#fb923c", hidrologia: "#22d3ee", riesgos: "#f87171",
  agricultura: "#4ade80", urbano: "#94a3b8", otro: "#facc15",
};
// El mapa base de OpenStreetMap se invierte y desatura para leerse sobre la interfaz oscura.
const LIGHT_BASE = { "raster-brightness-min": 0, "raster-brightness-max": 1, "raster-saturation": -0.35, "raster-hue-rotate": 0, "raster-contrast": 0 } as never;
const DARK_BASE = { "raster-brightness-min": 1, "raster-brightness-max": 0.08, "raster-saturation": -0.75, "raster-hue-rotate": 180, "raster-contrast": 0.1 } as never;
const LEVEL_COLOR = ["match", ["get", "level"], "critica", "#e11d48", "alta", "#f87171", "preventiva", "#f59e0b", "#60a5fa"];

const POLY = ["in", ["geometry-type"], ["literal", ["Polygon", "MultiPolygon"]]] as never;
const PT = ["in", ["geometry-type"], ["literal", ["Point", "MultiPoint"]]] as never;
const NOT_PT = ["!", ["in", ["geometry-type"], ["literal", ["Point", "MultiPoint"]]]] as never;
const dedupe = (p: [number, number][]) => p.filter((q, i) => i === 0 || q[0] !== p[i - 1][0] || q[1] !== p[i - 1][1]);

const fc = (features: unknown[]) => ({ type: "FeatureCollection", features }) as GeoJSON.FeatureCollection;

interface Props {
  areas?: Area[];
  alerts?: Alert[];
  overlays?: Overlay[];
  images?: ImageOverlay[];
  fitBbox?: number[] | null;
  draw?: { mode: DrawMode; onComplete: (g: Geometry) => void; onCancel?: () => void };
  onSelectArea?: (id: string) => void;
  onSelectAlert?: (id: string) => void;
  height?: number | string;
  flyTo?: { lon: number; lat: number; bbox?: number[] | null } | null;
}

export default function MapView({ areas = [], alerts = [], overlays = [], images = [], fitBbox, draw, onSelectArea, onSelectAlert, height = 420, flyTo }: Props) {
  const el = useRef<HTMLDivElement>(null);
  const map = useRef<MLMap | null>(null);
  const [ready, setReady] = useState(false);
  const [failed, setFailed] = useState<string | null>(null);
  const [cursor, setCursor] = useState<[number, number] | null>(null);
  // Fondo del mapa: «Mapa base» (OpenStreetMap) o «Mapa satélite» (Sentinel-2), con etiquetas opcionales encima.
  const [base, setBase] = useState<MapBase>(() => (localStorage.getItem("satgrd.mapa") === "sat" ? "sat" : "base"));
  const [labels, setLabels] = useState(() => localStorage.getItem("satgrd.etiquetas") === "1");
  const [theme] = useTheme();
  const [pts, setPts] = useState<[number, number][]>([]);
  const ptsRef = useRef(pts); ptsRef.current = pts;
  const drawRef = useRef(draw); drawRef.current = draw;
  const cbRef = useRef({ onSelectArea, onSelectAlert }); cbRef.current = { onSelectArea, onSelectAlert };
  const imgIds = useRef<string[]>([]);

  useEffect(() => {
    if (!el.current) return;
    let m: MLMap;
    try {
      m = new maplibregl.Map({
        container: el.current, center: [-74.8, 10.95], zoom: 2, attributionControl: false,
        style: {
          version: 8,
          sources: {
            base: { type: "raster", tiles: [TILES], tileSize: 256, attribution: ATTRIB, maxzoom: 19 },
            sat: { type: "raster", tiles: [SAT_TILES], tileSize: 256, attribution: SAT_ATTRIB, maxzoom: 17 },
            roads: { type: "raster", tiles: ROAD_TILES, tileSize: 256, maxzoom: 19 },
            labels: { type: "raster", tiles: LABEL_TILES, tileSize: 256, attribution: LABEL_ATTRIB, maxzoom: 19 },
          },
          layers: [{ id: "bg", type: "background", paint: { "background-color": theme === "dark" ? "#0b1117" : "#e9edf1" } }, { id: "base", type: "raster", source: "base", paint: theme === "dark" ? DARK_BASE : LIGHT_BASE },
            { id: "sat", type: "raster", source: "sat", layout: { visibility: "none" } },
            { id: "roads", type: "raster", source: "roads", layout: { visibility: "none" } },
            { id: "labels", type: "raster", source: "labels", layout: { visibility: "none" } }],
        },
      });
    } catch (e) {
      setFailed(`${L("El mapa no pudo iniciarse (¿WebGL desactivado?)", "The map could not start (is WebGL disabled?)")}: ${(e as Error).message}`);
      return;
    }
    map.current = m;
    m.addControl(new maplibregl.NavigationControl({ visualizePitch: false }), "top-right");
    m.addControl(new maplibregl.ScaleControl({ unit: "metric" }), "bottom-left");
    m.addControl(new maplibregl.AttributionControl({ compact: true }), "bottom-right");
    m.on("load", () => {
      for (const s of ["areas", "alerts", "overlays", "draft"]) m.addSource(s, { type: "geojson", data: fc([]) });
      m.addLayer({ id: "areas-fill", type: "fill", source: "areas", filter: POLY, paint: { "fill-color": ["get", "color"], "fill-opacity": 0.18 } });
      m.addLayer({ id: "areas-line", type: "line", source: "areas", filter: NOT_PT, paint: { "line-color": ["get", "color"], "line-width": ["case", ["in", ["geometry-type"], ["literal", ["LineString", "MultiLineString"]]], 4, 2] as never } });
      m.addLayer({ id: "areas-pt", type: "circle", source: "areas", filter: PT, paint: { "circle-color": ["get", "color"], "circle-radius": 7, "circle-stroke-color": "#0b1117", "circle-stroke-width": 2 } });
      m.addLayer({ id: "ov-fill", type: "fill", source: "overlays", filter: POLY, paint: { "fill-color": ["get", "color"], "fill-opacity": 0.25 } });
      m.addLayer({ id: "ov-line", type: "line", source: "overlays", filter: NOT_PT, paint: { "line-color": ["get", "color"], "line-width": 3 } });
      m.addLayer({ id: "ov-pt", type: "circle", source: "overlays", filter: PT, paint: { "circle-color": ["get", "color"], "circle-radius": 6 } });
      m.addLayer({ id: "alerts-pt", type: "circle", source: "alerts", paint: { "circle-color": LEVEL_COLOR as never, "circle-radius": ["match", ["get", "level"], "critica", 11, "alta", 9, 7], "circle-stroke-color": "#0b1117", "circle-stroke-width": 2 } });
      m.addLayer({ id: "draft-line", type: "line", source: "draft", paint: { "line-color": "#38bdf8", "line-width": 2, "line-dasharray": [2, 1] } });
      m.addLayer({ id: "draft-pt", type: "circle", source: "draft", filter: PT, paint: { "circle-color": "#38bdf8", "circle-radius": 5, "circle-stroke-color": "#0b1117", "circle-stroke-width": 1.5 } });
      setReady(true);
    });
    m.on("error", () => { /* teselas no disponibles: el fondo sigue visible */ });
    m.on("mousemove", (e) => setCursor([e.lngLat.lng, e.lngLat.lat]));
    const popup = new maplibregl.Popup({ closeButton: false, closeOnClick: false });
    const hover = (layer: string, text: (p: Record<string, unknown>) => string) => {
      m.on("mouseenter", layer, (e) => { m.getCanvas().style.cursor = "pointer"; const f = e.features?.[0]; if (f) popup.setLngLat(e.lngLat).setText(text(f.properties as Record<string, unknown>)).addTo(m); });
      m.on("mouseleave", layer, () => { m.getCanvas().style.cursor = ""; popup.remove(); });
    };
    hover("alerts-pt", (p) => `${p.code} · ${p.title}`);
    for (const l of ["areas-fill", "areas-line", "areas-pt"]) hover(l, (p) => `${p.code} · ${p.name}`);
    hover("ov-line", (p) => String(p.label ?? ""));
    hover("ov-fill", (p) => String(p.label ?? ""));
    m.on("click", (e) => {
      const d = drawRef.current;
      if (d?.mode) {
        const p: [number, number] = [+e.lngLat.lng.toFixed(7), +e.lngLat.lat.toFixed(7)];
        if (d.mode === "point") { d.onComplete({ type: "Point", coordinates: p }); setPts([]); return; }
        const next = [...ptsRef.current, p];
        if (d.mode === "rectangle" && next.length === 2) {
          const [[x1, y1], [x2, y2]] = next;
          const [w, e2, s, n] = [Math.min(x1, x2), Math.max(x1, x2), Math.min(y1, y2), Math.max(y1, y2)];
          d.onComplete({ type: "Polygon", coordinates: [[[w, s], [e2, s], [e2, n], [w, n], [w, s]]] });
          setPts([]); return;
        }
        setPts(next); return;
      }
      const hits = m.queryRenderedFeatures(e.point, { layers: ["alerts-pt", "areas-pt", "areas-line", "areas-fill"] });
      const hit = hits[0];
      if (!hit) return;
      if (hit.layer.id === "alerts-pt") cbRef.current.onSelectAlert?.(String(hit.properties.id));
      else cbRef.current.onSelectArea?.(String(hit.properties.id));
    });
    return () => { m.remove(); map.current = null; };
  }, []);

  // Datos
  useEffect(() => {
    const m = map.current; if (!m || !ready) return;
    (m.getSource("areas") as GeoJSONSource).setData(fc(areas.map((a) => ({ type: "Feature", geometry: a.geometry, properties: { id: a.id, code: a.code, name: a.name, color: DOMAIN_COLOR[a.domain] ?? "#333" } }))));
  }, [areas, ready]);
  useEffect(() => {
    const m = map.current; if (!m || !ready) return;
    (m.getSource("alerts") as GeoJSONSource).setData(fc(alerts.filter((a) => a.location).map((a) => ({ type: "Feature", geometry: a.location, properties: { id: a.id, code: a.code, title: a.title, level: a.level } }))));
  }, [alerts, ready]);
  useEffect(() => {
    const m = map.current; if (!m || !ready) return;
    (m.getSource("overlays") as GeoJSONSource).setData(fc(overlays.map((o) => ({ type: "Feature", geometry: o.geometry, properties: { id: o.id, color: o.color, label: o.label ?? "" } }))));
  }, [overlays, ready]);
  useEffect(() => {
    const m = map.current; if (!m || !ready) return;
    const g = draw?.mode && pts.length ? (pts.length === 1 ? { type: "Point", coordinates: pts[0] } : { type: "LineString", coordinates: draw.mode === "polygon" && pts.length > 2 ? [...pts, pts[0]] : pts }) : null;
    const vertices = pts.map((p) => ({ type: "Feature", geometry: { type: "Point", coordinates: p }, properties: {} }));
    (m.getSource("draft") as GeoJSONSource).setData(fc(g ? [{ type: "Feature", geometry: g, properties: {} }, ...vertices] : []));
    if (draw?.mode) m.doubleClickZoom.disable(); else m.doubleClickZoom.enable();
    m.getCanvas().style.cursor = draw?.mode ? "crosshair" : "";
  }, [pts, draw?.mode, ready]);
  useEffect(() => { setPts([]); }, [draw?.mode]);

  // Imágenes georreferenciadas
  useEffect(() => {
    const m = map.current; if (!m || !ready) return;
    for (const id of imgIds.current) { if (m.getLayer(id)) m.removeLayer(id); if (m.getSource(id)) m.removeSource(id); }
    imgIds.current = [];
    for (const im of images) {
      const [w, s, e, n] = im.bounds;
      const id = `img-${im.id}`;
      m.addSource(id, { type: "image", url: im.url, coordinates: [[w, n], [e, n], [e, s], [w, s]] });
      m.addLayer({ id, type: "raster", source: id, paint: { "raster-opacity": im.opacity } }, "areas-fill");
      imgIds.current.push(id);
    }
  }, [images, ready]);

  useEffect(() => {
    const m = map.current; if (!m || !ready || !fitBbox) return;
    const [w, s, e, n] = fitBbox;
    m.fitBounds([[w, s], [e, n]] as LngLatBoundsLike, { padding: 40, maxZoom: 16, duration: 0 });
  }, [fitBbox?.join(","), ready]);
  useEffect(() => {
    const m = map.current; if (!m || !ready || !flyTo) return;
    if (flyTo.bbox) { const [w, s, e, n] = flyTo.bbox; m.fitBounds([[w, s], [e, n]], { padding: 30, maxZoom: 16 }); }
    else m.flyTo({ center: [flyTo.lon, flyTo.lat], zoom: 14 });
  }, [flyTo, ready]);
  useEffect(() => {
    const m = map.current; if (!m || !ready) return;
    try { localStorage.setItem("satgrd.mapa", base); localStorage.setItem("satgrd.etiquetas", labels ? "1" : "0"); } catch { /* sin almacenamiento */ }
    m.setLayoutProperty("base", "visibility", base === "base" ? "visible" : "none");
    m.setLayoutProperty("sat", "visibility", base === "sat" ? "visible" : "none");
    for (const id of ["roads", "labels"]) m.setLayoutProperty(id, "visibility", base === "sat" && labels ? "visible" : "none");
  }, [base, labels, ready]);

  useEffect(() => {
    const m = map.current;
    if (!m || !ready) return;
    const p = (theme === "dark" ? DARK_BASE : LIGHT_BASE) as Record<string, number>;
    for (const [k, v] of Object.entries(p)) m.setPaintProperty("base", k, v);
    m.setPaintProperty("bg", "background-color", theme === "dark" ? "#0b1117" : "#e9edf1");
    for (const id of ["areas-pt", "draft-pt", "alerts-pt"]) if (m.getLayer(id)) m.setPaintProperty(id, "circle-stroke-color", theme === "dark" ? "#0b1117" : "#ffffff");
  }, [theme, ready]);

  const finish = () => {
    const d = draw; if (!d?.mode) return;
    const pts = dedupe(ptsRef.current);
    if (d.mode === "line" && pts.length >= 2) d.onComplete({ type: "LineString", coordinates: pts });
    else if (d.mode === "polygon" && pts.length >= 3) d.onComplete({ type: "Polygon", coordinates: [[...pts, pts[0]]] });
    else return;
    setPts([]);
  };

  return <div className="map-wrap" style={{ height }}>
    {failed ? <div className="map-fail">{failed}</div> : <div ref={el} className="map" data-testid="map" onDoubleClick={finish} />}
    <div className="map-tools">
      <div className="map-base" role="group" aria-label={L("Fondo del mapa", "Map background")}>
        <button type="button" aria-pressed={base === "base"} onClick={() => setBase("base")}>{L("Mapa base", "Base map")}</button>
        <button type="button" aria-pressed={base === "sat"} onClick={() => setBase("sat")}>{L("Mapa satélite", "Satellite map")}</button>
        <button type="button" aria-pressed={base === "sat" && labels} disabled={base !== "sat"} title={base !== "sat" ? L("El mapa base ya trae sus etiquetas", "The base map already has its labels") : L("Nombres de lugares y calles sobre el satélite", "Place and street names over the satellite")} onClick={() => setLabels(!labels)}>{L("Etiquetas", "Labels")}</button>
      </div>
      {draw?.mode && <span className="draw-hint">
        {draw.mode === "point" && L("Haga clic para ubicar el punto", "Click to place the point")}
        {draw.mode === "rectangle" && L(`Clic en dos esquinas opuestas (${pts.length}/2)`, `Click two opposite corners (${pts.length}/2)`)}
        {(draw.mode === "line" || draw.mode === "polygon") && L(`Clic para añadir vértices (${pts.length}); doble clic o «Finalizar»`, `Click to add vertices (${pts.length}); double-click or “Finish”`)}
        {(draw.mode === "line" || draw.mode === "polygon") && <button className="btn sm primary" onClick={finish} disabled={pts.length < (draw.mode === "line" ? 2 : 3)}>{L("Finalizar", "Finish")}</button>}
        <button className="btn sm" onClick={() => setPts((p) => p.slice(0, -1))} disabled={!pts.length}>{L("Deshacer", "Undo")}</button>
        <button className="btn sm" onClick={() => { setPts([]); draw.onCancel?.(); }}>{L("Cancelar", "Cancel")}</button>
      </span>}
    </div>
    <div className="map-coords" aria-live="off">{cursor ? `Lat ${cursor[1].toFixed(5)}  Lon ${cursor[0].toFixed(5)} · WGS 84` : "WGS 84 (EPSG:4326)"}</div>
    <div className="map-legend">
      {Object.entries(DOMAIN_COLOR).filter(([d]) => areas.some((a) => a.domain === d)).map(([d, c]) => <span key={d}><i style={{ background: c }} />{DOMAIN[d] ?? d}</span>)}
      {alerts.length > 0 && <span><i className="dot crit" />{L("alerta (tamaño = nivel)", "alert (size = level)")}</span>}
    </div>
  </div>;
}
