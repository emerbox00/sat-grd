// Qué es cada dominio, qué conviene medir en él y de dónde sale cada dato.
// Los códigos repiten backend/app/catalog/dominios.json (un test de vitest comprueba que coinciden);
// aquí viven los textos en los dos idiomas y los íconos.
import { Building2, CloudLightning, Mountain, Shapes, Sprout, Waves, Waypoints, type LucideIcon } from "lucide-react";
import IconSelect from "./components/IconSelect";
import { L } from "./i18n";
import "./components/badges.css";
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
    sigue: L("En una obra se sigue cómo la encuentran las inspecciones y si el terreno bajo ella se mueve. También se vigila lo que puede dañarla desde afuera: la lluvia sobre el talud, la creciente bajo un puente y las grietas o socavaciones que reporta la gente.", "For a built work, SAT-GRD follows what inspections find and whether the ground under it moves. It also watches what can damage it from outside: rain on the slope, floods under a bridge, and the cracks or scour people report."),
  },
  geodinamica: {
    def: L("Laderas, taludes y suelos que se deslizan, se hunden o se agrietan.", "Hillsides, slopes and ground that slide, sink or crack."),
    sigue: L("En un terreno inestable se mide cuánto se ha movido y si el movimiento se acelera. También se sigue, día a día, si llueve más de lo habitual sobre una ladera y si la gente ve grietas u otras señales.", "On unstable ground, SAT-GRD measures how far it has moved and whether the movement is speeding up. It also follows, day by day, whether more rain than usual falls on a slope and whether people see cracks or other signs."),
  },
  hidrologia: {
    def: L("Orillas, playas, ríos, ciénagas y cuerpos de agua.", "Shorelines, beaches, rivers, wetlands and water bodies."),
    sigue: L("En la costa o en un río se sigue dónde está la orilla y cuánta agua hay. Cada día se mira si el río va a crecer, si llueve más de lo habitual o si viene oleaje alto, y cuántas casas están en la ronda hídrica.", "On a coast or river, SAT-GRD follows where the shoreline is and how much water there is. Every day it checks whether the river will rise, whether more rain than usual is falling or high waves are coming, and how many houses are within the riparian strip."),
  },
  riesgos: {
    def: L("Incendios forestales y sequías: amenazas que dependen del clima y golpean grandes extensiones. Las inundaciones están en Hidrología y los deslizamientos en Geodinámica.", "Wildfires and droughts: climate-driven hazards that hit large areas. Floods are under Hydrology and landslides under Geodynamics."),
    sigue: L("Se mide cuánta superficie afecta un evento y si crece. Cada día se buscan focos de calor de los satélites y se cuenta cuánto lleva sin llover, que es lo que seca el combustible de los incendios.", "SAT-GRD measures how much ground an event affects and whether it grows. Every day it looks for satellite hotspots and counts how long it has gone without rain, which is what dries out wildfire fuel."),
  },
  agricultura: {
    def: L("Cultivos, potreros y cobertura vegetal.", "Crops, pastures and plant cover."),
    sigue: L("En un cultivo se sigue qué tan verde está la vegetación y si el agua alcanza: el balance entre lluvia y evaporación de 90 días frente a los mismos meses de otros años, y la racha sin lluvia.", "On farmland, SAT-GRD follows how green the vegetation is and whether there is enough water: the 90-day balance between rain and evaporation against the same months of other years, and the dry spell."),
  },
  urbano: {
    def: L("Barrios y bordes de ciudad donde aparecen construcciones nuevas.", "Neighbourhoods and city edges where new buildings appear."),
    sigue: L("En un borde urbano se mide cuánto se ha construido y dónde: cuántas casas quedan en ladera empinada o en la ronda de un río, que es donde la ocupación se vuelve riesgo.", "On an urban edge, SAT-GRD measures how much has been built and where: how many houses sit on steep slopes or in a river's riparian strip, which is where settlement becomes risk."),
  },
  otro: {
    def: L("Cualquier lugar que no encaje en las demás categorías.", "Any place that does not fit the other categories."),
    sigue: L("Sin una categoría definida se miden solo el tamaño del área y la regularidad de las observaciones. Puede sumar indicadores de otros dominios.", "Without a set category, SAT-GRD only measures the size of the area and how regularly it is observed. You can add indicators from other domains."),
  },
};

