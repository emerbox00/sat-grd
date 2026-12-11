"""Motor de indicadores.

Cada indicador del catálogo declara un `algorithm`. Este módulo registra las
funciones que implementan cada algoritmo. Añadir un indicador nuevo con un
algoritmo existente solo requiere editar el catálogo JSON.

Toda función devuelve un `Result` con estado explícito: `ok`,
`datos_insuficientes` o `requiere_validacion`. Ninguna rellena huecos de datos.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from functools import lru_cache
from pathlib import Path
from typing import Callable

import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import geo
from ..config import settings
from ..models import AnalysisRun, Area, IndicatorResult, Observation, utcnow

ENGINE_VERSION = "1.0.0"
CATALOG_PATH = Path(__file__).resolve().parent.parent / "catalog" / "indicators.json"
DAYS_PER_YEAR = 365.25


@lru_cache(maxsize=1)
def load_catalog() -> dict:
    data = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
    codes = [i["code"] for i in data["indicators"]]
    if len(codes) != len(set(codes)):
        raise RuntimeError("Códigos de indicador duplicados en el catálogo")
    return data


def catalog_index() -> dict[str, dict]:
    return {i["code"]: i for i in load_catalog()["indicators"]}


@dataclass
class Result:
    status: str
    value: float | None = None
    unit: str = ""
    uncertainty: float | None = None
    reference_value: float | None = None
    measured_at: datetime | None = None
    inputs: list[str] = field(default_factory=list)
    nature: str = "medicion_calculada"
    details: dict = field(default_factory=dict)


def insufficient(reason: str, **details) -> Result:
    return Result(status="datos_insuficientes", details={"motivo": reason, **details})


def is_valid(o: Observation) -> tuple[bool, str]:
    if o.superseded:
        return False, "reemplazada por una versión posterior"
    if o.quality == "no_valida":
        return False, "calidad marcada como no válida"
    if o.cloud_cover_pct is not None and o.cloud_cover_pct > settings.max_cloud_cover_pct:
        return False, f"nubosidad {o.cloud_cover_pct:.0f}% > máximo {settings.max_cloud_cover_pct:.0f}%"
    return True, ""


class Ctx:
    """Datos de un área preparados una sola vez por ejecución."""

    def __init__(self, db: Session, area: Area, now: datetime):
        self.area = area
        self.now = now
        rows = db.scalars(
            select(Observation).where(Observation.area_id == area.id).order_by(Observation.acquisition_date)
        ).all()
        self.current = [o for o in rows if not o.superseded]
        self.valid: list[Observation] = []
        self.excluded: list[dict] = []
        for o in self.current:
            ok, why = is_valid(o)
            if ok:
                self.valid.append(o)
            else:
                self.excluded.append({"id": o.id, "motivo": why})
        self.area_geom = geo.parse_geometry(area.geometry)

    def series(self, variable: str, numeric: bool = True) -> list[Observation]:
        out = [o for o in self.valid if o.variable == variable]
        if numeric:
            out = [o for o in out if o.value is not None]
        else:
            out = [o for o in out if o.geometry is not None]
        return out

    def baseline(self, variable: str, series: list[Observation]) -> tuple[Observation | None, str]:
        oid = (self.area.baseline or {}).get(variable)
        if oid:
            for o in series:
                if o.id == oid:
                    return o, "línea base fijada por el usuario"
            return None, "la observación fijada como línea base ya no es válida"
        return (series[0], "primera observación válida (línea base no fijada)") if series else (None, "")


def _years(a: datetime, b: datetime) -> float:
    return (b - a).total_seconds() / 86400 / DAYS_PER_YEAR


def _quad(u1: float | None, u2: float | None) -> float | None:
    if u1 is None or u2 is None:
        return None
    return float((u1**2 + u2**2) ** 0.5)


# ---------------------------------------------------------------- algoritmos


def alg_area_geometry(ctx: Ctx, ind: dict) -> Result:
    m = geo.geodesic_metrics(ctx.area_geom)
    if m["area_m2"] <= 0:
        return insufficient("La geometría del área no es poligonal")
    return Result("ok", m["area_m2"] / 10_000, "ha", details={"metodo": m["method"], "area_m2": m["area_m2"]})


def alg_length_geometry(ctx: Ctx, ind: dict) -> Result:
    m = geo.geodesic_metrics(ctx.area_geom)
    val = m["length_m"] or m["perimeter_m"]
    if val <= 0:
        return insufficient("Un punto no tiene longitud ni perímetro")
    kind = "longitud" if m["length_m"] else "perímetro"
    return Result("ok", val, "m", details={"metodo": m["method"], "magnitud": kind})


def alg_days_since_last(ctx: Ctx, ind: dict) -> Result:
    if not ctx.valid:
        return insufficient("No hay observaciones válidas", excluidas=ctx.excluded)
    last = max(ctx.valid, key=lambda o: o.acquisition_date)
    days = (ctx.now - last.acquisition_date).total_seconds() / 86400
    return Result("ok", round(days, 2), "días", measured_at=last.acquisition_date, inputs=[last.id], nature="medicion_calculada")


def alg_quality_ratio(ctx: Ctx, ind: dict) -> Result:
    if not ctx.current:
        return insufficient("No hay observaciones registradas")
    pct = 100 * len(ctx.valid) / len(ctx.current)
    return Result("ok", round(pct, 2), "%", details={"validas": len(ctx.valid), "vigentes": len(ctx.current), "excluidas": ctx.excluded})


def alg_days_since_inspection(ctx: Ctx, ind: dict) -> Result:
    insp = [o for o in ctx.valid if o.kind == "inspeccion" and o.nature == "validado"]
    if not insp:
        return insufficient("No hay inspecciones validadas registradas")
    last = max(insp, key=lambda o: o.acquisition_date)
    days = (ctx.now - last.acquisition_date).total_seconds() / 86400
    return Result("ok", round(days, 2), "días", measured_at=last.acquisition_date, inputs=[last.id])


def alg_last_value(ctx: Ctx, ind: dict) -> Result:
    s = ctx.series(ind["variable"])
    need = ind.get("params", {}).get("require_nature")
    if need:
        s = [o for o in s if o.nature == need]
    if not s:
        return insufficient(f"No hay mediciones válidas de '{ind['variable']}'" + (f" con naturaleza '{need}'" if need else ""))
    o = s[-1]
    return Result("ok", o.value, o.unit or ind["unit"], o.uncertainty, measured_at=o.acquisition_date, inputs=[o.id], nature=o.nature)


def alg_delta_baseline(ctx: Ctx, ind: dict) -> Result:
    s = ctx.series(ind["variable"])
    base, rule = ctx.baseline(ind["variable"], s)
    if base is None:
        return insufficient(rule or f"No hay mediciones de '{ind['variable']}'")
    later = [o for o in s if o.acquisition_date > base.acquisition_date]
    if not later:
        return insufficient("No hay mediciones posteriores a la línea base", linea_base=base.id)
    last = later[-1]
    delta = last.value - base.value
    r = Result(
        "ok", delta, last.unit or ind["unit"], _quad(last.uncertainty, base.uncertainty),
        reference_value=base.value, measured_at=last.acquisition_date, inputs=[base.id, last.id],
        details={"regla_linea_base": rule, "fecha_base": base.acquisition_date.isoformat(), "valor_ultimo": last.value},
    )
    win = ind.get("params", {}).get("season_window_days")
    if win:
        d1, d2 = base.acquisition_date.timetuple().tm_yday, last.acquisition_date.timetuple().tm_yday
        gap = min(abs(d1 - d2), 366 - abs(d1 - d2))
        if gap > win:
            r.status = "requiere_validacion"
            r.details["advertencia"] = (
                f"Las fechas difieren {gap} días en el calendario anual (> {win}); "
                "el cambio puede ser estacional"
            )
    return r


def _fit(series: list[Observation], degree: int) -> tuple[np.ndarray, np.ndarray | None, float]:
    t0 = series[0].acquisition_date
    t = np.array([_years(t0, o.acquisition_date) for o in series])
    y = np.array([o.value for o in series], dtype=float)
    X = np.vander(t, degree + 1, increasing=True)
    beta, *_ = np.linalg.lstsq(X, y, rcond=None)
    dof = len(y) - (degree + 1)
    cov = None
    if dof > 0:
        resid = y - X @ beta
        s2 = float(resid @ resid) / dof
        cov = s2 * np.linalg.inv(X.T @ X)
    span_days = (series[-1].acquisition_date - t0).total_seconds() / 86400
    return beta, cov, span_days


def _series_req(ctx: Ctx, ind: dict) -> tuple[list[Observation], Result | None]:
    s = ctx.series(ind["variable"])
    p = ind.get("params", {})
    n_min, span_min = p.get("min_obs", 2), p.get("min_span_days", 0)
    if len(s) < n_min:
        return s, insufficient(f"Se requieren ≥ {n_min} mediciones; hay {len(s)}")
    span = (s[-1].acquisition_date - s[0].acquisition_date).days
    if span < span_min:
        return s, insufficient(f"La serie cubre {span} días; se requieren ≥ {span_min}")
    return s, None


def alg_linear_rate(ctx: Ctx, ind: dict) -> Result:
    s, err = _series_req(ctx, ind)
    if err:
        return err
    beta, cov, span = _fit(s, 1)
    se = float(np.sqrt(cov[1, 1])) if cov is not None else None
    return Result(
        "ok", float(beta[1]), ind["unit"], se, measured_at=s[-1].acquisition_date, inputs=[o.id for o in s],
        nature="estimacion", details={"n": len(s), "dias_serie": round(span, 1), "intercepto": float(beta[0])},
    )


def alg_quadratic_accel(ctx: Ctx, ind: dict) -> Result:
    s, err = _series_req(ctx, ind)
    if err:
        return err
    beta, cov, span = _fit(s, 2)
    se = float(2 * np.sqrt(cov[2, 2])) if cov is not None else None
    r = Result(
        "requiere_validacion", float(2 * beta[2]), ind["unit"], se, measured_at=s[-1].acquisition_date,
        inputs=[o.id for o in s], nature="estimacion",
        details={"n": len(s), "dias_serie": round(span, 1), "advertencia": "La aceleración requiere revisión profesional"},
    )
    return r


def _geom_series(ctx: Ctx, variable: str) -> list[Observation]:
    return ctx.series(variable, numeric=False)


def alg_line_displacement(ctx: Ctx, ind: dict) -> Result:
    s = _geom_series(ctx, ind["variable"])
    base, rule = ctx.baseline(ind["variable"], s)
    if base is None:
        return insufficient(rule or "No hay líneas registradas")
    later = [o for o in s if o.acquisition_date > base.acquisition_date]
    if not later:
        return insufficient("No hay líneas posteriores a la línea base")
    last = later[-1]
    d = geo.line_displacement(geo.parse_geometry(base.geometry), geo.parse_geometry(last.geometry), ctx.area.metric_crs)
    u = _quad(base.spatial_resolution_m, last.spatial_resolution_m)
    return Result(
        "requiere_validacion", d["mean_m"], "m", u, measured_at=last.acquisition_date, inputs=[base.id, last.id],
        details={**d, "crs_metrico": ctx.area.metric_crs, "regla_linea_base": rule,
                 "advertencia": "Sin corrección de marea ni estacionalidad; sin signo erosión/acreción"},
    )


def alg_line_rate(ctx: Ctx, ind: dict) -> Result:
    r = alg_line_displacement(ctx, ind | {"variable": ind["variable"]})
    if r.status == "datos_insuficientes":
        return r
    s = _geom_series(ctx, ind["variable"])
    base = next(o for o in s if o.id == r.inputs[0])
    last = next(o for o in s if o.id == r.inputs[1])
    days = (last.acquisition_date - base.acquisition_date).days
    need = ind.get("params", {}).get("min_span_days", 0)
    if days < need:
        return insufficient(f"Separación de {days} días; se requieren ≥ {need}")
    yrs = days / DAYS_PER_YEAR
    r.value = r.value / yrs
    r.uncertainty = r.uncertainty / yrs if r.uncertainty is not None else None
    r.unit = "m/año"
    r.nature = "estimacion"
    r.details["anios"] = round(yrs, 3)
    return r


def _poly_area_ha(ctx: Ctx, o: Observation, clip: bool) -> tuple[float, float | None]:
    g = geo.parse_geometry(o.geometry)
    if g.geom_type not in ("Polygon", "MultiPolygon"):
        raise geo.GeometryError("La observación no es poligonal")
    if clip and ctx.area_geom.geom_type in ("Polygon", "MultiPolygon"):
        g = g.intersection(ctx.area_geom)
    m = geo.geodesic_metrics(g) if not g.is_empty else {"area_m2": 0.0, "perimeter_m": 0.0}
    u = (m["perimeter_m"] * o.spatial_resolution_m / 10_000) if o.spatial_resolution_m else None
    return m["area_m2"] / 10_000, u


def alg_polygon_area(ctx: Ctx, ind: dict) -> Result:
    s = _geom_series(ctx, ind["variable"])
    if not s:
        return insufficient(f"No hay polígonos '{ind['variable']}'")
    o = s[-1]
    clip = ind.get("params", {}).get("clip_to_area", True)
    a, u = _poly_area_ha(ctx, o, clip)
    return Result("ok", a, "ha", u, measured_at=o.acquisition_date, inputs=[o.id], details={"recortado_al_area": clip})


def alg_polygon_area_delta(ctx: Ctx, ind: dict) -> Result:
    s = _geom_series(ctx, ind["variable"])
    p = ind.get("params", {})
    clip = p.get("clip_to_area", True)
    if p.get("reference") == "baseline":
        ref, rule = ctx.baseline(ind["variable"], s)
        if ref is None:
            return insufficient(rule or "No hay polígonos")
        later = [o for o in s if o.acquisition_date > ref.acquisition_date]
        if not later:
            return insufficient("No hay polígonos posteriores a la línea base")
        last = later[-1]
    else:
        if len(s) < 2:
            return insufficient(f"Se requieren 2 polígonos; hay {len(s)}")
        ref, last, rule = s[-2], s[-1], "observación anterior"
    a1, u1 = _poly_area_ha(ctx, last, clip)
    a0, u0 = _poly_area_ha(ctx, ref, clip)
    return Result(
        "ok", a1 - a0, "ha", _quad(u1, u0), reference_value=a0, measured_at=last.acquisition_date,
        inputs=[ref.id, last.id], details={"referencia": rule, "area_ultima_ha": a1, "area_referencia_ha": a0},
    )


def alg_seasonal_anomaly(ctx: Ctx, ind: dict) -> Result:
    """z robusto del último mes frente a la misma época de otros años (ver services/seasonal.py)."""
    from . import seasonal

    s = ctx.series(ind["variable"])
    rows = seasonal.evaluate(ind["variable"], [(o.acquisition_date, o.value, o.id) for o in s])
    if not rows:
        return insufficient("Sin mediciones de esta variable")
    last = rows[-1]
    if last["z"] is None:
        return insufficient(
            f"El último mes ({last['mes']}) no tiene referencia estacional: hacen falta al menos {seasonal.MIN_REF} "
            f"valores de otros {seasonal.MIN_YEARS} años o más en la misma época; hay {last['n_ref']}",
            mes=last["mes"], valor=last["valor"])
    return Result(
        "ok", last["z"], "z", None, reference_value=last["mediana"], measured_at=last["fecha"],
        inputs=list(dict.fromkeys(last["ids"] + last["ref_ids"])),
        details={"mes": last["mes"], "valor": last["valor"], "mediana_referencia": last["mediana"],
                 "escala": last["escala"], "min_referencia": last["min_ref"], "max_referencia": last["max_ref"],
                 "anios_referencia": last["anios_ref"], "n_referencia": last["n_ref"], "clase": last["clase"],
                 "direccion": last["direccion"], "metodo": seasonal.METHOD},
    )


# ---------------------------------------------------------------- datos diarios y señales (todos los dominios)

SIGNAL_VARS = ("senales_campo", "senales_deslizamiento")


def _latest_any(ctx: Ctx, variable: str) -> Observation | None:
    """La observación más reciente de la variable, tenga valor o no (un «no aplica» se guarda sin valor)."""
    s = [o for o in ctx.valid if o.variable == variable]
    return s[-1] if s else None


def _slope_obs(ctx: Ctx) -> Observation | None:
    s = ctx.series("pendiente_grados")
    return s[-1] if s else None


def _signal_obs(ctx: Ctx, days: int, group: str | None = None) -> list[tuple[Observation, list[str]]]:
    from .hazards import SIGNAL_GROUP_OF

    since = ctx.now - timedelta(days=days)
    out = []
    for o in ctx.valid:
        if o.variable not in SIGNAL_VARS or o.acquisition_date < since:
            continue
        codes = [c for c in (o.details or {}).get("senales", [])
                 if group is None or SIGNAL_GROUP_OF.get(c, "deslizamiento") == group]
        if codes:
            out.append((o, codes))
    return out


def alg_slope(ctx: Ctx, ind: dict) -> Result:
    o = _slope_obs(ctx)
    if o is None:
        return insufficient("La pendiente se calcula con el modelo de elevación poco después de guardar el área; "
                            "todavía no hay dato.")
    d = {k: v for k, v in (o.details or {}).items() if k != "malla"}
    d["resumen"] = (f"Pendiente media {o.value:g}°, máxima {d.get('max_grados')}°. "
                    + ("El terreno tiene ladera suficiente para que la lluvia pueda desestabilizarlo."
                       if d.get("aplica", True) else
                       f"Terreno casi plano (máxima por debajo de {d.get('umbral_plano_grados', 10):g}°): "
                       "la lluvia sola no se usa para avisar de deslizamientos aquí."))
    return Result("ok", o.value, "°", measured_at=o.acquisition_date, inputs=[o.id], details=d)


def _daily_result(ctx: Ctx, ind: dict, o: Observation | None, wait: str) -> Result:
    if o is None:
        return insufficient(wait)
    d = dict(o.details or {})
    if d.get("aplica") is False:
        return Result("no_aplica", details={"motivo": o.method, **{k: v for k, v in d.items() if k != "aplica"}},
                      inputs=[o.id], measured_at=o.acquisition_date)
    if o.value is None:
        return insufficient(o.method or wait)
    d["resumen"] = o.method
    age = (ctx.now - o.acquisition_date).days
    if age > int(ind.get("params", {}).get("max_age_days", 3)):
        d["aviso"] = f"El último dato tiene {age} días."
    return Result("ok", o.value, ind["unit"], measured_at=o.acquisition_date, inputs=[o.id], nature=o.nature, details=d)


def alg_daily_obs(ctx: Ctx, ind: dict) -> Result:
    """Último dato diario de una fuente externa (lluvia, caudal, oleaje, focos, balance…)."""
    return _daily_result(ctx, ind, _latest_any(ctx, ind["variable"]), ind.get("params", {}).get(
        "espera", "Este dato se consulta una vez al día; todavía no hay dato para esta área."))


def alg_rain_index(ctx: Ctx, ind: dict) -> Result:
    """Lluvia para deslizamientos: en terreno casi plano y sin señales de campo de deslizamiento, no aplica."""
    slope = _slope_obs(ctx)
    flat = slope is not None and not (slope.details or {}).get("aplica", True)
    signals = _signal_obs(ctx, 90, "deslizamiento")
    if flat and not signals:
        return Result("no_aplica", details={
            "motivo": "El modelo de elevación muestra un terreno casi plano. Si en el sitio hay un talud o una ladera "
                      "que el modelo de 90 m no alcanza a ver, marque una señal en CAPTURAR y el indicador se activa.",
            "pendiente_max_grados": (slope.details or {}).get("max_grados")})
    r = _daily_result(ctx, ind, _latest_any(ctx, "lluvia_indice"),
                      "La lluvia se consulta una vez al día; todavía no hay dato para esta área.")
    if flat and r.status == "ok":
        r.details["nota"] = "Terreno casi plano según el modelo, pero hay señales de campo recientes: se sigue la lluvia."
    return r


def alg_exposure(ctx: Ctx, ind: dict) -> Result:
    """Un dato de la exposición: edificaciones, servicios, vías, ronda o ladera (OpenStreetMap) y población (WorldPop)."""
    var = ind["params"].get("variable", "exposicion")
    o = _latest_any(ctx, var)
    if o is None:
        return insufficient("La exposición se consulta en OpenStreetMap poco después de guardar el área y una vez al mes."
                            if var == "exposicion" else
                            "La población se consulta en WorldPop poco después de guardar el área.")
    d = dict(o.details or {})
    if d.get("aplica") is False:
        return Result("no_aplica", details={"motivo": o.method}, inputs=[o.id], measured_at=o.acquisition_date)
    d.pop("puntos_edificaciones", None)
    d.pop("franja_ronda", None)
    campo = ind["params"]["campo"]
    v = d.get(campo)
    if v is None:
        motivo = ("No hay cauces ni costa mapeados cerca del área para trazar la ronda." if campo == "poblacion_ronda" else
                  "El área es demasiado grande para contar edificaciones una por una." if not d.get("detalle") else
                  "Hace falta la pendiente del terreno para cruzarla con las edificaciones." if campo == "edificaciones_ladera"
                  else "OpenStreetMap no dio este dato para el área.")
        return insufficient(motivo)
    d["resumen"] = o.method
    return Result("ok", float(v), ind["unit"], measured_at=o.acquisition_date, inputs=[o.id],
                  nature=o.nature or "observacion_original", details=d)


def alg_field_signals(ctx: Ctx, ind: dict) -> Result:
    from .hazards import SIGNAL_GROUPS

    p = ind.get("params", {})
    days, group = int(p.get("days", 30)), p.get("grupo", "deslizamiento")
    recent = _signal_obs(ctx, days, group)
    photos = ctx.series("foto_campo", numeric=False)
    if not recent and not photos:
        return insufficient("Todavía no hay fotos de campo en esta área. Al fotografiarla, CAPTURAR pregunta por las "
                            "señales de este dominio.")
    names = SIGNAL_GROUPS.get(group, {})
    seen: dict[str, dict] = {}
    for o, codes in recent:
        for c in codes:
            x = seen.setdefault(c, {"senal": c, "nombre": names.get(c, c), "veces": 0, "ultima": None})
            x["veces"] += 1
            x["ultima"] = o.acquisition_date.isoformat()
    lista = list(seen.values())
    resumen = (f"Sin señales marcadas en los últimos {days} días." if not lista else
               f"Señales en los últimos {days} días: " + "; ".join(f"{x['nombre']} ({x['veces']})" for x in lista) + ".")
    return Result("ok", float(len(lista)), "señales", measured_at=recent[-1][0].acquisition_date if recent else ctx.now,
                  inputs=[o.id for o, _ in recent], nature="observacion_original",
                  details={"senales": lista, "grupo": group, "ventana_dias": days, "resumen": resumen})

ALGORITHMS: dict[str, Callable[[Ctx, dict], Result]] = {
    "area_geometry": alg_area_geometry,
    "length_geometry": alg_length_geometry,
    "days_since_last": alg_days_since_last,
    "quality_ratio": alg_quality_ratio,
    "days_since_inspection": alg_days_since_inspection,
    "last_value": alg_last_value,
    "delta_baseline": alg_delta_baseline,
    "linear_rate": alg_linear_rate,
    "quadratic_accel": alg_quadratic_accel,
    "line_displacement": alg_line_displacement,
    "line_rate": alg_line_rate,
    "polygon_area": alg_polygon_area,
    "polygon_area_delta": alg_polygon_area_delta,
    "seasonal_anomaly": alg_seasonal_anomaly,
    "slope": alg_slope,
    "rain_index": alg_rain_index,
    "field_signals": alg_field_signals,
    "daily_obs": alg_daily_obs,
    "exposure": alg_exposure,
}


def compute_indicator(ctx: Ctx, ind: dict) -> Result:
    if not ind.get("implemented"):
        return insufficient("Indicador no implementado en esta versión", requisitos=ind.get("requirements"))
    fn = ALGORITHMS.get(ind["algorithm"])
    if fn is None:
        return insufficient(f"Algoritmo desconocido: {ind['algorithm']}")
    try:
        r = fn(ctx, ind)
    except geo.GeometryError as exc:
        return insufficient(f"Geometría no utilizable: {exc}")
    if r.value is not None:
        r.value = float(r.value)
    return r


def run_analysis(db: Session, area: Area, trigger: str, user_id: str | None = None, now: datetime | None = None) -> AnalysisRun:
    """Calcula los indicadores aplicables del área y guarda una ejecución nueva."""
    now = now or utcnow()
    ctx = Ctx(db, area, now)
    cat = catalog_index()
    activate_seasonal(area, ctx)
    codes = [c for c in (area.indicators or []) if c in cat]
    run = AnalysisRun(area_id=area.id, trigger=trigger, engine_version=ENGINE_VERSION, created_by=user_id, started_at=now)
    db.add(run)
    db.flush()
    for code in codes:
        ind = cat[code]
        r = compute_indicator(ctx, ind)
        db.add(
            IndicatorResult(
                run_id=run.id, area_id=area.id, indicator_code=code, status=r.status, value=r.value,
                unit=r.unit or ind["unit"], uncertainty=r.uncertainty, nature=r.nature,
                method_version=f"{ind['algorithm']}@{ENGINE_VERSION}", input_observation_ids=r.inputs,
                reference_value=r.reference_value, measured_at=r.measured_at, details=r.details, computed_at=now,
            )
        )
    db.flush()
    return run


SEASONAL_MIN_OBS = 6


def activate_seasonal(area: Area, ctx: Ctx) -> list[str]:
    """Activa los indicadores de anomalía estacional de las variables que ya tienen serie mensual en el área.
    Solo añade; nunca quita lo que el usuario configuró."""
    from . import seasonal

    added = []
    current = list(area.indicators or [])
    for var, code in seasonal.INDICATOR.items():
        if code not in current and len(ctx.series(var)) >= SEASONAL_MIN_OBS:
            current.append(code)
            added.append(code)
    if added:
        area.indicators = current
    return added


def latest_results(db: Session, area_id: str) -> list[IndicatorResult]:
    run = db.scalars(
        select(AnalysisRun).where(AnalysisRun.area_id == area_id).order_by(AnalysisRun.started_at.desc()).limit(1)
    ).first()
    return list(run.results) if run else []


def load_domains() -> dict:
    """Recomendaciones por dominio y fuentes de cada indicador (catalog/dominios.json)."""
    return json.loads((CATALOG_PATH.parent / "dominios.json").read_text(encoding="utf-8"))


def default_indicators_for(domain: str) -> list[str]:
    d = load_domains()
    rec = d["dominios"].get(domain, {}).get("indicadores", [])
    return list(dict.fromkeys(d["base"] + rec))
