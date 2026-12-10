// Qué es cada dominio, qué conviene medir en él y de dónde sale cada dato.
// Los códigos repiten backend/app/catalog/dominios.json (un test de vitest comprueba que coinciden);
// aquí viven los textos en los dos idiomas y los íconos.
import { Building2, CloudLightning, Mountain, Shapes, Sprout, Waves, Waypoints, type LucideIcon } from "lucide-react";
import { useRef } from "react";
import { L } from "./i18n";
import { DOMAIN } from "./labels";

export const DOMAIN_ORDER = ["infraestructura", "geodinamica", "hidrologia", "riesgos", "agricultura", "urbano", "otro"] as const;

export const DOMAIN_ICON: Record<string, LucideIcon> = {
  infraestructura: Waypoints, geodinamica: Mountain, hidrologia: Waves, riesgos: CloudLightning,
  agricultura: Sprout, urbano: Building2, otro: Shapes,
};

export function DomainIcon({ domain, size = 16 }: { domain: string; size?: number }) {
  const I = DOMAIN_ICON[domain] ?? Shapes;
  return <I size={size} className={`ico tone-${domain}`} aria-hidden />;
}

/** Definición corta (globo del menú y texto bajo el selector) y lo que SAT-GRD sigue en ese tipo de lugar. */
export const DOMAIN_INFO: Record<string, { def: string; sigue: string }> = {
  infraestructura: {
    def: L("Puentes, vías, muros, presas y otras obras. Se vigila su estado y si se mueven.", "Bridges, roads, walls, dams and other built works. Their condition and any movement are tracked."),
    sigue: L("En una obra se sigue cómo la encuentran las inspecciones, cuánto tiempo pasa entre una y otra, y si el terreno bajo ella se hunde.", "For a built work, SAT-GRD follows what inspections find, how long it has been since the last one, and whether the ground under it is sinking."),
  },
  geodinamica: {
    def: L("Laderas, taludes y suelos que se deslizan, se hunden o se agrietan.", "Hillsides, slopes and ground that slide, sink or crack."),
    sigue: L("En un terreno inestable se mide cuánto se ha movido y si el movimiento se acelera. También se sigue, día a día, si llueve más de lo habitual sobre una ladera y si la gente ve grietas u otras señales.", "On unstable ground, SAT-GRD measures how far it has moved and whether the movement is speeding up. It also follows, day by day, whether more rain than usual falls on a slope and whether people see cracks or other signs."),
  },
  hidrologia: {
    def: L("Orillas, playas, ríos, ciénagas y cuerpos de agua.", "Shorelines, beaches, rivers, wetlands and water bodies."),
    sigue: L("En la costa o en un río se sigue dónde está la orilla y cuánta agua hay, comparado con el comienzo.", "On a coast or river, SAT-GRD follows where the shoreline is and how much water there is, compared with the start."),
  },
  riesgos: {
    def: L("Zonas golpeadas por inundaciones, incendios, deslizamientos u otros eventos.", "Places hit by floods, fires, landslides or other events."),
    sigue: L("Después de un evento se mide cuánta superficie quedó afectada y si esa mancha crece o se reduce.", "After an event, SAT-GRD measures how much ground was affected and whether that footprint grows or shrinks."),
  },
  agricultura: {
    def: L("Cultivos, potreros y cobertura vegetal.", "Crops, pastures and plant cover."),
    sigue: L("En un cultivo se sigue qué tan verde está la vegetación y si cambia más de lo esperado para la época.", "On farmland, SAT-GRD follows how green the vegetation is and whether it changes more than expected for the season."),
  },
  urbano: {
    def: L("Barrios y bordes de ciudad donde aparecen construcciones nuevas.", "Neighbourhoods and city edges where new buildings appear."),
    sigue: L("En un borde urbano se mide cuánta superficie construida se ha sumado desde el comienzo.", "On an urban edge, SAT-GRD measures how much built-up surface has been added since the start."),
  },
  otro: {
    def: L("Cualquier lugar que no encaje en las demás categorías.", "Any place that does not fit the other categories."),
    sigue: L("Sin una categoría definida se miden solo el tamaño del área y la regularidad de las observaciones. Puede sumar indicadores de otros dominios.", "Without a set category, SAT-GRD only measures the size of the area and how regularly it is observed. You can add indicators from other domains."),
  },
};

