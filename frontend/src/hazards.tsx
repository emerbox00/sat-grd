// Amenazas que se vigilan en cada dominio. Los códigos, indicadores, análisis y señales repiten
// backend/app/catalog/amenazas.json (un test de vitest comprueba que coinciden); aquí viven los textos y los íconos.
import { ArrowDownToLine, Bug, Construction, DropletOff, Flame, Mountain, Sun, TreePalm, Waves, Fish, HousePlus, type LucideIcon } from "lucide-react";
import { L } from "./i18n";
import { BASE_IND, sourcesFor } from "./domains";

export interface Hazard {
  code: string; domain: string; name: string; def: string; icon: LucideIcon;
  ind: string[]; sat: string[]; factors: string[]; signals: string[]; pending?: string;
}

export const HAZARDS: Hazard[] = [
  { code: "erosion_costera", domain: "hidrologia", icon: TreePalm, name: L("Erosión costera", "Coastal erosion"),
    def: L("La playa, la barra o la orilla retroceden y el mar entra en tierra.", "The beach, sandbar or shore retreats and the sea moves inland."),
    ind: ["HID-DESPL-COSTA", "HID-TASA-COSTA", "HID-OLEAJE", "EXP-EDIF-RONDA", "HID-SENALES-CAMPO"], sat: ["orilla"], factors: ["oleaje", "enso"],
    signals: ["erosion_costa", "socavacion_orilla", "agua_alta"] },
  { code: "inundacion", domain: "hidrologia", icon: Waves, name: L("Inundación", "Flooding"),
    def: L("El agua de un río, una ciénaga o el mar cubre terrenos, casas o vías.", "Water from a river, wetland or the sea covers land, homes or roads."),
    ind: ["HID-CAMBIO-SUP-AGUA", "HID-CAUDAL-PRONOSTICO", "HID-LLUVIA-ACUM", "OFI-ALERTA-HIDROLOGICA", "OFI-NIVEL-RIO", "EXP-EDIF-RONDA", "EXP-POB-RONDA", "HID-SENALES-CAMPO"],
    sat: ["agua", "radar"], factors: ["lluvias", "crecientes", "enso"], signals: ["agua_alta", "agua_en_viviendas", "cauce_obstruido", "socavacion_orilla"] },
  { code: "desecamiento_humedal", domain: "hidrologia", icon: Fish, name: L("Desecamiento de ciénaga o humedal", "Drying of a wetland"),
    def: L("La ciénaga o el humedal pierde agua, se rellena o se encoge.", "The wetland loses water, is filled in or shrinks."),
    ind: ["HID-CAMBIO-SUP-AGUA", "AGR-BALANCE-HIDRICO", "RIE-DIAS-SECOS", "HID-SENALES-CAMPO"], sat: ["agua", "radar", "verdor"],
    factors: ["sequias", "rachas_secas", "enso"], signals: ["nivel_bajo", "peces_muertos", "relleno_orilla", "desvio_agua"] },
  { code: "desecamiento_rio", domain: "hidrologia", icon: DropletOff, name: L("Desecamiento de río o quebrada", "Drying of a river or stream"),
    def: L("El río o la quebrada lleva menos agua de lo habitual o se seca por tramos.", "The river or stream carries less water than usual or dries up in stretches."),
    ind: ["HID-CAMBIO-SUP-AGUA", "HID-CAUDAL-PRONOSTICO", "OFI-NIVEL-RIO", "AGR-BALANCE-HIDRICO", "RIE-DIAS-SECOS", "HID-SENALES-CAMPO"], sat: ["agua", "radar"],
    factors: ["sequias", "rachas_secas", "crecientes", "enso"], signals: ["nivel_bajo", "cauce_seco", "peces_muertos", "desvio_agua"] },
  { code: "deslizamiento", domain: "geodinamica", icon: Mountain, name: L("Deslizamiento", "Landslide"),
    def: L("La ladera o el talud se mueve y cae tierra o roca.", "The hillside or slope moves and soil or rock falls."),
    ind: ["GEO-PENDIENTE", "GEO-LLUVIA-ACUM", "OFI-ALERTA-DESLIZAMIENTO", "GEO-SENALES-CAMPO"], sat: ["verdor", "suelo"],
    factors: ["lluvias", "sismos", "enso", "cicatrices"], signals: ["grietas_suelo", "grietas_obras", "inclinados", "agua_brota", "escalon", "caida_material"] },
  { code: "hundimiento", domain: "geodinamica", icon: ArrowDownToLine, name: L("Hundimiento del terreno", "Ground subsidence"),
    def: L("El suelo baja poco a poco y aparecen grietas o desniveles.", "The ground slowly sinks and cracks or steps appear."),
    ind: ["INF-DESPL-VERTICAL", "GEO-VEL-DESPL", "GEO-ACEL-DESPL", "GEO-SENALES-CAMPO"], sat: [], factors: ["sismos", "lluvias"],
    signals: ["escalon", "grietas_suelo", "grietas_obras", "inclinados"],
    pending: L("Desde el satélite necesita radar interferométrico (InSAR), que todavía no está conectado. Por ahora se sigue con mediciones GNSS o topográficas y con las señales de campo.", "From satellite it needs interferometric radar (InSAR), which is not connected yet. For now it is followed with GNSS or survey measurements and field signs.") },
  { code: "incendio_forestal", domain: "riesgos", icon: Flame, name: L("Incendio forestal", "Wildfire"),
    def: L("Fuego en bosque, rastrojo o potrero, y la vegetación seca que lo alimenta.", "Fire in forest, scrub or pasture, and the dry vegetation that feeds it."),
    ind: ["RIE-SUP-AFECTADA", "RIE-CAMBIO-SUP-AFECTADA", "RIE-FOCOS-CALOR", "OFI-ALERTA-INCENDIO", "RIE-DIAS-SECOS", "RIE-SENALES-CAMPO"], sat: ["quemado", "verdor"],
    factors: ["focos", "rachas_secas", "calor", "cicatrices"], signals: ["humo", "quema", "material_seco", "ceniza"] },
  { code: "sequia", domain: "riesgos", icon: Sun, name: L("Sequía", "Drought"),
    def: L("Llueve mucho menos de lo habitual y faltan agua y pasto.", "It rains much less than usual and water and pasture run short."),
    ind: ["AGR-BALANCE-HIDRICO", "RIE-DIAS-SECOS", "AGR-SENALES-CAMPO"], sat: ["verdor", "agua"], factors: ["sequias", "rachas_secas", "calor", "enso"],
    signals: ["fuente_seca", "suelo_reseco", "cultivo_marchito", "animales_sin_pasto"] },
  { code: "estres_cultivo", domain: "agricultura", icon: Bug, name: L("Estrés del cultivo o plagas", "Crop stress or pests"),
    def: L("El cultivo pierde verdor por falta de agua, calor o plagas.", "The crop loses greenness from lack of water, heat or pests."),
    ind: ["AGR-NDVI", "AGR-NDVI-DELTA", "AGR-BALANCE-HIDRICO", "RIE-DIAS-SECOS", "AGR-SENALES-CAMPO"], sat: ["verdor", "suelo"], factors: ["sequias", "rachas_secas", "calor"],
    signals: ["cultivo_marchito", "plaga", "suelo_reseco", "fuente_seca", "animales_sin_pasto"] },
  { code: "ocupacion_riesgo", domain: "urbano", icon: HousePlus, name: L("Ocupación de zonas de riesgo", "Settlement in risk zones"),
    def: L("Se construye en laderas empinadas o en la orilla de ríos y caños.", "Building on steep slopes or on the banks of rivers and channels."),
    ind: ["URB-CAMBIO-SUP-EDIFICADA", "URB-EDIF-LADERA", "EXP-EDIF-RONDA", "GEO-PENDIENTE", "URB-SENALES-CAMPO"], sat: ["construido"], factors: ["lluvias", "crecientes"],
    signals: ["construccion_ladera", "relleno_cauce", "corte_talud", "basura_cauce", "vertimiento"] },
  { code: "dano_obra", domain: "infraestructura", icon: Construction, name: L("Daño o socavación de la obra", "Damage or scour of the structure"),
    def: L("La obra se agrieta, se deforma o el agua le socava los cimientos.", "The structure cracks, deforms or water scours its foundations."),
    ind: ["GES-DIAS-INSPECCION", "INF-CONDICION-INSPECCION", "INF-DESPL-VERTICAL", "GEO-VEL-DESPL", "INF-SENALES-CAMPO", "GEO-LLUVIA-ACUM", "HID-CAUDAL-PRONOSTICO"],
    sat: ["suelo"], factors: ["lluvias", "crecientes", "sismos"], signals: ["grieta_estructura", "socavacion_cimiento", "deformacion", "acero_expuesto", "drenaje_tapado"] },
];

