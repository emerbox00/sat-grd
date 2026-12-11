"""Eventos ocurridos y calibración de umbrales.

Los eventos que de verdad pasaron en el área (reportados por la comunidad o traídos de la UNGRD y confirmados por
una persona) se usan para medir qué tan bien habría avisado cada índice diario de SAT-GRD:

- aciertos: eventos en los que el índice ya estaba en o por encima del umbral el mismo día o en los 3 días antes;
- días de alerta por año: cuántos días el índice habría estado en o por encima del umbral (falsas alarmas
  posibles, porque no todo día de lluvia alta termina en un evento).

Con esa tabla se propone un umbral calibrado para el lugar, que solo se aplica si una persona lo confirma.
"""
from __future__ import annotations

import logging
from datetime import date, timedelta

import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import AlertRule, Area, DisasterEvent, User, utcnow
from .audit import audit

log = logging.getLogger("satgrd.calibracion")

LEAD_DAYS = 3
THRESHOLDS = (0.5, 0.75, 1.0, 1.25, 1.5, 2.0, 2.5, 3.0)
MIN_EVENTS = 3
MAX_ALERT_DAYS = 30

# Qué índice diario sirve para anticipar cada tipo de evento
INDEX_FOR = {
    "lluvia": ("deslizamiento", "inundacion", "creciente", "avenida_torrencial"),
    "caudal": ("inundacion", "creciente", "avenida_torrencial"),
    "seco": ("incendio_forestal", "sequia"),
}
RULE_INDICATOR = {"lluvia": ("GEO-LLUVIA-ACUM", "HID-LLUVIA-ACUM"), "caudal": ("HID-CAUDAL-PRONOSTICO",),
                  "seco": ("RIE-DIAS-SECOS",)}
INDEX_NAME = {"lluvia": "Lluvia acumulada frente a lo alto del lugar", "caudal": "Caudal frente a la crecida de 2 años",
              "seco": "Racha de días sin lluvia frente a la racha alta"}


# --------------------------------------------------------------------------- eventos

def import_ungrd(db: Session, area: Area, user: User | None, events: list[dict] | None = None) -> dict:
    """Trae las emergencias de la UNGRD del municipio como eventos propuestos (no confirmados)."""
    from . import official

    if events is None:
        place = official.resolve(db, area)
        if not place.get("en_colombia"):
            return {"nuevos": 0, "existentes": 0, "municipio": None, "motivo": "El área está fuera de Colombia."}
        events = official.ungrd_events(place)
    else:
        place = {}
    have = {(e.occurred_on, e.kind) for e in db.scalars(select(DisasterEvent).where(
        DisasterEvent.area_id == area.id, DisasterEvent.origin == "ungrd")).all()}
    new = 0
    for e in events:
        d = date.fromisoformat(e["fecha"])
        if (d, e["tipo"]) in have:
            continue
        have.add((d, e["tipo"]))
        db.add(DisasterEvent(area_id=area.id, occurred_on=d, kind=e["tipo"], origin="ungrd", status="propuesto",
                             description=e.get("descripcion", ""), people=e.get("personas", 0),
                             families=e.get("familias", 0), deaths=e.get("fallecidos", 0),
                             houses_destroyed=e.get("viviendas_destruidas", 0),
                             houses_damaged=e.get("viviendas_averiadas", 0), external_code=str(e.get("codigo") or ""),
                             details={"evento_ungrd": e.get("evento_ungrd")}, created_by=user.id if user else None))
        new += 1
    db.flush()
    if user and new:
        audit(db, user, "area", area.id, "eventos_ungrd_importados", area_id=area.id, nuevos=new)
    return {"nuevos": new, "existentes": len(events) - new,
            "municipio": f"{place.get('municipio', '').title()} ({place.get('departamento', '').title()})" if place else None}


# --------------------------------------------------------------------------- series diarias del índice

