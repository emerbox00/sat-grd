export type Geometry = { type: string; coordinates: unknown };

export type Role = "administrador" | "observador" | "capturador" | "revisor";
export type Relation = "" | "habitante" | "visitante";
export interface User { id: string; email: string; name: string; role: string; roles: Role[]; pending_roles: Role[]; org_id: string; phone: string; default_relation: Relation; contact_consent: boolean }

export interface Area {
  id: string; code: string; name: string; description: string; domain: string; observation_type: string;
  geometry: Geometry; geometry_type: string; crs: string; metric_crs: string; bbox: number[];
  country: string; admin_location: string; responsible: string; purpose: string; petition?: string;
  periodicity_days: number | null; monitoring_start: string | null; monitoring_end: string | null;
  indicators: string[]; source_codes: string[]; baseline: Record<string, string>; is_simulated: boolean;
  created_at: string; updated_at: string;
  metrics?: { area_m2: number; perimeter_m: number; length_m: number; method: string } | null;
  stats?: { observaciones: number; primera_adquisicion: string | null; ultima_adquisicion: string | null; alertas_activas: number } | null;
}

export interface Evidence { id: string; filename: string; content_type: string; size_bytes: number; sha256: string; device_sha256: string | null; hash_match: boolean | null }

export interface Observation {
  id: string; area_id: string; kind: string; variable: string; value: number | null; unit: string;
  uncertainty: number | null; geometry: Geometry | null; image_bounds: number[] | null;
  acquisition_date: string; processing_date: string; quality: string; cloud_cover_pct: number | null;
  spatial_resolution_m: number | null; nature: string; method: string; notes: string; version: number;
  supersedes_id: string | null; superseded: boolean; is_simulated: boolean; source_code: string | null;
  evidence: Evidence[]; valid: boolean; invalid_reason: string | null;
  origin: string; received_at: string | null; gps_accuracy_m: number | null; author_relation?: string; integrity_flags: string[];
}

export interface Indicator {
  code: string; name: string; description: string; domain: string; category: string; variable: string | null;
  algorithm: string; unit: string; formula: string; method: string; source: string; spatial_resolution: string;
  frequency: string; interpretation: string; uncertainty: string; validation_status: string; limitations: string;
  visualization: string; requirements: string; implemented: boolean;
  suggested_rule?: { operator: string; threshold: number; level: string; alert_type: string };
}

export interface IndicatorResult {
  id: string; run_id: string; indicator_code: string; status: "ok" | "datos_insuficientes" | "requiere_validacion";
  value: number | null; unit: string; uncertainty: number | null; nature: string; method_version: string;
  input_observation_ids: string[]; reference_value: number | null; measured_at: string | null;
  details: Record<string, unknown>; computed_at: string;
}

export interface Rule {
  id: string; area_id: string; name: string; indicator_code: string; operator: string; threshold: number;
  level: string; alert_type: string; recommended_action: string; enabled: boolean; created_at: string;
}

export interface AlertEvent { id: string; at: string; user_name: string; action: string; from_status: string | null; to_status: string | null; comment: string }

export interface Priority {
  puntuacion: number; regla_de_seguridad: string | null; nota: string; informacion_faltante: string[];
  componentes: { componente: string; valor: unknown; aporte: number }[];
}

export interface Alert {
  id: string; code: string; area_id: string; area_name: string | null; rule_id: string | null;
  indicator_result_id: string | null; alert_type: string; level: string; status: string; title: string;
  description: string; indicator_code: string | null; observed_value: number | null; reference_value: number | null;
  previous_value: number | null; threshold: number | null; unit: string; location: Geometry | null;
  confidence: string; recommended_action: string; assignee: string; evidence_observation_ids: string[];
  occurrences: number; is_simulated: boolean; created_at: string; updated_at: string; priority: Priority;
  events: AlertEvent[];
}

export interface Task { id: string; title: string; responsible: string; due_date: string | null; done: boolean }

export interface Plan {
  id: string; code: string; area_id: string; area_name: string | null; alert_id: string | null;
  alternative_of_id: string | null; title: string; problem: string; location: Geometry | null;
  evidence_summary: string; preliminary_diagnosis: string; priority: string; recommended_actions: string;
  intervention_type: string; human_resources: string; equipment: string; estimated_cost: number | null;
  cost_currency: string; cost_origin: string; estimated_duration_days: number | null; responsible: string;
  start_date: string | null; due_date: string | null; dependencies: string; tracking_indicators: string[];
  closure_criteria: string; expected_impact: string; residual_risk: string; status: string; origin: string;
  approved_by: string | null; approved_at: string | null; created_at: string; updated_at: string; tasks: Task[];
}

export interface Source {
  id: string; code: string; name: string; adapter: string; data_type: string; coverage: string; period: string;
  spatial_resolution: string; update_frequency: string; auth_required: string; license: string; limitations: string;
  last_check_at: string | null; last_status: string; last_status_detail: string; last_acquisition_date: string | null;
}

export interface Summary {
  areas: number; areas_simuladas: number; observaciones: number;
  alertas_activas: Record<string, number>; alertas_nuevas_7d: number; areas_con_cambios: number;
  areas_inspeccion_pendiente: number; areas_sin_datos_recientes: number; indicadores_datos_insuficientes: number;
  planes_pendientes: number; fuentes: { total: number; conectadas: number; sin_verificar: number };
  prioritarias: Alert[]; ids: Record<string, string[]>;
}

export interface VariableSeries {
  variable: string; unit: string; n: number; numeric: boolean; geometric: boolean; images: number;
  points: { id: string; fecha: string; valor: number; incertidumbre: number | null; valida: boolean; motivo: string | null; simulada: boolean }[];
}
