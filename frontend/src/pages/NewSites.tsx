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
export interface LooseGroup {
  capturas: LooseCap[]; centro: [number, number]; poligono_propuesto: Geometry;
  area_cercana: { id: string; code: string; name: string; distancia_m: number } | null;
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
    if (!thumbs.has(id)) thumbs.set(id, api.blob(`/field-captures/loose/${id}/file`).then((b) => URL.createObjectURL(b)));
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
            {g.area_cercana && <div className="ns-near">
              <p>{L(`Está a ${Math.round(g.area_cercana.distancia_m)} m del área «${g.area_cercana.name}». Si es el mismo lugar, agréguelas allí en vez de crear otra área.`, `It is ${Math.round(g.area_cercana.distancia_m)} m from the area “${g.area_cercana.name}”. If it is the same place, add them there instead of creating another area.`)}</p>
              {canWrite && <button className="btn primary sm" onClick={() => assign(g.area_cercana!.id)}>{L("Agregar a", "Add to")} {g.area_cercana.code}</button>}
            </div>}
            {canWrite && <button className={`btn sm ${g.area_cercana ? "" : "primary"}`} onClick={() => nav(`/areas/nueva?capturas=${g.capturas.map((c) => c.id).join(",")}`)}>
              {L("Crear área con estas fotos", "Create area with these photos")}</button>}
            <div className="ns-photos">{g.capturas.map((c) => <Thumb key={c.id} c={c} />)}</div>
          </Card>}
        </aside>
      </div>}
  </div>;
}