/** Indicadores que se marcan solos en todas las áreas, y por dominio. */
export const BASE_IND = ["GEN-SUPERFICIE", "GEN-LONGITUD", "CAL-DIAS-ULTIMA-OBS", "CAL-PROPORCION-VALIDA", "EXP-EDIFICACIONES", "EXP-SERVICIOS", "EXP-VIAS", "EXP-POBLACION"];
export const DOMAIN_REC: Record<string, { ind: string[]; comp: string[] }> = {
  infraestructura: { ind: ["GES-DIAS-INSPECCION", "INF-CONDICION-INSPECCION", "INF-DESPL-VERTICAL", "GEO-VEL-DESPL", "INF-SENALES-CAMPO", "GEO-PENDIENTE", "GEO-LLUVIA-ACUM", "HID-CAUDAL-PRONOSTICO"], comp: [] },
  geodinamica: { ind: ["INF-DESPL-VERTICAL", "GEO-VEL-DESPL", "GEO-ACEL-DESPL", "GEO-PENDIENTE", "GEO-LLUVIA-ACUM", "OFI-ALERTA-DESLIZAMIENTO", "GEO-SENALES-CAMPO"], comp: [] },
  hidrologia: { ind: ["HID-DESPL-COSTA", "HID-TASA-COSTA", "HID-CAMBIO-SUP-AGUA", "HID-CAUDAL-PRONOSTICO", "HID-LLUVIA-ACUM", "HID-OLEAJE", "OFI-ALERTA-HIDROLOGICA", "OFI-NIVEL-RIO", "EXP-EDIF-RONDA", "EXP-POB-RONDA", "HID-SENALES-CAMPO"], comp: [] },
  riesgos: { ind: ["RIE-SUP-AFECTADA", "RIE-CAMBIO-SUP-AFECTADA", "RIE-FOCOS-CALOR", "OFI-ALERTA-INCENDIO", "RIE-DIAS-SECOS", "RIE-SENALES-CAMPO"], comp: [] },
  agricultura: { ind: ["AGR-NDVI", "AGR-NDVI-DELTA", "AGR-BALANCE-HIDRICO", "RIE-DIAS-SECOS", "AGR-SENALES-CAMPO"], comp: [] },
  urbano: { ind: ["URB-CAMBIO-SUP-EDIFICADA", "URB-EDIF-LADERA", "EXP-EDIF-RONDA", "GEO-PENDIENTE", "URB-SENALES-CAMPO"], comp: [] },
  otro: { ind: [], comp: [] },
};
export const ALWAYS_SRC = ["manual"];
/** Anomalías estacionales: el sistema las activa solo cuando el área junta una serie mensual suficiente. */
export const SEASONAL = ["EST-ANOM-NDVI", "EST-ANOM-AGUA", "EST-ANOM-AGUA-RADAR", "EST-ANOM-SUELO"];

