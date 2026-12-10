/** Reconoce coordenadas escritas de las formas más comunes y devuelve [latitud, longitud], o null.
 *
 *  Decimales: «11.2452, -73.5551», «11,2452; -73,5551», «11.2452 -73.5551».
 *  Grados, minutos y segundos: «11°14'43" N 73°33'18" O», «11 14 43 N, 73 33 18 W», «N 11°14.7' W 73°33.3'».
 *  La letra del hemisferio manda sobre el signo: S y O/W son negativas. Primero va la latitud. */
export function parseCoords(text: string): [number, number] | null {
  const t = text.trim().replace(/[′’']/g, "'").replace(/[″”"]|''/g, '"').replace(/º/g, "°");
  if (!t) return null;
  const ok = (lat: number, lon: number): [number, number] | null =>
    Number.isFinite(lat) && Number.isFinite(lon) && Math.abs(lat) <= 90 && Math.abs(lon) <= 180 ? [lat, lon] : null;

  // Decimales con punto y separador coma, punto y coma o espacio.
  let m = t.match(/^\s*([+-]?\d+(?:\.\d+)?)\s*[,;\s]\s*([+-]?\d+(?:\.\d+)?)\s*$/);
  if (m) return ok(+m[1], +m[2]);
  // Decimales con coma decimal: el separador debe ser punto y coma o espacio.
  m = t.match(/^\s*([+-]?\d+(?:,\d+)?)\s*[;\s]\s*([+-]?\d+(?:,\d+)?)\s*$/);
  if (m) return ok(+m[1].replace(",", "."), +m[2].replace(",", "."));

  // Grados, minutos y segundos (o grados y minutos decimales), con letra de hemisferio antes o después.
  const part = String.raw`([NSEWO])?\s*(\d+(?:[.,]\d+)?)\s*(?:°|\s)\s*(?:(\d+(?:[.,]\d+)?)\s*(?:'|\s)\s*)?(?:(\d+(?:[.,]\d+)?)\s*"?\s*)?([NSEWO])?`;
  m = t.toUpperCase().match(new RegExp(`^\\s*${part}\\s*[,;]?\\s*${part}\\s*$`));
  if (m) {
    const val = (d?: string, mi?: string, s?: string) => +(d ?? "0").replace(",", ".") + +(mi ?? "0").replace(",", ".") / 60 + +(s ?? "0").replace(",", ".") / 3600;
    // Con la letra delante («N 11° W 73°»), la que el patrón deja al final de la primera es la de la segunda.
    const h1 = m[1] || m[5], h2 = m[6] || m[10] || (m[1] && m[5] ? m[5] : undefined);
    if (!h1 && !h2 && !/[°'"]/.test(t)) return null;
    let a = val(m[2], m[3], m[4]), b = val(m[7], m[8], m[9]);
    // Si la primera es este/oeste, vienen al revés.
    if (h1 && "EWO".includes(h1)) { [a, b] = [b, a]; }
    const latH = h1 && "NS".includes(h1) ? h1 : h2 && "NS".includes(h2) ? h2 : null;
    const lonH = h1 && "EWO".includes(h1) ? h1 : h2 && "EWO".includes(h2) ? h2 : null;
    if (latH === "S") a = -a;
    if (lonH === "W" || lonH === "O") b = -b;
    return ok(a, b);
  }
  return null;
}

/** Texto corto de unas coordenadas, con 5 decimales (≈ 1 m). */
export const fmtCoords = ([lat, lon]: [number, number]) => `${lat.toFixed(5)}, ${lon.toFixed(5)}`;
