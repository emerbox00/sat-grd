"""Traza la línea de costa real de un litoral con Sentinel-2 (una escena despejada por año).

Uso:
    python scripts/generar_costa.py                 → Puerto Colombia (por omisión)
    python scripts/generar_costa.py palomino        → Palomino (Dibulla, La Guajira)

Escribe app/data/costa_<sitio>.json y app/data/<carpeta>/*.png.
Método: NDWI = (B03 − B08)/(B03 + B08) a 10 m; agua = NDWI > 0; la orilla es la curva de nivel NDWI = 0
más larga dentro del área, con el mar conectado al borde indicado. Sin corrección de marea.

Para cada año se prefieren escenas de la temporada seca (dic–abr), y entre las candidatas se elige la de
menos nubes y sombras DENTRO del área según la capa SCL (no la nubosidad de la tesela completa).
"""
from __future__ import annotations

import io
import json
import sys
from datetime import date
from pathlib import Path

import httpx
import numpy as np
from PIL import Image
from pyproj import Transformer
from scipy import ndimage
from shapely.geometry import LineString, shape
from shapely.ops import transform as shp_transform
from skimage import measure

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.seed import COSTA_MAN, COSTA_MAN_BBOX, COSTA_PAL, COSTA_PAL_BBOX, COSTA_PC, COSTA_PC_BBOX  # noqa: E402
from app.services import sentinel as s  # noqa: E402

OUT = Path(__file__).resolve().parents[1] / "app" / "data"
YEARS = range(2017, 2027)
NUBES_SCL = [3, 8, 9, 10]  # sombra, nube media, nube alta, cirro

SITIOS = {
    "puerto_colombia": dict(area=COSTA_PC, bbox=COSTA_PC_BBOX, archivo="costa_puerto_colombia.json", carpeta="costa",
                            mar=("norte", "oeste"), max_nubes_tesela=15, apertura=1, candidatas=1, max_nubes_area=100),
    # En Palomino el mar queda al norte. La apertura de 5 píxeles y la máscara del cauce evitan que la orilla se
    # meta río arriba por la desembocadura. Se evalúan varias candidatas porque la Sierra Nevada genera nubes locales.
    # Ciénaga de los Manatíes (Sabanilla, Puerto Colombia): barra de playa entre el mar y la laguna. Queda en el
    # borde oeste de la tesela 18PWT; la 18PVT la corta. Sin río: basta una apertura de 2 píxeles.
    "manaties": dict(area=COSTA_MAN, bbox=COSTA_MAN_BBOX, archivo="costa_manaties.json", carpeta="costa_manaties",
                     mar=("norte",), max_nubes_tesela=30, apertura=2, candidatas=6, max_nubes_area=3, espuma=True,
                     tesela="18PWT", reciente=True),
    "palomino": dict(area=COSTA_PAL, bbox=COSTA_PAL_BBOX, archivo="costa_palomino.json", carpeta="costa_palomino",
                     mar=("norte",), max_nubes_tesela=40, apertura=5, candidatas=8, max_nubes_area=5, espuma=True,
                     cauce={"type": "Polygon", "coordinates": [[[-73.5690, 11.2500], [-73.5635, 11.2500],
                                                                [-73.5635, 11.2572], [-73.5690, 11.2572],
                                                                [-73.5690, 11.2500]]]}),
}


def candidates(cfg: dict, year: int) -> list[dict]:
    fin = date(year, 12, 31) if year < date.today().year else date.today()
    items = s.search(cfg["area"], date(year, 1, 1), fin, max_cloud=cfg["max_nubes_tesela"])
    items = [i for i in items if i["properties"].get("eo:cloud_cover") is not None]
    if cfg.get("tesela"):
        # El área queda en el borde de dos teselas: solo una la cubre completa.
        items = [i for i in items if cfg["tesela"] in i["id"]]
    # Preferir la temporada seca (dic–abr), mar más tranquilo y menos nubes.
    items.sort(key=lambda i: (int(i["properties"]["datetime"][5:7]) not in (1, 2, 3, 4, 12), i["properties"]["eo:cloud_cover"]))
    return items[: cfg["candidatas"]]


