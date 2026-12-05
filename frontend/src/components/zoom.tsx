/** Acercamiento compartido entre la vista satelital y la vista gráfica.
 *  El estado se guarda en coordenadas geográficas (centro y factor respecto al rectángulo del área), así que dos
 *  vistas con encuadres distintos muestran siempre el mismo pedazo de terreno. */
import { Minus, Plus, RotateCcw } from "lucide-react";
import { createContext, useContext, useEffect, useRef, useState } from "react";
import { L } from "../i18n";

export const KMAX = 4; // Sentinel-2 tiene píxeles de 10 m: más allá solo se ven cuadros.

export interface ZoomView { lon: number; lat: number; k: number }
export interface ZoomState { v: ZoomView; set: (v: ZoomView) => void; bbox: number[] }

export const ZoomCtx = createContext<ZoomState | null>(null);

export const homeView = (bbox: number[]): ZoomView => ({ lon: (bbox[0] + bbox[2]) / 2, lat: (bbox[1] + bbox[3]) / 2, k: 1 });

/** Mantiene el factor entre 1 y KMAX y el centro dentro del área. */
export function clampView(v: ZoomView, bbox: number[]): ZoomView {
  const k = Math.max(1, Math.min(KMAX, v.k));
  const hw = (bbox[2] - bbox[0]) / (2 * k), hh = (bbox[3] - bbox[1]) / (2 * k);
  return {
    k,
    lon: Math.max(bbox[0] + hw, Math.min(bbox[2] - hw, v.lon)),
    lat: Math.max(bbox[1] + hh, Math.min(bbox[3] - hh, v.lat)),
  };
}

/** Transformación de una vista cuyo marco muestra la extensión `e` [oeste, sur, este, norte] cuando no hay acercamiento.
 *  Devuelve el factor efectivo y una función que lleva coordenadas geográficas a fracciones del marco (0–1). */
export function frameTransform(e: number[], v: ZoomView, bbox: number[]) {
  const ks = Math.max(1, (v.k * (e[2] - e[0])) / (bbox[2] - bbox[0]));
  const lim = (c: number) => (ks <= 1 ? 0.5 : Math.max(0.5 / ks, Math.min(1 - 0.5 / ks, c)));
  const uc = lim((v.lon - e[0]) / (e[2] - e[0])), vc = lim((e[3] - v.lat) / (e[3] - e[1]));
  const toFrame = (lon: number, lat: number): [number, number] => [0.5 + ks * ((lon - e[0]) / (e[2] - e[0]) - uc), 0.5 + ks * ((e[3] - lat) / (e[3] - e[1]) - vc)];
  return { ks, uc, vc, toFrame };
}

