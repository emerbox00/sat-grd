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
IMAGES = {"verdor", "agua", "orilla", "suelo", "quemado", "construido", "radar"}
OPTICAL = IMAGES - {"radar"}
# Además de las imágenes, el análisis del pasado puede leer registros largos (lluvia, crecientes, sismos…).
from .past_factors import KEYS as FACTOR_KEYS  # noqa: E402

ANALYSES = IMAGES | FACTOR_KEYS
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


MASK_MAX_PX = 320        # lado máximo de la malla que se vectoriza (se agrega por bloques si la escena es mayor)
MASK_MAX_COORDS = 2500   # vértices máximos de cada polígono guardado
MASK_MAX_RUNS = 6000     # tramos máximos antes de agregar más la malla (la unión es lo costoso)


def mask_polygons(mask: np.ndarray, x0: float, y0: float, px: float, inv, min_px: int = 4) -> dict | None:
    """Pasa una máscara de píxeles a polígonos lon/lat: rectángulos por tramos de fila, unión y simplificación.
    Sirve para dibujar en el mapa dónde quedó el agua, la quema o el suelo desnudo."""
    if mask is None or not mask.any():
        return None
    from scipy import ndimage

    mask = ndimage.binary_opening(mask, iterations=1)   # quita píxeles sueltos (ruido)
    if not mask.any():
        return None
    k = max(1, int(np.ceil(max(mask.shape) / MASK_MAX_PX)))
    while True:
        m = mask
        if k > 1:
            r, c = mask.shape
            R, C = -(-r // k) * k, -(-c // k) * k
            pad = np.zeros((R, C), bool)
            pad[:r, :c] = mask
            m = pad.reshape(R // k, k, C // k, k).mean(axis=(1, 3)) >= 0.5
        runs = int((np.diff(m.astype(np.int8), axis=1) == 1).sum() + m[:, 0].sum())
        if runs <= MASK_MAX_RUNS or k >= 64:
            break
        k *= 2
    mask = m
    step = px * k
    boxes = []
    for i, row in enumerate(mask):
        if not row.any():
            continue
        d = np.diff(np.concatenate(([0], row.astype(np.int8), [0])))
        starts, ends = np.flatnonzero(d == 1), np.flatnonzero(d == -1)
        top = y0 - i * step
        for a, b in zip(starts, ends):
            boxes.append(shapely.box(x0 + a * step, top - step, x0 + b * step, top))
    if not boxes:
        return None
    u = shapely.union_all(boxes)
    parts = [p for p in getattr(u, "geoms", [u]) if p.area >= min_px * px * px]
    if not parts:
        return None
    if not parts:
        return None
    u = shapely.MultiPolygon(parts) if len(parts) > 1 else parts[0]
    tol = step * 0.75
    g = u.simplify(tol, preserve_topology=True)
    while shapely.get_num_coordinates(g) > MASK_MAX_COORDS and tol < step * 20:
        tol *= 2
        g = u.simplify(tol, preserve_topology=True)
    g = shp_transform(inv, g)
    gj = shapely.geometry.mapping(g)

    def rnd(c):
        return [rnd(x) for x in c] if isinstance(c[0], (list, tuple)) else [round(c[0], 6), round(c[1], 6)]
    return {"type": gj["type"], "coordinates": rnd(gj["coordinates"])}


def analyze_scene(item: dict, geom, analyses: set[str], client: httpx.Client, state: dict | None = None) -> dict:
    """`state` guarda el NBR de la escena limpia anterior para calcular el área quemada (dNBR)."""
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
    if analyses & {"agua", "orilla", "suelo", "construido", "quemado"}:
        G = sc("green", rd("green")[0])
    if analyses & {"agua", "suelo", "construido", "quemado"}:
        sw, wx0, wy0, wpx = rd("swir16")
        S = sc("swir16", at10(sw, wx0, wy0, wpx))
        mndwi = (G - S) / np.where(G + S == 0, 1, G + S)
    if analyses & {"suelo", "construido"}:
        B = sc("blue", rd("blue")[0])
        bsi = ((S + R) - (N + B)) / np.where((S + R + N + B) == 0, 1, (S + R + N + B))
    if "agua" in analyses and frac_clean >= MIN_CLEAN_WATER:
        water = clean & (mndwi > 0)
        # La superficie de agua solo se da con el área casi despejada: las nubes caen
        # más sobre el mar que sobre tierra y escalar la fracción la sesgaría.
        out["agua_ha"] = round(float(water.sum() / frac_clean * pix_ha), 2)
        out["agua_pct"] = round(float(100 * water.sum() / clean.sum()), 1)
        out["agua_geom"] = mask_polygons(water, x0, y0, px, inv)
    if "suelo" in analyses and clean.sum():
        bare = clean & (bsi > 0.1) & (ndvi < 0.25)
        out["suelo_pct"] = round(float(100 * bare.sum() / clean.sum()), 1)
        out["suelo_geom"] = mask_polygons(bare, x0, y0, px, inv)
    if "construido" in analyses and clean.sum():
        # NDBI > 0 con poca vegetación y sin agua. El suelo desnudo muy seco puede confundirse con techos y pavimento.
        ndbi = (S - N) / np.where(S + N == 0, 1, S + N)
        built = clean & (ndbi > 0) & (ndvi < 0.2) & (mndwi < 0) & (bsi < 0.2)
        out["construido_ha"] = round(float(built.sum() / frac_clean * pix_ha), 2)
    if "quemado" in analyses:
        sw2, zx0, zy0, zpx = rd("swir22")
        S2 = sc("swir22", at10(sw2, zx0, zy0, zpx))
        nbr = (N - S2) / np.where(N + S2 == 0, 1, N + S2)
        key = (round(x0, 1), round(y0, 1), nbr.shape)
        wet = mndwi > 0
        prev = (state or {}).get("nbr")
        if prev is not None and prev[0] == key:
            p_nbr, p_clean, p_wet = prev[1], prev[2], prev[3]
            land = inside & ~wet & ~p_wet
            both = clean & p_clean & land
            # Se compara solo la tierra: el agua no se quema y en la costa puede ser casi la mitad del área.
            if land.sum() >= 50 and both.sum() >= MIN_CLEAN * land.sum():
                # Quema de severidad moderada o alta (dNBR > 0,27, escala de Key y Benson, USGS) sobre terreno que
                # antes tenía vegetación (NBR > 0,3) y que ahora está oscuro (NIR < 0,18). Esto descarta la mayor parte
                # del secado de pastos en temporada seca, que sube el SWIR pero no oscurece el infrarrojo cercano.
                burned = both & (p_nbr > 0.3) & ((p_nbr - nbr) > 0.27) & (nbr < 0.1) & (N < 0.18)
                out["quemado_ha"] = round(float(burned.sum() * pix_ha), 2)
                out["quemado_geom"] = mask_polygons(burned, x0, y0, px, inv)
        if state is not None and frac_clean >= MIN_CLEAN:
            state["nbr"] = (key, nbr, clean, wet)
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


PC_STAC = "https://planetarycomputer.microsoft.com/api/stac/v1/search"
PC_TOKEN = "https://planetarycomputer.microsoft.com/api/sas/v1/token/sentinel-1-rtc"


class _Sas:
    """Token SAS público de Planetary Computer; dura cerca de una hora y se renueva antes de vencer."""
    def __init__(self, client: httpx.Client):
        self.client, self.token, self.t = client, "", 0.0

    def sign(self, href: str) -> str:
        import time
        if not self.token or time.time() - self.t > 40 * 60:
            self.token, self.t = self.client.get(PC_TOKEN).json()["token"], time.time()
        return f"{href}?{self.token}"


def radar_scenes(geometry: dict, start: date, client: httpx.Client) -> list[dict]:
    """Escenas Sentinel-1 RTC sobre el área, una por mes, siempre con la misma órbita (la más frecuente),
    para que la geometría de observación sea comparable entre meses."""
    b = shape(geometry).bounds
    items, body = [], {"collections": ["sentinel-1-rtc"], "bbox": list(b),
                       "datetime": f"{start.isoformat()}T00:00:00Z/{date.today().isoformat()}T23:59:59Z", "limit": 250}
    url = PC_STAC
    for _ in range(20):
        r = client.post(url, json=body).json()
        items += r.get("features", [])
        nxt = next((l for l in r.get("links", []) if l.get("rel") == "next"), None)
        if not nxt:
            break
        body = nxt.get("body", body)
        url = nxt.get("href", url)
    if not items:
        return []
    from collections import Counter
    orbit = Counter(i["properties"].get("sat:orbit_state") for i in items).most_common(1)[0][0]
    by_month: dict[str, dict] = {}
    for it in sorted(items, key=lambda i: i["properties"]["datetime"]):
        if it["properties"].get("sat:orbit_state") == orbit:
            by_month.setdefault(it["properties"]["datetime"][:7], it)
    return [by_month[m] for m in sorted(by_month)]


def analyze_radar(item: dict, geom, client: httpx.Client, sas: _Sas) -> dict:
    """Agua por umbral en VV (dB): Otsu de la escena, acotado entre −20 y −15 dB."""
    from skimage.filters import threshold_otsu

    p, a = item["properties"], item["assets"]["vv"]
    epsg = p.get("proj:epsg") or int(str(p.get("proj:code", "")).split(":")[-1])
    fwd = Transformer.from_crs(4326, epsg, always_xy=True).transform
    inv = Transformer.from_crs(epsg, 4326, always_xy=True).transform
    g = shp_transform(fwd, geom)
    vv, x0, y0, px = sentinel.read_window(sas.sign(a["href"]), a.get("proj:transform") or p["proj:transform"], g.bounds, client)
    rows, cols = vv.shape
    xs = x0 + (np.arange(cols) + .5) * px
    ys = y0 - (np.arange(rows) + .5) * px
    XX, YY = np.meshgrid(xs, ys)
    inside = shapely.contains_xy(g, XX, YY) if g.geom_type in ("Polygon", "MultiPolygon") else np.ones_like(XX, bool)
    ok = inside & (vv > 0) & np.isfinite(vv)
    out = {"scene_id": item["id"], "fecha": p["datetime"], "orbita": p.get("sat:orbit_state"), "pixeles_area": int(inside.sum())}
    if ok.sum() < 0.8 * inside.sum() or ok.sum() < 50:
        return out
    db = 10 * np.log10(np.where(ok, vv, 1))
    try:
        thr = float(threshold_otsu(db[ok]))
    except ValueError:
        thr = -18.0
    thr = min(-15.0, max(-20.0, thr))
    water = ok & (db < thr)
    pix_ha = px * px / 1e4
    out.update(agua_ha=round(float(water.sum() / (ok.sum() / inside.sum()) * pix_ha), 2), umbral_db=round(thr, 1),
               agua_geom=mask_polygons(water, x0, y0, px, inv))
    # Imagen en escala de grises (−25 a 0 dB) para la línea de tiempo.
    img = np.clip((np.where(np.isfinite(vv) & (vv > 0), 10 * np.log10(np.where(vv > 0, vv, 1)), -25) + 25) / 25 * 255, 0, 255)
    im = Image.fromarray(img.astype(np.uint8)).convert("RGB")
    scale = max(1, int(600 / max(im.size)))
    im = im.resize((im.size[0] * scale, im.size[1] * scale), Image.NEAREST)
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=80)
    lo0, la0 = inv(x0, y0 - rows * px)
    lo1, la1 = inv(x0 + cols * px, y0)
    out.update(imagen=buf.getvalue(), imagen_bounds=[round(lo0, 6), round(la0, 6), round(lo1, 6), round(la1, 6)])
    return out


# Variable que deja cada análisis; sirve para no repetir lo ya calculado.
VARIABLE = {"verdor": "ndvi_medio", "agua": "agua_ha", "suelo": "suelo_desnudo_pct", "orilla": "linea_costa",
            "quemado": "area_quemada_ha", "construido": "superficie_edificada_ha", "radar": "agua_radar_ha"}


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
            optical = analyses & OPTICAL
            scenes = pick_scenes(sentinel.search(area.geometry, date(job.start_year, 1, 1), date.today(),
                                                 max_cloud=80, limit=5000)) if optical else []
            # Lo ya calculado en el área, por escena y variable (para no repetir si se vuelve a pedir).
            done: dict[str, set[str]] = {}
            for o in db.query(Observation).filter(Observation.area_id == area.id,
                                                  Observation.origin.in_(["sentinel2", "sentinel1"])).all():
                if "Escena " in (o.notes or ""):
                    done.setdefault(o.notes.split("Escena ")[1].split(" ")[0], set()).add(o.variable)
            counts = {k: 0 for k in sorted(analyses)} | {"sin_dato": 0}
            state: dict = {}
            built_year: dict[int, list] = {}
            with httpx.Client(timeout=90, follow_redirects=True) as client:
                radar = radar_scenes(area.geometry, date(job.start_year, 1, 1), client) if "radar" in analyses else []
                factors = analyses & FACTOR_KEYS
                job.total = len(scenes) + len(radar) + len(factors)
                job.message = (f"{len(scenes)} meses con escena óptica" + (f" y {len(radar)} con radar" if radar else "")
                               if analyses & IMAGES else f"{len(factors)} registros del pasado por consultar")
                db.commit()
                for i, it in enumerate(scenes, 1):
                    job.progress, job.message = i - 1, f"Escena {i} de {len(scenes)} · {it['properties']['datetime'][:10]}"
                    db.commit()
                    have = done.get(it["id"], set())
                    want = {a for a in optical if VARIABLE[a] not in have}
                    # El área quemada necesita la escena anterior: con «quemado» se vuelve a leer aunque ya esté.
                    if not want:
                        continue
                    try:
                        r = analyze_scene(it, geom, want | ({"quemado"} & optical), client, state)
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
                    if "ndvi" in r and "ndvi_medio" not in have:
                        add(kind="medicion", variable="ndvi_medio", value=r["ndvi"], unit="adimensional", uncertainty=0.02,
                            method="NDVI medio (B08−B04)/(B08+B04), píxeles limpios según SCL"); counts["verdor"] += 1
                    if "agua_ha" in r and "agua_ha" not in have:
                        add(kind="medicion", variable="agua_ha", value=r["agua_ha"], unit="ha", geometry=r.get("agua_geom"),
                            method="Superficie con MNDWI (B03−B11)/(B03+B11) > 0, escalada al área"); counts["agua"] += 1
                    if "suelo_pct" in r and "suelo_desnudo_pct" not in have:
                        add(kind="medicion", variable="suelo_desnudo_pct", value=r["suelo_pct"], unit="%",
                            geometry=r.get("suelo_geom"),
                            method="Píxeles con BSI > 0,1 y NDVI < 0,25 (suelo sin cubierta vegetal)"); counts["suelo"] += 1
                    if "construido_ha" in r:
                        # Se guarda una vez por año (mediana de las escenas del año): escena a escena varía mucho con la humedad del suelo.
                        built_year.setdefault(when.year, []).append((when, r["construido_ha"], r["scene_id"]))
                    if "quemado_ha" in r and "area_quemada_ha" not in have:
                        add(kind="medicion", variable="area_quemada_ha", value=r["quemado_ha"], unit="ha",
                            geometry=r.get("quemado_geom"),
                            method="Área quemada: dNBR > 0,27 frente a la escena limpia anterior y NBR < 0,1; "
                                   "NBR = (B08−B12)/(B08+B12)"); counts["quemado"] += 1
                    if "orilla" in r and "linea_costa" not in have:
                        add(kind="geometria", variable="linea_costa", geometry=r["orilla"], image_bounds=r.get("imagen_bounds"),
                            method="Orilla por NDWI (B03−B08)/(B03+B08) = 0 del cuerpo de agua mayor"); counts["orilla"] += 1
                    if first is None:
                        counts["sin_dato"] += 0 if (have or "construido_ha" in r) else 1
                        continue
                    if r.get("imagen") and not have:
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
                done_years = {o.acquisition_date.year for o in db.query(Observation).filter(
                    Observation.area_id == area.id, Observation.variable == "superficie_edificada_ha",
                    Observation.origin == "sentinel2").all()}
                for year, vals in sorted(built_year.items()):
                    if year in done_years or len(vals) < 3:
                        continue
                    import statistics
                    v = round(statistics.median(x[1] for x in vals), 2)
                    last = max(x[0] for x in vals)
                    o = add_observation(db, area, user, ObservationIn(
                        kind="medicion", variable="superficie_edificada_ha", value=v, unit="ha", acquisition_date=last,
                        spatial_resolution_m=10, nature="estimacion", source_code="sentinel2", quality="aceptable",
                        uncertainty=round((max(x[1] for x in vals) - min(x[1] for x in vals)) / 2, 2),
                        method=f"Superficie construida estimada: mediana anual de {len(vals)} escenas con NDBI (B11−B08)/(B11+B08) > 0, "
                               "NDVI < 0,2, MNDWI < 0 y BSI < 0,2. El suelo desnudo muy seco y la arena pueden confundirse con techos.",
                        notes=f"Año {year} · escenas {', '.join(x[2] for x in vals[:3])}{'…' if len(vals) > 3 else ''}"), origin="sentinel2")
                    counts["construido"] += 1
                    db.commit()
                sas = _Sas(client)
                for k, it in enumerate(radar, 1):
                    job.progress = len(scenes) + k - 1
                    job.message = f"Radar {k} de {len(radar)} · {it['properties']['datetime'][:10]}"
                    db.commit()
                    if "agua_radar_ha" in done.get(it["id"], set()):
                        continue
                    try:
                        r = analyze_radar(it, geom, client, sas)
                    except Exception as exc:  # noqa: BLE001
                        log.warning("Radar %s: %s", it["id"], exc)
                        counts["sin_dato"] += 1
                        continue
                    if "agua_ha" not in r:
                        counts["sin_dato"] += 1
                        continue
                    when = datetime.fromisoformat(r["fecha"].replace("Z", "+00:00")).replace(tzinfo=None)
                    o = add_observation(db, area, user, ObservationIn(
                        kind="medicion", variable="agua_radar_ha", value=r["agua_ha"], unit="ha", acquisition_date=when,
                        geometry=r.get("agua_geom"),
                        spatial_resolution_m=10, nature="medicion_calculada", source_code="sentinel1_rtc", quality="aceptable",
                        image_bounds=r.get("imagen_bounds"),
                        method=f"Agua por radar: VV (gamma0, dB) < {r['umbral_db']} dB (umbral de Otsu acotado entre −20 y −15 dB); "
                               f"órbita {r['orbita']}",
                        notes=f"Escena {r['scene_id']} · Sentinel-1 RTC de Microsoft Planetary Computer"), origin="sentinel1")
                    counts["radar"] += 1
                    if r.get("imagen"):
                        rel, digest = storage.save(area.org_id, area.id, r["imagen"], ".jpg", db=db)
                        ev = Evidence(area_id=area.id, observation_id=o.id, content_type="image/jpeg",
                                      filename=f"sentinel1_vv_{r['fecha'][:10]}.jpg", size_bytes=len(r["imagen"]),
                                      sha256=digest, storage_path=rel, created_by=user.id)
                        db.add(ev)
                        db.flush()
                        ledger.record_evidence(db, ev)
                    db.commit()
            if factors:
                from . import past_factors
                from .past_factors import FACTORS

                base = len(scenes) + len(radar)

                def step(i, k):
                    job.progress, job.message = base + i - 1, f"Registro {i} de {len(factors)} · {FACTORS[k]['nombre']}"
                    db.commit()
                pf = past_factors.run(db, area, user, factors, step)
                for k in factors:
                    counts[k] = pf["eventos"].get(k, 0)
                if pf["errores"]:
                    counts["registros_fallidos"] = len(pf["errores"])
                    job.summary = {**counts, "errores": pf["errores"]}
            run = run_analysis(db, area, "analisis_historico", user.id)
            evaluate_rules(db, area, run, "sistema (análisis del pasado)")
            job.status, job.progress, job.finished_at = "terminado", job.total, utcnow()
            job.summary = {**counts, **({"errores": pf["errores"]} if factors and pf["errores"] else {})}
            img = len(scenes) + len(radar)
            done_f = len(factors) - len(pf["errores"]) if factors else 0
            job.message = ("Listo: " + (f"{img} meses revisados · {counts['sin_dato']} sin dato utilizable" if analyses & IMAGES else "")
                           + (" · " if analyses & IMAGES and factors else "")
                           + (f"{done_f} de {len(factors)} registros del pasado" if factors else ""))
            db.commit()
        except Exception as exc:  # noqa: BLE001
            db.rollback()
            log.exception("Análisis del pasado %s falló", job_id)
            job = db.get(HistoryJob, job_id)
            job.status, job.finished_at, job.message = "fallido", utcnow(), f"{type(exc).__name__}: {exc}"[:500]
            db.commit()


def start(job_id: str) -> None:
    threading.Thread(target=run_job, args=(job_id,), name=f"historico-{job_id[:8]}", daemon=True).start()