/** Indicadores que se marcan solos en todas las áreas, y por dominio. */
export const BASE_IND = ["GEN-SUPERFICIE", "GEN-LONGITUD", "CAL-DIAS-ULTIMA-OBS", "CAL-PROPORCION-VALIDA"];
export const DOMAIN_REC: Record<string, { ind: string[]; comp: string[] }> = {
  infraestructura: { ind: ["GES-DIAS-INSPECCION", "INF-CONDICION-INSPECCION", "INF-DESPL-VERTICAL", "GEO-VEL-DESPL"], comp: ["dem"] },
  geodinamica: { ind: ["INF-DESPL-VERTICAL", "GEO-VEL-DESPL", "GEO-ACEL-DESPL", "GEO-PENDIENTE", "GEO-LLUVIA-ACUM", "GEO-SENALES-CAMPO"], comp: [] },
  hidrologia: { ind: ["HID-DESPL-COSTA", "HID-TASA-COSTA", "HID-CAMBIO-SUP-AGUA"], comp: ["meteo"] },
  riesgos: { ind: ["RIE-SUP-AFECTADA", "RIE-CAMBIO-SUP-AFECTADA"], comp: ["meteo", "dem"] },
  agricultura: { ind: ["AGR-NDVI", "AGR-NDVI-DELTA"], comp: ["meteo"] },
  urbano: { ind: ["URB-CAMBIO-SUP-EDIFICADA"], comp: [] },
  otro: { ind: [], comp: [] },
};
export const ALWAYS_SRC = ["manual"];
/** Anomalías estacionales: el sistema las activa solo cuando el área junta una serie mensual suficiente. */
export const SEASONAL = ["EST-ANOM-NDVI", "EST-ANOM-AGUA", "EST-ANOM-AGUA-RADAR", "EST-ANOM-SUELO"];

export const IND_SOURCES: Record<string, string[]> = {
  "GEN-SUPERFICIE": [], "GEN-LONGITUD": [], "CAL-DIAS-ULTIMA-OBS": [], "CAL-PROPORCION-VALIDA": [],
  "GES-DIAS-INSPECCION": ["manual"], "INF-CONDICION-INSPECCION": ["manual"],
  "INF-DESPL-VERTICAL": ["gnss_topo", "sentinel1_insar"], "GEO-VEL-DESPL": ["gnss_topo", "sentinel1_insar"], "GEO-ACEL-DESPL": ["gnss_topo", "sentinel1_insar"],
  "HID-DESPL-COSTA": ["sentinel2"], "HID-TASA-COSTA": ["sentinel2"], "HID-CAMBIO-SUP-AGUA": ["sentinel2", "sentinel1_rtc"],
  "RIE-SUP-AFECTADA": ["sentinel2", "manual"], "RIE-CAMBIO-SUP-AFECTADA": ["sentinel2", "manual"],
  "AGR-NDVI": ["sentinel2"], "AGR-NDVI-DELTA": ["sentinel2"],
  "URB-CAMBIO-SUP-EDIFICADA": ["sentinel2"],
  "EST-ANOM-NDVI": ["sentinel2"], "EST-ANOM-AGUA": ["sentinel2"], "EST-ANOM-AGUA-RADAR": ["sentinel1_rtc"], "EST-ANOM-SUELO": ["sentinel2"],
  "GEO-PENDIENTE": ["dem"], "GEO-LLUVIA-ACUM": ["meteo"], "GEO-SENALES-CAMPO": ["manual"],
};