def index_series(db: Session, area: Area, which: str, start: date, end: date, fetch=None) -> dict[str, float]:
    """Índice diario reconstruido con el mismo cálculo que usa el sistema cada día."""
    from . import hazards

    get = fetch or hazards._get
    lat, lon = hazards.center(area)
    if which in ("lluvia", "seco"):
        ref = hazards.climate_reference(db, lat, lon)
        data = get(hazards.ARCHIVE, {"latitude": round(lat, 4), "longitude": round(lon, 4),
                                     "start_date": (start - timedelta(days=40)).isoformat(), "end_date": end.isoformat(),
                                     "daily": "precipitation_sum", "timezone": "auto"})
        dd = data.get("daily") or {}
        times, rain = dd.get("time") or [], dd.get("precipitation_sum") or []
        out = {}
        if which == "lluvia":
            for i, t in enumerate(times):
                vals = []
                for n in hazards.WINDOWS:
                    if i + 1 >= n:
                        w = rain[i - n + 1:i + 1]
                        vals.append(sum(v or 0.0 for v in w) / ref["lluvia"][str(n)])
                if vals and t >= start.isoformat():
                    out[t] = round(max(vals), 3)
        else:
            streak = 0
            for t, r in zip(times, rain):
                streak = streak + 1 if (r or 0.0) < 1.0 else 0
                if t >= start.isoformat():
                    out[t] = round(streak / ref["racha_seca_p95"], 3)
        return out
    fr = hazards.flow_reference(db, lat, lon)
    if not fr.get("aplica"):
        return {}
    data = get(hazards.FLOOD, {"latitude": round(lat, 4), "longitude": round(lon, 4), "daily": "river_discharge",
                               "start_date": start.isoformat(), "end_date": end.isoformat()})
    dd = data.get("daily") or {}
    return {t: round(v / fr["q2_m3s"], 3) for t, v in zip(dd.get("time") or [], dd.get("river_discharge") or [])
            if v is not None}


def evaluate(series: dict[str, float], events: list[date], thresholds=THRESHOLDS, current: float = 1.0) -> dict:
    days = sorted(series)
    if not days:
        return {"tabla": [], "eventos": len(events)}
    years = max(0.25, (date.fromisoformat(days[-1]) - date.fromisoformat(days[0])).days / 365.25)
    vals = np.array([series[d] for d in days])
    peak = []
    for e in events:
        w = [series.get((e - timedelta(days=k)).isoformat()) for k in range(LEAD_DAYS + 1)]
        w = [v for v in w if v is not None]
        peak.append(max(w) if w else None)
    usable = [p for p in peak if p is not None]
    rows = []
    for t in sorted(set(thresholds) | {current}):
        hits = sum(1 for p in usable if p >= t)
        rows.append({"umbral": t, "aciertos": hits, "eventos": len(usable),
                     "tasa_aciertos": round(hits / len(usable), 2) if usable else None,
                     "dias_alerta_anio": round(float((vals >= t).sum()) / years, 1), "actual": t == current})
    out = {"tabla": rows, "eventos": len(events), "eventos_con_dato": len(usable),
           "desde": days[0], "hasta": days[-1], "anios": round(years, 1),
           "valor_en_eventos": [{"fecha": e.isoformat(), "indice_max": p} for e, p in zip(events, peak)]}
    if len(usable) >= MIN_EVENTS:
        # Un umbral que avisa más de un mes al año deja de servir: la gente deja de hacerle caso.
        ok = [r for r in rows if r["dias_alerta_anio"] <= MAX_ALERT_DAYS and r["aciertos"] > 0]
        if not ok:
            out["razon"] = ("Ningún umbral anticipa estos eventos sin dar más de "
                            f"{MAX_ALERT_DAYS} días de alerta al año. Este índice no basta para avisarlos aquí: "
                            "conviene apoyarse en las señales de campo y en las alertas oficiales.")
        else:
            best = max(r["tasa_aciertos"] for r in ok)
            pick = min((r for r in ok if r["tasa_aciertos"] >= 0.8 * best), key=lambda r: (r["dias_alerta_anio"], -r["umbral"]))
            out["propuesto"] = pick["umbral"]
            out["razon"] = (f"Con {pick['umbral']:g} se habrían anticipado {pick['aciertos']} de {pick['eventos']} eventos "
                            f"con unos {pick['dias_alerta_anio']:g} días de alerta al año. Entre los umbrales que no pasan de "
                            f"{MAX_ALERT_DAYS} días de alerta al año, es el que menos alerta acertando al menos el 80 % de "
                            "lo que acierta el mejor.")
            if best < 0.5:
                out["razon"] += (" Aun así acierta menos de la mitad: buena parte de estos eventos no se ve venir con este "
                                 "índice.")
    else:
        out["razon"] = (f"Hacen falta al menos {MIN_EVENTS} eventos confirmados con dato para proponer un umbral; hay "
                        f"{len(usable)}.")
    return out


