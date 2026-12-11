"""Informe del área en cinco partes, escrito por reglas fijas a partir de los datos del sistema.

1. Qué se observa hoy.
2. Cómo ha cambiado.
3. Qué puede pasar.
4. Quiénes y qué están expuestos.
5. Qué se recomienda, con plazo y nivel de urgencia.

No hay un modelo de lenguaje detrás: cada frase sale de una regla que lee un indicador, una observación o una alerta,
y lleva la cifra, la fecha y la fuente. Así cualquiera puede rastrear de dónde salió cada afirmación y el texto queda
cubierto por la firma del expediente. Las reglas son conservadoras: describen condiciones y escenarios, nunca anuncian
que un desastre va a ocurrir, y remiten a las alertas oficiales.
"""
from __future__ import annotations

from datetime import datetime, timedelta

import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Alert, Area, IndicatorResult, Observation, utcnow

VERSION = "1.0"
URGENCY = ("inmediata", "prioritaria", "programada", "seguimiento")
DEADLINE = {"inmediata": "en las próximas 24 a 72 horas", "prioritaria": "en 1 a 2 semanas",
            "programada": "en 1 a 3 meses", "seguimiento": "de forma continua"}
MESES = ("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre",
         "noviembre", "diciembre")
CMGRD = "Consejo Municipal de Gestión del Riesgo de Desastres (CMGRD)"
CAR = "autoridad ambiental (Corporación Autónoma Regional)"
JAC = "Junta de Acción Comunal y vecinos"

HAZARD = {
    "infraestructura": "deterioro o falla de la obra", "geodinamica": "deslizamiento o movimiento del terreno",
    "hidrologia": "inundación o erosión", "riesgos": "incendio o evento que afecta el área",
    "agricultura": "sequía o pérdida de cultivos", "urbano": "ocupación de zonas de amenaza", "otro": "cambio en el área",
}


# --------------------------------------------------------------------------- formato

def n(v: float | None, nd: int = 1) -> str:
    if v is None:
        return "—"
    if abs(v - round(v)) < 1e-9 and nd <= 1:
        return f"{int(round(v)):,}".replace(",", ".")
    return f"{v:,.{nd}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def pl(k: float | int, one: str, many: str) -> str:
    """«1 edificación», «3 edificaciones»."""
    return f"{n(k)} {one if k == 1 else many}"


def fecha(d: datetime | str | None) -> str:
    if d is None:
        return "fecha sin registrar"
    if isinstance(d, str):
        d = datetime.fromisoformat(d.replace("Z", "")[:19] if "T" in d else d)
    return f"{d.day} de {MESES[d.month - 1]} de {d.year}"


def P(texto: str, *codes: str, fuentes: list[str] | None = None) -> dict:
    return {"texto": texto, "indicadores": [c for c in codes if c], "fuentes": fuentes or []}


class Data:
    """Lo que el informe necesita del área, leído una sola vez."""

    def __init__(self, db: Session, area: Area, coast: dict | None = None, now: datetime | None = None):
        from .indicators import catalog_index, is_valid, latest_results

        self.area, self.now = area, now or utcnow()
        self.cat = catalog_index()
        self.res: dict[str, IndicatorResult] = {r.indicator_code: r for r in latest_results(db, area.id)}
        obs = db.scalars(select(Observation).where(Observation.area_id == area.id, Observation.superseded.is_(False))
                         .order_by(Observation.acquisition_date)).all()
        self.obs = [o for o in obs if is_valid(o)[0]]
        self.alerts = db.scalars(select(Alert).where(Alert.area_id == area.id).order_by(Alert.created_at)).all()
        self.coast = coast
        self.photos = [o for o in self.obs if o.variable == "foto_campo"]
        # Factores del pasado: el último cálculo de cada uno
        self.past: dict[str, Observation] = {o.variable[7:]: o for o in self.obs if o.variable.startswith("pasado_")}
        from ..models import DisasterEvent
        self.events = db.scalars(select(DisasterEvent).where(DisasterEvent.area_id == area.id,
                                                             DisasterEvent.status == "confirmado")
                                 .order_by(DisasterEvent.occurred_on)).all()

    def past_events(self, factor: str) -> list[dict]:
        o = self.past.get(factor)
        return list((o.details or {}).get("eventos", [])) if o else []

    def ok(self, code: str) -> IndicatorResult | None:
        r = self.res.get(code)
        return r if r is not None and r.status == "ok" and r.value is not None else None

    def status(self, code: str) -> str | None:
        r = self.res.get(code)
        return r.status if r else None

    def latest(self, variable: str) -> Observation | None:
        s = [o for o in self.obs if o.variable == variable]
        return s[-1] if s else None

    def name(self, code: str) -> str:
        return self.cat.get(code, {}).get("name", code)


# --------------------------------------------------------------------------- 1. hoy

DAILY_ORDER = ("HID-CAUDAL-PRONOSTICO", "HID-OLEAJE", "GEO-LLUVIA-ACUM", "HID-LLUVIA-ACUM", "RIE-FOCOS-CALOR",
               "RIE-DIAS-SECOS", "AGR-BALANCE-HIDRICO", "GEO-PENDIENTE")
SIGNAL_CODES = ("GEO-SENALES-CAMPO", "HID-SENALES-CAMPO", "RIE-SENALES-CAMPO", "AGR-SENALES-CAMPO",
                "URB-SENALES-CAMPO", "INF-SENALES-CAMPO")


EVENT_NAME = {"deslizamiento": "deslizamiento", "inundacion": "inundación", "creciente": "creciente súbita",
              "avenida_torrencial": "avenida torrencial", "incendio_forestal": "incendio forestal", "sequia": "sequía",
              "vendaval": "vendaval", "erosion": "erosión", "erosion_costera": "erosión costera", "sismo": "sismo",
              "colapso_estructural": "colapso estructural", "otro": "otro evento"}
EVENT_NAMES = {"deslizamiento": "deslizamientos", "inundacion": "inundaciones", "creciente": "crecientes súbitas",
               "avenida_torrencial": "avenidas torrenciales", "incendio_forestal": "incendios forestales",
               "sequia": "sequías", "vendaval": "vendavales", "erosion": "erosiones", "erosion_costera": "episodios de erosión costera",
               "sismo": "sismos", "colapso_estructural": "colapsos estructurales", "otro": "otros eventos"}

OFFICIAL = (("OFI-ALERTA-DESLIZAMIENTO", "deslizamiento", "GEO-LLUVIA-ACUM"),
            ("OFI-ALERTA-HIDROLOGICA", "hidrologica", "HID-CAUDAL-PRONOSTICO"),
            ("OFI-ALERTA-INCENDIO", "incendio", "RIE-FOCOS-CALOR"))