def window(cfg: dict, it: dict):
    p = it["properties"]
    epsg = p.get("proj:epsg") or int(str(p.get("proj:code")).split(":")[-1])
    fwd = Transformer.from_crs(4326, epsg, always_xy=True).transform
    minx, miny, maxx, maxy = cfg["bbox"]
    bx = shp_transform(fwd, shape({"type": "Polygon", "coordinates": [[[minx, miny], [maxx, miny], [maxx, maxy], [minx, maxy], [minx, miny]]]}))
    return epsg, bx.bounds


def area_cloud(cfg: dict, it: dict, c: httpx.Client) -> float:
    """Porcentaje de nubes y sombras en la ventana del área, con la capa SCL (20 m)."""
    _, b = window(cfg, it)
    a = it["assets"]
    scl, *_ = s.read_window(a["scl"]["href"], a["scl"]["proj:transform"], b, c)
    valid = scl > 0
    return float(np.isin(scl[valid], NUBES_SCL).mean() * 100) if valid.any() else 100.0


def trace(cfg: dict, it: dict, c: httpx.Client) -> dict | None:
    p, a = it["properties"], it["assets"]
    epsg, b = window(cfg, it)
    inv = Transformer.from_crs(epsg, 4326, always_xy=True).transform
    g, x0, y0, px = s.read_window(a["green"]["href"], a["green"]["proj:transform"], b, c)
    n, *_ = s.read_window(a["nir"]["href"], a["nir"]["proj:transform"], b, c)
    scl, sx0, sy0, spx = s.read_window(a["scl"]["href"], a["scl"]["proj:transform"], b, c)
    tci, *_ = s.read_window(a["visual"]["href"], a["visual"]["proj:transform"], b, c)
    gb, nb = a["green"]["raster:bands"][0], a["nir"]["raster:bands"][0]
    gr = g * gb["scale"] + gb["offset"]; nr = n * nb["scale"] + nb["offset"]
    ndwi = (gr - nr) / np.where(gr + nr == 0, 1, gr + nr)
    rows, cols = ndwi.shape
    ys = y0 - (np.arange(rows) + .5) * px; xs = x0 + (np.arange(cols) + .5) * px
    si = np.clip(((sy0 - ys) / spx).astype(int), 0, scl.shape[0] - 1)
    sj = np.clip(((xs - sx0) / spx).astype(int), 0, scl.shape[1] - 1)
    cloud = np.isin(scl[np.ix_(si, sj)], NUBES_SCL).mean() * 100
    water = ndwi > 0
    if cfg.get("espuma"):
        # La espuma del oleaje es brillante en verde y en infrarrojo cercano, y el NDWI la toma por tierra.
        # En el infrarrojo de onda corta (B11) el agua con espuma sigue siendo oscura y la arena no:
        # MNDWI = (B03 − B11)/(B03 + B11) > 0 la devuelve al mar.
        w, wx0, wy0, wpx = s.read_window(a["swir16"]["href"], a["swir16"]["proj:transform"], b, c)
        wb = a["swir16"]["raster:bands"][0]
        wi = np.clip(((wy0 - ys) / wpx).astype(int), 0, w.shape[0] - 1)
        wj = np.clip(((xs - wx0) / wpx).astype(int), 0, w.shape[1] - 1)
        sw = w[np.ix_(wi, wj)] * wb["scale"] + wb["offset"]
        mndwi = (gr - sw) / np.where(gr + sw == 0, 1, gr + sw)
        water = water | (mndwi > 0)
    if cfg.get("cauce"):
        # El cauce del río tierra adentro se marca como tierra para que la orilla no lo recorra.
        import shapely
        fwd = Transformer.from_crs(4326, epsg, always_xy=True).transform
        cz = shp_transform(fwd, shape(cfg["cauce"]))
        XX, YY = np.meshgrid(xs, ys)
        water = water & ~shapely.contains_xy(cz, XX, YY)
    water = ndimage.binary_opening(water, iterations=cfg["apertura"])
    lab, _ = ndimage.label(water)
    sea_labels = set()
    if "norte" in cfg["mar"]:
        sea_labels |= set(np.unique(lab[0, :]))
    if "oeste" in cfg["mar"]:
        sea_labels |= set(np.unique(lab[:, 0]))
    sea_labels.discard(0)
    sea = np.isin(lab, list(sea_labels))
    sea = ndimage.binary_fill_holes(ndimage.binary_closing(sea, iterations=2))
    contours = measure.find_contours(ndimage.gaussian_filter(sea.astype(float), 1.0), 0.5)
    if not contours:
        return None
    cmax = max(contours, key=len)
    # Se descartan los tramos que siguen el borde de la ventana (no son orilla).
    segs, cur = [], []
    for rr, cc in cmax:
        if rr <= 1.5 or cc <= 1.5 or rr >= rows - 2.5 or cc >= cols - 2.5:
            if len(cur) > 1:
                segs.append(cur)
            cur = []
        else:
            cur.append(inv(x0 + (cc + .5) * px, y0 - (rr + .5) * px))
    if len(cur) > 1:
        segs.append(cur)
    if not segs:
        return None
    line = LineString(max(segs, key=len)).intersection(shape(cfg["area"]))
    if line.geom_type == "MultiLineString":
        line = max(line.geoms, key=lambda l: l.length)
    if line.is_empty or line.geom_type != "LineString":
        return None
    line = line.simplify(0.00003)
    img = Image.fromarray(tci.astype(np.uint8)).resize((cols * 2, rows * 2), Image.NEAREST)
    name = f"costa_{p['datetime'][:10]}.png"
    buf = io.BytesIO(); img.save(buf, "PNG", optimize=True)
    (OUT / cfg["carpeta"] / name).write_bytes(buf.getvalue())
    return {"scene_id": it["id"], "acquired": p["datetime"], "scene_cloud_pct": p.get("eo:cloud_cover"),
            "cloud_pct_area": round(float(cloud), 1), "line": [[round(x, 6), round(y2, 6)] for x, y2 in line.coords],
            "image": name, "image_bounds_utm": [x0, y0 - rows * px, x0 + cols * px, y0], "epsg": epsg}


