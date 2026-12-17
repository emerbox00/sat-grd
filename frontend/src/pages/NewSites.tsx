import { useEffect, useMemo, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api } from "../api";
import MapView from "../components/MapView";
import { Card, Empty, ErrorBox, Loading, useNotice } from "../components/ui";
import { useAuth, useRefresh } from "../context";
import { useAsync } from "../hooks";
import { L } from "../i18n";
import { INTEGRITY, fmtDate } from "../labels";
import type { Geometry } from "../types";

export interface LooseCap {
  id: string; captured_at: string; received_at: string; lat: number; lon: number; accuracy_m: number | null;
  distance: string; note: string; sha256: string; hash_match: boolean; integrity_flags: string[];
}
export interface RankedArea { id: string; code: string; name: string; domain: string; distancia_m: number; dentro: boolean; detectada: boolean }
export interface LooseGroup {
  capturas: LooseCap[]; centro: [number, number]; poligono_propuesto: Geometry;
  area_cercana: { id: string; code: string; name: string; distancia_m: number; dentro?: boolean } | null;
  areas?: RankedArea[];
}
const far = (m: number) => (m < 1000 ? `${Math.round(m)} m` : `${(m / 1000).toLocaleString(undefined, { maximumFractionDigits: 1 })} km`);
const fold = (t: string) => t.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();

/** Elegir a qué área ya observada pertenecen las fotos: la que detecta el sistema por coordenadas viene
 *  marcada; las demás se ordenan por distancia y se pueden buscar por nombre o código. */
function AreaChooser({ g, assign, canWrite }: { g: LooseGroup; assign: (id: string) => void; canWrite: boolean }) {
  const list = g.areas ?? [];
  const [q, setQ] = useState("");
  const [pick, setPick] = useState<string>(g.area_cercana?.id ?? "");
  useEffect(() => { setPick(g.area_cercana?.id ?? ""); setQ(""); }, [g]);
  const shown = useMemo(() => {
    const f = fold(q.trim());
    return f ? list.filter((a) => fold(`${a.name} ${a.code}`).includes(f)) : list.slice(0, 8);
  }, [list, q]);
  const chosen = list.find((a) => a.id === pick);
  if (!list.length) return null;
  return <div className="ns-choose">
    <b>{L("¿A qué área ya observada pertenecen?", "Which area already being observed do they belong to?")}</b>
    {g.area_cercana ? <p className="small">{g.area_cercana.dentro
      ? L(`Por sus coordenadas, las fotos están dentro de «${g.area_cercana.name}». Quedó marcada.`, `From their coordinates, the photos are inside “${g.area_cercana.name}”. It is selected.`)
      : L(`Por sus coordenadas, las fotos están a ${far(g.area_cercana.distancia_m)} de «${g.area_cercana.name}». Quedó marcada.`, `From their coordinates, the photos are ${far(g.area_cercana.distancia_m)} from “${g.area_cercana.name}”. It is selected.`)}</p>
      : <p className="small muted">{L("Las coordenadas no caen en ninguna área ni a menos de 100 m de una. Elija una de la lista si es el mismo lugar, o cree un área nueva.", "The coordinates are not inside any area or within 100 m of one. Pick one from the list if it is the same place, or create a new area.")}</p>}
    <input type="search" value={q} onChange={(e) => setQ(e.target.value)} placeholder={L("Buscar área por nombre o código", "Search area by name or code")} aria-label={L("Buscar área", "Search area")} />
    <ul className="ns-areas" role="radiogroup" aria-label={L("Áreas observadas", "Observed areas")}>
      {shown.map((a) => <li key={a.id}><label className={pick === a.id ? "on" : ""}>
        <input type="radio" name="ns-area" checked={pick === a.id} onChange={() => setPick(a.id)} />
        <span><b>{a.name}</b> <span className="muted small">{a.code}</span></span>
        <span className="small">{a.dentro ? L("las fotos están dentro", "photos are inside") : L(`a ${far(a.distancia_m)}`, `${far(a.distancia_m)} away`)}</span>
      </label></li>)}
      {!shown.length && <li className="small muted">{L("Ninguna área coincide con la búsqueda.", "No area matches the search.")}</li>}
    </ul>
    {!q && list.length > shown.length && <p className="small muted">{L(`Se muestran las ${shown.length} más cercanas de ${list.length}. Escriba para buscar las demás.`, `Showing the ${shown.length} nearest of ${list.length}. Type to search the rest.`)}</p>}
    {canWrite && <button className="btn primary sm" disabled={!chosen} onClick={() => chosen && assign(chosen.id)}>
      {chosen ? L(`Agregar ${g.capturas.length === 1 ? "la foto" : `las ${g.capturas.length} fotos`} a ${chosen.name}`, `Add ${g.capturas.length === 1 ? "the photo" : `the ${g.capturas.length} photos`} to ${chosen.name}`) : L("Elija un área", "Choose an area")}</button>}
    {chosen && !chosen.detectada && <p className="small muted">{L(`Ojo: las fotos están a ${far(chosen.distancia_m)} de esa área. Revise que sea el mismo lugar.`, `Note: the photos are ${far(chosen.distancia_m)} from that area. Check that it is the same place.`)}</p>}
  </div>;
}