def _official_paragraphs(d: Data) -> list[dict]:
    """Primero lo que dice la autoridad (IDEAM) y si los datos de SAT-GRD van en la misma dirección."""
    out = []
    for code, kind, ours in OFFICIAL:
        r = d.ok(code)
        if not r:
            continue
        txt = (r.details or {}).get("resumen", "")
        mine = d.ok(ours) or (d.ok("HID-LLUVIA-ACUM") if kind == "hidrologica" else None)
        if mine is not None:
            hot = mine.value >= 1
            if r.value >= 2 and hot:
                txt += " Los datos de SAT-GRD apuntan en la misma dirección."
            elif r.value >= 2 and not hot:
                txt += (f" El indicador propio de SAT-GRD ({d.name(mine.indicator_code).lower()}) todavía no supera su "
                        "umbral; manda la alerta oficial.")
            elif r.value == 0 and hot:
                txt += (f" En cambio, el indicador propio de SAT-GRD ({d.name(mine.indicator_code).lower()}) sí está por "
                        "encima de su umbral: conviene revisar en campo y consultar al CMGRD.")
        out.append(P(txt, code, *([mine.indicator_code] if mine else []), fuentes=["IDEAM"]))
    r = d.ok("OFI-NIVEL-RIO")
    if r:
        out.append(P((r.details or {}).get("resumen", "") + f" Dato del {fecha(r.measured_at)}.", "OFI-NIVEL-RIO",
                     fuentes=["IDEAM"]))
    return out


def section_today(d: Data) -> list[dict]:
    out = _official_paragraphs(d)
    seen = set()
    for code in DAILY_ORDER:
        r = d.ok(code)
        if not r:
            continue
        txt = (r.details or {}).get("resumen")
        if not txt or txt in seen:
            continue
        seen.add(txt)
        out.append(P(f"{txt} Dato del {fecha(r.measured_at)}.", code,
                     fuentes=[d.cat.get(code, {}).get("source", "")]))
    if d.status("GEO-LLUVIA-ACUM") == "no_aplica":
        out.append(P("El terreno es casi plano según el modelo de elevación, por eso la lluvia sola no se usa para avisar "
                     "de deslizamientos en esta área.", "GEO-LLUVIA-ACUM"))
    for code, what in (("HID-CAUDAL-PRONOSTICO", "caudal de río"), ("HID-OLEAJE", "oleaje")):
        if d.status(code) == "no_aplica":
            out.append(P(f"El {what} no aplica a esta área: {(d.res[code].details or {}).get('motivo', '')}", code))
    # Mediciones del área (satélite, inspecciones, topografía)
    for code, tpl in (
        ("INF-CONDICION-INSPECCION", "La última inspección validada calificó la obra con {v} en una escala de 1 (muy buena) a 5 (muy deficiente)."),
        ("AGR-NDVI", "El verdor de la vegetación (NDVI) es {v} en la última imagen sin nubes."),
        ("HID-CAMBIO-SUP-AGUA", "La superficie de agua cambió {v} ha respecto de la línea base."),
        ("RIE-SUP-AFECTADA", "La superficie afectada registrada es de {v} ha."),
        ("URB-CAMBIO-SUP-EDIFICADA", "La superficie construida cambió {v} ha desde la línea base."),
        ("INF-DESPL-VERTICAL", "El terreno o la obra se ha desplazado {v} mm en vertical desde la primera medición."),
    ):
        r = d.ok(code)
        if r:
            nd = 2 if code == "AGR-NDVI" else 1
            out.append(P(tpl.format(v=n(r.value, nd)) + f" Medido el {fecha(r.measured_at)}.", code))
    for code in SIGNAL_CODES:
        r = d.ok(code)
        if r and r.value >= 1:
            out.append(P(r.details.get("resumen", ""), code, fuentes=["Fotos de campo (CAPTURAR)"]))
    open_alerts = [a for a in d.alerts if a.status not in ("resuelta", "descartada")]
    if open_alerts:
        lv: dict[str, int] = {}
        for a in open_alerts:
            lv[a.level] = lv.get(a.level, 0) + 1
        out.append(P("Hay " + " y ".join(f"{k} alerta{'s' if k > 1 else ''} de nivel {lvl}" for lvl, k in lv.items())
                     + " sin cerrar. La más reciente: «" + open_alerts[-1].title + "».", fuentes=["Alertas de SAT-GRD"]))
    r = d.ok("CAL-DIAS-ULTIMA-OBS")
    if r and r.value > 60:
        out.append(P(f"La observación válida más reciente tiene {n(r.value)} días: lo que sigue puede no reflejar el "
                     "estado actual.", "CAL-DIAS-ULTIMA-OBS"))
    if not out:
        out.append(P("Todavía no hay datos suficientes para describir el estado actual del área. Los datos diarios se "
                     "consultan poco después de guardarla; las imágenes se agregan con «Analizar el pasado»."))
    return out


# --------------------------------------------------------------------------- 2. cambio

def _coast_rate(coast: dict | None) -> tuple[float, float, int, int] | None:
    """Tasa de retroceso (m/año, positiva = tierra adentro) por mínimos cuadrados, con su error estándar."""
    if not coast or not coast.get("series"):
        return None
    pts = [(datetime.fromisoformat(s["fecha"].replace("Z", "")[:19]), s["cambio_medio_m"]) for s in coast["series"]
           if s.get("cambio_medio_m") is not None]
    if len(pts) < 4:
        return None
    t0 = pts[0][0]
    x = np.array([(t - t0).days / 365.25 for t, _ in pts])
    y = np.array([v for _, v in pts])
    if x[-1] - x[0] < 2:
        return None
    A = np.vstack([x, np.ones_like(x)]).T
    coef, res, *_ = np.linalg.lstsq(A, y, rcond=None)
    dof = max(1, len(x) - 2)
    s2 = float(res[0]) / dof if len(res) else 0.0
    se = (s2 / float(((x - x.mean()) ** 2).sum())) ** 0.5
    return float(coef[0]), se, pts[0][0].year, pts[-1][0].year


