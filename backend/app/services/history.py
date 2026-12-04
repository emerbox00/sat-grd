"""Análisis del pasado de un área con Sentinel-2 L2A (Earth Search, AWS Open Data).

Para cada mes desde el año pedido se toma la escena menos nublada sobre el área y se calcula, dentro del
polígono y solo con píxeles limpios según la capa SCL:
- verdor: NDVI medio
- agua: superficie cubierta de agua (MNDWI > 0)
- orilla: línea agua-tierra (curva NDWI = 0 del cuerpo de agua mayor)
- suelo: porcentaje de suelo desnudo (BSI > 0,1 y NDVI < 0,25), indicio de erosión, quema o cosecha
Cada valor se registra como observación con el identificador de la escena, y se guarda un recorte en color
verdadero como evidencia. Nada se interpola ni se rellena: los meses sin escena limpia quedan vacíos.
"""
from __future__ import annotations

import io
import logging
import math
import threading
from datetime import date, datetime

import httpx
import numpy as np
import shapely
from PIL import Image
from pyproj import Geod, Transformer
from shapely.geometry import LineString, shape
from shapely.ops import transform as shp_transform

from . import sentinel

log = logging.getLogger("satgrd.historico")
GEOD = Geod(ellps="WGS84")
MAX_KM2 = 5.0
ANALYSES = {"verdor", "agua", "orilla", "suelo"}
CLEAN = {4, 5, 6, 7, 11}
MIN_CLEAN = 0.6        # fracción mínima de píxeles limpios para verdor y suelo
MIN_CLEAN_WATER = 0.95  # para superficie de agua
_lock = threading.Lock()


def window_km2(bbox: list[float]) -> float:
    x0, y0, x1, y1 = bbox
    w = GEOD.inv(x0, (y0 + y1) / 2, x1, (y0 + y1) / 2)[2]
    h = GEOD.inv(x0, y0, x0, y1)[2]
    return w * h / 1e6


def pick_scenes(items: list[dict]) -> list[dict]:
    """Una escena por mes, la menos nublada; en la misma fecha se queda la mejor tesela."""
    by_month: dict[str, dict] = {}
    for it in items:
        p = it["properties"]
        m = p["datetime"][:7]
        if m not in by_month or p.get("eo:cloud_cover", 100) < by_month[m]["properties"].get("eo:cloud_cover", 100):
            by_month[m] = it
    return [by_month[m] for m in sorted(by_month)]


def _shoreline(ndwi: np.ndarray, valid: np.ndarray, x0: float, y0: float, px: float, inv) -> LineString | None:
    from scipy import ndimage
    from skimage import measure

    water = ndimage.binary_opening((ndwi > 0) & valid, iterations=1)
    lab, n = ndimage.label(water)
    if n == 0:
        return None
    sizes = ndimage.sum(water, lab, range(1, n + 1))
    big = lab == (int(np.argmax(sizes)) + 1)
    if big.sum() < 30 or big.mean() > 0.97:
        return None  # sin agua suficiente o todo es agua: no hay orilla en la ventana
    big = ndimage.binary_fill_holes(ndimage.binary_closing(big, iterations=2))
    cs = measure.find_contours(ndimage.gaussian_filter(big.astype(float), 1.0), 0.5)
    if not cs:
        return None
    rows, cols = ndwi.shape
    best, cur = [], []
    for rr, cc in max(cs, key=len):
        if rr <= 1.5 or cc <= 1.5 or rr >= rows - 2.5 or cc >= cols - 2.5:
            best, cur = (cur if len(cur) > len(best) else best), []
        else:
            cur.append(inv(x0 + (cc + .5) * px, y0 - (rr + .5) * px))
    best = cur if len(cur) > len(best) else best
    if len(best) < 5:
        return None
    return LineString(best).simplify(0.00003)


