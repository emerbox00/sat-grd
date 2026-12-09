"""Evolución del fenómeno, año por año (para el PDF del expediente).

Es el mismo cálculo de frontend/src/evolution.ts, que dibuja la gráfica en OBSERVAR y en VERIFICAR. Las dos
versiones se prueban con el mismo archivo de ejemplo (frontend/src/__fixtures__/evolucion.json).

Orilla: en cada perfil, la mediana de las fechas de un mismo año, con signo positivo hacia el mar.
Otros indicadores: mediana, mínimo y máximo de las imágenes de cada año.
"""
from __future__ import annotations

from datetime import datetime


def _median(v: list[float]) -> float:
    s = sorted(v)
    m = len(s) // 2
    return s[m] if len(s) % 2 else (s[m - 1] + s[m]) / 2


def _r(v: float, nd: int) -> float:
    # Igual que Math.round de JavaScript (la mitad sube), no el redondeo bancario de Python.
    f = 10 ** nd
    from math import floor
    return floor(v * f + 0.5) / f


def profiles_by_year(coast: dict | None) -> dict | None:
    ser = [s for s in (coast or {}).get("series", []) if s.get("perfiles") and s.get("perfil_m")]
    if not coast or not ser:
        return None
    k = max(len(s["perfil_m"]) for s in ser)
    spacing = coast.get("espaciado_m") or 50
    signed = coast.get("con_signo") is not False
    by: dict[int, list[dict]] = {}
    for s in ser:
        by.setdefault(int(s["fecha"][:4]), []).append(s)
    years = []
    for year in sorted(by):
        rows = by[year]
        y = []
        for i in range(k):
            v = [r["perfil_m"][i] for r in rows if i < len(r["perfil_m"]) and r["perfil_m"][i] is not None]
            y.append(_r(-_median(v) if signed else _median(v), 1) if v else None)
        years.append({"year": year, "n": len(rows), "y": y})
    return {"x": [(i + 0.5) * spacing for i in range(k)], "years": years, "signed": signed,
            "base": coast.get("linea_base") or ser[0]["fecha"], "spacing": spacing}


def robust_range(vals: list[float]) -> tuple[float, float, bool]:
    if not vals:
        return -1.0, 1.0, False
    s = sorted(vals)
    q = lambda p: s[min(len(s) - 1, max(0, int(_r(p * (len(s) - 1), 0))))]  # noqa: E731
    lo, hi = min(0.0, q(0.02)), max(0.0, q(0.98))
    pad = (hi - lo) * 0.12 or 5
    lo, hi = lo - pad, hi + pad
    return lo, hi, s[0] < lo or s[-1] > hi


def plot_frame(vals: list[float], x1: float, ex: float, pw: float, min_h: float = 170, max_h: float = 420) -> dict:
    """Igual que plotFrame de evolution.ts: marco con proporción conocida (ex = ampliación vertical, 1 = escala real)."""
    k = (pw / x1) * ex
    all_ = vals or [0.0]
    lo, hi = min(0.0, *all_), max(0.0, *all_)
    span = (hi - lo) * 1.1 or 10
    clipped = False
    if span * k > max_h:
        lo, hi, _ = robust_range(all_)
        span = hi - lo
        if span * k > max_h:
            span = max_h / k
        clipped = any(v < (lo + hi) / 2 - span / 2 or v > (lo + hi) / 2 + span / 2 for v in all_)
    h = max(min_h, min(max_h, span * k))
    span = h / k
    c = (lo + hi) / 2
    return {"lo": c - span / 2, "hi": c + span / 2, "h": h, "clipped": clipped}


def yearly(points: list[tuple[datetime, float]]) -> list[dict]:
    by: dict[int, list[float]] = {}
    for t, v in points:
        by.setdefault(t.year, []).append(v)
    return [{"year": y, "n": len(v), "med": _r(_median(v), 3), "lo": min(v), "hi": max(v)} for y, v in sorted(by.items())]


YEAR_COLORS = ["#7c3aed", "#2563eb", "#0891b2", "#059669", "#65a30d", "#d97706", "#ea580c", "#dc2626", "#db2777"]


def year_color(i: int, total: int) -> str:
    if total <= 1:
        return YEAR_COLORS[3]
    j = _r((i / max(total - 2, 1)) * (len(YEAR_COLORS) - 1), 0)
    return YEAR_COLORS[min(int(j), len(YEAR_COLORS) - 1)]