def section_change(d: Data, comps: list[dict]) -> list[dict]:
    from .dossier import LABEL

    out = []
    for c in comps:
        k = c["variable"]
        if k == "costa":
            out.append(P(f"La orilla está {n(abs(c['ahora']))} m {'tierra adentro' if c['ahora'] >= 0 else 'mar afuera'} "
                         f"de donde estaba al empezar los registros. En {c['antes_periodo']} se movía hasta "
                         f"{n(max(abs(c['antes_min']), abs(c['antes_max'])))} m con las temporadas: el cambio actual es "
                         f"{n(c['veces'])} veces ese vaivén.", "HID-DESPL-COSTA", fuentes=["Sentinel-2"]))
            continue
        nd = 2 if k == "ndvi_medio" else 1
        u = f" {LABEL[k][1]}" if LABEL[k][1] else ""
        pct = c.get("cambio_pct")
        trend = ("igual que antes" if pct is None or abs(pct) < 5 else ("más" if pct > 0 else "menos"))
        out.append(P(f"{LABEL[k][0].capitalize()}: {n(c['ahora'], nd)}{u} el {fecha(c['ahora_fecha'])}, frente a un "
                     f"promedio de {n(c['antes_promedio'], nd)}{u} en {c['antes_periodo']}"
                     + (f" ({'+' if pct >= 0 else '−'}{n(abs(pct))} %, {trend})" if pct is not None else "")
                     + (". Sigue dentro de lo que variaba al comienzo." if c.get("dentro_de_lo_anterior")
                        else ". Está fuera del rango que tenía al comienzo."), fuentes=["Imágenes de satélite"]))
    rate = _coast_rate(d.coast)
    if rate:
        r, se, y0, y1 = rate
        out.append(P(f"Entre {y0} y {y1} la orilla {'retrocedió' if r > 0 else 'avanzó'} en promedio {n(abs(r))} ± "
                     f"{n(se)} m por año (ajuste lineal de todas las fechas).", "HID-TASA-COSTA", fuentes=["Sentinel-2"]))
    for code, tpl in (("GEO-VEL-DESPL", "El desplazamiento vertical avanza a {v} mm por año."),
                      ("GEO-ACEL-DESPL", "Ese ritmo cambia a {v} mm por año²: {s}.")):
        r = d.ok(code)
        if r:
            s = ("se está acelerando" if r.value > 0 and (r.uncertainty is None or r.value > 2 * r.uncertainty) else
                 "se está frenando" if r.value < 0 and (r.uncertainty is None or -r.value > 2 * r.uncertainty) else
                 "no se distingue un cambio de ritmo con la incertidumbre actual")
            out.append(P(tpl.format(v=n(r.value), s=s), code))
    for code in ("EST-ANOM-NDVI", "EST-ANOM-AGUA", "EST-ANOM-AGUA-RADAR", "EST-ANOM-SUELO"):
        r = d.ok(code)
        det = (r.details or {}) if r else {}
        if r and det.get("clase") in ("inusual", "muy_inusual"):
            arriba = det.get("direccion") == "alto"
            out.append(P(f"{d.name(code)}: el último mes ({det.get('mes')}) salió {det['clase'].replace('_', ' ')}mente "
                         f"{'alto' if arriba else 'bajo'} frente a los mismos meses de "
                         f"{det.get('anios_referencia') or 'años anteriores'}.", code))
    out.extend(_coincidences(d))
    out.extend(_past_paragraphs(d))
    year_ago = d.now - timedelta(days=365)
    past = [a for a in d.alerts if a.created_at >= year_ago]
    if past:
        out.append(P(f"En los últimos 12 meses el sistema levantó {len(past)} alerta{'s' if len(past) > 1 else ''} en "
                     "esta área.", fuentes=["Alertas de SAT-GRD"]))
    recent_photos = [o for o in d.photos if o.acquisition_date >= d.now - timedelta(days=90)]
    if d.photos:
        out.append(P(f"La comunidad ha registrado {len(d.photos)} fotos de campo, {len(recent_photos)} en los últimos "
                     "90 días.", fuentes=["Fotos de campo (CAPTURAR)"]))
    if not out:
        out.append(P("Todavía no hay una serie de datos suficiente para decir cómo ha cambiado el área. Pida el análisis "
                     "del pasado para reconstruir los últimos años con imágenes de satélite."))
    return out


# --------------------------------------------------------------------------- factores del pasado

PAST_ORDER = ("crecientes", "lluvias", "oleaje", "sequias", "rachas_secas", "calor", "focos", "vientos", "sismos",
              "cicatrices", "enso")
PAST_SOURCE = {"lluvias": "Open-Meteo (reanálisis ERA5)", "rachas_secas": "Open-Meteo (reanálisis ERA5)",
               "sequias": "Open-Meteo (reanálisis ERA5)", "calor": "Open-Meteo (reanálisis ERA5)",
               "vientos": "Open-Meteo (reanálisis ERA5)", "crecientes": "GloFAS", "oleaje": "ERA5-Ocean",
               "sismos": "USGS", "enso": "NOAA (índice ONI)", "focos": "NASA FIRMS", "cicatrices": "Sentinel-2"}


def _past_paragraphs(d: Data) -> list[dict]:
    out = []
    for k in PAST_ORDER:
        o = d.past.get(k)
        if o is None or (o.details or {}).get("aplica") is False:
            continue
        out.append(P(o.method, fuentes=[PAST_SOURCE[k]]))
    return out


def _series(d: Data, var: str) -> list[tuple[datetime, float]]:
    return [(o.acquisition_date, o.value) for o in d.obs if o.variable == var and o.value is not None]


def _coincidences(d: Data, limit: int = 4) -> list[dict]:
    """Cambios bruscos entre dos fechas seguidas de las imágenes, con los eventos del pasado de esas semanas."""
    from .past_factors import events_between

    if not d.past:
        return []
    jumps: list[tuple[datetime, datetime, str, float]] = []
    s = _series(d, "agua_ha")
    for (t0, v0), (t1, v1) in zip(s, s[1:]):
        if abs(v1 - v0) >= 1 and abs(v1 - v0) / max(v0, 1) >= 0.3:
            jumps.append((t0, t1, f"la superficie de agua pasó de {n(v0)} a {n(v1)} ha", abs(v1 - v0) / max(v0, 1)))
    s = _series(d, "suelo_desnudo_pct")
    for (t0, v0), (t1, v1) in zip(s, s[1:]):
        if v1 - v0 >= 8:
            jumps.append((t0, t1, f"el suelo desnudo subió de {n(v0)} % a {n(v1)} %", (v1 - v0) / 10))
    for t1, v in _series(d, "area_quemada_ha"):
        if v >= 0.5:
            jumps.append((t1 - timedelta(days=45), t1, f"aparecieron {n(v)} ha quemadas", v))
    if d.coast and d.coast.get("series"):
        cs = [(datetime.fromisoformat(x["fecha"].replace("Z", "")[:19]), x["cambio_medio_m"]) for x in d.coast["series"]
              if x.get("cambio_medio_m") is not None]
        for (t0, v0), (t1, v1) in zip(cs, cs[1:]):
            if abs(v1 - v0) >= 10:
                jumps.append((t0, t1, f"la orilla se movió {n(abs(v1 - v0))} m {'tierra adentro' if v1 > v0 else 'mar afuera'}",
                              abs(v1 - v0) / 10))
    out = []
    for t0, t1, what, _ in sorted(jumps, key=lambda j: -j[3]):
        ev = events_between(d.obs, t0 - timedelta(days=30), t1)
        ev = [e for e in ev if e.get("tipo") not in ("nino", "nina")][:2]
        if not ev:
            continue
        cause = "; ".join(f"{e['texto'].lower() if e['texto'][:2] != 'El' else e['texto']} ({fecha(e['fecha'])})" for e in ev)
        out.append(P(f"Entre el {fecha(t0)} y el {fecha(t1)} {what}. En esas semanas hubo: {cause}. La coincidencia en el "
                     "tiempo no prueba la causa, pero orienta dónde mirar.", fuentes=[PAST_SOURCE.get(ev[0]["factor"], "")]))
        if len(out) >= limit:
            break
    return out


