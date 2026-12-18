from __future__ import annotations

from datetime import datetime, timezone
from typing import Annotated, Any, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, field_validator

def _naive_utc(v: datetime) -> datetime:
    """Normaliza a UTC sin zona horaria (convención de almacenamiento)."""
    if v.tzinfo is not None:
        v = v.astimezone(timezone.utc).replace(tzinfo=None)
    return v


UTCDateTime = Annotated[datetime, AfterValidator(_naive_utc)]

Domain = Literal["infraestructura", "geodinamica", "hidrologia", "riesgos", "agricultura", "urbano", "otro"]
ObsKind = Literal["medicion", "imagen", "inspeccion", "geometria", "sensor", "captura_campo"]
Quality = Literal["buena", "aceptable", "baja", "no_valida"]
Nature = Literal["observacion_original", "medicion_calculada", "estimacion", "prediccion", "validado"]
Level = Literal["informativa", "preventiva", "alta", "critica"]
AlertStatus = Literal["nueva", "en_revision", "confirmada", "descartada", "asignada", "en_intervencion", "resuelta"]
PlanStatus = Literal["borrador", "propuesto", "aprobado", "en_ejecucion", "completado", "cancelado"]
Operator = Literal["gt", "gte", "lt", "lte", "abs_gt"]


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class LoginIn(BaseModel):
    email: str
    password: str


class UserOut(ORM):
    id: str
    email: str
    name: str
    role: str
    roles: list[str] = []
    pending_roles: list[str] = []
    org_id: str
    phone: str = ""
    default_relation: str = ""
    contact_consent: bool = False
    guest: bool = False


class UserAdminOut(UserOut):
    active: bool
    self_registered: bool
    consent_version: str
    consent_at: UTCDateTime | None = None
    created_at: UTCDateTime


class RegisterIn(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    email: str = Field(min_length=5, max_length=254)
    password: str = Field(min_length=8, max_length=200)
    phone: str = Field(default="", max_length=40)
    roles: list[str] = Field(min_length=1)
    default_relation: str = ""
    accepts_privacy: bool
    privacy_version: str
    contact_consent: bool = False


class MeUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=200)
    phone: str | None = Field(default=None, max_length=40)
    default_relation: str | None = None
    contact_consent: bool | None = None
    current_password: str | None = None
    new_password: str | None = Field(default=None, min_length=8, max_length=200)


