import { L } from "../i18n";
import { FormEvent, useEffect, useMemo, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { api } from "../api";
import MapView, { DrawMode } from "../components/MapView";
import { SearchBox } from "../components/GlobalSearch";
import { Card, Field, SourceBadge, useNotice } from "../components/ui";
import HazardPicker from "../components/HazardPicker";
import { recommendedForHazards } from "../hazards";
import { BASE_IND, DOMAIN_ORDER, DOMAIN_INFO, DOMAIN_REC, DomainBadges, DomainIcon, DomainPicker, IND_PLAIN, IND_SOURCES, SEASONAL, SRC_PLAIN, domainsOfIndicator, recommendedFor } from "../domains";
import { useAuth } from "../context";
import { useAsync } from "../hooks";
import { DOMAIN } from "../labels";
import { parseCoordsList } from "../geomUtils";
import type { Area, Geometry, Indicator, Source } from "../types";
import type { LooseList } from "./NewSites";

type Overlap = { id: string; code: string; name: string; cubre_nueva_pct: number; cubre_existente_pct: number };

export default function AreaNew() {
  const nav = useNavigate();
  const { canWrite } = useAuth();
  const notice = useNotice();
  const cat = useAsync(() => api.get<{ indicators: Indicator[] }>("/catalog/indicators"), []);
  const sources = useAsync(() => api.get<Source[]>("/sources"), []);
  const [mode, setMode] = useState<DrawMode>(null);
  const [geom, setGeom] = useState<Geometry | null>(null);
  const [sp] = useSearchParams();
  // Si se llegó desde el mapa global con una búsqueda, el mapa de dibujo arranca en ese punto.
  const [fly, setFly] = useState<{ lat: number; lon: number; bbox?: number[] | null } | null>(() => {
    const la = sp.get("lat"), lo = sp.get("lon"), b = sp.get("bbox");
    return la && lo && Number.isFinite(+la) && Number.isFinite(+lo) ? { lat: +la, lon: +lo, bbox: b ? b.split(",").map(Number) : null } : null;
  });
  const [coordText, setCoordText] = useState("");
  const [f, setF] = useState({ name: "", domain: "infraestructura", observation_type: "", country: "", admin_location: "", responsible: "", purpose: "", periodicity_days: "", monitoring_start: "", monitoring_end: "", description: "" });
  const [inds, setInds] = useState<string[]>([]);
  const [hz, setHz] = useState<string[]>([]);
  const [srcs, setSrcs] = useState<string[]>(["manual"]);
  const [busy, setBusy] = useState(false);
  // Fotos de «sitio nuevo» desde OBSERVAR: el mapa se centra en ellas con el polígono propuesto.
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

  // Indicadores y fuentes se marcan solos según la categoría. Si la persona ya cambió algo, se le pregunta antes de reemplazarlo.
  const [touched, setTouched] = useState(false);
  const implemented = useMemo(() => new Set(cat.data?.indicators.filter((i) => i.implemented).map((i) => i.code) ?? []), [cat.data]);
  const known = useMemo(() => new Set(sources.data?.map((s) => s.code) ?? []), [sources.data]);
  // Sin amenazas elegidas se marca lo recomendado para el dominio; con amenazas, solo lo que ellas necesitan.
  const applyRec = (d: string, h: string[] = []) => {
    const r = h.length ? recommendedForHazards(h) : recommendedFor(d);
    setInds(r.ind.filter((c) => !implemented.size || implemented.has(c)));
    setSrcs(r.src.filter((c) => !known.size || known.has(c)));
    setTouched(false);
  };
  const chooseHazards = (h: string[]) => {
    setHz(h);
    if (!touched) { applyRec(f.domain, h); return; }
    // Si ya cambió los indicadores a mano, se suman los de las amenazas sin quitar nada.
    const r = recommendedForHazards(h);
    setInds([...new Set([...inds, ...r.ind.filter((c) => !implemented.size || implemented.has(c))])]);
    setSrcs([...new Set([...srcs, ...r.src.filter((c) => !known.size || known.has(c))])]);
  };
  useEffect(() => { if (cat.data && sources.data && !touched) applyRec(f.domain); }, [cat.data, sources.data]); // eslint-disable-line react-hooks/exhaustive-deps
  const chooseDomain = (d: string) => {
    if (d === f.domain) return;
    setF({ ...f, domain: d });
    setHz([]);
    if (!touched || confirm(L(`Usted cambió los indicadores o las fuentes. ¿Reemplazarlos por los recomendados para «${DOMAIN[d]}»?`, `You changed the indicators or sources. Replace them with the ones recommended for “${DOMAIN[d]}”?`))) applyRec(d);
  };
  const toggleInd = (code: string, on: boolean) => {
    setTouched(true);
    setInds(on ? [...inds, code] : inds.filter((x) => x !== code));
    // Al sumar un indicador se marcan también las fuentes de las que sale.
    if (on) setSrcs([...new Set([...srcs, ...(IND_SOURCES[code] ?? []).filter((c) => !known.size || known.has(c))])]);
  };
  const toggleSrc = (code: string, on: boolean) => { setTouched(true); setSrcs(on ? [...srcs, code] : srcs.filter((x) => x !== code)); };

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
      const body = { ...f, geometry: geom, indicators: inds, source_codes: srcs, hazards: hz, periodicity_days: f.periodicity_days ? +f.periodicity_days : null,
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
    <div className="page-h row between"><h1>{L("Nueva área de monitoreo", "New monitoring area")}</h1><button className="btn primary" disabled={busy}>{busy ? L("Guardando…", "Saving…") : L("Guardar área", "Save area")}</button></div>
    {notice.node}
    {capCount > 0 && <p className="ns-banner">{L(`Área a partir de ${capCount} foto(s) de campo. El polígono propuesto cubre 100 m alrededor de las fotos: ajústelo o redibújelo para que cubra lo que se observa. Al guardar, las fotos quedan como primeras observaciones del área.`, `Area from ${capCount} field photo(s). The proposed polygon covers 100 m around the photos: adjust or redraw it so it covers what is being observed. When you save, the photos become the area’s first observations.`)}</p>}
    <div className="grid-new">
      <div>
        <Card title={L("1. Ubicar y delimitar", "1. Locate and outline")}>
          {/* El mismo buscador de la barra superior, sin alertas. Si se llegó desde el mapa global, trae esa búsqueda. */}
          <SearchBox className="search-inline" scopes={["todo", "lugares", "coordenadas", "areas"]} initial={sp.get("q") ?? ""} near={fly}
            onPick={(p) => {
              if (p.kind === "place") setFly({ lat: p.lat, lon: p.lon, bbox: p.bbox ?? null });
              else if (p.kind === "area" && p.area.bbox) setFly({ lat: (p.area.bbox[1] + p.area.bbox[3]) / 2, lon: (p.area.bbox[0] + p.area.bbox[2]) / 2, bbox: p.area.bbox });
            }} />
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
          </div>
          <DomainPicker label={L("Dominio: dónde se ubica lo que se observa *", "Domain: where what you observe belongs *")} value={f.domain} onChange={chooseDomain} />
          <HazardPicker domain={f.domain} value={hz} onChange={chooseHazards} />
          <Field label={L("Tipo de observación", "Observation type")}><input value={f.observation_type} onChange={set("observation_type")} placeholder={L("p. ej., talud, puente, playa", "e.g. slope, bridge, beach")} /></Field>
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
        <IndicatorPick domain={f.domain} inds={inds} toggle={toggleInd} all={cat.data?.indicators ?? []} touched={touched} reset={() => applyRec(f.domain)} nSrc={srcs.length} />
        <SourcePick domain={f.domain} inds={inds} srcs={srcs} toggle={toggleSrc} all={sources.data ?? []} indicators={cat.data?.indicators ?? []} />
      </div>
    </div>
  </form>;
}

const srcLabel = (c: string) => (SRC_PLAIN[c]?.short ?? c).split(" · ")[0];
const usesOf = (code: string) => {
  const fs = IND_SOURCES[code] ?? [];
  if (fs.length) return fs.map((c) => <span key={c} className="src-chip">{srcLabel(c)}</span>);
  return <span className="src-chip nodata">{code.startsWith("GEN-") ? L("sale del dibujo", "from the drawing") : L("todas las fuentes", "all sources")}</span>;
};

function IndRow({ i, on, toggle, note }: { i: Indicator; on: boolean; toggle: (c: string, on: boolean) => void; note?: string }) {
  return <label className="pick-row">
    <input type="checkbox" checked={on} onChange={(e) => toggle(i.code, e.target.checked)} />
    <span><span className="pr-t">{i.name}</span><DomainBadges domains={domainsOfIndicator(i.code, i.domain)} />{usesOf(i.code)}
      <span className="pr-d">{IND_PLAIN[i.code] ?? i.description}{note && <> {note}</>} <span className="mono">{i.code}</span></span></span>
  </label>;
}

/** 3. Qué se va a medir: lo recomendado para la categoría, lo general y, plegado, lo de otros dominios. */
function IndicatorPick({ domain, inds, toggle, all, touched, reset, nSrc }: { domain: string; inds: string[]; toggle: (c: string, on: boolean) => void; all: Indicator[]; touched: boolean; reset: () => void; nSrc: number }) {
  const by = new Map(all.filter((i) => i.implemented).map((i) => [i.code, i]));
  const rows = (codes: string[], note?: string) => codes.map((c) => by.get(c)).filter((i): i is Indicator => !!i)
    .map((i) => <IndRow key={i.code} i={i} on={inds.includes(i.code)} toggle={toggle} note={note} />);
  const rec = DOMAIN_REC[domain]?.ind ?? [];
  const others = DOMAIN_ORDER.filter((d) => d !== domain).map((d) => ({ d, codes: (DOMAIN_REC[d]?.ind ?? []).filter((c) => !rec.includes(c)) })).filter((x) => x.codes.length);
  const seen = new Set<string>();
  const otherOn = others.some((o) => o.codes.some((c) => inds.includes(c)));
  return <Card title={L("3. Indicadores aplicables: qué se va a medir", "3. Applicable indicators: what will be measured")}>
    <p className="why-box"><DomainIcon domain={domain} size={18} /><span>{DOMAIN_INFO[domain]?.sigue} {L("Por eso estos indicadores ya vienen marcados. Puede quitar o sumar los que quiera.", "That is why these indicators come already ticked. You can remove or add any of them.")}</span></p>
    {rec.length > 0 && <><div className="pick-h"><DomainBadges domains={[domain]} size={15} label="" />{L(`Recomendados para ${DOMAIN[domain]}`, `Recommended for ${DOMAIN[domain]}`)}</div>{rows(rec)}</>}
    <div className="pick-h">{L("Para todas las áreas", "For every area")}</div>
    {rows(BASE_IND)}
    <div className="pick-h">{L("Lo normal para la época del año", "Normal for the time of year")}</div>
    <p className="small muted">{L("Estos se encienden solos cuando el área junta al menos 6 meses de imágenes, porque antes no hay con qué comparar. Puede marcarlos desde ya.", "These switch on by themselves once the area has at least 6 months of imagery, since before that there is nothing to compare with. You can tick them now.")}</p>
    {rows(SEASONAL)}
    {others.length > 0 && <details className="pick-more" open={otherOn}>
      <summary>{L("De otros dominios, por si el área también tiene cultivos, obras, agua…", "From other domains, in case the area also has crops, works, water…")}</summary>
      {others.map(({ d, codes }) => {
        const fresh = codes.filter((c) => !seen.has(c)); fresh.forEach((c) => seen.add(c));
        return fresh.length ? <div key={d}><div className="pick-h"><DomainBadges domains={[d]} size={15} label="" />{DOMAIN[d]}</div>{rows(fresh)}</div> : null;
      })}
    </details>}
    <div className="pick-foot">
      <span className="small">{L(`Va a medir ${inds.length} indicadores con ${nSrc} fuentes.`, `It will measure ${inds.length} indicators from ${nSrc} sources.`)}</span>
      <button type="button" className="btn sm" disabled={!touched} onClick={reset}>{L("Volver a lo recomendado", "Back to the recommendation")}</button>
    </div>
  </Card>;
}

/** 4. De dónde salen los datos: primero las fuentes que piden los indicadores elegidos. */
function SourcePick({ domain, inds, srcs, toggle, all, indicators }: { domain: string; inds: string[]; srcs: string[]; toggle: (c: string, on: boolean) => void; all: Source[]; indicators: Indicator[] }) {
  const need = new Set(inds.flatMap((c) => IND_SOURCES[c] ?? []));
  const extra = new Set(["manual", ...(DOMAIN_REC[domain]?.comp ?? [])]);
  const names = new Map(indicators.map((i) => [i.code, i.name]));
  const groups = [
    { h: L("Necesarias para lo que se va a medir", "Needed for what will be measured"), list: all.filter((s) => need.has(s.code)).sort((a, b) => inds.filter((c) => IND_SOURCES[c]?.includes(b.code)).length - inds.filter((c) => IND_SOURCES[c]?.includes(a.code)).length) },
    { h: L("Siempre útiles en esta categoría", "Always useful in this category"), list: all.filter((s) => !need.has(s.code) && extra.has(s.code)) },
  ];
  const rest = all.filter((s) => !need.has(s.code) && !extra.has(s.code));
  const row = (s: Source) => {
    const on = srcs.includes(s.code);
    const users = inds.filter((c) => (IND_SOURCES[c] ?? []).includes(s.code));
    const orphan = on ? [] : users.filter((c) => !(IND_SOURCES[c] ?? []).some((x) => srcs.includes(x)));
    const doms = DOMAIN_ORDER.filter((d) => (DOMAIN_REC[d]?.ind ?? []).some((c) => (IND_SOURCES[c] ?? []).includes(s.code)) || (DOMAIN_REC[d]?.comp ?? []).includes(s.code));
    return <label key={s.code} className="pick-row">
      <input type="checkbox" checked={on} onChange={(e) => toggle(s.code, e.target.checked)} />
      <span><span className="pr-t">{SRC_PLAIN[s.code]?.short ?? s.name}</span> <SourceBadge s={s.last_status} />
        <DomainBadges domains={doms} label={L("Dominios que la usan: ", "Domains that use it: ")} />
        <span className="pr-d">{SRC_PLAIN[s.code]?.what ?? s.limitations}</span>
        {users.length > 0 && <span className="pr-uses">{L("La usa: ", "Used by: ")}{users.map((c) => names.get(c) ?? c).join(", ")}</span>}
        {!users.length && (DOMAIN_REC[domain]?.comp ?? []).includes(s.code) && <span className="pr-uses">{L(`Recomendada como apoyo para ${DOMAIN[domain]}.`, `Recommended as support for ${DOMAIN[domain]}.`)}</span>}
        {orphan.length > 0 && <span className="pick-warn">{L(`Sin esta fuente se queda sin datos: ${orphan.map((c) => names.get(c) ?? c).join(", ")}.`, `Without this source there is no data for: ${orphan.map((c) => names.get(c) ?? c).join(", ")}.`)}</span>}
        <span className="pr-d small">{s.name} · {s.spatial_resolution} · {s.update_frequency}</span>
      </span>
    </label>;
  };
  return <Card title={L("4. Fuentes de datos: de dónde salen", "4. Data sources: where the data comes from")}>
    <p className="why-box"><span>{L("Se marcaron solas las fuentes que necesitan los indicadores de arriba. Cada una dice cuál la usa; si quita una que hace falta, aquí mismo se lo avisamos.", "The sources needed by the indicators above were ticked automatically. Each one says which indicator uses it; if you remove one that is needed, you will see a warning right here.")}</span></p>
    {groups.map((g) => g.list.length > 0 && <div key={g.h}><div className="pick-h">{g.h}</div>{g.list.map(row)}</div>)}
    {rest.length > 0 && <details className="pick-more" open={rest.some((s) => srcs.includes(s.code))}>
      <summary>{L(`Otras fuentes (${rest.length})`, `Other sources (${rest.length})`)}</summary>{rest.map(row)}</details>}
  </Card>;
}