def _enso_rates(d: Data) -> tuple[str, float, float] | None:
    """Aguaceros por año durante la fase actual de ENSO frente a los demás años."""
    enso = d.past.get("enso")
    rain = d.past_events("lluvias")
    if not enso or not rain:
        return None
    phase = (enso.details or {}).get("fase_actual")
    if phase not in ("La Niña", "El Niño"):
        return None
    code = "nina" if phase == "La Niña" else "nino"
    months: set[str] = set()
    for e in d.past_events("enso"):
        if e["tipo"] != code:
            continue
        y, m = int(e["fecha"][:4]), int(e["fecha"][5:7])
        y1, m1 = int(e["fin"][:4]), int(e["fin"][5:7])
        while (y, m) <= (y1, m1):
            months.add(f"{y:04d}-{m:02d}")
            m = m + 1 if m < 12 else 1
            y = y + (1 if m == 1 else 0)
    if len(months) < 12:
        return None
    aguaceros = [e for e in rain if e["tipo"] == "aguacero"]
    total_months = max(1, (d.now.year - 1980) * 12 + d.now.month)
    inside = sum(1 for e in aguaceros if e["fecha"][:7] in months)
    rate_in = 12 * inside / len(months)
    rate_out = 12 * (len(aguaceros) - inside) / max(1, total_months - len(months))
    return phase, rate_in, rate_out


# --------------------------------------------------------------------------- 3. qué puede pasar