export const HAZARD = Object.fromEntries(HAZARDS.map((h) => [h.code, h])) as Record<string, Hazard>;
export const hazardsOf = (domain: string) => HAZARDS.filter((h) => h.domain === domain);

/** Nombre corto de cada análisis de satélite, para decir qué se activa. */
export const SAT_NAME: Record<string, string> = {
  orilla: L("línea de costa (Sentinel-2)", "shoreline (Sentinel-2)"), agua: L("superficie de agua (Sentinel-2)", "water surface (Sentinel-2)"),
  radar: L("agua con radar, aunque esté nublado (Sentinel-1)", "water by radar, even when cloudy (Sentinel-1)"),
  verdor: L("verdor de la vegetación (Sentinel-2)", "vegetation greenness (Sentinel-2)"), suelo: L("suelo desnudo (Sentinel-2)", "bare soil (Sentinel-2)"),
  quemado: L("área quemada (Sentinel-2)", "burned area (Sentinel-2)"), construido: L("superficie construida (Sentinel-2)", "built-up area (Sentinel-2)"),
};

export function HazardIcon({ code, size = 16 }: { code: string; size?: number }) {
  const h = HAZARD[code];
  if (!h) return null;
  const I = h.icon;
  return <I size={size} className={`ico tone-${h.domain}`} aria-hidden />;
}

/** Indicadores (los base más los de cada amenaza) y fuentes que necesitan las amenazas elegidas. */
export function recommendedForHazards(codes: string[]) {
  const hz = codes.map((c) => HAZARD[c]).filter(Boolean);
  const ind = [...new Set([...BASE_IND, ...hz.flatMap((h) => h.ind)])];
  return { ind, src: sourcesFor(ind, hz[0]?.domain ?? "otro") };
}