/** Ratón, rueda, doble clic y dos dedos sobre un marco; mueve el estado compartido. */
export function useZoomGestures(extent: number[] | null) {
  const z = useContext(ZoomCtx);
  const [el, setEl] = useState<HTMLElement | SVGElement | null>(null);
  const live = useRef({ z, extent });
  live.current = { z, extent };
  useEffect(() => {
    if (!el) return;
    const pts = new Map<number, { x: number; y: number }>();
    let last: { x: number; y: number; d: number } | null = null;
    const geom = () => {
      const { z, extent: e } = live.current;
      if (!z || !e) return null;
      const r = el.getBoundingClientRect();
      if (!r.width || !r.height) return null;
      return { z, e, r, t: frameTransform(e, z.v, z.bbox) };
    };
    /** Acercar por `f` dejando quieto el punto bajo (fx, fy), fracciones del marco. */
    const zoomAt = (f: number, fx: number, fy: number) => {
      const g = geom(); if (!g) return;
      const { z, e, t } = g;
      const u = t.uc + (fx - 0.5) / t.ks, w = t.vc + (fy - 0.5) / t.ks;
      const k2 = Math.max(1, Math.min(KMAX, z.v.k * f));
      const ks2 = Math.max(1, (k2 * (e[2] - e[0])) / (z.bbox[2] - z.bbox[0]));
      const uc2 = u - (fx - 0.5) / ks2, vc2 = w - (fy - 0.5) / ks2;
      z.set(clampView({ k: k2, lon: e[0] + uc2 * (e[2] - e[0]), lat: e[3] - vc2 * (e[3] - e[1]) }, z.bbox));
    };
    const panBy = (dx: number, dy: number) => {
      const g = geom(); if (!g) return;
      const { z, e, r, t } = g;
      if (z.v.k <= 1) return;
      z.set(clampView({ ...z.v, lon: z.v.lon - (dx / r.width / t.ks) * (e[2] - e[0]), lat: z.v.lat + (dy / r.height / t.ks) * (e[3] - e[1]) }, z.bbox));
    };
    const frac = (x: number, y: number) => { const r = el.getBoundingClientRect(); return [(x - r.left) / r.width, (y - r.top) / r.height]; };
    const onWheel = (ev: WheelEvent) => {
      ev.preventDefault();
      const [fx, fy] = frac(ev.clientX, ev.clientY);
      zoomAt(Math.exp(-ev.deltaY * 0.0022), fx, fy);
    };
    const onDown = (ev: PointerEvent) => {
      if ((ev.target as Element).closest?.(".zoom-ctl")) return;
      el.setPointerCapture(ev.pointerId);
      pts.set(ev.pointerId, { x: ev.clientX, y: ev.clientY });
      last = null;
    };
    const onMove = (ev: PointerEvent) => {
      if (!pts.has(ev.pointerId)) return;
      const prev = pts.get(ev.pointerId)!;
      pts.set(ev.pointerId, { x: ev.clientX, y: ev.clientY });
      if (pts.size === 1) { panBy(ev.clientX - prev.x, ev.clientY - prev.y); return; }
      const [a, b] = Array.from(pts.values());
      const cur = { x: (a.x + b.x) / 2, y: (a.y + b.y) / 2, d: Math.hypot(a.x - b.x, a.y - b.y) };
      if (last && last.d > 0) {
        const [fx, fy] = frac(cur.x, cur.y);
        zoomAt(cur.d / last.d, fx, fy);
        panBy(cur.x - last.x, cur.y - last.y);
      }
      last = cur;
    };
    const onUp = (ev: PointerEvent) => { pts.delete(ev.pointerId); last = null; };
    const onDbl = (ev: MouseEvent) => { if ((ev.target as Element).closest?.(".zoom-ctl")) return; const [fx, fy] = frac(ev.clientX, ev.clientY); zoomAt(2, fx, fy); };
    el.addEventListener("wheel", onWheel as EventListener, { passive: false });
    el.addEventListener("pointerdown", onDown as EventListener);
    el.addEventListener("pointermove", onMove as EventListener);
    el.addEventListener("pointerup", onUp as EventListener);
    el.addEventListener("pointercancel", onUp as EventListener);
    el.addEventListener("dblclick", onDbl as EventListener);
    return () => {
      el.removeEventListener("wheel", onWheel as EventListener);
      el.removeEventListener("pointerdown", onDown as EventListener);
      el.removeEventListener("pointermove", onMove as EventListener);
      el.removeEventListener("pointerup", onUp as EventListener);
      el.removeEventListener("pointercancel", onUp as EventListener);
      el.removeEventListener("dblclick", onDbl as EventListener);
    };
  }, [el]);
  return setEl as (node: HTMLElement | SVGElement | null) => void;
}

/** Botones de acercar, alejar y volver a la vista completa. Actúan sobre las dos vistas a la vez. */
export function ZoomControls() {
  const z = useContext(ZoomCtx);
  if (!z) return null;
  const by = (f: number) => z.set(clampView({ ...z.v, k: z.v.k * f }, z.bbox));
  return <div className="zoom-ctl" role="group" aria-label={L("Acercamiento (se aplica a las dos vistas)", "Zoom (applies to both views)")}>
    <button type="button" onClick={() => by(1.6)} disabled={z.v.k >= KMAX} title={L("Acercar", "Zoom in")} aria-label={L("Acercar", "Zoom in")}><Plus size={14} /></button>
    <button type="button" onClick={() => by(1 / 1.6)} disabled={z.v.k <= 1} title={L("Alejar", "Zoom out")} aria-label={L("Alejar", "Zoom out")}><Minus size={14} /></button>
    <button type="button" onClick={() => z.set(homeView(z.bbox))} disabled={z.v.k <= 1} title={L("Ver toda el área", "Show the whole area")} aria-label={L("Ver toda el área", "Show the whole area")}><RotateCcw size={13} /></button>
    {z.v.k > 1.01 && <span className="mono">×{z.v.k.toFixed(1).replace(".", L(",", "."))}</span>}
  </div>;
}

/** Longitud redonda de la barra de escala para que ocupe cerca de `target` metros. */
export function niceUnit(target: number) {
  const units = [5, 10, 20, 25, 50, 100, 200, 250, 500, 1000, 2000, 5000];
  return units.reduce((b, u) => (Math.abs(Math.log(u / target)) < Math.abs(Math.log(b / target)) ? u : b), 100);
}
export const unitLabel = (u: number) => (u >= 1000 ? `${u / 1000} km` : `${u} m`);

/** Ancho en metros de una extensión geográfica (en su latitud media). */
export function widthM(e: number[]) {
  return (e[2] - e[0]) * Math.cos(((e[1] + e[3]) / 2) * Math.PI / 180) * 111320;
}
