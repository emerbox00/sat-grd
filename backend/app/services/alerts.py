"""Motor de alertas basado en reglas, con deduplicación y máquina de estados."""
from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import geo
from ..models import Alert, AlertEvent, AlertRule, AnalysisRun, Area, IndicatorResult, utcnow
from .indicators import catalog_index

OPERATORS = {
    "gt": (lambda v, t: v > t, ">"),
    "gte": (lambda v, t: v >= t, "≥"),
    "lt": (lambda v, t: v < t, "<"),
    "lte": (lambda v, t: v <= t, "≤"),
    "abs_gt": (lambda v, t: abs(v) > t, "|x| >"),
}

TRANSITIONS: dict[str, set[str]] = {
    "nueva": {"en_revision", "confirmada", "descartada"},
    "en_revision": {"confirmada", "descartada"},
    "confirmada": {"asignada", "en_intervencion", "resuelta", "en_revision"},
    "asignada": {"en_intervencion", "resuelta", "en_revision"},
    "en_intervencion": {"resuelta"},
    "descartada": {"en_revision"},
    "resuelta": {"en_revision"},
}
OPEN = {"nueva", "en_revision", "confirmada", "asignada", "en_intervencion"}
LEVEL_RANK = {"informativa": 1, "preventiva": 2, "alta": 3, "critica": 4}

DEFAULT_ACTION = (
    "Revisar la evidencia y programar una inspección o un estudio especializado. "
    "El sistema no dispone de datos suficientes para recomendar una reparación concreta."
)


class TransitionError(ValueError):
    pass


def new_code(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4().hex[:8].upper()}"


def _confidence(res: IndicatorResult) -> str:
    if res.status == "requiere_validacion":
        return "baja"
    if res.nature in ("estimacion", "prediccion"):
        return "media"
    return "alta" if res.uncertainty is not None else "media"


def evaluate_rules(db: Session, area: Area, run: AnalysisRun, user_name: str = "sistema") -> list[Alert]:
    """Evalúa las reglas activas del área contra los resultados de `run`.

    Deduplicación: una regla mantiene como máximo una alerta abierta. Si vuelve a
    cumplirse con la misma observación de entrada no se registra nada; con una
    observación nueva se añade un evento 'repeticion' y se actualiza el valor.
    """
    results = {r.indicator_code: r for r in run.results}
    rules = db.scalars(select(AlertRule).where(AlertRule.area_id == area.id, AlertRule.enabled.is_(True))).all()
    cat = catalog_index()
    touched: list[Alert] = []
    area_geom = geo.parse_geometry(area.geometry)
    for rule in rules:
        res = results.get(rule.indicator_code)
        if res is None or res.value is None or res.status == "datos_insuficientes":
            continue
        test, sym = OPERATORS[rule.operator]
        if not test(res.value, rule.threshold):
            continue
        inputs = ",".join(res.input_observation_ids or [])
        dedup = f"rule:{rule.id}"
        existing = db.scalars(
            select(Alert).where(Alert.dedup_key == dedup, Alert.status.in_(OPEN)).order_by(Alert.created_at.desc())
        ).first()
        ind = cat.get(rule.indicator_code, {})
        if existing:
            last_inputs = ",".join(existing.evidence_observation_ids or [])
            if last_inputs == inputs:
                continue
            prev = existing.observed_value
            existing.previous_value = prev
            existing.observed_value = res.value
            existing.indicator_result_id = res.id
            existing.evidence_observation_ids = res.input_observation_ids
            existing.occurrences += 1
            if LEVEL_RANK[rule.level] > LEVEL_RANK[existing.level]:
                existing.level = rule.level
            existing.events.append(
                AlertEvent(action="repeticion", user_name=user_name,
                           comment=f"Regla cumplida de nuevo: {res.value:.4g} {res.unit} (antes {prev:.4g})")
            )
            touched.append(existing)
            continue
        prior = db.scalars(
            select(Alert).where(Alert.dedup_key == dedup).order_by(Alert.created_at.desc())
        ).first()
        desc = (
            f"{ind.get('name', rule.indicator_code)}: valor {res.value:.4g} {res.unit} {sym} umbral {rule.threshold:g}. "
            f"Estado del cálculo: {res.status}. Método {res.method_version}."
        )
        if res.details.get("advertencia"):
            desc += f" Advertencia: {res.details['advertencia']}."
        alert = Alert(
            code=new_code("AL"), area_id=area.id, rule_id=rule.id, indicator_result_id=res.id,
            alert_type=rule.alert_type, level=rule.level, status="nueva",
            title=f"{rule.name} — {area.name}", description=desc, indicator_code=rule.indicator_code,
            observed_value=res.value, reference_value=res.reference_value,
            previous_value=prior.observed_value if prior else None, threshold=rule.threshold, unit=res.unit,
            location=geo.representative_point(area_geom), confidence=_confidence(res),
            recommended_action=rule.recommended_action or DEFAULT_ACTION, dedup_key=dedup,
            evidence_observation_ids=res.input_observation_ids, is_simulated=area.is_simulated,
        )
        alert.events.append(AlertEvent(action="creada", to_status="nueva", user_name=user_name,
                                       comment="Generada automáticamente por regla"))
        db.add(alert)
        touched.append(alert)
    db.flush()
    return touched