def section_scenarios(d: Data) -> tuple[list[dict], list[str]]:
    """Escenarios condicionales. Devuelve también las claves de amenaza activas para las recomendaciones."""
    out, active = [], []
    dom = d.area.domain
    rain = d.ok("GEO-LLUVIA-ACUM") or d.ok("HID-LLUVIA-ACUM")
    rain_code = "GEO-LLUVIA-ACUM" if d.ok("GEO-LLUVIA-ACUM") else "HID-LLUVIA-ACUM"
    fc = (rain.details or {}).get("pronostico_veces_umbral_3d") if rain else None
    slope = d.ok("GEO-PENDIENTE")
    slope_ok = slope is not None and (slope.details or {}).get("aplica", True)
    sig_slide = d.ok("GEO-SENALES-CAMPO")

    # Deslizamiento
    if d.ok("GEO-LLUVIA-ACUM") and slope_ok:
        if d.ok("GEO-LLUVIA-ACUM").value >= 1 or (sig_slide and sig_slide.value >= 1):
            active.append("deslizamiento")
            out.append(P("Con lluvia por encima de lo habitual sobre una ladera" + (" y señales reportadas en campo" if sig_slide and sig_slide.value >= 1 else "")
                         + ", hay condiciones favorables a un deslizamiento en los próximos días. No es un pronóstico: "
                         "indica dónde mirar primero.", "GEO-LLUVIA-ACUM", "GEO-PENDIENTE", "GEO-SENALES-CAMPO"))
        elif fc is not None and fc >= 1:
            active.append("deslizamiento_pronostico")
            out.append(P("Si se cumple el pronóstico de hoy y mañana, la lluvia de 3 días superará lo que es alto aquí y "
                         "sobre esta ladera aumentarían las condiciones para un deslizamiento.", "GEO-LLUVIA-ACUM"))
    vel, acc = d.ok("GEO-VEL-DESPL"), d.ok("GEO-ACEL-DESPL")
    if vel and abs(vel.value) >= 5:
        cur = d.ok("INF-DESPL-VERTICAL")
        base = cur.value if cur else 0.0
        out.append(P(f"Si el ritmo actual se mantiene, en 12 meses el desplazamiento acumulado llegaría a unos "
                     f"{n(base + vel.value)} mm" + (f" (± {n(vel.uncertainty)} mm por la incertidumbre de la tasa)" if vel.uncertainty else "")
                     + ".", "GEO-VEL-DESPL", "INF-DESPL-VERTICAL"))
        if acc and acc.value > 0 and (acc.uncertainty is None or acc.value > 2 * acc.uncertainty):
            active.append("aceleracion")
            out.append(P("El movimiento se está acelerando. Una aceleración sostenida es la señal más clara de que una "
                         "ladera o una estructura puede fallar: requiere revisión técnica pronto.", "GEO-ACEL-DESPL"))

    # Inundación y costa
    q = d.ok("HID-CAUDAL-PRONOSTICO")
    if q:
        det = q.details or {}
        if q.value >= 1:
            active.append("creciente")
            out.append(P(f"El río puede salirse de su cauce alrededor del {fecha(det.get('pico_fecha'))}: el caudal "
                         f"pronosticado ({n(det.get('pico_7d_m3s'))} m³/s) iguala o supera la crecida de cada 2 años.",
                         "HID-CAUDAL-PRONOSTICO", fuentes=["GloFAS"]))
        elif (det.get("indice_escenario_alto") or 0) >= 1:
            active.append("creciente_posible")
            out.append(P(f"El pronóstico central no muestra desborde, pero en el escenario más alto el río llegaría a "
                         f"{n(det.get('escenario_alto_7d_m3s'))} m³/s, por encima de la crecida de cada 2 años. Conviene "
                         "seguirlo a diario.", "HID-CAUDAL-PRONOSTICO", fuentes=["GloFAS"]))
        else:
            out.append(P("GloFAS no pronostica una crecida del río en los próximos 7 días.", "HID-CAUDAL-PRONOSTICO"))
    if d.ok("HID-LLUVIA-ACUM") and dom in ("hidrologia", "urbano", "infraestructura"):
        r = d.ok("HID-LLUVIA-ACUM")
        if r.value >= 1:
            active.append("lluvia_alta")
            w = (r.details or {}).get("ventana_mayor")
            out.append(P("Con lluvia por encima de lo habitual" + (f" en {w} días" if w else "")
                         + ", calles, quebradas y zonas bajas pueden inundarse aunque el río principal no se desborde.",
                         "HID-LLUVIA-ACUM"))
        elif fc is not None and fc >= 1:
            active.append("lluvia_pronostico")
            out.append(P("Si se cumple el pronóstico, la lluvia de 3 días superará lo que es alto aquí.", "HID-LLUVIA-ACUM"))
    w = d.ok("HID-OLEAJE")
    if w and w.value >= 1:
        active.append("oleaje")
        out.append(P(f"Se espera oleaje alto el {fecha((w.details or {}).get('pico_fecha'))} ({n((w.details or {}).get('pico_m'))} m): "
                     "puede comer playa y golpear viviendas y obras de primera línea.", "HID-OLEAJE",
                     fuentes=["Open-Meteo Marine"]))
    rate = _coast_rate(d.coast)
    if rate and rate[0] > 0.3:
        r, se, *_ = rate
        active.append("retroceso_costa")
        out.append(P(f"Si la orilla sigue retrocediendo al ritmo de los últimos años, en 5 años estaría unos "
                     f"{n(5 * r)} ± {n(5 * se)} m más adentro y en 10 años unos {n(10 * r)} ± {n(10 * se)} m. "
                     "Es una extrapolación: una tormenta fuerte o una obra pueden cambiarlo.", "HID-TASA-COSTA"))

    # Incendio
    fire, dry = d.ok("RIE-FOCOS-CALOR"), d.ok("RIE-DIAS-SECOS")
    if fire and fire.value >= 1:
        active.append("fuego")
        near = (fire.details or {}).get("mas_cercano_m")
        out.append(P(f"Hay fuego activo o quemas a {n(near)} m del área" + (" con una racha seca larga" if dry and dry.value >= 1 else "")
                     + ": el fuego puede propagarse hacia el área si hay viento y vegetación seca.", "RIE-FOCOS-CALOR",
                     "RIE-DIAS-SECOS", fuentes=["NASA FIRMS"]))
    elif dry and dry.value >= 1 and dom in ("riesgos", "agricultura"):
        active.append("seco")
        out.append(P("La racha sin lluvia ya es más larga de lo habitual: si aparece una chispa o una quema, la vegetación "
                     "seca favorece que el fuego se propague.", "RIE-DIAS-SECOS"))

    # Sequía
    bal = d.ok("AGR-BALANCE-HIDRICO")
    if bal and bal.value <= 25:
        active.append("sequia" if bal.value <= 10 else "sequia_moderada")
        out.append(P(("Si no llueve en las próximas semanas, son probables pérdidas de cosecha y falta de agua para los "
                      "animales: el balance de agua es de los más secos de los últimos diez años para esta época."
                      if bal.value <= 10 else
                      "El balance de agua está por debajo de lo habitual: los cultivos sin riego pueden empezar a sufrir "
                      "estrés hídrico."), "AGR-BALANCE-HIDRICO"))

    # Ocupación y obra
    expo = d.latest("exposicion")
    x = (expo.details or {}) if expo else {}
    grow = d.ok("URB-CAMBIO-SUP-EDIFICADA")
    if dom == "urbano" and grow and grow.value > 0:
        active.append("ocupacion")
        out.append(P(f"La superficie construida creció {n(grow.value)} ha. Si la ocupación sigue"
                     + (f" y ya hay {x.get('edificaciones_ronda')} edificaciones en la ronda hídrica" if x.get("edificaciones_ronda") else "")
                     + (f" y {x.get('edificaciones_ladera')} en ladera empinada" if x.get("edificaciones_ladera") else "")
                     + ", más familias quedarán expuestas a inundaciones y deslizamientos.", "URB-CAMBIO-SUP-EDIFICADA",
                     "EXP-EDIF-RONDA", "URB-EDIF-LADERA"))
    cond = d.ok("INF-CONDICION-INSPECCION")
    if cond and cond.value >= 4:
        active.append("obra_deficiente")
        out.append(P("Con una calificación de condición deficiente, la obra puede perder capacidad o fallar, en especial "
                     "si coincide con lluvias fuertes o crecientes.", "INF-CONDICION-INSPECCION"))
    sig_inf = d.ok("INF-SENALES-CAMPO")
    if sig_inf and sig_inf.value >= 1:
        active.append("obra_senales")
    if dom == "infraestructura" and (q and q.value >= 1):
        out.append(P("La creciente pronosticada puede socavar pilas, estribos o cimientos de la obra.", "HID-CAUDAL-PRONOSTICO"))

    er = _enso_rates(d)
    if er:
        phase, rin, rout = er
        more = rin > rout * 1.2
        out.append(P(f"El Pacífico está en fase {phase}. En los episodios de {phase} desde 1980 hubo aquí en promedio "
                     f"{n(rin, 1)} aguaceros extremos por año, frente a {n(rout, 1)} en los demás años"
                     + (": conviene prepararse para más lluvias fuertes de lo normal." if more else
                        ": en este lugar esa fase no ha traído más aguaceros." if rin <= rout else "."),
                     fuentes=["NOAA (índice ONI)", "Open-Meteo (reanálisis ERA5)"]))
        if more:
            active.append("enso_lluvioso")
    cre = d.past_events("crecientes")
    if cre and dom in ("hidrologia", "infraestructura", "urbano"):
        years = max(1, d.now.year - 1984)
        out.append(P(f"El río superó la crecida de 2 años {len(cre)} veces desde 1984, en promedio una cada "
                     f"{n(years / len(cre), 1)} años: es razonable esperar otra en los próximos años.",
                     fuentes=["GloFAS"]))
        active.append("crecientes_historicas")
    what = {"deslizamiento": "deslizamientos", "hidrologica": "crecientes de los ríos", "incendio": "incendios de la vegetación"}
    for code, kind, _ in OFFICIAL:
        r = d.ok(code)
        if r and r.value >= 2:
            out.append(P(f"El IDEAM tiene en alerta {(r.details or {}).get('nivel_texto', '')} el lugar por {what[kind]}: "
                         "mientras dure, el escenario es posible en cualquier momento y las decisiones las toma el CMGRD con "
                         "base en ese aviso.", code, fuentes=["IDEAM"]))
            active.append(f"oficial_{kind}")
    ev = getattr(d, "events", [])
    if ev:
        kinds: dict[str, int] = {}
        for e in ev:
            kinds[e.kind] = kinds.get(e.kind, 0) + 1
        top = ", ".join(f"{pl(k, EVENT_NAME.get(t, t), EVENT_NAMES.get(t, t))}" for t, k in
                        sorted(kinds.items(), key=lambda x: -x[1])[:4])
        out.append(P(f"En el lugar ya ocurrieron, según los registros confirmados para el área, {top} desde "
                     f"{ev[0].occurred_on.year}. Lo que ya pasó es la mejor pista de lo que puede repetirse.",
                     fuentes=["Eventos confirmados del área"]))
    if not out:
        out.append(P(f"Con los datos de hoy no se ve un escenario cercano de {HAZARD.get(dom, 'amenaza')}. Esto puede "
                     "cambiar con la lluvia o con nuevas observaciones: el sistema lo revisa a diario."))
    out.append(P("Estos escenarios son condicionales y no reemplazan los avisos oficiales del Servicio Geológico "
                 "Colombiano, el IDEAM, la DIMAR y la UNGRD."))
    return out, active


