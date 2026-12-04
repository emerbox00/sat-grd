"""NDVI real a partir de Sentinel-2 L2A (colección sentinel-2-c1-l2a de Earth Search, AWS Open Data).

Lee solo las teselas internas de los GeoTIFF optimizados (COG) que cubren el área, con peticiones HTTP por
rangos de bytes. No requiere GDAL ni credenciales. Cada resultado guarda el identificador de la escena.
"""
from __future__ import annotations

import io
import math
from dataclasses import dataclass
from datetime import date

import httpx
import numpy as np
import tifffile
from pyproj import Transformer
from shapely.geometry import Point, shape
from shapely.ops import transform as shp_transform

from ..config import settings

STAC = "https://earth-search.aws.element84.com/v1/search"
COLLECTION = "sentinel-2-c1-l2a"
# Clases SCL válidas para vegetación: 4 vegetación, 5 suelo desnudo, 6 agua, 7 sin clasificar, 11 nieve.
VALID_SCL = {4, 5, 6, 7, 11}
CLOUD_SCL = {3, 8, 9, 10}  # sombra de nube, nube media, nube alta, cirro


class SentinelError(RuntimeError):
    pass


class RangeFile(io.RawIOBase):
    """Archivo remoto de solo lectura con peticiones por rangos y caché de bloques de 64 KiB."""

    BLOCK = 65536

    def __init__(self, url: str, client: httpx.Client):
        self.url, self.client, self.pos, self.cache = url, client, 0, {}
        r = client.head(url)
        r.raise_for_status()
        self.size = int(r.headers["content-length"])

    def readable(self):
        return True

    def seekable(self):
        return True

    def tell(self):
        return self.pos

    def seek(self, off, whence=0):
        self.pos = off if whence == 0 else self.pos + off if whence == 1 else self.size + off
        return self.pos

    def _block(self, i: int) -> bytes:
        if i not in self.cache:
            a, b = i * self.BLOCK, min(self.size, (i + 1) * self.BLOCK) - 1
            r = self.client.get(self.url, headers={"Range": f"bytes={a}-{b}"})
            r.raise_for_status()
            self.cache[i] = r.content
        return self.cache[i]

    def read_range(self, off: int, n: int) -> bytes:
        if n > 4 * self.BLOCK:  # teselas grandes: una sola petición
            r = self.client.get(self.url, headers={"Range": f"bytes={off}-{off + n - 1}"})
            r.raise_for_status()
            return r.content
        out = bytearray()
        while n > 0:
            i, o = divmod(off, self.BLOCK)
            chunk = self._block(i)[o:o + n]
            if not chunk:
                break
            out += chunk
            off += len(chunk)
            n -= len(chunk)
        return bytes(out)

    def read(self, n=-1):
        if n is None or n < 0:
            n = self.size - self.pos
        data = self.read_range(self.pos, n)
        self.pos += len(data)
        return data

    def readinto(self, b):
        data = self.read(len(b))
        b[:len(data)] = data
        return len(data)


