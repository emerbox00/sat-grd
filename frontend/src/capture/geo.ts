/** Qué área contiene una posición GPS, sin conexión: punto en polígono y distancia al borde en metros. */
import type { Geometry } from "../types";

type Pt = [number, number]; // [lon, lat]
export const NEAR_M = 100; // como el servidor: a menos de 100 m se propone el área

function inRing(p: Pt, ring: number[][]): boolean {
  let inside = false;
  for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
    const [xi, yi] = ring[i], [xj, yj] = ring[j];
    if ((yi > p[1]) !== (yj > p[1]) && p[0] < ((xj - xi) * (p[1] - yi)) / (yj - yi) + xi) inside = !inside;
  }
  return inside;
}

/** Distancia en metros del punto a un segmento, en una proyección local (suficiente a escala de un sitio). */
function segM(p: Pt, a: number[], b: number[]): number {
  const kx = 111320 * Math.cos((p[1] * Math.PI) / 180), ky = 110540;
  const ax = (a[0] - p[0]) * kx, ay = (a[1] - p[1]) * ky, bx = (b[0] - p[0]) * kx, by = (b[1] - p[1]) * ky;
  const dx = bx - ax, dy = by - ay, l2 = dx * dx + dy * dy;
  const t = l2 ? Math.max(0, Math.min(1, -(ax * dx + ay * dy) / l2)) : 0;
  return Math.hypot(ax + t * dx, ay + t * dy);
}

function lines(g: Geometry): number[][][] {
  const c = g.coordinates as unknown;
  switch (g.type) {
    case "Polygon": return c as number[][][];
    case "MultiPolygon": return (c as number[][][][]).flat();
    case "LineString": return [c as number[][]];
    case "MultiLineString": return c as number[][][];
    case "Point": return [[c as number[], c as number[]]];
    default: return [];
  }
}

function contains(g: Geometry, p: Pt): boolean {
  const c = g.coordinates as unknown;
  if (g.type === "Polygon") { const r = c as number[][][]; return inRing(p, r[0]) && !r.slice(1).some((h) => inRing(p, h)); }
  if (g.type === "MultiPolygon") return (c as number[][][][]).some((r) => inRing(p, r[0]) && !r.slice(1).some((h) => inRing(p, h)));
  return false;
}

/** 0 si el punto está dentro; si no, metros hasta el borde más cercano. */
export function distanceM(g: Geometry, lat: number, lon: number): number {
  const p: Pt = [lon, lat];
  if (contains(g, p)) return 0;
  let best = Infinity;
  for (const l of lines(g)) for (let i = 0; i + 1 < l.length; i++) best = Math.min(best, segM(p, l[i], l[i + 1]));
  return best;
}

export interface Detected<T> { area: T; m: number }
/** El área que contiene el punto o, si ninguna, la más cercana a menos de NEAR_M. */
export function detectArea<T extends { geometry?: Geometry | null }>(areas: T[], lat: number, lon: number): Detected<T> | null {
  let best: Detected<T> | null = null;
  for (const a of areas) {
    if (!a.geometry) continue;
    const m = distanceM(a.geometry, lat, lon);
    if (m <= NEAR_M && (!best || m < best.m)) best = { area: a, m };
  }
  return best;
}
