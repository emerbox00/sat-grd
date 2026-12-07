import { PointerEvent, useMemo, useRef, useState } from "react";
import { L, LOC } from "../i18n";
import { toTs } from "../labels";
import type { Geometry, Observation } from "../types";
import { useImage } from "./timelineEnv";

const DAY = 86400000;
const dia = (t: number) => new Date(t).toLocaleDateString(LOC, { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" });
const img = (o: Observation) => o.evidence.find((e) => e.content_type.startsWith("image/"));
const sensor = (o: Observation) => (o.origin === "sentinel1" ? "radar" : "optico");

/**
 * Deslizador para comparar dos fechas de la misma área. Cada imagen se coloca según sus coordenadas, así que las dos
 * quedan alineadas aunque sus recortes no midan exactamente lo mismo. Funciona igual en OBSERVAR y en VERIFICAR.
 */
export default function DateCompare({ sat, all, cur, onClose }: { sat: Observation[]; all: Observation[]; cur: number; onClose: () => void }) {
  const withImg = useMemo(() => sat.filter((o) => img(o) && o.image_bounds), [sat]);
  const atCur = useMemo(() => [...withImg].reverse().find((o) => toTs(o.acquisition_date) <= cur) ?? withImg[withImg.length - 1], [withImg, cur]);
  const [kind, setKind] = useState<"optico" | "radar">(atCur ? sensor(atCur) : "optico");
  const list = withImg.filter((o) => sensor(o) === kind);
  const [ia, setIa] = useState(() => list[0]?.id ?? "");
  const [ib, setIb] = useState(() => (atCur && sensor(atCur) === kind ? atCur.id : list[list.length - 1]?.id ?? ""));
  const [pos, setPos] = useState(50);
  const frame = useRef<HTMLDivElement>(null);
  const drag = useRef(false);
  const a = list.find((o) => o.id === ia) ?? list[0];
  const b = list.find((o) => o.id === ib) ?? list[list.length - 1];
  const sa = useImage(a ? img(a)?.id : undefined);
  const sb = useImage(b ? img(b)?.id : undefined);
  const kinds = Array.from(new Set(withImg.map(sensor)));

  if (list.length < 2 || !a || !b) return <div className="dc">
    <p className="muted">{L("Hacen falta al menos dos imágenes del mismo sensor para comparar.", "At least two images from the same sensor are needed to compare.")}</p>
    <button className="btn sm" onClick={onClose}>{L("Volver", "Back")}</button>
  </div>;

  const ba = a.image_bounds!, bb = b.image_bounds!;
  const ext = [Math.min(ba[0], bb[0]), Math.min(ba[1], bb[1]), Math.max(ba[2], bb[2]), Math.max(ba[3], bb[3])];
  const lat = ((ext[1] + ext[3]) / 2) * Math.PI / 180;
  const ratio = (ext[3] - ext[1]) / ((ext[2] - ext[0]) * Math.cos(lat) || 1);
  const box = (bnd: number[]) => ({ left: `${((bnd[0] - ext[0]) / (ext[2] - ext[0])) * 100}%`, top: `${((ext[3] - bnd[3]) / (ext[3] - ext[1])) * 100}%`,
    width: `${((bnd[2] - bnd[0]) / (ext[2] - ext[0])) * 100}%`, height: `${((bnd[3] - bnd[1]) / (ext[3] - ext[1])) * 100}%` });
  // Orilla trazada el mismo día que cada imagen, si existe.
  const shore = (o: Observation) => all.find((x) => x.variable === "linea_costa" && Math.abs(toTs(x.acquisition_date) - toTs(o.acquisition_date)) < DAY && x.geometry?.type === "LineString")?.geometry ?? null;
  const pts = (g: Geometry | null) => (g ? (g.coordinates as number[][]).map(([lo, la]) => `${((lo - ext[0]) / (ext[2] - ext[0])) * 100},${((ext[3] - la) / (ext[3] - ext[1])) * 100}`).join(" ") : null);
  const la = pts(shore(a)), lb = pts(shore(b));
  const ta = toTs(a.acquisition_date), tb = toTs(b.acquisition_date);
  const d1 = new Date(ta), d2 = new Date(tb);
  const doy = (d: Date) => (Date.UTC(d.getUTCFullYear(), d.getUTCMonth(), d.getUTCDate()) - Date.UTC(d.getUTCFullYear(), 0, 0)) / DAY;
  const gap = Math.abs(doy(d1) - doy(d2)), season = Math.min(gap, 366 - gap) > 45;
  const move = (clientX: number) => {
    const r = frame.current!.getBoundingClientRect();
    setPos(Math.max(0, Math.min(100, ((clientX - r.left) / r.width) * 100)));
  };
  const opts = list.map((o) => <option key={o.id} value={o.id}>{dia(toTs(o.acquisition_date))}{o.cloud_cover_pct != null ? ` · ${Math.round(o.cloud_cover_pct)} % ${L("nubes", "clouds")}` : ""}</option>);

  return <div className="dc">
    <div className="dc-ctl row gap wrap">
      <label className="small">{L("Antes", "Before")} <select value={a.id} onChange={(e) => setIa(e.target.value)} aria-label={L("Fecha de antes", "Before date")}>{opts}</select></label>
      <button className="btn xs" onClick={() => { setIa(b.id); setIb(a.id); }} aria-label={L("Intercambiar fechas", "Swap dates")}>⇄</button>
      <label className="small">{L("Después", "After")} <select value={b.id} onChange={(e) => setIb(e.target.value)} aria-label={L("Fecha de después", "After date")}>{opts}</select></label>
      {kinds.length > 1 && <select className="small" value={kind} onChange={(e) => { const k = e.target.value as "optico" | "radar"; setKind(k); const l = withImg.filter((o) => sensor(o) === k); setIa(l[0]?.id ?? ""); setIb(l[l.length - 1]?.id ?? ""); }} aria-label={L("Sensor", "Sensor")}>
        <option value="optico">{L("Óptico (Sentinel-2)", "Optical (Sentinel-2)")}</option><option value="radar">{L("Radar (Sentinel-1)", "Radar (Sentinel-1)")}</option></select>}
      <button className="btn xs" onClick={onClose}>{L("Cerrar comparación", "Close comparison")}</button>
    </div>
    <div className="dc-frame" ref={frame} style={{ aspectRatio: `${1 / ratio}` }}
      onPointerDown={(e: PointerEvent) => { drag.current = true; (e.target as Element).setPointerCapture?.(e.pointerId); move(e.clientX); }}
      onPointerMove={(e: PointerEvent) => drag.current && move(e.clientX)} onPointerUp={() => (drag.current = false)}>
      <div className="dc-layer">{sa ? <img src={sa} style={box(ba)} alt={`${L("Antes", "Before")}: ${dia(ta)}`} draggable={false} /> : <span className="spinner" />}</div>
      <div className="dc-layer" style={{ clipPath: `inset(0 0 0 ${pos}%)` }}>{sb ? <img src={sb} style={box(bb)} alt={`${L("Después", "After")}: ${dia(tb)}`} draggable={false} /> : null}</div>
      {(la || lb) && <svg viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden>
        {la && <polyline className="l-base" points={la} vectorEffect="non-scaling-stroke" />}
        {lb && <polyline className="l-cur" points={lb} vectorEffect="non-scaling-stroke" />}
      </svg>}
      <div className="dc-bar" style={{ left: `${pos}%` }}><i /></div>
      <span className="dc-tag l">{dia(ta)}</span><span className="dc-tag r">{dia(tb)}</span>
    </div>
    <input type="range" min={0} max={100} value={pos} onChange={(e) => setPos(+e.target.value)} className="dc-range"
      aria-label={L("Posición del deslizador: izquierda muestra antes, derecha muestra después", "Slider position: left shows before, right shows after")} />
    <p className="small muted">{(la || lb) && <>{L("Línea clara: orilla de antes; línea fuerte: orilla de después. ", "Light line: earlier shoreline; strong line: later shoreline. ")}</>}
      {season ? <b>{L("Las fechas son de distinta época del año: parte del cambio puede ser estacional (lluvias, marea, cultivos). ", "The dates are from different times of year: part of the change may be seasonal (rain, tide, crops). ")}</b> : null}
      {L("La comparación visual no corrige iluminación, nubes, marea ni diferencias de adquisición.", "The visual comparison does not correct lighting, clouds, tide or acquisition differences.")}</p>
  </div>;
}