class UserCreateIn(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    email: str = Field(min_length=5, max_length=254)
    password: str = Field(min_length=8, max_length=200)
    roles: list[str] = Field(min_length=1)
    phone: str = Field(default="", max_length=40)


class UserAdminUpdate(BaseModel):
    roles: list[str] | None = None
    active: bool | None = None


class PasswordIn(BaseModel):
    password: str = Field(min_length=8, max_length=200)


class TokenOut(BaseModel):
    token: str
    user: UserOut
    organization: str


class AreaIn(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    description: str = ""
    domain: Domain
    observation_type: str = ""
    geometry: dict[str, Any]
    country: str = ""
    admin_location: str = ""
    responsible: str = ""
    purpose: str = ""
    periodicity_days: int | None = Field(default=None, ge=1, le=3650)
    monitoring_start: UTCDateTime | None = None
    monitoring_end: UTCDateTime | None = None
    indicators: list[str] | None = None
    source_codes: list[str] = Field(default_factory=lambda: ["manual"])
    hazards: list[str] = Field(default_factory=list, max_length=12)

    @field_validator("monitoring_end")
    @classmethod
    def _end_after_start(cls, v, info):
        start = info.data.get("monitoring_start")
        if v and start and v < start:
            raise ValueError("La fecha de finalización es anterior a la de inicio")
        return v


class AreaUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=200)
    description: str | None = None
    domain: Domain | None = None
    observation_type: str | None = None
    geometry: dict[str, Any] | None = None
    country: str | None = None
    admin_location: str | None = None
    responsible: str | None = None
    purpose: str | None = None
    petition: str | None = Field(default=None, max_length=5000)
    periodicity_days: int | None = Field(default=None, ge=1, le=3650)
    monitoring_start: UTCDateTime | None = None
    monitoring_end: UTCDateTime | None = None
    indicators: list[str] | None = None
    source_codes: list[str] | None = None
    hazards: list[str] | None = Field(default=None, max_length=12)


class AreaOut(ORM):
    id: str
    code: str
    name: str
    description: str
    domain: str
    observation_type: str
    geometry: dict
    geometry_type: str
    crs: str
    metric_crs: str
    bbox: list[float]
    country: str
    admin_location: str
    responsible: str
    purpose: str
    petition: str = ""
    periodicity_days: int | None
    monitoring_start: UTCDateTime | None
    monitoring_end: UTCDateTime | None
    indicators: list[str]
    source_codes: list[str]
    hazards: list[str] | None = None
    activacion: dict | None = None  # qué se puso en marcha al elegir amenazas (solo en la respuesta de guardar)
    baseline: dict
    is_simulated: bool
    created_by: str | None = None
    created_at: UTCDateTime
    updated_at: UTCDateTime
    metrics: dict | None = None
    stats: dict | None = None


class ObservationIn(BaseModel):
    kind: ObsKind
    variable: str = Field(min_length=1, max_length=80, pattern=r"^[a-z0-9_]+$")
    value: float | None = None
    unit: str = ""
    uncertainty: float | None = Field(default=None, ge=0)
    geometry: dict[str, Any] | None = None
    image_bounds: list[float] | None = None
    acquisition_date: UTCDateTime
    quality: Quality = "aceptable"
    cloud_cover_pct: float | None = Field(default=None, ge=0, le=100)
    spatial_resolution_m: float | None = Field(default=None, gt=0)
    nature: Nature = "observacion_original"
    method: str = ""
    notes: str = ""
    source_code: str = "manual"

    @field_validator("image_bounds")
    @classmethod
    def _bounds(cls, v):
        if v is None:
            return v
        if len(v) != 4 or not (v[0] < v[2] and v[1] < v[3]):
            raise ValueError("image_bounds debe ser [oeste, sur, este, norte] con oeste<este y sur<norte")
        if not (-180 <= v[0] <= 180 and -180 <= v[2] <= 180 and -90 <= v[1] <= 90 and -90 <= v[3] <= 90):
            raise ValueError("image_bounds fuera de rango WGS 84")
        return v


class EvidenceOut(ORM):
    id: str
    filename: str
    content_type: str
    size_bytes: int
    sha256: str
    device_sha256: str | None = None
    hash_match: bool | None = None


class ObservationOut(ORM):
    id: str
    area_id: str
    kind: str
    variable: str
    value: float | None
    unit: str
    uncertainty: float | None
    geometry: dict | None
    image_bounds: list[float] | None
    acquisition_date: UTCDateTime
    processing_date: UTCDateTime
    quality: str
    cloud_cover_pct: float | None
    spatial_resolution_m: float | None
    nature: str
    method: str
    notes: str
    version: int
    supersedes_id: str | None
    superseded: bool
    details: dict | None = None
    is_simulated: bool
    origin: str = "web"
    received_at: UTCDateTime | None = None
    gps_accuracy_m: float | None = None
    author_relation: str = ""
    integrity_flags: list[str] = []
    source_code: str | None = None
    evidence: list[EvidenceOut] = []
    valid: bool | None = None
    invalid_reason: str | None = None


class RuleIn(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    indicator_code: str
    operator: Operator
    threshold: float
    level: Level
    alert_type: str = "umbral_superado"
    recommended_action: str = ""
    enabled: bool = True


class RuleOut(ORM):
    id: str
    area_id: str
    name: str
    indicator_code: str
    operator: str
    threshold: float
    level: str
    alert_type: str
    recommended_action: str
    enabled: bool
    created_at: UTCDateTime


class IndicatorResultOut(ORM):
    id: str
    run_id: str
    indicator_code: str
    status: str
    value: float | None
    unit: str
    uncertainty: float | None
    nature: str
    method_version: str
    input_observation_ids: list[str]
    reference_value: float | None
    measured_at: UTCDateTime | None
    details: dict
    computed_at: UTCDateTime


class AlertEventOut(ORM):
    id: str
    at: UTCDateTime
    user_name: str
    action: str
    from_status: str | None
    to_status: str | None
    comment: str


class AlertOut(ORM):
    id: str
    code: str
    area_id: str
    area_name: str | None = None
    rule_id: str | None
    indicator_result_id: str | None
    alert_type: str
    level: str
    status: str
    title: str
    description: str
    indicator_code: str | None
    observed_value: float | None
    reference_value: float | None
    previous_value: float | None
    threshold: float | None
    unit: str
    location: dict | None
    confidence: str
    recommended_action: str
    assignee: str
    evidence_observation_ids: list[str]
    occurrences: int
    is_simulated: bool
    created_at: UTCDateTime
    updated_at: UTCDateTime
    priority: dict | None = None
    events: list[AlertEventOut] = []


class AlertStatusIn(BaseModel):
    status: AlertStatus
    comment: str = ""


class AssignIn(BaseModel):
    assignee: str = Field(min_length=1, max_length=200)


class CommentIn(BaseModel):
    comment: str = Field(min_length=1, max_length=5000)


class TaskIn(BaseModel):
    title: str = Field(min_length=1, max_length=300)
    responsible: str = ""
    due_date: UTCDateTime | None = None


class TaskOut(ORM):
    id: str
    title: str
    responsible: str
    due_date: UTCDateTime | None
    done: bool


class PlanIn(BaseModel):
    title: str = Field(min_length=2, max_length=300)
    alert_id: str | None = None
    area_id: str | None = None
    alternative_of_id: str | None = None
    problem: str = ""
    evidence_summary: str = ""
    preliminary_diagnosis: str = ""
    priority: Level | None = None
    recommended_actions: str = ""
    intervention_type: str = "inspeccion"
    human_resources: str = ""
    equipment: str = ""
    estimated_cost: float | None = Field(default=None, ge=0)
    cost_currency: str = ""
    cost_origin: Literal["introducido", "catalogo", "estimacion", "sin_dato"] = "sin_dato"
    estimated_duration_days: float | None = Field(default=None, ge=0)
    responsible: str = ""
    start_date: UTCDateTime | None = None
    due_date: UTCDateTime | None = None
    dependencies: str = ""
    tracking_indicators: list[str] = []
    closure_criteria: str = ""
    expected_impact: str = ""
    residual_risk: str = ""
    tasks: list[TaskIn] = []


class PlanUpdate(BaseModel):
    title: str | None = None
    problem: str | None = None
    evidence_summary: str | None = None
    preliminary_diagnosis: str | None = None
    priority: Level | None = None
    recommended_actions: str | None = None
    intervention_type: str | None = None
    human_resources: str | None = None
    equipment: str | None = None
    estimated_cost: float | None = Field(default=None, ge=0)
    cost_currency: str | None = None
    cost_origin: Literal["introducido", "catalogo", "estimacion", "sin_dato"] | None = None
    estimated_duration_days: float | None = Field(default=None, ge=0)
    responsible: str | None = None
    start_date: UTCDateTime | None = None
    due_date: UTCDateTime | None = None
    dependencies: str | None = None
    tracking_indicators: list[str] | None = None
    closure_criteria: str | None = None
    expected_impact: str | None = None
    residual_risk: str | None = None


class PlanStatusIn(BaseModel):
    status: PlanStatus
    comment: str = ""


class PlanOut(ORM):
    id: str
    code: str
    area_id: str
    area_name: str | None = None
    alert_id: str | None
    alternative_of_id: str | None
    title: str
    problem: str
    location: dict | None
    evidence_summary: str
    preliminary_diagnosis: str
    priority: str
    recommended_actions: str
    intervention_type: str
    human_resources: str
    equipment: str
    estimated_cost: float | None
    cost_currency: str
    cost_origin: str
    estimated_duration_days: float | None
    responsible: str
    start_date: UTCDateTime | None
    due_date: UTCDateTime | None
    dependencies: str
    tracking_indicators: list[str]
    closure_criteria: str
    expected_impact: str
    residual_risk: str
    status: str
    origin: str
    approved_by: str | None
    approved_at: UTCDateTime | None
    created_at: UTCDateTime
    updated_at: UTCDateTime
    tasks: list[TaskOut] = []


class SourceOut(ORM):
    id: str
    code: str
    name: str
    adapter: str
    data_type: str
    coverage: str
    period: str
    spatial_resolution: str
    update_frequency: str
    auth_required: str
    license: str
    limitations: str
    last_check_at: UTCDateTime | None
    last_status: str
    last_status_detail: str
    last_acquisition_date: UTCDateTime | None