# --------------------------------------------------------------------------- 4. expuestos

def _population(d: Data) -> list[dict]:
    pop = d.ok("EXP-POBLACION")
    if not pop:
        return []
    x2 = pop.details or {}
    txt = f"Viven unas {n(pop.value)} personas en el área y {x2.get('radio_alrededor_m', 100)} m alrededor"
    if x2.get("menores_5") is not None:
        txt += (f"; cerca de {n(x2['menores_5'])} serían menores de 5 años y {n(x2['mayores_65'])} mayores de 65, "
                "que necesitan ayuda para evacuar")
    txt += "."
    if x2.get("crecimiento_pct") is not None and x2.get("poblacion_2000", 0) >= 20 and abs(x2["crecimiento_pct"]) >= 10:
        txt += (f" Entre 2000 y 2020 la población {'creció' if x2['crecimiento_pct'] > 0 else 'bajó'} "
                f"{abs(x2['crecimiento_pct'])} %.")
    if x2.get("poblacion_ronda"):
        txt += f" Unas {n(x2['poblacion_ronda'])} viven a 30 m o menos de un cauce o de la costa."
    return [P(txt + " Son estimaciones del modelo WorldPop 2020, no un censo.", "EXP-POBLACION",
              *(["EXP-POB-RONDA"] if x2.get("poblacion_ronda") else []), fuentes=["WorldPop"])]


def section_exposure(d: Data) -> list[dict]:
    out = []
    o = d.latest("exposicion")
    if o is None:
        return _population(d) + [P("Todavía no se ha consultado qué hay alrededor del área en OpenStreetMap. Se consulta "
                                   "poco después de guardarla y una vez al mes.")]
    x = o.details or {}
    if x.get("edificaciones_alrededor") is not None:
        dentro, alr = x["edificaciones_dentro"], x["edificaciones_alrededor"]
        txt = (f"Hay al menos {n(dentro)} edificaciones dentro del área y {n(alr)} contando {x['radio_alrededor_m']} m "
               "alrededor." if dentro else
               f"No hay edificaciones mapeadas dentro del área; contando {x['radio_alrededor_m']} m alrededor hay "
               f"{n(alr)}." if alr else
               f"No hay edificaciones mapeadas dentro del área ni a {x['radio_alrededor_m']} m alrededor.")
        out.append(P(txt, "EXP-EDIFICACIONES", fuentes=["OpenStreetMap"]))
    else:
        out.append(P(f"El área es demasiado grande para contar edificaciones una por una; en el rectángulo consultado hay "
                     f"{n(x.get('edificaciones_rectangulo'))} mapeadas.", "EXP-EDIFICACIONES", fuentes=["OpenStreetMap"]))
    if x.get("edificaciones_ronda"):
        k = x["edificaciones_ronda"]
        out.append(P(f"{pl(k, 'edificación está', 'edificaciones están')} a {x['ronda_m']} m o menos de un río, quebrada o "
                     "de la costa, dentro de la faja que la ley reserva al cuerpo de agua (ronda hídrica): "
                     + ("es la primera en inundarse o socavarse." if k == 1 else "son las primeras en inundarse o socavarse."), "EXP-EDIF-RONDA", fuentes=["OpenStreetMap"]))
    if x.get("edificaciones_ladera"):
        out.append(P(f"{pl(x['edificaciones_ladera'], 'edificación está', 'edificaciones están')} sobre pendientes de "
                     f"{n(x.get('ladera_grados', 15))}° o más, las más expuestas a deslizamientos.", "URB-EDIF-LADERA",
                     fuentes=["OpenStreetMap", "Copernicus DEM"]))
    serv = x.get("servicios") or []
    if serv:
        top = "; ".join(f"{s['tipo']}{' ' + s['nombre'] if s.get('nombre') else ''} "
                        + ("dentro del área" if not s["distancia_m"] else f"a {n(s['distancia_m'])} m")
                        for s in serv[:6])
        out.append(P(f"Servicios esenciales a {x['radio_servicios_m']} m o menos ({x['servicios_total']}): {top}"
                     + (" y otros." if len(serv) > 6 else ".")
                     + " Pueden estar expuestos o servir como refugio y punto de atención.", "EXP-SERVICIOS",
                     fuentes=["OpenStreetMap"]))
    else:
        out.append(P(f"No hay servicios esenciales mapeados a {x.get('radio_servicios_m', 500)} m o menos.", "EXP-SERVICIOS"))
    if x.get("vias_km"):
        out.append(P(f"Cruzan el área y su franja {n(x['vias_km'], 2)} km de vías"
                     + (f", {n(x['vias_principales_km'], 2)} de ellos de vías principales" if x.get("vias_principales_km") else "")
                     + ": pueden quedar cortadas y son también las rutas de evacuación.", "EXP-VIAS"))
    pop = d.ok("EXP-POBLACION")
    out += _population(d)
    hab = sum(1 for p in d.photos if p.author_relation == "habitante")
    if hab:
        out.append(P(f"{hab} de las fotos de campo las tomaron habitantes del lugar, que conocen y viven el riesgo de "
                     "primera mano.", fuentes=["Fotos de campo (CAPTURAR)"]))
    out.append(P(f"Datos de OpenStreetMap al {fecha(o.acquisition_date)}. Es un mapa colaborativo: donde no se ha mapeado "
                 "faltan edificaciones, así que las cifras son un mínimo."
                 + ("" if pop else " Todavía no hay estimación de cuántas personas viven allí.")))
    return out


# --------------------------------------------------------------------------- 5. recomendaciones

def _rec(accion: str, urgencia: str, responsable: str, porque: str, *codes: str) -> dict:
    return {"accion": accion, "urgencia": urgencia, "plazo": DEADLINE[urgencia], "responsable": responsable,
            "porque": porque, "indicadores": [c for c in codes if c]}