/** Qué mide cada indicador, en una línea y sin jerga. */
export const IND_PLAIN: Record<string, string> = {
  "GEN-SUPERFICIE": L("El tamaño del área que dibujó. Sale del dibujo, no necesita imágenes.", "The size of the area you drew. It comes from the drawing and needs no imagery."),
  "GEN-LONGITUD": L("El perímetro, o el largo si es un corredor. También sale del dibujo.", "The perimeter, or the length for a corridor. It also comes from the drawing."),
  "CAL-DIAS-ULTIMA-OBS": L("Avisa si el área lleva mucho tiempo sin datos nuevos.", "Warns when the area has gone a long time without new data."),
  "CAL-PROPORCION-VALIDA": L("Qué parte de las observaciones sirve (sin nubes, sin errores).", "How many observations are usable (no clouds, no errors)."),
  "GES-DIAS-INSPECCION": L("Cuántos días han pasado desde la última inspección revisada.", "How many days since the last reviewed inspection."),
  "INF-CONDICION-INSPECCION": L("La nota de estado que da la inspección profesional, de bueno a crítico.", "The condition score given by the professional inspection, from good to critical."),
  "INF-DESPL-VERTICAL": L("Cuánto ha bajado o subido el terreno desde la primera medición.", "How far the ground has gone down or up since the first measurement."),
  "GEO-VEL-DESPL": L("A qué ritmo se mueve: centímetros por año.", "How fast it is moving, in centimetres per year."),
  "GEO-ACEL-DESPL": L("Si ese ritmo aumenta, que es la señal de alarma más clara.", "Whether that pace is increasing, the clearest warning sign."),
  "HID-DESPL-COSTA": L("Cuántos metros avanzó o retrocedió la orilla desde la línea base.", "How many metres the shoreline advanced or retreated since the baseline."),
  "HID-TASA-COSTA": L("A qué ritmo se mueve la orilla: metros por año.", "How fast the shoreline moves, in metres per year."),
  "HID-CAMBIO-SUP-AGUA": L("Si la ciénaga, el río o el embalse tiene más o menos agua que al comienzo.", "Whether the wetland, river or reservoir holds more or less water than at the start."),
  "RIE-SUP-AFECTADA": L("Cuántas hectáreas quedaron inundadas, quemadas o cubiertas por el evento.", "How many hectares were flooded, burned or buried by the event."),
  "RIE-CAMBIO-SUP-AFECTADA": L("Si la zona afectada crece o se reduce entre una observación y la siguiente.", "Whether the affected zone grows or shrinks from one observation to the next."),
  "AGR-NDVI": L("Qué tan verde y vigorosa está la vegetación (índice NDVI).", "How green and vigorous the vegetation is (NDVI index)."),
  "AGR-NDVI-DELTA": L("Cuánto cambió ese verdor respecto del comienzo.", "How much that greenness changed since the start."),
  "URB-CAMBIO-SUP-EDIFICADA": L("Cuántas hectáreas construidas se sumaron.", "How many hectares of buildings were added."),
  "EST-ANOM-NDVI": L("Si el verdor de este mes es raro para la época del año.", "Whether this month's greenness is unusual for the time of year."),
  "EST-ANOM-AGUA": L("Si el agua de este mes es rara para la época del año.", "Whether this month's water is unusual for the time of year."),
  "EST-ANOM-AGUA-RADAR": L("Lo mismo, visto por el radar, que funciona con nubes.", "The same, seen by radar, which works through clouds."),
  "EST-ANOM-SUELO": L("Si hay más suelo desnudo de lo normal para la época.", "Whether there is more bare ground than usual for the season."),
  "GEO-PENDIENTE": L("Qué tan inclinado es el terreno. Si es casi plano, la lluvia sola no activa avisos de deslizamiento.", "How steep the ground is. If it is almost flat, rain alone does not trigger landslide warnings."),
  "GEO-LLUVIA-ACUM": L("Si la lluvia de los últimos 3, 7 o 30 días es más de lo que suele caer aquí. Es lo que más dispara deslizamientos.", "Whether the rain of the last 3, 7 or 30 days is more than usually falls here. It is the most common landslide trigger."),
  "GEO-SENALES-CAMPO": L("Grietas, árboles inclinados o agua que brota, marcados por la gente al tomar fotos.", "Cracks, leaning trees or seeping water, marked by people when taking photos."),
};

/** Qué es cada fuente y su principal límite, dicho para quien no conoce los satélites. */
export const SRC_PLAIN: Record<string, { short: string; what: string }> = {
  sentinel2: { short: L("Sentinel-2 · imagen óptica", "Sentinel-2 · optical image"), what: L("Foto en color desde el espacio cada 5 días, 10 m por píxel. Se ve la vegetación, el agua y la orilla, pero no ve a través de las nubes.", "A colour photo from space every 5 days, 10 m per pixel. It shows vegetation, water and shorelines, but cannot see through clouds.") },
  sentinel1_rtc: { short: L("Sentinel-1 · radar", "Sentinel-1 · radar"), what: L("Ve con nubes y de noche. Distingue muy bien el agua de la tierra. Una pasada cada 6 a 12 días.", "Sees through clouds and at night. Tells water from land very well. One pass every 6 to 12 days.") },
  sentinel1_insar: { short: L("Sentinel-1 · interferometría (InSAR)", "Sentinel-1 · interferometry (InSAR)"), what: L("Compara pasadas del radar para medir hundimientos de milímetros. Hoy se procesa por fuera y aquí se cargan los resultados.", "Compares radar passes to measure millimetre-scale sinking. It is processed elsewhere for now and the results are uploaded here.") },
  gnss_topo: { short: L("GNSS y topografía", "GNSS and surveying"), what: L("Mediciones en el sitio con GPS de precisión o equipo topográfico. Es la referencia más exacta para saber si algo se mueve.", "On-site measurements with survey-grade GPS or surveying equipment. The most accurate reference to know whether something is moving.") },
  dem: { short: L("Modelo de elevación", "Elevation model"), what: L("La altura del terreno punto por punto. Sirve para pendientes y perfiles, y para entender por dónde corre el agua.", "Ground height point by point. Used for slopes and profiles, and to see where water runs.") },
  meteo: { short: L("Clima y caudales", "Weather and river flow"), what: L("Lluvia, temperatura y caudales. No mide el área, pero ayuda a explicar por qué cambió.", "Rain, temperature and river flow. It does not measure the area, but helps explain why it changed.") },
  copernicus_stac: { short: L("Catálogo Copernicus", "Copernicus catalogue"), what: L("Dice qué imágenes existen del área y de qué fecha. No mide nada por sí solo.", "Lists which images exist for the area and their dates. It measures nothing on its own.") },
  nominatim: { short: L("Búsqueda de lugares", "Place search"), what: L("Encuentra lugares por su nombre. No produce mediciones.", "Finds places by name. It produces no measurements.") },
  manual: { short: L("Fotos de campo y archivos", "Field photos and files"), what: L("Lo que la gente sube con CAPTURAR: fotos, inspecciones, levantamientos y documentos.", "What people upload with CAPTURE: photos, inspections, surveys and documents.") },
};