def analyze_scene(item: dict, geom, analyses: set[str], client: httpx.Client) -> dict:
    p, a = item["properties"], item["assets"]
    epsg = p.get("proj:epsg") or int(str(p.get("proj:code", "")).split(":")[-1])
    fwd = Transformer.from_crs(4326, epsg, always_xy=True).transform
    inv = Transformer.from_crs(epsg, 4326, always_xy=True).transform
    g = shp_transform(fwd, geom)
    b = g.bounds
    rd = lambda k: sentinel.read_window(a[k]["href"], a[k]["proj:transform"], b, client)  # noqa: E731
    sc = lambda k, arr: arr.astype(float) * a[k]["raster:bands"][0].get("scale", 1e-4) + a[k]["raster:bands"][0].get("offset", 0)  # noqa: E731
    red, x0, y0, px = rd("red")
    nir = rd("nir")[0]
    scl20, sx0, sy0, spx = rd("scl")
    rows, cols = red.shape
    xs = x0 + (np.arange(cols) + .5) * px
    ys = y0 - (np.arange(rows) + .5) * px
    XX, YY = np.meshgrid(xs, ys)
    inside = shapely.contains_xy(g, XX, YY) if g.geom_type in ("Polygon", "MultiPolygon") else np.ones_like(XX, bool)

    def at10(arr20, ax0, ay0, apx):
        si = np.clip(((ay0 - ys) / apx).astype(int), 0, arr20.shape[0] - 1)
        sj = np.clip(((xs - ax0) / apx).astype(int), 0, arr20.shape[1] - 1)
        return arr20[np.ix_(si, sj)]

    scl = at10(scl20, sx0, sy0, spx)
    nodata = (red == 0) | (nir == 0)
    clean = inside & ~nodata & np.isin(scl, list(CLEAN))
    cloud_pct = 100 * float((inside & ~np.isin(scl, list(CLEAN))).sum()) / max(1, int(inside.sum()))
    R, N = sc("red", red), sc("nir", nir)
    ndvi = (N - R) / np.where(N + R == 0, 1, N + R)
    out: dict = {"scene_id": item["id"], "fecha": p["datetime"], "nubes_pct": round(cloud_pct, 1),
                 "pixeles_limpios": int(clean.sum()), "pixeles_area": int(inside.sum()), "px_m": px}
    pix_ha = px * px / 1e4
    frac_clean = clean.sum() / max(1, int(inside.sum()))
    out["frac_limpia"] = round(float(frac_clean), 3)
    # Con más de la mitad del área bajo nubes o sombras el promedio deja de representar el área: no se reporta.
    if frac_clean < MIN_CLEAN:
        analyses = analyses & {"orilla"}
    if "verdor" in analyses and clean.sum():
        out["ndvi"] = round(float(ndvi[clean].mean()), 4)
    need_green = analyses & {"agua", "orilla", "suelo"}
    if need_green:
        G = sc("green", rd("green")[0])
        if analyses & {"agua", "suelo"}:
            sw, wx0, wy0, wpx = rd("swir16")
            S = sc("swir16", at10(sw, wx0, wy0, wpx))
        if "agua" in analyses and frac_clean >= MIN_CLEAN_WATER:
            mndwi = (G - S) / np.where(G + S == 0, 1, G + S)
            water = clean & (mndwi > 0)
            # La superficie de agua solo se da con el área casi despejada: las nubes caen
            # más sobre el mar que sobre tierra y escalar la fracción la sesgaría.
            out["agua_ha"] = round(float(water.sum() / frac_clean * pix_ha), 2)
            out["agua_pct"] = round(float(100 * water.sum() / clean.sum()), 1)
        if "suelo" in analyses and clean.sum():
            B = sc("blue", rd("blue")[0])
            bsi = ((S + R) - (N + B)) / np.where((S + R + N + B) == 0, 1, (S + R + N + B))
            bare = clean & (bsi > 0.1) & (ndvi < 0.25)
            out["suelo_pct"] = round(float(100 * bare.sum() / clean.sum()), 1)
        if "orilla" in analyses:
            ndwi = (G - N) / np.where(G + N == 0, 1, G + N)
            line = None if frac_clean < 0.3 else _shoreline(ndwi, ~nodata & np.isin(scl, list(CLEAN | {6})), x0, y0, px, inv)
            if line is not None and not line.is_empty:
                out["orilla"] = {"type": "LineString", "coordinates": [[round(x, 6), round(y, 6)] for x, y in line.coords]}
    # Recorte en color verdadero para la línea de tiempo (JPEG pequeño).
    tci = rd("visual")[0]
    if tci.ndim == 3:
        im = Image.fromarray(tci[..., :3].astype(np.uint8))
        scale = max(1, int(600 / max(im.size)))
        im = im.resize((im.size[0] * scale, im.size[1] * scale), Image.NEAREST)
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=82)
        out["imagen"] = buf.getvalue()
        lo0, la0 = inv(x0, y0 - rows * px)
        lo1, la1 = inv(x0 + cols * px, y0)
        out["imagen_bounds"] = [round(lo0, 6), round(la0, 6), round(lo1, 6), round(la1, 6)]
    return out