function usePlace(c: [number, number] | undefined) {
  const [name, setName] = useState<string | null>(null);
  useEffect(() => {
    let ok = true; setName(null);
    if (c) api.get<{ lugar: string | null }>(`/geo/lugar?lat=${c[1]}&lon=${c[0]}`).then((r) => ok && setName(r.lugar)).catch(() => {});
    return () => { ok = false; };
  }, [c?.[0], c?.[1]]);
  return name;
}
export interface LooseList { grupos: LooseGroup[]; total: number; agrupar_m: number; sugerir_m: number }

export const DIST_LABEL: Record<string, string> = {
  "": L("distancia no declarada", "distance not declared"), cerca: L("a menos de 10 m", "under 10 m away"),
  media: L("a 10–30 m", "10–30 m away"), lejos: L("a más de 30 m", "over 30 m away"),
};

const thumbs = new Map<string, Promise<string>>();
export function useLooseThumb(id: string) {
  const [src, setSrc] = useState<string | null>(null);
  useEffect(() => {
    let ok = true;
    if (!thumbs.has(id)) thumbs.set(id, api.blob(`/field-captures/loose/${id}/file?vista=1`).then((b) => URL.createObjectURL(b)));
    thumbs.get(id)!.then((u) => ok && setSrc(u)).catch(() => {});
    return () => { ok = false; };
  }, [id]);
  return src;
}

function Thumb({ c }: { c: LooseCap }) {
  const src = useLooseThumb(c.id);
  return <figure className="ns-photo">
    {src ? <img src={src} alt={c.note || L("Foto de campo", "Field photo")} /> : <div className="tl-ph"><span className="spinner" /></div>}
    <figcaption>
      <b>{fmtDate(c.captured_at, true)}</b>
      <span className="mono small">{c.lat.toFixed(5)}, {c.lon.toFixed(5)}{c.accuracy_m != null && ` · ±${Math.round(c.accuracy_m)} m`} · {DIST_LABEL[c.distance] ?? c.distance}</span>
      {c.note && <span className="small">{c.note}</span>}
      <span className="small">{c.hash_match ? <span className="badge badge-int-ok">✔ {L("hash del teléfono", "phone hash")}</span> : <span className="badge badge-int-bad">✘ {L("hash distinto", "hash differs")}</span>}
        {c.integrity_flags.filter((f) => f !== "hash_archivo_no_coincide").map((f) => <span key={f} className="danger-text"> · {INTEGRITY[f] ?? f}</span>)}</span>
    </figcaption>
  </figure>;
}

