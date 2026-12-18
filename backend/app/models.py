"""Modelo de datos de SAT-GRD.

Las geometrías se guardan como GeoJSON (WGS 84, EPSG:4326) en una columna JSON
portable. En PostgreSQL la migración añade una columna PostGIS `geom` mantenida
por trigger, con índice GIST, para consultas espaciales.
"""
from __future__ import annotations

import uuid
from datetime import date, datetime, timezone

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


def new_id() -> str:
    return str(uuid.uuid4())


def utcnow() -> datetime:
    """UTC sin tzinfo: se guarda igual en SQLite y PostgreSQL."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


ROLES = ("administrador", "observador", "capturador", "revisor")
DOMAINS = ("infraestructura", "geodinamica", "hidrologia", "riesgos", "agricultura", "urbano", "otro")
OBS_KINDS = ("medicion", "imagen", "inspeccion", "geometria", "sensor", "captura_campo")
QUALITY = ("buena", "aceptable", "baja", "no_valida")
NATURE = ("observacion_original", "medicion_calculada", "estimacion", "prediccion", "validado")
ALERT_LEVELS = ("informativa", "preventiva", "alta", "critica")
ALERT_STATUS = ("nueva", "en_revision", "confirmada", "descartada", "asignada", "en_intervencion", "resuelta")
PLAN_STATUS = ("borrador", "propuesto", "aprobado", "en_ejecucion", "completado", "cancelado")


class Organization(Base):
    __tablename__ = "organizations"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    name: Mapped[str] = mapped_column(String(200), unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


GUEST_EMAIL = "visita@satgrd.invalid"


class User(Base):
    __tablename__ = "users"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    org_id: Mapped[str] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    email: Mapped[str] = mapped_column(String(254), unique=True)
    name: Mapped[str] = mapped_column(String(200))
    # Roles separados por coma: administrador, observador, capturador, revisor (ver ROLES).
    role: Mapped[str] = mapped_column(String(100), default="revisor")
    password_hash: Mapped[str] = mapped_column(String(300))
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    phone: Mapped[str] = mapped_column(String(40), default="")
    requested_roles: Mapped[str] = mapped_column(String(100), default="")   # pedidos al registrarse, por aprobar
    default_relation: Mapped[str] = mapped_column(String(20), default="")   # habitante | visitante
    consent_version: Mapped[str] = mapped_column(String(20), default="")
    consent_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    contact_consent: Mapped[bool] = mapped_column(Boolean, default=False)   # acepta que entidades lo contacten
    self_registered: Mapped[bool] = mapped_column(Boolean, default=False)
    organization: Mapped[Organization] = relationship()

    @property
    def roles(self) -> set[str]:
        return {r for r in (self.role or "").split(",") if r}

    @property
    def guest(self) -> bool:
        """Cuenta compartida de solo lectura con la que entra cualquiera desde /revisar."""
        return self.email == GUEST_EMAIL

    @property
    def pending_roles(self) -> set[str]:
        return {r for r in (self.requested_roles or "").split(",") if r} - self.roles


class DataSource(Base):
    __tablename__ = "data_sources"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    code: Mapped[str] = mapped_column(String(60), unique=True)
    name: Mapped[str] = mapped_column(String(200))
    adapter: Mapped[str] = mapped_column(String(60))
    data_type: Mapped[str] = mapped_column(String(120))
    coverage: Mapped[str] = mapped_column(String(200), default="")
    period: Mapped[str] = mapped_column(String(120), default="")
    spatial_resolution: Mapped[str] = mapped_column(String(120), default="")
    update_frequency: Mapped[str] = mapped_column(String(120), default="")
    auth_required: Mapped[str] = mapped_column(String(200), default="")
    license: Mapped[str] = mapped_column(String(300), default="")
    limitations: Mapped[str] = mapped_column(Text, default="")
    last_check_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    last_status: Mapped[str] = mapped_column(String(30), default="sin_verificar")
    last_status_detail: Mapped[str] = mapped_column(Text, default="")
    last_acquisition_date: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class Area(Base):
    __tablename__ = "areas"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    code: Mapped[str] = mapped_column(String(20), unique=True)
    org_id: Mapped[str] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text, default="")
    domain: Mapped[str] = mapped_column(String(30), index=True)
    observation_type: Mapped[str] = mapped_column(String(120), default="")
    geometry: Mapped[dict] = mapped_column(JSON)
    geometry_type: Mapped[str] = mapped_column(String(30))
    crs: Mapped[str] = mapped_column(String(20), default="EPSG:4326")
    metric_crs: Mapped[str] = mapped_column(String(200))
    bbox: Mapped[list] = mapped_column(JSON)
    country: Mapped[str] = mapped_column(String(120), default="")
    admin_location: Mapped[str] = mapped_column(String(300), default="")
    responsible: Mapped[str] = mapped_column(String(200), default="")
    purpose: Mapped[str] = mapped_column(Text, default="")
    petition: Mapped[str] = mapped_column(Text, default="")  # lo que la comunidad solicita (va en el expediente)
    # Texto que una persona agrega al informe automático; va al expediente marcado como redacción humana.
    report_note: Mapped[str] = mapped_column(Text, default="")
    report_note_by: Mapped[str | None] = mapped_column(String(200), nullable=True)
    report_note_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    periodicity_days: Mapped[int | None] = mapped_column(Integer, nullable=True)
    monitoring_start: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    monitoring_end: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    indicators: Mapped[list] = mapped_column(JSON, default=list)
    source_codes: Mapped[list] = mapped_column(JSON, default=list)
    hazards: Mapped[list] = mapped_column(JSON, default=list)  # amenazas que se vigilan (catalog/amenazas.json)
    baseline: Mapped[dict] = mapped_column(JSON, default=dict)  # variable -> observation_id
    is_simulated: Mapped[bool] = mapped_column(Boolean, default=False)
    archived: Mapped[bool] = mapped_column(Boolean, default=False)
    created_by: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)

    observations: Mapped[list["Observation"]] = relationship(back_populates="area", cascade="all, delete-orphan")


class Observation(Base):
    """Observación o medición. Nunca se sobrescribe: una corrección crea una versión nueva."""

    __tablename__ = "observations"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    area_id: Mapped[str] = mapped_column(ForeignKey("areas.id", ondelete="CASCADE"), index=True)
    source_id: Mapped[str | None] = mapped_column(ForeignKey("data_sources.id", ondelete="SET NULL"), nullable=True)
    kind: Mapped[str] = mapped_column(String(20))
    variable: Mapped[str] = mapped_column(String(80), index=True)
    value: Mapped[float | None] = mapped_column(Float, nullable=True)
    unit: Mapped[str] = mapped_column(String(30), default="")
    uncertainty: Mapped[float | None] = mapped_column(Float, nullable=True)
    geometry: Mapped[dict | None] = mapped_column(JSON(none_as_null=True), nullable=True)
    image_bounds: Mapped[list | None] = mapped_column(JSON(none_as_null=True), nullable=True)  # [oeste, sur, este, norte]
    acquisition_date: Mapped[datetime] = mapped_column(DateTime, index=True)
    processing_date: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    quality: Mapped[str] = mapped_column(String(20), default="aceptable")
    cloud_cover_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    spatial_resolution_m: Mapped[float | None] = mapped_column(Float, nullable=True)
    nature: Mapped[str] = mapped_column(String(30), default="observacion_original")
    method: Mapped[str] = mapped_column(Text, default="")
    notes: Mapped[str] = mapped_column(Text, default="")
    version: Mapped[int] = mapped_column(Integer, default=1)
    supersedes_id: Mapped[str | None] = mapped_column(ForeignKey("observations.id", ondelete="SET NULL"), nullable=True)
    superseded: Mapped[bool] = mapped_column(Boolean, default=False)
    is_simulated: Mapped[bool] = mapped_column(Boolean, default=False)
    origin: Mapped[str] = mapped_column(String(30), default="web")  # web | csv | captura_campo | demo
    received_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    client_uuid: Mapped[str | None] = mapped_column(String(64), unique=True, nullable=True)
    gps_accuracy_m: Mapped[float | None] = mapped_column(Float, nullable=True)
    device_info: Mapped[str] = mapped_column(Text, default="")
    author_relation: Mapped[str] = mapped_column(String(20), default="")  # habitante | visitante | "" (no declarada)
    device_record_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    integrity_flags: Mapped[list] = mapped_column(JSON, default=list)
    # Datos estructurados que no caben en valor y unidad (p. ej., lluvia por ventana con su umbral local).
    details: Mapped[dict | None] = mapped_column(JSON(none_as_null=True), nullable=True)
    created_by: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    area: Mapped[Area] = relationship(back_populates="observations")
    source: Mapped[DataSource | None] = relationship()
    evidence: Mapped[list["Evidence"]] = relationship(back_populates="observation")

    __table_args__ = (Index("ix_obs_area_var_date", "area_id", "variable", "acquisition_date"),)


class Evidence(Base):
    __tablename__ = "evidence"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    area_id: Mapped[str] = mapped_column(ForeignKey("areas.id", ondelete="CASCADE"), index=True)
    observation_id: Mapped[str | None] = mapped_column(ForeignKey("observations.id", ondelete="CASCADE"), nullable=True)
    filename: Mapped[str] = mapped_column(String(300))
    content_type: Mapped[str] = mapped_column(String(100))
    size_bytes: Mapped[int] = mapped_column(Integer)
    sha256: Mapped[str] = mapped_column(String(64))
    storage_path: Mapped[str] = mapped_column(String(500))
    device_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    hash_match: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    created_by: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    observation: Mapped[Observation | None] = relationship(back_populates="evidence")


class LedgerEntry(Base):
    """Registro encadenado por área: cada entrada incluye el hash de la anterior.

    `payload` es el texto JSON canónico exacto que se resume; no se vuelve a
    serializar al verificar, para que Python y JavaScript calculen lo mismo.
    """

    __tablename__ = "ledger_entries"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    area_id: Mapped[str] = mapped_column(ForeignKey("areas.id", ondelete="CASCADE"), index=True)
    seq: Mapped[int] = mapped_column(Integer)
    entry_type: Mapped[str] = mapped_column(String(30))
    observation_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    evidence_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    payload: Mapped[str] = mapped_column(Text)
    prev_hash: Mapped[str] = mapped_column(String(64))
    entry_hash: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    __table_args__ = (UniqueConstraint("area_id", "seq", name="uq_ledger_area_seq"),)


class AnalysisRun(Base):
    __tablename__ = "analysis_runs"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    area_id: Mapped[str] = mapped_column(ForeignKey("areas.id", ondelete="CASCADE"), index=True)
    trigger: Mapped[str] = mapped_column(String(60))
    engine_version: Mapped[str] = mapped_column(String(20))
    started_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    created_by: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    results: Mapped[list["IndicatorResult"]] = relationship(back_populates="run", cascade="all, delete-orphan")


class IndicatorResult(Base):
    """Resultado de un indicador en una ejecución. Se conservan todas las ejecuciones."""

    __tablename__ = "indicator_results"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    run_id: Mapped[str] = mapped_column(ForeignKey("analysis_runs.id", ondelete="CASCADE"), index=True)
    area_id: Mapped[str] = mapped_column(ForeignKey("areas.id", ondelete="CASCADE"), index=True)
    indicator_code: Mapped[str] = mapped_column(String(40), index=True)
    status: Mapped[str] = mapped_column(String(30))  # ok | datos_insuficientes | requiere_validacion
    value: Mapped[float | None] = mapped_column(Float, nullable=True)
    unit: Mapped[str] = mapped_column(String(30), default="")
    uncertainty: Mapped[float | None] = mapped_column(Float, nullable=True)
    nature: Mapped[str] = mapped_column(String(30), default="medicion_calculada")
    method_version: Mapped[str] = mapped_column(String(40))
    input_observation_ids: Mapped[list] = mapped_column(JSON, default=list)
    reference_value: Mapped[float | None] = mapped_column(Float, nullable=True)
    measured_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    details: Mapped[dict] = mapped_column(JSON, default=dict)
    computed_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    run: Mapped[AnalysisRun] = relationship(back_populates="results")


class AlertRule(Base):
    __tablename__ = "alert_rules"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    area_id: Mapped[str] = mapped_column(ForeignKey("areas.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(200))
    indicator_code: Mapped[str] = mapped_column(String(40))
    operator: Mapped[str] = mapped_column(String(10))  # gt gte lt lte abs_gt
    threshold: Mapped[float] = mapped_column(Float)
    level: Mapped[str] = mapped_column(String(20))
    alert_type: Mapped[str] = mapped_column(String(60), default="umbral_superado")
    recommended_action: Mapped[str] = mapped_column(Text, default="")
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    created_by: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class Alert(Base):
    __tablename__ = "alerts"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    code: Mapped[str] = mapped_column(String(20), unique=True)
    area_id: Mapped[str] = mapped_column(ForeignKey("areas.id", ondelete="CASCADE"), index=True)
    rule_id: Mapped[str | None] = mapped_column(ForeignKey("alert_rules.id", ondelete="SET NULL"), nullable=True)
    indicator_result_id: Mapped[str | None] = mapped_column(
        ForeignKey("indicator_results.id", ondelete="SET NULL"), nullable=True
    )
    alert_type: Mapped[str] = mapped_column(String(60))
    level: Mapped[str] = mapped_column(String(20), index=True)
    status: Mapped[str] = mapped_column(String(20), default="nueva", index=True)
    title: Mapped[str] = mapped_column(String(300))
    description: Mapped[str] = mapped_column(Text)
    indicator_code: Mapped[str | None] = mapped_column(String(40), nullable=True)
    observed_value: Mapped[float | None] = mapped_column(Float, nullable=True)
    reference_value: Mapped[float | None] = mapped_column(Float, nullable=True)
    previous_value: Mapped[float | None] = mapped_column(Float, nullable=True)
    threshold: Mapped[float | None] = mapped_column(Float, nullable=True)
    unit: Mapped[str] = mapped_column(String(30), default="")
    location: Mapped[dict | None] = mapped_column(JSON(none_as_null=True), nullable=True)
    confidence: Mapped[str] = mapped_column(String(20), default="media")
    recommended_action: Mapped[str] = mapped_column(Text, default="")
    assignee: Mapped[str] = mapped_column(String(200), default="")
    evidence_observation_ids: Mapped[list] = mapped_column(JSON, default=list)
    dedup_key: Mapped[str] = mapped_column(String(200), index=True)
    occurrences: Mapped[int] = mapped_column(Integer, default=1)
    is_simulated: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)
    events: Mapped[list["AlertEvent"]] = relationship(
        back_populates="alert", cascade="all, delete-orphan", order_by="AlertEvent.at"
    )
    area: Mapped[Area] = relationship()


class AlertEvent(Base):
    __tablename__ = "alert_events"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    alert_id: Mapped[str] = mapped_column(ForeignKey("alerts.id", ondelete="CASCADE"), index=True)
    at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    user_name: Mapped[str] = mapped_column(String(200), default="sistema")
    action: Mapped[str] = mapped_column(String(40))
    from_status: Mapped[str | None] = mapped_column(String(20), nullable=True)
    to_status: Mapped[str | None] = mapped_column(String(20), nullable=True)
    comment: Mapped[str] = mapped_column(Text, default="")
    alert: Mapped[Alert] = relationship(back_populates="events")


class ActionPlan(Base):
    __tablename__ = "action_plans"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    code: Mapped[str] = mapped_column(String(20), unique=True)
    area_id: Mapped[str] = mapped_column(ForeignKey("areas.id", ondelete="CASCADE"), index=True)
    alert_id: Mapped[str | None] = mapped_column(ForeignKey("alerts.id", ondelete="SET NULL"), nullable=True)
    alternative_of_id: Mapped[str | None] = mapped_column(ForeignKey("action_plans.id", ondelete="SET NULL"), nullable=True)
    title: Mapped[str] = mapped_column(String(300))
    problem: Mapped[str] = mapped_column(Text, default="")
    location: Mapped[dict | None] = mapped_column(JSON(none_as_null=True), nullable=True)
    evidence_summary: Mapped[str] = mapped_column(Text, default="")
    preliminary_diagnosis: Mapped[str] = mapped_column(Text, default="")
    priority: Mapped[str] = mapped_column(String(20), default="preventiva")
    recommended_actions: Mapped[str] = mapped_column(Text, default="")
    intervention_type: Mapped[str] = mapped_column(String(60), default="inspeccion")
    human_resources: Mapped[str] = mapped_column(Text, default="")
    equipment: Mapped[str] = mapped_column(Text, default="")
    estimated_cost: Mapped[float | None] = mapped_column(Float, nullable=True)
    cost_currency: Mapped[str] = mapped_column(String(10), default="")
    cost_origin: Mapped[str] = mapped_column(String(30), default="sin_dato")  # introducido | catalogo | estimacion | sin_dato
    estimated_duration_days: Mapped[float | None] = mapped_column(Float, nullable=True)
    responsible: Mapped[str] = mapped_column(String(200), default="")
    start_date: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    due_date: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    dependencies: Mapped[str] = mapped_column(Text, default="")
    tracking_indicators: Mapped[list] = mapped_column(JSON, default=list)
    closure_criteria: Mapped[str] = mapped_column(Text, default="")
    expected_impact: Mapped[str] = mapped_column(Text, default="")
    residual_risk: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(20), default="borrador")
    origin: Mapped[str] = mapped_column(String(40), default="recomendacion_automatica")
    approved_by: Mapped[str | None] = mapped_column(String(200), nullable=True)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_by: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)
    tasks: Mapped[list["ActionTask"]] = relationship(
        back_populates="plan", cascade="all, delete-orphan", order_by="ActionTask.created_at"
    )


class ActionTask(Base):
    __tablename__ = "action_tasks"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    plan_id: Mapped[str] = mapped_column(ForeignKey("action_plans.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(300))
    responsible: Mapped[str] = mapped_column(String(200), default="")
    due_date: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    done: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    plan: Mapped[ActionPlan] = relationship(back_populates="tasks")


class AuditLog(Base):
    __tablename__ = "audit_log"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    org_id: Mapped[str] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    area_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)
    user_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    user_name: Mapped[str] = mapped_column(String(200), default="sistema")
    entity: Mapped[str] = mapped_column(String(40))
    entity_id: Mapped[str] = mapped_column(String(36))
    action: Mapped[str] = mapped_column(String(40))
    details: Mapped[dict] = mapped_column(JSON, default=dict)

    __table_args__ = (UniqueConstraint("id"),)


class Blob(Base):
    """Contenido de archivos de evidencia guardado en la base de datos, para despliegues sin disco permanente."""
    __tablename__ = "blobs"
    key: Mapped[str] = mapped_column(String(300), primary_key=True)
    content: Mapped[bytes] = mapped_column(LargeBinary)
    size_bytes: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class HistoryJob(Base):
    """Análisis del pasado de un área con imágenes Sentinel-2, ejecutado en segundo plano."""
    __tablename__ = "history_jobs"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    area_id: Mapped[str] = mapped_column(ForeignKey("areas.id", ondelete="CASCADE"), index=True)
    requested_by: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    analyses: Mapped[list] = mapped_column(JSON, default=list)
    start_year: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(20), default="en_cola")  # en_cola | en_curso | terminado | fallido
    progress: Mapped[int] = mapped_column(Integer, default=0)
    total: Mapped[int] = mapped_column(Integer, default=0)
    message: Mapped[str] = mapped_column(Text, default="")
    summary: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    started_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class LooseCapture(Base):
    """Foto de campo tomada en un «sitio nuevo», todavía sin área. Al crear o elegir el área se convierte
    en observación de esa área, conservando hashes, hora de captura y hora de recepción."""
    __tablename__ = "loose_captures"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    org_id: Mapped[str] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    created_by: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    client_uuid: Mapped[str] = mapped_column(String(64), unique=True)
    captured_at: Mapped[datetime] = mapped_column(DateTime)
    received_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    lat: Mapped[float] = mapped_column(Float)
    lon: Mapped[float] = mapped_column(Float)
    accuracy_m: Mapped[float | None] = mapped_column(Float, nullable=True)
    distance: Mapped[str] = mapped_column(String(20), default="")  # cerca | media | lejos | "" (no declarada)
    note: Mapped[str] = mapped_column(Text, default="")
    filename: Mapped[str] = mapped_column(String(300))
    content_type: Mapped[str] = mapped_column(String(100))
    size_bytes: Mapped[int] = mapped_column(Integer)
    sha256: Mapped[str] = mapped_column(String(64))
    storage_path: Mapped[str] = mapped_column(String(500))
    device_sha256: Mapped[str] = mapped_column(String(64))
    device_record_hash: Mapped[str] = mapped_column(String(64))
    device_info: Mapped[str] = mapped_column(Text, default="")
    author_relation: Mapped[str] = mapped_column(String(20), default="")  # habitante | visitante | "" (no declarada)
    integrity_flags: Mapped[list] = mapped_column(JSON, default=list)
    assigned_area_id: Mapped[str | None] = mapped_column(ForeignKey("areas.id", ondelete="SET NULL"), nullable=True)
    assigned_observation_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    assigned_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


INSPECTION_STATUS = ("pendiente", "con_fotos", "resuelta", "cancelada")
INSPECTION_OUTCOMES = ("confirma", "descarta", "no_concluyente")


class Inspection(Base):
    """Visita de campo pedida a partir de una alerta. Se cierra con fotos tomadas en CAPTURAR, que confirman o
    descartan lo que vio el satélite. La solicitud y el resultado quedan en el registro encadenado del área."""
    __tablename__ = "inspections"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    code: Mapped[str] = mapped_column(String(20), unique=True)
    area_id: Mapped[str] = mapped_column(ForeignKey("areas.id", ondelete="CASCADE"), index=True)
    alert_id: Mapped[str | None] = mapped_column(ForeignKey("alerts.id", ondelete="SET NULL"), nullable=True, index=True)
    status: Mapped[str] = mapped_column(String(20), default="pendiente", index=True)
    instructions: Mapped[str] = mapped_column(Text, default="")
    lat: Mapped[float] = mapped_column(Float)
    lon: Mapped[float] = mapped_column(Float)
    radius_m: Mapped[float] = mapped_column(Float, default=100)
    assignee_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    due_date: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    observation_ids: Mapped[list] = mapped_column(JSON, default=list)
    photo_checks: Mapped[list] = mapped_column(JSON, default=list)  # [{observacion_id, distancia_m, dentro}]
    outcome: Mapped[str] = mapped_column(String(20), default="")
    outcome_comment: Mapped[str] = mapped_column(Text, default="")
    is_simulated: Mapped[bool] = mapped_column(Boolean, default=False)
    created_by: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    closed_by: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    area: Mapped[Area] = relationship()
    alert: Mapped["Alert | None"] = relationship()


class LedgerAnchor(Base):
    """Sello OpenTimestamps de la cabeza de la cadena de un área en un momento dado. Prueba que los registros
    1..seq ya existían, tal como están, en la fecha del bloque de Bitcoin que confirma el sello."""
    __tablename__ = "ledger_anchors"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    area_id: Mapped[str] = mapped_column(ForeignKey("areas.id", ondelete="CASCADE"), index=True)
    seq: Mapped[int] = mapped_column(Integer)
    chain_head: Mapped[str] = mapped_column(String(64))
    anchor_text: Mapped[str] = mapped_column(Text)
    ots: Mapped[bytes] = mapped_column(LargeBinary)
    status: Mapped[str] = mapped_column(String(20), default="pendiente")  # pendiente | confirmado
    calendars: Mapped[list] = mapped_column(JSON, default=list)
    bitcoin_height: Mapped[int | None] = mapped_column(Integer, nullable=True)
    bitcoin_time: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    requested_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    last_check_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    __table_args__ = (UniqueConstraint("area_id", "seq", name="uq_anchor_area_seq"),)


class AreaSubscription(Base):
    """Análisis mensual automático de un área, activado por una persona con rol de observador. Mientras esté
    activo, cada mes se revisan las imágenes nuevas y se le envía un aviso a su correo."""
    __tablename__ = "area_subscriptions"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    area_id: Mapped[str] = mapped_column(ForeignKey("areas.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)

    __table_args__ = (UniqueConstraint("area_id", "user_id", name="uq_subscription_area_user"),)


class MonthlyRun(Base):
    """Una ejecución del análisis mensual automático de un área (una por área y mes)."""
    __tablename__ = "monthly_runs"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    area_id: Mapped[str] = mapped_column(ForeignKey("areas.id", ondelete="CASCADE"), index=True)
    period: Mapped[str] = mapped_column(String(7))  # AAAA-MM
    status: Mapped[str] = mapped_column(String(20), default="en_curso")  # en_curso | terminado | fallido | omitido
    history_job_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    summary: Mapped[dict] = mapped_column(JSON, default=dict)
    message: Mapped[str] = mapped_column(Text, default="")
    started_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    __table_args__ = (UniqueConstraint("area_id", "period", name="uq_monthly_area_period"),)


class Notification(Base):
    """Bandeja de salida de correos. Se guarda siempre, se haya podido enviar o no."""
    __tablename__ = "notifications"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    org_id: Mapped[str] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    area_id: Mapped[str | None] = mapped_column(ForeignKey("areas.id", ondelete="CASCADE"), nullable=True, index=True)
    user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    kind: Mapped[str] = mapped_column(String(30))  # informe_mensual | inspeccion | prueba
    period: Mapped[str] = mapped_column(String(7), default="")
    to_email: Mapped[str] = mapped_column(String(254))
    subject: Mapped[str] = mapped_column(String(300))
    body_text: Mapped[str] = mapped_column(Text)
    body_html: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(20), default="pendiente")  # enviado | no_configurado | fallido
    detail: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class PublishedCase(Base):
    """Expediente publicado: copia congelada y pública del expediente firmado de un área en un momento dado."""
    __tablename__ = "published_cases"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    slug: Mapped[str] = mapped_column(String(80), unique=True)
    org_id: Mapped[str] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    area_id: Mapped[str | None] = mapped_column(ForeignKey("areas.id", ondelete="SET NULL"), nullable=True, index=True)
    area_code: Mapped[str] = mapped_column(String(40))
    area_name: Mapped[str] = mapped_column(String(200))
    area_domain: Mapped[str] = mapped_column(String(40), default="")
    simulated: Mapped[bool] = mapped_column(Boolean, default=False)
    generated_at: Mapped[str] = mapped_column(String(40))
    entries: Mapped[int] = mapped_column(Integer)
    evidences: Mapped[int] = mapped_column(Integer, default=0)
    chain_head: Mapped[str] = mapped_column(String(64))
    zip_sha256: Mapped[str] = mapped_column(String(64))
    zip_bytes: Mapped[int] = mapped_column(Integer)
    storage_path: Mapped[str] = mapped_column(String(500))
    note: Mapped[str] = mapped_column(Text, default="")
    published_by: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    published_by_name: Mapped[str] = mapped_column(String(200), default="")
    published_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    withdrawn_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    withdrawn_reason: Mapped[str] = mapped_column(Text, default="")


EVENT_KINDS = ("deslizamiento", "inundacion", "creciente", "avenida_torrencial", "incendio_forestal", "sequia",
               "vendaval", "erosion", "erosion_costera", "sismo", "colapso_estructural", "otro")


class DisasterEvent(Base):
    """Algo que de verdad pasó en el área: lo reporta la comunidad o se trae de la UNGRD. Solo los confirmados
    se usan para calibrar umbrales y para el informe."""
    __tablename__ = "disaster_events"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    area_id: Mapped[str] = mapped_column(ForeignKey("areas.id", ondelete="CASCADE"), index=True)
    occurred_on: Mapped[date] = mapped_column(Date, index=True)
    kind: Mapped[str] = mapped_column(String(40))
    origin: Mapped[str] = mapped_column(String(20), default="comunidad")  # comunidad | ungrd
    status: Mapped[str] = mapped_column(String(20), default="propuesto")  # propuesto | confirmado | descartado
    description: Mapped[str] = mapped_column(Text, default="")
    people: Mapped[int] = mapped_column(Integer, default=0)
    families: Mapped[int] = mapped_column(Integer, default=0)
    deaths: Mapped[int] = mapped_column(Integer, default=0)
    houses_destroyed: Mapped[int] = mapped_column(Integer, default=0)
    houses_damaged: Mapped[int] = mapped_column(Integer, default=0)
    external_code: Mapped[str] = mapped_column(String(60), default="")
    details: Mapped[dict] = mapped_column(JSON, default=dict)
    created_by: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    reviewed_by: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    __table_args__ = (UniqueConstraint("area_id", "origin", "occurred_on", "kind", name="uq_event_area_origin_date_kind"),)


CONTACT_ROLES = ("cmgrd", "jac", "lider", "vecino", "institucion", "otro")
NOTICE_LEVELS = ("inmediata", "prioritaria", "programada")


class AreaContact(Base):
    """Persona que recibe los avisos del área (CMGRD, JAC, líderes, vecinos). Solo con su consentimiento, y con un
    enlace para dejar de recibirlos."""
    __tablename__ = "area_contacts"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    area_id: Mapped[str] = mapped_column(ForeignKey("areas.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(200))
    role: Mapped[str] = mapped_column(String(30), default="otro")
    email: Mapped[str] = mapped_column(String(254), default="")
    phone: Mapped[str] = mapped_column(String(30), default="")
    min_level: Mapped[str] = mapped_column(String(20), default="prioritaria")
    consent: Mapped[bool] = mapped_column(Boolean, default=False)
    consent_note: Mapped[str] = mapped_column(Text, default="")
    consent_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    token: Mapped[str] = mapped_column(String(64), unique=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_by: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    unsubscribed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class Notice(Base):
    """Aviso emitido para un área: el boletín de una página que se envía a sus contactos."""
    __tablename__ = "notices"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    area_id: Mapped[str] = mapped_column(ForeignKey("areas.id", ondelete="CASCADE"), index=True)
    level: Mapped[str] = mapped_column(String(20))
    title: Mapped[str] = mapped_column(String(300))
    bulletin: Mapped[dict] = mapped_column(JSON, default=dict)
    token: Mapped[str] = mapped_column(String(64), unique=True)
    trigger: Mapped[str] = mapped_column(String(20), default="automatico")  # automatico | manual
    emails_sent: Mapped[int] = mapped_column(Integer, default=0)
    emails_failed: Mapped[int] = mapped_column(Integer, default=0)
    created_by: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)