def section_recommendations(d: Data, active: list[str]) -> list[dict]:
    recs = []
    o = d.latest("exposicion")
    x = (o.details or {}) if o else {}
    ronda, ladera = x.get("edificaciones_ronda") or 0, x.get("edificaciones_ladera") or 0
    a = set(active)

    off = [k for k in ("deslizamiento", "hidrologica", "incendio") if f"oficial_{k}" in a]
    if off:
        recs.append(_rec("Activar el protocolo de respuesta del municipio para la alerta oficial del IDEAM, difundir el "
                         "aviso a las familias del área y verificar en terreno los puntos críticos.", "inmediata",
                         f"{CMGRD} y {JAC}",
                         "El IDEAM tiene alerta moderada, naranja o más alta para el lugar.",
                         *[c for c, k, _ in OFFICIAL if k in off]))
    if "creciente" in a or ("lluvia_alta" in a and ronda):
        recs.append(_rec("Avisar a las familias de las edificaciones cercanas al cauce y en zonas bajas; revisar con ellas "
                         "la ruta de evacuación y el punto de encuentro; retirar del cauce basuras y palos que lo tapen.",
                         "inmediata", f"{CMGRD} y {JAC}",
                         "El caudal o la lluvia pronosticados superan lo habitual"
                         + (f" y hay {pl(ronda, 'edificación', 'edificaciones')} en la ronda hídrica." if ronda else "."),
                         "HID-CAUDAL-PRONOSTICO", "HID-LLUVIA-ACUM", "EXP-EDIF-RONDA"))
    if "creciente_posible" in a or "lluvia_pronostico" in a:
        recs.append(_rec("Seguir el pronóstico a diario y alistar el aviso a la comunidad por si el caudal sube.",
                         "prioritaria", CMGRD, "El escenario alto del pronóstico supera lo habitual.", "HID-CAUDAL-PRONOSTICO"))
    if "deslizamiento" in a or "aceleracion" in a:
        recs.append(_rec("Inspección visual de la ladera por personal técnico. Si aparecen grietas nuevas, agua que brota "
                         "o árboles que se inclinan, evacuar de forma preventiva las viviendas al pie y en la corona.",
                         "inmediata", f"{CMGRD}, con apoyo técnico del Servicio Geológico Colombiano",
                         "Hay condiciones favorables a deslizamiento o el movimiento medido se acelera.",
                         "GEO-LLUVIA-ACUM", "GEO-ACEL-DESPL", "GEO-SENALES-CAMPO"))
    if "deslizamiento_pronostico" in a:
        recs.append(_rec("Recorrer la ladera antes de la lluvia y limpiar cunetas y drenajes para que el agua no se infiltre.",
                         "prioritaria", JAC, "El pronóstico de lluvia supera lo que es alto aquí.", "GEO-LLUVIA-ACUM"))
    if "oleaje" in a:
        recs.append(_rec("Avisar a pescadores y a quienes viven en primera línea; asegurar embarcaciones y evitar el baño "
                         "en el mar los días de oleaje alto.", "inmediata", f"{CMGRD} y Capitanía de Puerto (DIMAR)",
                         "Se pronostica oleaje por encima de lo habitual.", "HID-OLEAJE"))
    if "retroceso_costa" in a:
        recs.append(_rec("Pedir a la autoridad ambiental un estudio de erosión costera del tramo y no autorizar nuevas "
                         "construcciones en la franja que la orilla alcanzaría en 10 años.", "programada",
                         f"{CAR}, INVEMAR y Secretaría de Planeación", "La orilla retrocede de forma sostenida.", "HID-TASA-COSTA"))
    if "fuego" in a:
        recs.append(_rec("Reportar los focos a bomberos para verificar en campo si es incendio o quema controlada, y "
                         "avisar a las familias cercanas.", "inmediata", f"Bomberos y {CMGRD}",
                         "Los satélites detectaron fuego activo cerca del área.", "RIE-FOCOS-CALOR"))
    if "seco" in a or ("fuego" in a and d.ok("RIE-DIAS-SECOS") and d.ok("RIE-DIAS-SECOS").value >= 1):
        recs.append(_rec("Evitar quemas de basura y de potreros, limpiar franjas cortafuego alrededor de viviendas y "
                         "cultivos, y tener agua a mano.", "prioritaria", f"{CMGRD}, {CAR} y {JAC}",
                         "La racha sin lluvia es más larga de lo habitual.", "RIE-DIAS-SECOS"))
    if "sequia" in a:
        recs.append(_rec("Activar el plan de abastecimiento de agua para cultivos y animales, priorizar el riego y reportar "
                         "la situación a la secretaría de agricultura.", "prioritaria",
                         "Secretaría de Agricultura o UMATA y productores",
                         "El balance de agua es de los más secos de los últimos diez años para la época.", "AGR-BALANCE-HIDRICO"))
    if "sequia_moderada" in a:
        recs.append(_rec("Revisar las reservas de agua y programar el riego de los cultivos más sensibles.", "programada",
                         "Productores", "El balance de agua está por debajo de lo habitual.", "AGR-BALANCE-HIDRICO"))
    if "obra_deficiente" in a:
        recs.append(_rec("Restringir el uso o la carga de la obra hasta que un ingeniero evalúe la estructura.", "inmediata",
                         "Dueño u operador de la obra", "La última inspección la calificó como deficiente.",
                         "INF-CONDICION-INSPECCION"))
    if "obra_senales" in a:
        recs.append(_rec("Programar una inspección profesional de la obra que revise las señales reportadas.", "prioritaria",
                         "Dueño u operador de la obra", "La comunidad reportó señales de deterioro.", "INF-SENALES-CAMPO"))
    insp = d.ok("GES-DIAS-INSPECCION")
    if insp and d.area.periodicity_days and insp.value > d.area.periodicity_days:
        recs.append(_rec("Hacer la inspección periódica que está vencida.", "prioritaria", "Dueño u operador de la obra",
                         f"Han pasado {n(insp.value)} días desde la última inspección; la periodicidad es de "
                         f"{d.area.periodicity_days}.", "GES-DIAS-INSPECCION"))
    for code, what, who in (("URB-SENALES-CAMPO", "Control urbano de las construcciones nuevas en ladera o en cauces reportadas por la comunidad.", "Secretaría de Planeación y control urbano"),
                            ("HID-SENALES-CAMPO", "Verificar en el sitio las señales de inundación o socavación reportadas.", CMGRD),
                            ("AGR-SENALES-CAMPO", "Visita técnica a los cultivos afectados reportados.", "Secretaría de Agricultura o UMATA"),
                            ("RIE-SENALES-CAMPO", "Verificar las quemas o el humo reportados.", "Bomberos")):
        r = d.ok(code)
        if r and r.value >= 1 and not any(code in x["indicadores"] for x in recs):
            recs.append(_rec(what, "prioritaria", who, r.details.get("resumen", ""), code))
    if ronda and not any("EXP-EDIF-RONDA" in x["indicadores"] for x in recs):
        recs.append(_rec("Verificar con la autoridad ambiental la ronda hídrica acotada y la situación de las edificaciones "
                         "dentro de ella.", "programada", f"{CAR} y Secretaría de Planeación",
                         f"Hay {pl(ronda, 'edificación', 'edificaciones')} a 30 m o menos de un cauce o de la costa.", "EXP-EDIF-RONDA"))
    if ladera:
        recs.append(_rec("Pedir un estudio de amenaza por movimientos en masa a escala detallada para las viviendas en "
                         "ladera, como lo indica la guía del Servicio Geológico Colombiano.", "programada",
                         "Secretaría de Planeación", f"Hay {pl(ladera, 'edificación', 'edificaciones')} en pendientes de 15° o más.", "URB-EDIF-LADERA"))
    cre = d.past_events("crecientes")
    if cre and (ronda or d.area.domain in ("hidrologia", "urbano")) and "creciente" not in a:
        recs.append(_rec("Armar con la comunidad un plan de respuesta a crecientes (alerta temprana, rutas, punto de "
                         "encuentro) y ensayarlo antes de la temporada de lluvias.", "programada", f"{CMGRD} y {JAC}",
                         f"El río superó la crecida de 2 años {len(cre)} veces desde 1984.", "HID-CAUDAL-PRONOSTICO"))
    big = [e for e in d.past_events("sismos") if (e.get("magnitud") or 0) >= 6 and (e.get("distancia_km") or 999) <= 100]
    if big and d.area.domain in ("infraestructura", "urbano", "geodinamica"):
        recs.append(_rec("Revisar la vulnerabilidad sísmica de las construcciones y obras del área frente al Reglamento "
                         "Colombiano de Construcción Sismo Resistente (NSR-10).", "programada",
                         "Dueños de las obras y Secretaría de Planeación",
                         f"Hubo {len(big)} sismo{'s' if len(big) > 1 else ''} de magnitud 6 o más a 100 km o menos desde 1980."))
    seq = d.past_events("sequias")
    if len(seq) >= 3 and d.area.domain == "agricultura" and "sequia" not in a:
        recs.append(_rec("Planear reservas de agua para la temporada seca (reservorios, cosecha de agua lluvia, riego "
                         "eficiente) con base en las sequías que ya se repitieron.", "programada",
                         "Productores y Secretaría de Agricultura o UMATA", f"Hubo {len(seq)} sequías de un mes o más desde 1980."))
    if "enso_lluvioso" in a:
        recs.append(_rec("Limpiar cauces, cunetas y drenajes y revisar los puntos críticos antes de que lleguen las lluvias "
                         "de la fase actual del Pacífico.", "prioritaria", f"{CMGRD} y {JAC}",
                         "En la fase actual de ENSO este lugar ha tenido más aguaceros extremos que en otros años."))
    new_alerts = [al for al in d.alerts if al.status == "nueva"]
    if new_alerts:
        recs.append(_rec("Revisar y clasificar las alertas nuevas del área (confirmar, descartar o pedir inspección).",
                         "prioritaria", "Equipo que administra el área en SAT-GRD",
                         f"Hay {len(new_alerts)} alerta{'s' if len(new_alerts) > 1 else ''} sin revisar.", ))
    recent = [p for p in d.photos if p.acquisition_date >= d.now - timedelta(days=90)]
    if not recent:
        recs.append(_rec("Visitar el área y tomar fotos con CAPTURAR, marcando las señales que se vean: es la forma de "
                         "confirmar en terreno lo que muestran los datos.", "seguimiento", JAC,
                         "No hay fotos de campo en los últimos 90 días."))
    recs.append(_rec("Seguir el área en SAT-GRD, que actualiza a diario lluvia, caudal, oleaje y focos de calor, y contrastar "
                     "con los avisos oficiales del IDEAM, el Servicio Geológico Colombiano y la UNGRD.", "seguimiento",
                     "Equipo que administra el área", "Las condiciones cambian de un día a otro."))
    order = {u: i for i, u in enumerate(URGENCY)}
    return sorted(recs, key=lambda r: order[r["urgencia"]])