def main(sitio: str = "puerto_colombia") -> None:
    cfg = SITIOS[sitio]
    (OUT / cfg["carpeta"]).mkdir(parents=True, exist_ok=True)
    res = []
    with httpx.Client(timeout=90, follow_redirects=True) as c:
        for y in YEARS:
            cands = candidates(cfg, y)
            if cfg["candidatas"] > 1:
                scored = [(area_cloud(cfg, it, c), it) for it in cands]
                # El orden de `cands` ya favorece la temporada seca; se toma la primera bajo el umbral.
                ok = [it for nub, it in scored if nub <= cfg["max_nubes_area"]]
                cands = ok[:1]
            if not cands:
                print(y, "sin escena despejada sobre el área"); continue
            r = trace(cfg, cands[0], c)
            if not r:
                print(y, "sin orilla trazable"); continue
            res.append(r)
            print(y, r["scene_id"], r["acquired"][:10], r["scene_cloud_pct"], r["cloud_pct_area"], len(r["line"]), r["image"])
        if cfg.get("reciente") and res:
            # Además de una escena por año, la más reciente sin nubes, para mostrar el estado actual.
            hoy = date.today()
            items = s.search(cfg["area"], date.fromisoformat(res[-1]["acquired"][:10]), hoy, max_cloud=cfg["max_nubes_tesela"])
            items = [i for i in items if cfg.get("tesela", "") in i["id"] and i["properties"]["datetime"][:10] > res[-1]["acquired"][:10]]
            items.sort(key=lambda i: i["properties"]["datetime"], reverse=True)
            for it in items[:6]:
                if area_cloud(cfg, it, c) <= cfg["max_nubes_area"]:
                    r = trace(cfg, it, c)
                    if r and (date.fromisoformat(r["acquired"][:10]) - date.fromisoformat(res[-1]["acquired"][:10])).days > 60:
                        res.append(r)
                        print("reciente", r["scene_id"], r["acquired"][:10], r["cloud_pct_area"], len(r["line"]))
                    break
    (OUT / cfg["archivo"]).write_text(json.dumps({
        "fuente": "Sentinel-2 L2A, colección sentinel-2-c1-l2a de Earth Search (Element 84, AWS Open Data)",
        "metodo": ("NDWI (B03−B08)/(B03+B08) a 10 m"
                   + (" o MNDWI (B03−B11)/(B03+B11) > 0 para contar la espuma como mar" if cfg.get("espuma") else "")
                   + f", apertura morfológica de {cfg['apertura']} píxel(es), agua conectada al mar, "
                   "curva de nivel 0,5 tras suavizado gaussiano de 1 píxel"),
        "imagen_bounds_wgs84": list(cfg["bbox"]), "escenas": res}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main(*(sys.argv[1:2] or ["puerto_colombia"]))
