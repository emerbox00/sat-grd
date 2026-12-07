"""Inspección de campo pedida desde una alerta: el ciclo satélite → comunidad → decisión.

1. Una alerta (casi siempre de un análisis de satélite) pide una visita: punto, radio e instrucciones.
2. Quien tiene el rol de capturador la ve en CAPTURAR, va al sitio y toma fotos asociadas a la inspección. Cada foto
   es una captura normal (hash en el teléfono, cadena, marcas de integridad) con la referencia de la inspección.
3. Un observador revisa las fotos y cierra la inspección: confirma, descarta o la declara no concluyente. Confirmar o
   descartar exige al menos una foto y un comentario, y cambia el estado de la alerta.
La solicitud y el cierre quedan en el registro encadenado del área.
"""
from __future__ import annotations

import math
import uuid
from datetime import datetime

from sqlalchemy.orm import Session

from ..models import Alert, AlertEvent, Inspection, Observation, User, utcnow
from . import ledger
from .alerts import TRANSITIONS, change_status


class InspectionError(ValueError):
    pass


OUTCOME_LABEL = {"confirma": "confirma la alerta", "descarta": "descarta la alerta",
                 "no_concluyente": "no es concluyente"}


def new_code() -> str:
    return f"IN-{uuid.uuid4().hex[:8].upper()}"


def meters(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371008.8
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def _point(alert: Alert) -> tuple[float, float]:
    loc = alert.location or {}
    if loc.get("type") == "Point":
        lon, lat = loc["coordinates"][:2]
        return float(lat), float(lon)
    from .. import geo
    p = geo.representative_point(geo.parse_geometry(alert.area.geometry))
    lon, lat = p["coordinates"][:2]
    return float(lat), float(lon)


def payload(i: Inspection) -> dict:
    return {"inspeccion_id": i.id, "codigo": i.code, "alerta": i.alert.code if i.alert else None,
            "punto": {"lat": round(i.lat, 7), "lon": round(i.lon, 7)}, "radio_m": i.radius_m,
            "instrucciones": i.instructions, "fecha_limite": ledger.iso(i.due_date), "simulada": i.is_simulated}


def create(db: Session, alert: Alert, user: User, instructions: str, radius_m: float = 100,
           assignee: User | None = None, due_date: datetime | None = None, lat: float | None = None,
           lon: float | None = None) -> Inspection:
    if alert.status in ("resuelta", "descartada"):
        raise InspectionError("La alerta está cerrada; reábrala antes de pedir una inspección")
    if (lat is None) != (lon is None):
        raise InspectionError("Indique latitud y longitud juntas")
    if lat is None:
        lat, lon = _point(alert)
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        raise InspectionError("Coordenadas fuera de rango")
    i = Inspection(code=new_code(), area_id=alert.area_id, alert_id=alert.id, status="pendiente",
                   instructions=instructions.strip(), lat=lat, lon=lon, radius_m=radius_m,
                   assignee_id=assignee.id if assignee else None, due_date=due_date, observation_ids=[],
                   photo_checks=[], is_simulated=alert.is_simulated, created_by=user.id)
    db.add(i)
    db.flush()
    db.refresh(i, ["alert"])
    who = f" a {assignee.name}" if assignee else " (sin asignar: la ve cualquier capturador)"
    alert.events.append(AlertEvent(action="inspeccion_solicitada", user_id=user.id, user_name=user.name,
                                   comment=f"Inspección {i.code} pedida{who}. Radio {radius_m:g} m."))
    if alert.status == "nueva":
        change_status(alert, "en_revision", user.id, user.name, f"Se pidió verificar en campo ({i.code})")
    ledger.append(db, i.area_id, "inspeccion_solicitada", {"inspeccion": payload(i)})
    return i


def attach(db: Session, i: Inspection, obs: Observation, user: User) -> dict:
    """Asocia una foto de campo a la inspección y mide su distancia al punto pedido (no bloquea si está lejos)."""
    if i.status not in ("pendiente", "con_fotos"):
        raise InspectionError(f"La inspección {i.code} ya está cerrada")
    if obs.area_id != i.area_id:
        raise InspectionError("La foto es de otra área")
    check = {"observacion_id": obs.id, "distancia_m": None, "dentro": None}
    g = obs.geometry or {}
    if g.get("type") == "Point":
        lon, lat = g["coordinates"][:2]
        d = meters(i.lat, i.lon, lat, lon)
        check.update(distancia_m=round(d, 1), dentro=d <= i.radius_m + (obs.gps_accuracy_m or 0))
    i.observation_ids = [*i.observation_ids, obs.id]
    i.photo_checks = [*i.photo_checks, check]
    if i.status == "pendiente":
        i.status = "con_fotos"
    if i.alert:
        far = "" if check["dentro"] is not False else f" · a {check['distancia_m']:.0f} m del punto, fuera del radio"
        i.alert.events.append(AlertEvent(action="foto_de_inspeccion", user_id=user.id, user_name=user.name,
                                         comment=f"Foto de campo para {i.code}{far}"))
    return check


def resolve(db: Session, i: Inspection, user: User, outcome: str, comment: str) -> Inspection:
    if i.status not in ("pendiente", "con_fotos"):
        raise InspectionError(f"La inspección {i.code} ya está cerrada")
    if outcome not in OUTCOME_LABEL:
        raise InspectionError("Resultado no válido: confirma, descarta o no_concluyente")
    if not comment.strip():
        raise InspectionError("Explique en un comentario qué se vio en campo")
    if outcome != "no_concluyente" and not i.observation_ids:
        raise InspectionError("Para confirmar o descartar hace falta al menos una foto de campo de la inspección")
    i.status, i.outcome, i.outcome_comment = "resuelta", outcome, comment.strip()
    i.closed_by, i.closed_at = user.id, utcnow()
    alert = i.alert
    if alert is not None:
        target = {"confirma": "confirmada", "descarta": "descartada"}.get(outcome)
        text = f"Inspección {i.code}: {OUTCOME_LABEL[outcome]}. {comment.strip()}"
        if target and target in TRANSITIONS.get(alert.status, set()):
            change_status(alert, target, user.id, user.name, text)
        else:
            alert.events.append(AlertEvent(action="inspeccion_resuelta", user_id=user.id, user_name=user.name,
                                           comment=text))
    ledger.append(db, i.area_id, "inspeccion_resuelta", {"inspeccion": {
        **payload(i), "resultado": outcome, "comentario": i.outcome_comment, "fotos": list(i.photo_checks),
        "cerrada_en": ledger.iso(i.closed_at)}})
    return i


def cancel(db: Session, i: Inspection, user: User, reason: str) -> Inspection:
    if i.status not in ("pendiente", "con_fotos"):
        raise InspectionError(f"La inspección {i.code} ya está cerrada")
    if not reason.strip():
        raise InspectionError("Indique por qué se cancela")
    i.status, i.outcome_comment, i.closed_by, i.closed_at = "cancelada", reason.strip(), user.id, utcnow()
    if i.alert:
        i.alert.events.append(AlertEvent(action="inspeccion_cancelada", user_id=user.id, user_name=user.name,
                                         comment=f"{i.code}: {reason.strip()}"))
    ledger.append(db, i.area_id, "inspeccion_cancelada", {"inspeccion": {**payload(i), "motivo": reason.strip(),
                                                                         "cerrada_en": ledger.iso(i.closed_at)}})
    return i