# --------------------------------------------------------------------------- informe

def headline(d: Data, active: list[str], urg: str) -> str:
    dom = d.area.domain
    if urg == "inmediata":
        return f"Condiciones que piden actuar pronto frente a {HAZARD.get(dom, 'la amenaza')}"
    if urg == "prioritaria":
        return f"Condiciones a vigilar de cerca: {HAZARD.get(dom, 'la amenaza')}"
    return f"Sin condiciones de {HAZARD.get(dom, 'amenaza')} que pidan acción inmediata"


def coast_for(db: Session, area: Area) -> dict | None:
    """El análisis de la orilla por perfiles, el mismo del expediente."""
    from . import shoreline
    from .indicators import is_valid

    obs = db.scalars(select(Observation).where(Observation.area_id == area.id, Observation.variable == "linea_costa",
                                               Observation.superseded.is_(False))
                     .order_by(Observation.acquisition_date)).all()
    lines = [(o.acquisition_date.isoformat(), o.id, o.geometry) for o in obs
             if o.geometry and o.geometry.get("type") == "LineString" and is_valid(o)[0]]
    if not lines:
        return None
    try:
        return shoreline.analyze(lines)
    except Exception:  # noqa: BLE001 - sin relieve no hay signo; el informe sigue sin la orilla
        return None


def build(db: Session, area: Area, coast: dict | None = None, comps: list[dict] | None = None,
          now: datetime | None = None, with_coast: bool = True) -> dict:
    if coast is None and with_coast:
        coast = coast_for(db, area)
    d = Data(db, area, coast, now)
    if comps is None:
        from .dossier import _series, compare
        comps = [{"variable": k, **compare(v, k == "costa")} for k, v in _series(d.obs, coast).items()]
    scen, active = section_scenarios(d)
    recs = section_recommendations(d, active)
    urg = recs[0]["urgencia"] if recs else "seguimiento"
    return {
        "version": VERSION,
        "metodo": "Reglas fijas sobre los indicadores, observaciones y alertas del área; sin redacción automática libre. "
                  "Cada párrafo nombra los indicadores de los que sale.",
        "generado": d.now.replace(microsecond=0).isoformat() + "Z",
        "titulo": headline(d, active, urg),
        "urgencia": urg,
        "amenaza": HAZARD.get(area.domain),
        "secciones": [
            {"id": "hoy", "titulo": "Qué se observa hoy", "parrafos": section_today(d)},
            {"id": "cambio", "titulo": "Cómo ha cambiado", "parrafos": section_change(d, comps)},
            {"id": "escenarios", "titulo": "Qué puede pasar", "parrafos": scen},
            {"id": "expuestos", "titulo": "Quiénes y qué están expuestos", "parrafos": section_exposure(d)},
            {"id": "recomendaciones", "titulo": "Qué se recomienda", "parrafos": [
                P(f"{r['accion']} Urgencia {r['urgencia']}, {r['plazo']}. Responsable: {r['responsable']}. "
                  f"Por qué: {r['porque']}", *r["indicadores"]) for r in recs]},
        ],
        "recomendaciones": recs,
        "advertencia": "Este informe describe condiciones y escenarios a partir de datos abiertos y de lo que reporta la "
                       "comunidad. No es un pronóstico oficial ni reemplaza la evaluación de un profesional en el sitio.",
    }