def read_window(url: str, transform: list[float], bounds: tuple[float, float, float, float], client: httpx.Client):
    """Devuelve (matriz, x0, y0, tamaño_pixel) para la ventana en coordenadas del raster (página completa, sin overviews)."""
    px, _, x_origin, _, py, y_origin = transform[:6]
    minx, miny, maxx, maxy = bounds
    c0, c1 = int(math.floor((minx - x_origin) / px)), int(math.ceil((maxx - x_origin) / px))
    r0, r1 = int(math.floor((maxy - y_origin) / py)), int(math.ceil((miny - y_origin) / py))
    f = RangeFile(url, client)
    with tifffile.TiffFile(f) as tif:
        page = tif.pages[0]
        tw, th = page.tilewidth, page.tilelength
        if not tw:
            raise SentinelError("El GeoTIFF no está organizado en teselas")
        tiles_x = math.ceil(page.imagewidth / tw)
        spp = page.samplesperpixel
        out = np.zeros((r1 - r0, c1 - c0) + ((spp,) if spp > 1 else ()), dtype=page.dtype)
        for ty in range(r0 // th, (r1 - 1) // th + 1):
            for tx in range(c0 // tw, (c1 - 1) // tw + 1):
                idx = ty * tiles_x + tx
                off, cnt = page.dataoffsets[idx], page.databytecounts[idx]
                data = f.read_range(off, cnt)
                arr = page.decode(data, idx)[0]
                arr = arr.reshape((th, tw, spp) if spp > 1 else (th, tw))
                ys, xs = ty * th, tx * tw
                a0, a1 = max(r0, ys), min(r1, ys + th)
                b0, b1 = max(c0, xs), min(c1, xs + tw)
                out[a0 - r0:a1 - r0, b0 - c0:b1 - c0] = arr[a0 - ys:a1 - ys, b0 - xs:b1 - xs]
    return out, x_origin + c0 * px, y_origin + r0 * py, px


@dataclass
class NdviResult:
    scene_id: str
    acquired: str
    scene_cloud_pct: float | None
    ndvi_mean: float | None
    ndvi_std: float | None
    valid_pixels: int
    area_pixels: int
    cloud_pct_area: float


def ndvi_for_item(item: dict, geom_wgs84, client: httpx.Client) -> NdviResult:
    props, assets = item["properties"], item["assets"]
    epsg = props.get("proj:epsg") or int(str(props.get("proj:code", "")).split(":")[-1])
    to_utm = Transformer.from_crs(4326, epsg, always_xy=True).transform
    g = shp_transform(to_utm, geom_wgs84)
    b = g.bounds
    red, x0, y0, px = read_window(assets["red"]["href"], assets["red"]["proj:transform"], b, client)
    nir, *_ = read_window(assets["nir"]["href"], assets["nir"]["proj:transform"], b, client)
    scl20, sx0, sy0, spx = read_window(assets["scl"]["href"], assets["scl"]["proj:transform"], b, client)
    rb, nb = assets["red"]["raster:bands"][0], assets["nir"]["raster:bands"][0]
    # Malla de centros de píxel a 10 m y máscara del polígono.
    rows, cols = red.shape
    xs = x0 + (np.arange(cols) + 0.5) * px
    ys = y0 + (np.arange(rows) + 0.5) * -px
    inside = np.array([[g.contains(Point(x, y)) for x in xs] for y in ys])
    # SCL a 20 m: se toma la celda que contiene cada píxel de 10 m.
    si = np.clip(((sy0 - ys) / spx).astype(int), 0, scl20.shape[0] - 1)
    sj = np.clip(((xs - sx0) / spx).astype(int), 0, scl20.shape[1] - 1)
    scl = scl20[np.ix_(si, sj)]
    r = red.astype(float) * rb.get("scale", 1e-4) + rb.get("offset", 0)
    n = nir.astype(float) * nb.get("scale", 1e-4) + nb.get("offset", 0)
    nodata = (red == 0) | (nir == 0)
    valid = inside & ~nodata & np.isin(scl, list(VALID_SCL)) & ((n + r) > 0)
    cloudy = inside & np.isin(scl, list(CLOUD_SCL))
    area_px = int(inside.sum())
    ndvi = np.where(valid, (n - r) / np.where(valid, n + r, 1), np.nan)
    v = ndvi[valid]
    return NdviResult(
        scene_id=item["id"], acquired=props["datetime"], scene_cloud_pct=props.get("eo:cloud_cover"),
        ndvi_mean=round(float(v.mean()), 4) if v.size else None, ndvi_std=round(float(v.std()), 4) if v.size else None,
        valid_pixels=int(valid.sum()), area_pixels=area_px,
        cloud_pct_area=round(100 * float(cloudy.sum()) / area_px, 1) if area_px else 100.0)


def search(geometry: dict, start: date, end: date, max_cloud: float = 70, limit: int = 200) -> list[dict]:
    body = {"collections": [COLLECTION], "intersects": geometry, "limit": limit,
            "datetime": f"{start.isoformat()}T00:00:00Z/{end.isoformat()}T23:59:59Z",
            "query": {"eo:cloud_cover": {"lt": max_cloud}}, "sortby": [{"field": "properties.datetime", "direction": "asc"}]}
    # Earth Search entrega como mucho unas centenas por página: se siguen los enlaces «next».
    # Un 502 o 503 pasajero se reintenta dos veces antes de rendirse.
    import time

    out: list[dict] = []
    url, page = STAC, dict(body, limit=min(limit, 250))
    for _ in range(40):
        for attempt in range(3):
            r = httpx.post(url, json=page, timeout=settings.external_timeout_s * 4)
            if r.status_code not in (429, 502, 503, 504) or attempt == 2:
                break
            time.sleep(3 * (attempt + 1))
        r.raise_for_status()
        data = r.json()
        out += data.get("features", [])
        nxt = next((ln for ln in data.get("links", []) if ln.get("rel") == "next"), None)
        if not nxt or len(out) >= limit:
            break
        url, page = nxt.get("href", url), nxt.get("body") or page
    return out[:limit]


def ndvi_series(geometry: dict, start: date, end: date, per_month: int = 2) -> list[NdviResult]:
    """Serie NDVI: hasta `per_month` escenas por mes, las de menor nubosidad, sobre el polígono."""
    geom = shape(geometry)
    items = search(geometry, start, end)
    by_month: dict[str, list[dict]] = {}
    for it in items:
        by_month.setdefault(it["properties"]["datetime"][:7], []).append(it)
    chosen = [it for m in sorted(by_month) for it in sorted(by_month[m], key=lambda i: i["properties"].get("eo:cloud_cover", 100))[:per_month]]
    out = []
    with httpx.Client(timeout=60, follow_redirects=True) as client:
        for it in chosen:
            try:
                out.append(ndvi_for_item(it, geom, client))
            except (httpx.HTTPError, SentinelError, KeyError, ValueError) as exc:
                raise SentinelError(f"Escena {it.get('id')}: {type(exc).__name__}: {exc}") from exc
    return out