def change_status(alert: Alert, to: str, user_id: str | None, user_name: str, comment: str = "") -> None:
    if to not in TRANSITIONS.get(alert.status, set()):
        raise TransitionError(f"Transición no permitida: {alert.status} → {to}")
    if to in ("confirmada", "descartada") and not comment.strip():
        raise TransitionError("Confirmar o descartar exige un comentario que justifique la decisión")
    alert.events.append(AlertEvent(action="estado", from_status=alert.status, to_status=to,
                                   user_id=user_id, user_name=user_name, comment=comment))
    alert.status = to
    alert.updated_at = utcnow()


# ------------------------------------------------------------- priorización

PRIORITY_WEIGHTS = {
    "nivel": {"informativa": 10, "preventiva": 30, "alta": 60, "critica": 90},
    "confirmada": 15,
    "por_repeticion": 3,
    "max_repeticion": 15,
    "confianza": {"alta": 5, "media": 0, "baja": -10},
}


def priority(alert: Alert, w: dict = PRIORITY_WEIGHTS) -> dict:
    """Puntuación transparente para ordenar. No es una probabilidad de falla."""
    parts = [{"componente": "nivel de alerta", "valor": alert.level, "aporte": w["nivel"][alert.level]}]
    confirmed = alert.status in ("confirmada", "asignada", "en_intervencion")
    if confirmed:
        parts.append({"componente": "confirmada por usuario", "valor": True, "aporte": w["confirmada"]})
    rep = min((alert.occurrences - 1) * w["por_repeticion"], w["max_repeticion"])
    if rep:
        parts.append({"componente": "persistencia (repeticiones)", "valor": alert.occurrences, "aporte": rep})
    parts.append({"componente": "confianza de la detección", "valor": alert.confidence,
                  "aporte": w["confianza"].get(alert.confidence, 0)})
    score = sum(p["aporte"] for p in parts)
    override = alert.level == "critica" and confirmed
    if override:
        score = max(score, 1000)
    pending = []
    if alert.confidence == "baja":
        pending.append("Validación profesional de la medición de origen")
    if alert.status == "nueva":
        pending.append("Revisión humana de la alerta")
    return {
        "puntuacion": score,
        "regla_de_seguridad": "Crítica confirmada: prevalece sobre cualquier otra puntuación" if override else None,
        "componentes": parts,
        "informacion_faltante": pending,
        "nota": "Puntuación de ordenación configurable; no representa una probabilidad de falla.",
    }