def calibrate(db: Session, area: Area, fetch=None, today: date | None = None) -> dict:
    """Desempeño de cada índice frente a los eventos confirmados del área."""
    today = today or utcnow().date()
    evs = db.scalars(select(DisasterEvent).where(DisasterEvent.area_id == area.id, DisasterEvent.status == "confirmado")
                     .order_by(DisasterEvent.occurred_on)).all()
    rules = {r.indicator_code: r for r in db.scalars(select(AlertRule).where(
        AlertRule.area_id == area.id, AlertRule.enabled.is_(True))).all()}
    out = {"calculado": today.isoformat(), "eventos_confirmados": len(evs), "indices": []}
    for which, kinds in INDEX_FOR.items():
        mine = [e.occurred_on for e in evs if e.kind in kinds]
        if not mine:
            continue
        code = next((c for c in RULE_INDICATOR[which] if c in (area.indicators or [])), RULE_INDICATOR[which][0])
        current = rules[code].threshold if code in rules else 1.0
        start = min(mine) - timedelta(days=365)
        end = min(today - timedelta(days=6), max(max(mine), today - timedelta(days=6)))
        try:
            series = index_series(db, area, which, start, end, fetch)
        except Exception as exc:  # noqa: BLE001 - un índice sin datos no detiene a los demás
            log.warning("Calibración %s de %s: %s", which, area.code, exc)
            out["indices"].append({"indice": which, "nombre": INDEX_NAME[which], "error": str(exc)[:200]})
            continue
        if not series:
            out["indices"].append({"indice": which, "nombre": INDEX_NAME[which],
                                   "error": "Este índice no aplica al área (por ejemplo, no hay río modelado cerca)."})
            continue
        ev = evaluate(series, mine, current=current)
        out["indices"].append({"indice": which, "nombre": INDEX_NAME[which], "indicador": code,
                               "tipos_evento": list(kinds), "umbral_actual": current,
                               "regla_actual": rules[code].id if code in rules else None, **ev})
    return out


def apply_threshold(db: Session, area: Area, user: User, code: str, threshold: float, reason: str) -> AlertRule:
    """Deja el umbral calibrado como regla de alerta del área. Solo se llama con confirmación de una persona."""
    from .indicators import catalog_index

    cat = catalog_index()[code]
    rule = db.scalars(select(AlertRule).where(AlertRule.area_id == area.id, AlertRule.indicator_code == code,
                                              AlertRule.enabled.is_(True))).first()
    before = rule.threshold if rule else None
    if rule is None:
        sr = cat.get("suggested_rule") or {"operator": "gte", "level": "alta", "alert_type": "riesgo_elevado"}
        rule = AlertRule(area_id=area.id, name=f"{cat['name']} (umbral calibrado)", indicator_code=code,
                         operator="gte", threshold=threshold, level=sr.get("level", "alta"),
                         alert_type=sr.get("alert_type", "riesgo_elevado"), created_by=user.id)
        db.add(rule)
    else:
        rule.threshold = threshold
        rule.name = f"{cat['name']} (umbral calibrado)"
    rule.recommended_action = reason[:2000]
    db.flush()
    audit(db, user, "regla", rule.id, "umbral_calibrado", area_id=area.id, indicador=code, antes=before,
          despues=threshold, motivo=reason[:500])
    return rule
