"""Amenazas que se vigilan en un área: qué indicadores, fuentes, análisis de satélite y factores del pasado activan.

El catálogo está en catalog/amenazas.json. Cada amenaza pertenece a un dominio; un área tiene un dominio y una o
varias amenazas de ese dominio. Al elegirlas, el área suma lo que cada amenaza necesita sin perder lo que ya medía.
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

CATALOG = Path(__file__).resolve().parent.parent / "catalog" / "amenazas.json"


@lru_cache
def catalog() -> list[dict]:
    return json.loads(CATALOG.read_text(encoding="utf-8"))["amenazas"]


def index() -> dict[str, dict]:
    return {h["codigo"]: h for h in catalog()}


def of_domain(domain: str) -> list[dict]:
    return [h for h in catalog() if h["dominio"] == domain]


def check(domain: str, codes: list[str]) -> list[str]:
    """Códigos válidos y sin repetir, en el orden del catálogo. ValueError si alguno no existe o es de otro dominio."""
    idx = index()
    bad = [c for c in codes if c not in idx]
    if bad:
        raise ValueError(f"Amenazas desconocidas: {', '.join(bad)}")
    other = [idx[c]["nombre"] for c in codes if idx[c]["dominio"] != domain]
    if other:
        raise ValueError(f"Estas amenazas no son del dominio elegido: {', '.join(other)}")
    wanted = set(codes)
    return [h["codigo"] for h in catalog() if h["codigo"] in wanted]


def _union(codes: list[str], key: str) -> list[str]:
    idx = index()
    return list(dict.fromkeys(x for c in codes if c in idx for x in idx[c][key]))


def indicators_for(codes: list[str]) -> list[str]:
    return _union(codes, "indicadores")


def satellite_for(codes: list[str]) -> list[str]:
    return _union(codes, "satelite")


def factors_for(codes: list[str]) -> list[str]:
    return _union(codes, "factores")


def sources_for(indicators: list[str]) -> list[str]:
    from .indicators import load_domains

    d = load_domains()
    per = d["fuentes_por_indicador"]
    return list(dict.fromkeys([*d["siempre"], *(s for i in indicators for s in per.get(i, []))]))


def apply(area, codes: list[str]) -> dict:
    """Fija las amenazas del área y le suma sus indicadores y fuentes (los que ya tenía se conservan, para no
    perder la serie). Devuelve lo que se agregó."""
    codes = check(area.domain, codes)
    before_ind, before_src = list(area.indicators or []), list(area.source_codes or [])
    inds = list(dict.fromkeys([*before_ind, *indicators_for(codes)]))
    srcs = list(dict.fromkeys([*before_src, *sources_for(indicators_for(codes))]))
    area.hazards, area.indicators, area.source_codes = codes, inds, srcs
    return {"indicadores": [i for i in inds if i not in before_ind], "fuentes": [s for s in srcs if s not in before_src]}
