import { LOC, lang } from "./i18n";
export const DOMAIN: Record<string, string> = lang === "en" ? { infraestructura: "Infrastructure", geodinamica: "Geodynamics and terrain", hidrologia: "Hydrology and coasts", riesgos: "Natural hazards", agricultura: "Agriculture and livestock", urbano: "Urban growth", otro: "Other" } : {
  infraestructura: "Infraestructura", geodinamica: "Geodinámica y terreno", hidrologia: "Hidrología y costas",
  riesgos: "Riesgos naturales", agricultura: "Agricultura y ganadería", urbano: "Crecimiento urbano", otro: "Otro",
};
export const LEVEL: Record<string, string> = lang === "en" ? { informativa: "Informational", preventiva: "Precautionary", alta: "High", critica: "Critical" } : { informativa: "Informativa", preventiva: "Preventiva", alta: "Alta", critica: "Crítica" };
export const LEVEL_ICON: Record<string, string> = { informativa: "i", preventiva: "!", alta: "!!", critica: "▲" };
export const ALERT_STATUS: Record<string, string> = lang === "en" ? { nueva: "New", en_revision: "Under review", confirmada: "Confirmed", descartada: "Dismissed", asignada: "Assigned", en_intervencion: "In intervention", resuelta: "Resolved" } : {
  nueva: "Nueva", en_revision: "En revisión", confirmada: "Confirmada", descartada: "Descartada",
  asignada: "Asignada", en_intervencion: "En intervención", resuelta: "Resuelta",
};
export const ALERT_NEXT: Record<string, string[]> = {
  nueva: ["en_revision", "confirmada", "descartada"], en_revision: ["confirmada", "descartada"],
  confirmada: ["asignada", "en_intervencion", "resuelta", "en_revision"], asignada: ["en_intervencion", "resuelta", "en_revision"],
  en_intervencion: ["resuelta"], descartada: ["en_revision"], resuelta: ["en_revision"],
};
export const PLAN_STATUS: Record<string, string> = lang === "en" ? { borrador: "Draft", propuesto: "Proposed", aprobado: "Approved", en_ejecucion: "In progress", completado: "Completed", cancelado: "Cancelled" } : {
  borrador: "Borrador", propuesto: "Propuesto", aprobado: "Aprobado", en_ejecucion: "En ejecución",
  completado: "Completado", cancelado: "Cancelado",
};
export const PLAN_NEXT: Record<string, string[]> = {
  borrador: ["propuesto", "cancelado"], propuesto: ["aprobado", "borrador", "cancelado"], aprobado: ["en_ejecucion", "cancelado"],
  en_ejecucion: ["completado", "cancelado"], completado: [], cancelado: ["borrador"],
};
export const ALERT_TYPE: Record<string, string> = lang === "en" ? { cambio_fisico: "Physical change detected", umbral_superado: "Threshold exceeded", tendencia_anormal: "Abnormal trend", aceleracion_desplazamiento: "Accelerating displacement", nueva_zona_afectada: "New affected zone", deterioro_persistente: "Persistent deterioration", falta_de_datos: "Missing data", fuente_desconectada: "Source disconnected", inspeccion_pendiente: "Inspection pending", riesgo_elevado: "Elevated risk", revision_profesional: "Needs professional review", anomalia_estacional: "Unusual for the season" } : {
  cambio_fisico: "Cambio físico detectado", umbral_superado: "Umbral superado", tendencia_anormal: "Tendencia anormal",
  aceleracion_desplazamiento: "Aceleración de desplazamiento", nueva_zona_afectada: "Nueva zona afectada",
  deterioro_persistente: "Deterioro persistente", falta_de_datos: "Falta de datos", fuente_desconectada: "Fuente desconectada",
  inspeccion_pendiente: "Inspección pendiente", riesgo_elevado: "Riesgo elevado", revision_profesional: "Requiere revisión profesional",
  anomalia_estacional: "Inusual para la temporada",
};
export const RESULT_STATUS: Record<string, string> = lang === "en" ? { ok: "Calculated", datos_insuficientes: "Insufficient data", requiere_validacion: "Needs validation", no_aplica: "Does not apply" } : { ok: "Calculado", datos_insuficientes: "Datos insuficientes", requiere_validacion: "Requiere validación", no_aplica: "No aplica" };
export const NATURE: Record<string, string> = lang === "en" ? { observacion_original: "Original observation", medicion_calculada: "Calculated measurement", estimacion: "Estimate", prediccion: "Prediction", validado: "Validated by specialist" } : {
  observacion_original: "Observación original", medicion_calculada: "Medición calculada", estimacion: "Estimación",
  prediccion: "Predicción", validado: "Validado por especialista",
};
export const OBS_KIND: Record<string, string> = lang === "en" ? { medicion: "Measurement", imagen: "Image", inspeccion: "Inspection", geometria: "Geometry", sensor: "Sensor", captura_campo: "Field capture" } : { medicion: "Medición", imagen: "Imagen", inspeccion: "Inspección", geometria: "Geometría", sensor: "Sensor", captura_campo: "Captura en campo" };
export const ORIGIN: Record<string, string> = lang === "en" ? { web: "web", csv: "CSV", captura_campo: "phone in the field", demo: "example (simulated)", sentinel2: "Sentinel-2 (satellite)", sentinel1: "Sentinel-1 (radar)" } : { web: "web", csv: "CSV", captura_campo: "teléfono en campo", demo: "ejemplo (simulado)", sentinel2: "Sentinel-2 (satélite)", sentinel1: "Sentinel-1 (radar)" };
export const INTEGRITY: Record<string, string> = lang === "en" ? { hash_archivo_no_coincide: "the received file does not match the phone's hash", hash_registro_no_coincide: "the data changed between the phone and the server", hora_dispositivo_en_el_futuro: "phone clock ahead", sin_precision_gps: "no GPS accuracy" } : { hash_archivo_no_coincide: "el archivo recibido no coincide con el hash del teléfono", hash_registro_no_coincide: "los datos cambiaron entre el teléfono y el servidor", hora_dispositivo_en_el_futuro: "hora del teléfono adelantada", sin_precision_gps: "sin precisión GPS" };
export const QUALITY: Record<string, string> = lang === "en" ? { buena: "Good", aceptable: "Acceptable", baja: "Low", no_valida: "Invalid" } : { buena: "Buena", aceptable: "Aceptable", baja: "Baja", no_valida: "No válida" };
export const OPERATOR: Record<string, string> = { gt: ">", gte: "≥", lt: "<", lte: "≤", abs_gt: "|valor| >" };
export const CATEGORY: Record<string, string> = lang === "en" ? { A: "Physical condition", B: "Change over time", C: "Rate of change", D: "Exposure", E: "Hazard or susceptibility", F: "Risk", G: "Data quality and confidence", H: "Management and intervention" } : {
  A: "Condición física", B: "Cambio temporal", C: "Velocidad de cambio", D: "Exposición", E: "Amenaza o susceptibilidad",
  F: "Riesgo", G: "Calidad y confianza de datos", H: "Gestión e intervención",
};
export const SOURCE_STATUS: Record<string, string> = lang === "en" ? { conectada: "Connected (verified)", desconectada: "Disconnected", no_configurada: "Not configured", error: "Error", sin_verificar: "Not verified" } : {
  conectada: "Conectada (verificada)", desconectada: "Desconectada", no_configurada: "No configurada", error: "Error", sin_verificar: "Sin verificar",
};

export function fmtNum(v: number | null | undefined, digits = 4): string {
  if (v === null || v === undefined || Number.isNaN(v)) return "—";
  const a = Math.abs(v);
  if (a !== 0 && (a < 0.001 || a >= 1e7)) return v.toExponential(2);
  return new Intl.NumberFormat(LOC, { maximumSignificantDigits: digits }).format(v);
}
export function fmtDate(s: string | null | undefined, time = false): string {
  if (!s) return "—";
  const d = new Date(s.endsWith("Z") || s.includes("+") ? s : s + "Z");
  return time ? d.toLocaleString(LOC, { timeZone: "UTC", dateStyle: "medium", timeStyle: "short" }) + " UTC"
    : d.toLocaleDateString(LOC, { timeZone: "UTC", year: "numeric", month: "short", day: "numeric" });
}
export const toTs = (s: string) => new Date(s.endsWith("Z") ? s : s + "Z").getTime();