/** Bandeja de OBSERVAR con las fotos que llegaron de CAPTURAR como «sitio nuevo». */
export default function NewSites() {
  const nav = useNavigate();
  const { canWrite } = useAuth();
  const { bump } = useRefresh();
  const notice = useNotice();
  const q = useAsync(() => api.get<LooseList>("/field-captures/loose"), []);
  const [sel, setSel] = useState(0);
  const groups = q.data?.grupos ?? [];
  const g = groups[Math.min(sel, groups.length - 1)];
  const place = usePlace(g?.centro);
  const overlays = useMemo(() => !g ? [] : [
    { id: "prop", geometry: g.poligono_propuesto, color: "#fbbf24", label: L("Polígono propuesto", "Proposed polygon") },
    ...g.capturas.map((c, i) => ({ id: c.id, geometry: { type: "Point", coordinates: [c.lon, c.lat] } as Geometry, color: "#fbbf24", label: `${L("Foto", "Photo")} ${i + 1}` })),
  ], [g]);
  const bbox = useMemo(() => {
    if (!g) return null;
    const r = (g.poligono_propuesto.coordinates as number[][][])[0];
    const xs = r.map((p) => p[0]), ys = r.map((p) => p[1]);
    const pad = 0.002;
    return [Math.min(...xs) - pad, Math.min(...ys) - pad, Math.max(...xs) + pad, Math.max(...ys) + pad];
  }, [g]);

  if (q.error) return <ErrorBox error={q.error} onRetry={q.reload} />;
  if (!q.data) return <Loading />;
  const assign = async (areaId: string) => {
    try {
      const r = await api.post<{ asignadas: number }>("/field-captures/loose/assign", { ids: g.capturas.map((c) => c.id), area_id: areaId });
      notice.ok(L(`${r.asignadas} foto(s) agregadas al área.`, `${r.asignadas} photo(s) added to the area.`));
      bump(); nav(`/areas/${areaId}`);
    } catch (e) { notice.err((e as Error).message); }
  };
  return <div className="page">
    <div className="page-h">
      <h1>{L("Fotos de sitios nuevos", "Photos of new sites")}</h1>
      <p className="muted">{L(`Fotos tomadas en CAPTURAR como «sitio nuevo». Las que están a menos de ${q.data.agrupar_m} m entre sí se agrupan como un mismo sitio, y se propone un polígono que las abarca con 50 m de margen (100 m de lado como mínimo). La ubicación es la del teléfono, no la de lo fotografiado: revise el polígono antes de guardar.`, `Photos taken in CAPTURE as a “new site”. Those less than ${q.data.agrupar_m} m apart are grouped as one site, and a polygon covering them with a 50 m margin (at least 100 m per side) is proposed. The location is the phone’s, not the photographed object’s: check the polygon before saving.`)}</p>
    </div>
    {notice.node}
    {groups.length === 0 ? <Empty>{L("No hay fotos de sitios nuevos pendientes.", "There are no pending new-site photos.")} <Link to="/captura" className="btn sm">{L("Ir a CAPTURAR", "Go to CAPTURE")}</Link></Empty> :
      <div className="grid-map">
        <div>
          <MapView overlays={overlays} fitBbox={bbox} height={520} />
          <p className="small muted"><span className="sw" style={{ background: "#fbbf24" }} /> {L("Fotos y polígono propuesto", "Photos and proposed polygon")}</p>
        </div>
        <aside>
          <Card title={L(`Sitios (${groups.length})`, `Sites (${groups.length})`)}>
            <ul className="ns-list">{groups.map((x, i) => <li key={x.capturas[0].id}>
              <button className={i === sel ? "on" : ""} onClick={() => setSel(i)}>
                <b>{L("Sitio", "Site")} {i + 1}</b> · {x.capturas.length} {x.capturas.length === 1 ? L("foto", "photo") : L("fotos", "photos")}
                <span className="small muted"> · {fmtDate(x.capturas[0].captured_at)}</span>
                {x.area_cercana && <span className="small"> · {L("cerca de", "near")} {x.area_cercana.name}</span>}
              </button></li>)}</ul>
          </Card>
          {g && <Card title={L("Qué hacer con este sitio", "What to do with this site")}>
            {place && <p className="small">📍 {place}</p>}
            {g.areas ? <AreaChooser g={g} assign={assign} canWrite={canWrite} /> : g.area_cercana && <div className="ns-near">
              <p>{L(`Está a ${Math.round(g.area_cercana.distancia_m)} m del área «${g.area_cercana.name}». Si es el mismo lugar, agréguelas allí en vez de crear otra área.`, `It is ${Math.round(g.area_cercana.distancia_m)} m from the area “${g.area_cercana.name}”. If it is the same place, add them there instead of creating another area.`)}</p>
              {canWrite && <button className="btn primary sm" onClick={() => assign(g.area_cercana!.id)}>{L("Agregar a", "Add to")} {g.area_cercana.code}</button>}
            </div>}
            {canWrite && <p className="small">{L("¿Es un lugar que todavía no se observa?", "Is it a place not yet being observed?")}{" "}
              <button className={`btn sm ${g.area_cercana ? "" : "primary"}`} onClick={() => nav(`/areas/nueva?capturas=${g.capturas.map((c) => c.id).join(",")}`)}>
              {L("Crear área nueva con estas fotos", "Create a new area with these photos")}</button></p>}
            <div className="ns-photos">{g.capturas.map((c) => <Thumb key={c.id} c={c} />)}</div>
          </Card>}
        </aside>
      </div>}
  </div>;
}
