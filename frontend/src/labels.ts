export const DOMAIN: Record<string, string> = {
  infraestructura: "Infraestructura", geodinamica: "Geodinámica y terreno", hidrologia: "Hidrología y costas",
  riesgos: "Riesgos naturales", agricultura: "Agricultura y ganadería", urbano: "Crecimiento urbano", otro: "Otro",
};
export const LEVEL: Record<string, string> = { informativa: "Informativa", preventiva: "Preventiva", alta: "Alta", critica: "Crítica" };
export const LEVEL_ICON: Record<string, string> = { informativa: "i", preventiva: "!", alta: "!!", critica: "▲" };
export const ALERT_STATUS: Record<string, string> = {
  nueva: "Nueva", en_revision: "En revisión", confirmada: "Confirmada", descartada: "Descartada",
  asignada: "Asignada", en_intervencion: "En intervención", resuelta: "Resuelta",
};
export const ALERT_NEXT: Record<string, string[]> = {
  nueva: ["en_revision", "confirmada", "descartada"], en_revision: ["confirmada", "descartada"],
  confirmada: ["asignada", "en_intervencion", "resuelta", "en_revision"], asignada: ["en_intervencion", "resuelta", "en_revision"],
  en_intervencion: ["resuelta"], descartada: ["en_revision"], resuelta: ["en_revision"],
};
export const PLAN_STATUS: Record<string, string> = {
  borrador: "Borrador", propuesto: "Propuesto", aprobado: "Aprobado", en_ejecucion: "En ejecución",
  completado: "Completado", cancelado: "Cancelado",
};
export const PLAN_NEXT: Record<string, string[]> = {
  borrador: ["propuesto", "cancelado"], propuesto: ["aprobado", "borrador", "cancelado"], aprobado: ["en_ejecucion", "cancelado"],
  en_ejecucion: ["completado", "cancelado"], completado: [], cancelado: ["borrador"],
};
export const ALERT_TYPE: Record<string, string> = {
  cambio_fisico: "Cambio físico detectado", umbral_superado: "Umbral superado", tendencia_anormal: "Tendencia anormal",
  aceleracion_desplazamiento: "Aceleración de desplazamiento", nueva_zona_afectada: "Nueva zona afectada",
  deterioro_persistente: "Deterioro persistente", falta_de_datos: "Falta de datos", fuente_desconectada: "Fuente desconectada",
  inspeccion_pendiente: "Inspección pendiente", riesgo_elevado: "Riesgo elevado", revision_profesional: "Requiere revisión profesional",
};
export const RESULT_STATUS: Record<string, string> = { ok: "Calculado", datos_insuficientes: "Datos insuficientes", requiere_validacion: "Requiere validación" };
export const NATURE: Record<string, string> = {
  observacion_original: "Observación original", medicion_calculada: "Medición calculada", estimacion: "Estimación",
  prediccion: "Predicción", validado: "Validado por especialista",
};
export const OBS_KIND: Record<string, string> = { medicion: "Medición", imagen: "Imagen", inspeccion: "Inspección", geometria: "Geometría", sensor: "Sensor", captura_campo: "Captura en campo" };
export const ORIGIN: Record<string, string> = { web: "web", csv: "CSV", captura_campo: "teléfono en campo", demo: "demostración", sentinel2: "Sentinel-2 (satélite)" };
export const INTEGRITY: Record<string, string> = { hash_archivo_no_coincide: "el archivo recibido no coincide con el hash del teléfono", hash_registro_no_coincide: "los datos cambiaron entre el teléfono y el servidor", hora_dispositivo_en_el_futuro: "hora del teléfono adelantada", sin_precision_gps: "sin precisión GPS" };
export const QUALITY: Record<string, string> = { buena: "Buena", aceptable: "Aceptable", baja: "Baja", no_valida: "No válida" };
export const OPERATOR: Record<string, string> = { gt: ">", gte: "≥", lt: "<", lte: "≤", abs_gt: "|valor| >" };
export const CATEGORY: Record<string, string> = {
  A: "Condición física", B: "Cambio temporal", C: "Velocidad de cambio", D: "Exposición", E: "Amenaza o susceptibilidad",
  F: "Riesgo", G: "Calidad y confianza de datos", H: "Gestión e intervención",
};
export const SOURCE_STATUS: Record<string, string> = {
  conectada: "Conectada (verificada)", desconectada: "Desconectada", no_configurada: "No configurada", error: "Error", sin_verificar: "Sin verificar",
};

export function fmtNum(v: number | null | undefined, digits = 4): string {
  if (v === null || v === undefined || Number.isNaN(v)) return "—";
  const a = Math.abs(v);
  if (a !== 0 && (a < 0.001 || a >= 1e7)) return v.toExponential(2);
  return new Intl.NumberFormat("es", { maximumSignificantDigits: digits }).format(v);
}
export function fmtDate(s: string | null | undefined, time = false): string {
  if (!s) return "—";
  const d = new Date(s.endsWith("Z") || s.includes("+") ? s : s + "Z");
  return time ? d.toLocaleString("es", { timeZone: "UTC", dateStyle: "medium", timeStyle: "short" }) + " UTC"
    : d.toLocaleDateString("es", { timeZone: "UTC", year: "numeric", month: "short", day: "numeric" });
}
export const toTs = (s: string) => new Date(s.endsWith("Z") ? s : s + "Z").getTime();