/** Lo recomendado para un dominio: indicadores base y propios, y las fuentes que estos necesitan. */
export function recommendedFor(domain: string) {
  const rec = DOMAIN_REC[domain] ?? DOMAIN_REC.otro;
  const ind = [...BASE_IND, ...rec.ind];
  return { ind, src: sourcesFor(ind, domain) };
}

/** Fuentes que necesitan los indicadores elegidos, más las que siempre se ofrecen y las complementarias del dominio. */
export function sourcesFor(ind: string[], domain: string): string[] {
  const need = ind.flatMap((c) => IND_SOURCES[c] ?? []);
  return [...new Set([...ALWAYS_SRC, ...need, ...(DOMAIN_REC[domain]?.comp ?? [])])];
}

/** Indicadores elegidos que se quedarían sin ninguna fuente si se quita «code». */
export function orphanedBy(code: string, ind: string[], srcs: string[]): string[] {
  const left = srcs.filter((s) => s !== code);
  return ind.filter((c) => (IND_SOURCES[c] ?? []).includes(code) && !(IND_SOURCES[c] ?? []).some((s) => left.includes(s)));
}

/** Selector de categoría con íconos (un grupo de opciones, navegable con las flechas) y la definición del elegido debajo. */
export function DomainPicker({ value, onChange, label }: { value: string; onChange: (d: string) => void; label: string }) {
  const box = useRef<HTMLDivElement>(null);
  const key = (e: React.KeyboardEvent, i: number) => {
    const step = e.key === "ArrowRight" || e.key === "ArrowDown" ? 1 : e.key === "ArrowLeft" || e.key === "ArrowUp" ? -1 : 0;
    if (!step) return;
    e.preventDefault();
    const d = DOMAIN_ORDER[(i + step + DOMAIN_ORDER.length) % DOMAIN_ORDER.length];
    onChange(d);
    (box.current?.querySelector(`[data-d="${d}"]`) as HTMLElement | null)?.focus();
  };
  return <div className="field">
    <span id="dom-pick-l">{label}</span>
    <div ref={box} className="dom-pick" role="radiogroup" aria-labelledby="dom-pick-l">
      {DOMAIN_ORDER.map((d, i) => <button type="button" key={d} data-d={d} role="radio" aria-checked={value === d} tabIndex={value === d ? 0 : -1}
        onClick={() => onChange(d)} onKeyDown={(e) => key(e, i)}><DomainIcon domain={d} size={17} />{DOMAIN[d]}</button>)}
    </div>
    <p className="dom-def"><DomainIcon domain={value} />{DOMAIN_INFO[value]?.def}</p>
  </div>;
}

/** Señales de deslizamiento que CAPTURAR pregunta en las áreas que siguen GEO-SENALES-CAMPO (mismos códigos que landslide.SIGNALS). */
export const LANDSLIDE_SIGNALS: [string, string][] = [
  ["grietas_suelo", L("Grietas nuevas en el suelo", "New cracks in the ground")],
  ["grietas_obras", L("Grietas en muros, vías o andenes", "Cracks in walls, roads or sidewalks")],
  ["inclinados", L("Árboles, postes o cercas inclinados", "Leaning trees, poles or fences")],
  ["agua_brota", L("Agua que brota donde antes no salía", "Water seeping where it did not before")],
  ["escalon", L("Hundimiento o escalón en el terreno", "Sunken ground or a step in the terrain")],
  ["caida_material", L("Caída de piedras o tierra", "Falling rocks or soil")],
];
