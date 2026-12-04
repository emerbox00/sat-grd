import { L } from "./i18n";
/** Convierte líneas «lat, lon» (una por línea o separadas por ;) en pares [lon, lat] (orden GeoJSON). */
export function parseCoordsList(text: string): [number, number][] {
  return text.split(/\n|;/).map((l) => l.trim()).filter(Boolean).map((l) => {
    const [lat, lon] = l.split(/[,\s]+/).map((x) => parseFloat(x));
    if (!Number.isFinite(lat) || !Number.isFinite(lon) || Math.abs(lat) > 90 || Math.abs(lon) > 180) throw new Error(L(`Coordenada no válida: «${l}» (use lat, lon)`, `Invalid coordinate: “${l}” (use lat, lon)`));
    return [lon, lat];
  });
}