export const IND_SOURCES: Record<string, string[]> = {
  "GEN-SUPERFICIE": [], "GEN-LONGITUD": [], "CAL-DIAS-ULTIMA-OBS": [],
  "CAL-PROPORCION-VALIDA": [], "GES-DIAS-INSPECCION": ["manual"], "INF-CONDICION-INSPECCION": ["manual"],
  "INF-DESPL-VERTICAL": ["gnss_topo", "sentinel1_insar"], "GEO-VEL-DESPL": ["gnss_topo", "sentinel1_insar"], "GEO-ACEL-DESPL": ["gnss_topo", "sentinel1_insar"],
  "HID-DESPL-COSTA": ["sentinel2"], "HID-TASA-COSTA": ["sentinel2"], "HID-CAMBIO-SUP-AGUA": ["sentinel2", "sentinel1_rtc"],
  "RIE-SUP-AFECTADA": ["sentinel2", "manual"], "RIE-CAMBIO-SUP-AFECTADA": ["sentinel2", "manual"], "AGR-NDVI": ["sentinel2"],
  "AGR-NDVI-DELTA": ["sentinel2"], "URB-CAMBIO-SUP-EDIFICADA": ["sentinel2"], "EST-ANOM-NDVI": ["sentinel2"],
  "EST-ANOM-AGUA": ["sentinel2"], "EST-ANOM-AGUA-RADAR": ["sentinel1_rtc"], "EST-ANOM-SUELO": ["sentinel2"],
  "GEO-PENDIENTE": ["dem"], "GEO-LLUVIA-ACUM": ["meteo"], "GEO-SENALES-CAMPO": ["manual"],
  "EXP-EDIFICACIONES": ["osm"], "EXP-SERVICIOS": ["osm"], "EXP-VIAS": ["osm"],
  "EXP-EDIF-RONDA": ["osm"], "URB-EDIF-LADERA": ["osm", "dem"], "HID-CAUDAL-PRONOSTICO": ["glofas"],
  "HID-LLUVIA-ACUM": ["meteo"], "HID-OLEAJE": ["oleaje"], "RIE-FOCOS-CALOR": ["firms"],
  "RIE-DIAS-SECOS": ["meteo"], "AGR-BALANCE-HIDRICO": ["meteo"], "HID-SENALES-CAMPO": ["manual"],
  "OFI-ALERTA-DESLIZAMIENTO": ["ideam_alertas"], "OFI-ALERTA-INCENDIO": ["ideam_alertas"], "OFI-ALERTA-HIDROLOGICA": ["ideam_alertas"],
  "OFI-NIVEL-RIO": ["ideam_niveles"], "EXP-POBLACION": ["worldpop"], "EXP-POB-RONDA": ["worldpop", "osm"],
  "RIE-SENALES-CAMPO": ["manual"], "AGR-SENALES-CAMPO": ["manual"], "URB-SENALES-CAMPO": ["manual"],
  "INF-SENALES-CAMPO": ["manual"],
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
  "EXP-EDIFICACIONES": L("Cuántas casas y construcciones hay dentro del área y a 100 m. Sale de OpenStreetMap.", "How many houses and buildings there are inside the area and within 100 m. From OpenStreetMap."),
  "EXP-SERVICIOS": L("Escuelas, centros de salud, bomberos y otros servicios a 500 m o menos: pueden estar expuestos o servir de refugio.", "Schools, health centres, fire stations and other services within 500 m: they may be exposed or serve as shelter."),
  "EXP-VIAS": L("Kilómetros de vía en el área: lo que se puede cortar y lo que sirve para evacuar.", "Kilometres of road in the area: what could be cut off and what serves for evacuation."),
  "EXP-EDIF-RONDA": L("Construcciones a 30 m o menos de un río, quebrada o del mar: las primeras que se inundan o se socavan.", "Buildings within 30 m of a river, stream or the sea: the first to flood or be undermined."),
  "URB-EDIF-LADERA": L("Construcciones sobre pendientes de 15° o más, las más expuestas a deslizamientos.", "Buildings on slopes of 15° or more, the most exposed to landslides."),
  "HID-CAUDAL-PRONOSTICO": L("Si el río va a crecer en los próximos 7 días por encima de la crecida que tiene cada 2 años, cuando suele salirse del cauce.", "Whether the river will rise in the next 7 days above its 2-year flood, when it usually overflows."),
  "HID-LLUVIA-ACUM": L("Si llueve más de lo que suele caer aquí en 3, 7 o 30 días: inunda calles, quebradas y ciénagas.", "Whether more rain than usual falls here in 3, 7 or 30 days: it floods streets, streams and wetlands."),
  "HID-OLEAJE": L("Si se esperan olas más altas de lo habitual en esa costa en los próximos 7 días.", "Whether waves higher than usual are expected on that coast in the next 7 days."),
  "HID-SENALES-CAMPO": L("Agua más alta, orillas socavadas, cauces tapados o agua en las casas, marcados por la gente.", "Higher water, undermined banks, blocked channels or water in homes, marked by people."),
  "OFI-ALERTA-DESLIZAMIENTO": L("La alerta oficial del IDEAM por deslizamientos para su municipio, de 0 (sin alerta) a 3 (alta).", "IDEAM's official landslide alert for the municipality, from 0 (none) to 3 (high)."),
  "OFI-ALERTA-INCENDIO": L("La alerta oficial del IDEAM por incendios de la vegetación para su municipio, de 0 a 3.", "IDEAM's official vegetation fire alert for the municipality, from 0 to 3."),
  "OFI-ALERTA-HIDROLOGICA": L("La alerta oficial del IDEAM por crecientes en la cuenca donde está el área: amarilla, naranja o roja.", "IDEAM's official flood alert for the basin the area is in: yellow, orange or red."),
  "OFI-NIVEL-RIO": L("Qué tan alto está hoy el río en la estación del IDEAM más cercana, frente a sus propios registros.", "How high the river is today at the nearest IDEAM gauge, compared with its own records."),
  "EXP-POBLACION": L("Cuántas personas viven en el área y 100 m alrededor, y cuántas son niños pequeños o mayores.", "How many people live in the area and 100 m around it, and how many are young children or elderly."),
  "EXP-POB-RONDA": L("Cuántas personas viven a 30 m o menos de un río, un caño o la costa.", "How many people live within 30 m of a river, stream or the coast."),
  "RIE-FOCOS-CALOR": L("Fuegos activos o quemas que los satélites detectaron a 2 km o menos en la última semana.", "Active fires or burns that satellites detected within 2 km in the last week."),
  "RIE-DIAS-SECOS": L("Cuántos días seguidos lleva sin llover, comparado con lo que ya es una racha larga aquí.", "How many days in a row without rain, compared with what is already a long dry spell here."),
  "RIE-SENALES-CAMPO": L("Humo, quemas, rastrojo seco o ceniza, marcados por la gente.", "Smoke, burning, dry stubble or ash, marked by people."),
  "AGR-BALANCE-HIDRICO": L("Si en los últimos 90 días llovió menos de lo que las plantas y el suelo pierden, comparado con los mismos meses de otros años.", "Whether in the last 90 days less rain fell than plants and soil lose, compared with the same months of other years."),
  "AGR-SENALES-CAMPO": L("Cultivos marchitos, pozos secos, suelo reseco, animales sin pasto o plagas, marcados por la gente.", "Withered crops, dry wells, parched soil, animals without pasture or pests, marked by people."),
  "URB-SENALES-CAMPO": L("Construcciones nuevas en ladera, rellenos en cauces o cortes de talud, marcados por la gente.", "New buildings on slopes, fills in channels or slope cuts, marked by people."),
  "INF-SENALES-CAMPO": L("Grietas, socavación, deformaciones o drenajes tapados en la obra, marcados por la gente.", "Cracks, scour, deformation or blocked drains in the structure, marked by people."),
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
  glofas: { short: L("GloFAS · caudal de ríos", "GloFAS · river flow"), what: L("Modelo de Copernicus que calcula y pronostica cuánta agua lleva cada río grande. No ve quebradas pequeñas ni crecientes de pocas horas.", "Copernicus model that computes and forecasts how much water each large river carries. It does not see small streams or flash floods.") },
  oleaje: { short: L("Oleaje · Open-Meteo Marine", "Waves · Open-Meteo Marine"), what: L("Pronóstico de la altura de las olas y diez años de registro para saber qué es alto en esa costa. No sirve para navegar.", "Wave-height forecast and ten years of records to know what counts as high on that coast. Not for navigation.") },
  ideam_alertas: { short: L("IDEAM · alertas oficiales", "IDEAM · official alerts"), what: L("El boletín diario del IDEAM con las alertas por deslizamientos, incendios y crecientes de cada municipio y cuenca de Colombia.", "IDEAM's daily bulletin with landslide, fire and flood alerts for every Colombian municipality and basin.") },
  ideam_niveles: { short: L("IDEAM · nivel de ríos", "IDEAM · river levels"), what: L("Estaciones automáticas que miden cada hora el nivel de los ríos. Se usa la más cercana a 30 km o menos.", "Automatic gauges that measure river levels every hour. The nearest one within 30 km is used.") },
  ungrd_emergencias: { short: L("UNGRD · emergencias reportadas", "UNGRD · reported emergencies"), what: L("Las emergencias que los municipios reportaron a la UNGRD desde 2019: inundaciones, deslizamientos, incendios, vendavales.", "Emergencies municipalities reported to UNGRD since 2019: floods, landslides, fires, windstorms.") },
  worldpop: { short: L("WorldPop · población", "WorldPop · population"), what: L("Un mapa de cuántas personas viven en cada cuadro de 100 m, con su edad, hecho a partir de los censos.", "A map of how many people live in each 100 m square, with their ages, built from censuses.") },
  firms: { short: L("NASA FIRMS · focos de calor", "NASA FIRMS · hotspots"), what: L("Satélites que detectan fuego activo varias veces al día, con píxeles de 375 m. Un foco puede ser incendio o quema; las nubes los ocultan.", "Satellites that detect active fire several times a day, with 375 m pixels. A hotspot may be a wildfire or a burn; clouds hide them.") },
  osm: { short: L("OpenStreetMap · edificaciones y vías", "OpenStreetMap · buildings and roads"), what: L("El mapa colaborativo del mundo: casas, vías, ríos y servicios. Donde nadie ha mapeado faltan cosas, así que las cifras son un mínimo.", "The world's collaborative map: houses, roads, rivers and services. Where nobody has mapped, things are missing, so figures are a minimum.") },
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

/** Selector de dominio: menú desplegable con el ícono y el nombre de cada uno, y la definición del elegido debajo. */
export function DomainPicker({ value, onChange, label }: { value: string; onChange: (d: string) => void; label: string }) {
  const options = DOMAIN_ORDER.map((d) => ({ value: d, label: DOMAIN[d], hint: DOMAIN_INFO[d]?.def,
    icon: <span className={`dom-badge bg-${d}`}><DomainIcon domain={d} size={16} /></span> }));
  return <div>
    <IconSelect label={label} options={options} value={value} onChange={onChange} />
    <p className={`dom-def t-${value}`}><span className={`dom-badge bg-${value}`}><DomainIcon domain={value} size={16} /></span><span><b>{DOMAIN[value]}:</b> {DOMAIN_INFO[value]?.def}</span></p>
  </div>;
}

/** Señales de campo que CAPTURAR pregunta según los indicadores de señales del área (mismos códigos que
 *  hazards.SIGNAL_GROUPS en el backend). */
export const SIGNAL_GROUPS: { ind: string; title: string; items: [string, string][] }[] = [
  { ind: "GEO-SENALES-CAMPO", title: L("Deslizamiento", "Landslide"), items: [
    ["grietas_suelo", L("Grietas nuevas en el suelo", "New cracks in the ground")],
    ["grietas_obras", L("Grietas en muros, vías o andenes", "Cracks in walls, roads or sidewalks")],
    ["inclinados", L("Árboles, postes o cercas inclinados", "Leaning trees, poles or fences")],
    ["agua_brota", L("Agua que brota donde antes no salía", "Water seeping where it did not before")],
    ["escalon", L("Hundimiento o escalón en el terreno", "Sunken ground or a step in the terrain")],
    ["caida_material", L("Caída de piedras o tierra", "Falling rocks or soil")]] },
  { ind: "HID-SENALES-CAMPO", title: L("Agua: crecientes, erosión o desecamiento", "Water: floods, erosion or drying"), items: [
    ["agua_alta", L("El agua está más alta de lo normal", "The water is higher than normal")],
    ["socavacion_orilla", L("La orilla se está socavando", "The bank is being undermined")],
    ["cauce_obstruido", L("Cauce tapado por basura, palos o sedimento", "Channel blocked by rubbish, logs or sediment")],
    ["agua_en_viviendas", L("Agua dentro de casas o calles", "Water inside homes or streets")],
    ["erosion_costa", L("La playa o la costa retrocede", "The beach or coast is retreating")],
    ["nivel_bajo", L("El río, la quebrada o la ciénaga tiene menos agua de lo normal", "The river, stream or wetland has less water than normal")],
    ["cauce_seco", L("Tramos del cauce están secos", "Stretches of the channel are dry")],
    ["peces_muertos", L("Peces muertos o agua con mal olor", "Dead fish or foul-smelling water")],
    ["relleno_orilla", L("Rellenos, quemas o cercas que avanzan sobre la orilla", "Fills, burns or fences advancing over the shore")],
    ["desvio_agua", L("Bombeos, canales o desvíos que sacan el agua", "Pumping, canals or diversions taking the water")]] },
  { ind: "RIE-SENALES-CAMPO", title: L("Incendio", "Wildfire"), items: [
    ["humo", L("Humo o fuego visible", "Visible smoke or fire")],
    ["quema", L("Quemas de basura o de potreros", "Burning of rubbish or pastures")],
    ["material_seco", L("Pasto o rastrojo seco acumulado", "Accumulated dry grass or stubble")],
    ["ceniza", L("Ceniza o terreno recién quemado", "Ash or recently burned ground")]] },
  { ind: "AGR-SENALES-CAMPO", title: L("Sequía o cultivo", "Drought or crops"), items: [
    ["cultivo_marchito", L("Cultivos marchitos o amarillos", "Withered or yellowing crops")],
    ["fuente_seca", L("Pozos, jagüeyes o quebradas secas", "Dry wells, ponds or streams")],
    ["suelo_reseco", L("Suelo reseco y agrietado por falta de agua", "Parched soil cracked from lack of water")],
    ["animales_sin_pasto", L("Animales sin pasto o sin agua", "Animals without pasture or water")],
    ["plaga", L("Plagas o enfermedades en el cultivo", "Pests or disease in the crop")]] },
  { ind: "URB-SENALES-CAMPO", title: L("Ocupación de zonas de riesgo", "Settlement in risk zones"), items: [
    ["construccion_ladera", L("Construcciones nuevas en ladera", "New buildings on slopes")],
    ["relleno_cauce", L("Rellenos o construcciones en la orilla de un cauce", "Fills or buildings on a channel bank")],
    ["corte_talud", L("Cortes de talud para construir", "Slope cuts for building")],
    ["basura_cauce", L("Basuras o escombros en cauces", "Rubbish or debris in channels")],
    ["vertimiento", L("Aguas negras vertidas al terreno o al cauce", "Sewage discharged onto the ground or channel")]] },
  { ind: "INF-SENALES-CAMPO", title: L("Estado de la obra", "Condition of the structure"), items: [
    ["grieta_estructura", L("Grietas en la estructura", "Cracks in the structure")],
    ["socavacion_cimiento", L("Socavación en pilas, estribos o cimientos", "Scour at piers, abutments or foundations")],
    ["deformacion", L("Deformaciones, hundimientos o desniveles", "Deformation, settlement or unevenness")],
    ["acero_expuesto", L("Acero expuesto u oxidado", "Exposed or rusted steel")],
    ["drenaje_tapado", L("Drenajes o alcantarillas tapados", "Blocked drains or culverts")]] },
];

/** Íconos de dominio bien visibles: círculo con el color del dominio y su nombre al pasar el cursor. */
export function DomainBadges({ domains, size = 16, label }: { domains: string[]; size?: number; label?: string }) {
  const ds = DOMAIN_ORDER.filter((d) => domains.includes(d));
  if (!ds.length) return null;
  return <span className="dom-badges" role="img" aria-label={(label ?? L("Dominios: ", "Domains: ")) + ds.map((d) => DOMAIN[d]).join(", ")}>
    {ds.map((d) => <span key={d} className={`dom-badge bg-${d}`} title={DOMAIN[d]}><DomainIcon domain={d} size={size} /></span>)}
  </span>;
}

/** Dominios que recomiendan un indicador (más el suyo propio, si no es «general»). */
export function domainsOfIndicator(code: string, own?: string): string[] {
  const ds = DOMAIN_ORDER.filter((d) => DOMAIN_REC[d]?.ind.includes(code));
  return own && own !== "general" && !ds.includes(own as typeof DOMAIN_ORDER[number]) ? [...ds, own] : [...ds];
}
