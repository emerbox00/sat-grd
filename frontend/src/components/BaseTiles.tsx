import { L } from "../i18n";

/** Mapa base (o solo sus etiquetas) dibujado con teselas dentro del mismo marco que la imagen de satélite: mismo
 *  encuadre y misma escala, y se acerca con el mismo zoom. Cada tesela se coloca por sus bordes en grados, así que
 *  queda alineada con la imagen y con las líneas dibujadas encima. Solo se piden las teselas que se ven. */

export const BASE_TILES = (import.meta.env.VITE_BASEMAP_TILES as string | undefined) || "https://tile.openstreetmap.org/{z}/{x}/{y}.png";
// Etiquetas sin clave de acceso: capas de referencia de Esri (nombres de lugares y límites, y vías), transparentes.
export const LABEL_TILES = "https://server.arcgisonline.com/ArcGIS/rest/services/Reference/World_Boundaries_and_Places/MapServer/tile/{z}/{y}/{x}";
export const ROAD_TILES = "https://server.arcgisonline.com/ArcGIS/rest/services/Reference/World_Transportation/MapServer/tile/{z}/{y}/{x}";
export const BASE_ATTRIB = (import.meta.env.VITE_BASEMAP_ATTRIBUTION as string | undefined) || L("© colaboradores de OpenStreetMap", "© OpenStreetMap contributors");
export const LABEL_ATTRIB = L("Etiquetas © Esri y sus proveedores", "Labels © Esri and its providers");

const lon2x = (lon: number, z: number) => ((lon + 180) / 360) * 2 ** z;
const lat2y = (lat: number, z: number) => {
  const r = (lat * Math.PI) / 180;
  return ((1 - Math.log(Math.tan(r) + 1 / Math.cos(r)) / Math.PI) / 2) * 2 ** z;
};
const x2lon = (x: number, z: number) => (x / 2 ** z) * 360 - 180;
const y2lat = (y: number, z: number) => (Math.atan(Math.sinh(Math.PI * (1 - (2 * y) / 2 ** z))) * 180) / Math.PI;

/** `e` = extensión de la imagen [O, S, E, N]; `ks`, `uc`, `vc` = acercamiento y centro visible (0–1) del marco;
 *  `px` = ancho del marco en pantalla. */
export default function BaseTiles({ e, ks, uc, vc, px, template, className }: { e: number[]; ks: number; uc: number; vc: number; px: number; template: string; className?: string }) {
  const span = e[2] - e[0], hspan = e[3] - e[1];
  // Nivel de zoom de las teselas para que cada una se vea de unos 256 px.
  const z = Math.max(0, Math.min(19, Math.round(Math.log2((360 * px * ks) / (256 * span)))));
  // Parte visible de la imagen, con un margen de media pantalla para que al mover no aparezcan huecos.
  const half = 0.5 / ks + 0.25 / ks;
  const v = [e[0] + Math.max(0, uc - half) * span, e[3] - Math.min(1, vc + half) * hspan, e[0] + Math.min(1, uc + half) * span, e[3] - Math.max(0, vc - half) * hspan];
  const x0 = Math.floor(lon2x(v[0], z)), x1 = Math.floor(lon2x(v[2], z));
  const y0 = Math.floor(lat2y(v[3], z)), y1 = Math.floor(lat2y(v[1], z));
  if ((x1 - x0 + 1) * (y1 - y0 + 1) > 120) return null;
  const tiles = [];
  for (let x = x0; x <= x1; x++) for (let y = y0; y <= y1; y++) {
    const w = x2lon(x, z), east = x2lon(x + 1, z), n = y2lat(y, z), s = y2lat(y + 1, z);
    const url = template.replace("{z}", String(z)).replace("{x}", String(x)).replace("{y}", String(y)).replace("{s}", "abcd"[(x + y) % 4]);
    tiles.push(<img key={`${z}/${x}/${y}`} src={url} alt="" draggable={false} loading="lazy" referrerPolicy="strict-origin-when-cross-origin"
      style={{ left: `${((w - e[0]) / span) * 100}%`, top: `${((e[3] - n) / hspan) * 100}%`, width: `${((east - w) / span) * 100}%`, height: `${((n - s) / hspan) * 100}%` }} />);
  }
  return <div className={`base-tiles${className ? ` ${className}` : ""}`} aria-hidden>{tiles}</div>;
}