def run_job(job_id: str) -> None:
    """Ejecuta un trabajo en un hilo; uno a la vez para no agotar la memoria del servidor."""
    from ..api.observations import add_observation
    from ..db import SessionLocal
    from ..models import Area, Evidence, HistoryJob, Observation, User, utcnow
    from ..schemas import ObservationIn
    from . import ledger, storage
    from .alerts import evaluate_rules
    from .indicators import run_analysis

    with _lock, SessionLocal() as db:
        job = db.get(HistoryJob, job_id)
        if job is None:
            return
        area, user = db.get(Area, job.area_id), db.get(User, job.requested_by) if job.requested_by else None
        if area is None or user is None:
            job.status, job.message, job.finished_at = "fallido", "El área o el usuario ya no existen", utcnow()
            db.commit()
            return
        job.status, job.started_at, job.message = "en_curso", utcnow(), "Buscando escenas Sentinel-2…"
        db.commit()
        geom = shape(area.geometry)
        analyses = set(job.analyses)
        try:
            items = sentinel.search(area.geometry, date(job.start_year, 1, 1), date.today(), max_cloud=80, limit=1000)
            scenes = pick_scenes(items)
            job.total = len(scenes)
            job.message = f"{len(scenes)} meses con escena disponible"
            db.commit()
            # Fechas ya analizadas en el área (para no repetir si se vuelve a pedir).
            done = {o.notes.split("Escena ")[1].split(" ")[0] for o in db.query(Observation).filter(
                Observation.area_id == area.id, Observation.origin == "sentinel2").all() if "Escena " in (o.notes or "")}
            counts = {"verdor": 0, "agua": 0, "orilla": 0, "suelo": 0, "sin_dato": 0}
            with httpx.Client(timeout=90, follow_redirects=True) as client:
                for i, it in enumerate(scenes, 1):
                    job.progress, job.message = i - 1, f"Escena {i} de {len(scenes)} · {it['properties']['datetime'][:10]}"
                    db.commit()
                    if it["id"] in done:
                        continue
                    try:
                        r = analyze_scene(it, geom, analyses, client)
                    except Exception as exc:  # noqa: BLE001 - una escena dañada no detiene el trabajo
                        log.warning("Escena %s: %s", it["id"], exc)
                        counts["sin_dato"] += 1
                        continue
                    when = datetime.fromisoformat(r["fecha"].replace("Z", "+00:00")).replace(tzinfo=None)
                    note = f"Escena {r['scene_id']} · {r['pixeles_limpios']} de {r['pixeles_area']} píxeles limpios"
                    common = dict(acquisition_date=when, cloud_cover_pct=r["nubes_pct"], spatial_resolution_m=10,
                                  nature="medicion_calculada", source_code="sentinel2", notes=note,
                                  quality="buena" if r["nubes_pct"] < 10 else "aceptable" if r["nubes_pct"] < 60 else "baja")
                    first = None
                    def add(**kw):
                        nonlocal first
                        o = add_observation(db, area, user, ObservationIn(**{**common, **kw}), origin="sentinel2")
                        first = first or o
                        return o
                    if "ndvi" in r:
                        add(kind="medicion", variable="ndvi_medio", value=r["ndvi"], unit="adimensional", uncertainty=0.02,
                            method="NDVI medio (B08−B04)/(B08+B04), píxeles limpios según SCL"); counts["verdor"] += 1
                    if "agua_ha" in r:
                        add(kind="medicion", variable="agua_ha", value=r["agua_ha"], unit="ha",
                            method="Superficie con MNDWI (B03−B11)/(B03+B11) > 0, escalada al área"); counts["agua"] += 1
                    if "suelo_pct" in r:
                        add(kind="medicion", variable="suelo_desnudo_pct", value=r["suelo_pct"], unit="%",
                            method="Píxeles con BSI > 0,1 y NDVI < 0,25 (suelo sin cubierta vegetal)"); counts["suelo"] += 1
                    if "orilla" in r:
                        add(kind="geometria", variable="linea_costa", geometry=r["orilla"], image_bounds=r.get("imagen_bounds"),
                            method="Orilla por NDWI (B03−B08)/(B03+B08) = 0 del cuerpo de agua mayor"); counts["orilla"] += 1
                    if first is None:
                        counts["sin_dato"] += 1
                        continue
                    if r.get("imagen"):
                        if not first.image_bounds:
                            first.image_bounds = r["imagen_bounds"]
                        rel, digest = storage.save(area.org_id, area.id, r["imagen"], ".jpg", db=db)
                        ev = Evidence(area_id=area.id, observation_id=first.id, content_type="image/jpeg",
                                      filename=f"sentinel2_{r['fecha'][:10]}.jpg", size_bytes=len(r["imagen"]),
                                      sha256=digest, storage_path=rel, created_by=user.id)
                        db.add(ev)
                        db.flush()
                        ledger.record_evidence(db, ev)
                    db.commit()
            run = run_analysis(db, area, "analisis_historico", user.id)
            evaluate_rules(db, area, run, "sistema (análisis del pasado)")
            job.status, job.progress, job.finished_at = "terminado", len(scenes), utcnow()
            job.summary = counts
            job.message = (f"Listo: {len(scenes)} meses revisados · {counts['sin_dato']} sin dato utilizable")
            db.commit()
        except Exception as exc:  # noqa: BLE001
            db.rollback()
            log.exception("Análisis del pasado %s falló", job_id)
            job = db.get(HistoryJob, job_id)
            job.status, job.finished_at, job.message = "fallido", utcnow(), f"{type(exc).__name__}: {exc}"[:500]
            db.commit()


def start(job_id: str) -> None:
    threading.Thread(target=run_job, args=(job_id,), name=f"historico-{job_id[:8]}", daemon=True).start()
