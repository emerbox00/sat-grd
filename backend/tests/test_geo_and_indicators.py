"""Pruebas unitarias de geometría y algoritmos (sin API)."""
from datetime import datetime, timedelta

import pytest
from shapely.geometry import LineString

from app import geo
from app.models import Observation
from app.services.alerts import priority
from app.services.indicators import ALGORITHMS, Ctx, catalog_index, load_catalog


def test_catalog_integrity():
    cat = load_catalog()["indicators"]
    required = {"code", "name", "domain", "category", "algorithm", "unit", "formula", "method", "source",
                "interpretation", "uncertainty", "validation_status", "limitations", "requirements", "implemented"}
    for ind in cat:
        assert required <= ind.keys(), ind["code"]
        assert ind["category"] in "ABCDEFGH"
        if ind["implemented"]:
            assert ind["algorithm"] in ALGORITHMS, ind["code"]


def test_geodesic_area_square_at_equator():
    g = geo.parse_geometry({"type": "Polygon", "coordinates": [[[0, 0], [0.01, 0], [0.01, 0.01], [0, 0.01], [0, 0]]]})
    m = geo.geodesic_metrics(g)
    # 0,01° × 0,01° en el ecuador ≈ 1113,2 m × 1105,7 m ≈ 123,1 ha
    assert m["area_m2"] / 1e4 == pytest.approx(123.1, rel=0.005)
    assert geo.metric_crs_for(g) == "EPSG:32631"


def test_metric_crs_south_and_wide():
    assert geo.metric_crs_for(geo.parse_geometry({"type": "Point", "coordinates": [-70.6, -33.4]})) == "EPSG:32719"
    wide = geo.parse_geometry({"type": "LineString", "coordinates": [[-80, 0], [-60, 5]]})
    assert geo.metric_crs_for(wide).startswith("+proj=laea")


@pytest.mark.parametrize("bad, msg", [
    ({"type": "Polygon", "coordinates": [[[11, -74], [11.1, -74], [11.1, 200], [11, -74]]]}, "fuera de rango"),
    ({"type": "Polygon", "coordinates": [[[0, 0], [1, 1], [1, 0], [0, 1], [0, 0]]]}, "inválida"),
    ({"type": "GeometryCollection", "geometries": []}, "no admitido"),
    ({"foo": 1}, "GeoJSON"),
])
def test_invalid_geometries(bad, msg):
    with pytest.raises(geo.GeometryError, match=msg):
        geo.parse_geometry(bad)


def test_line_displacement_parallel_offset():
    a = LineString([(-74.0, 11.0), (-73.99, 11.0)])
    # 0,0009° de latitud ≈ 99,5 m
    b = LineString([(-74.0, 11.0009), (-73.99, 11.0009)])
    crs = geo.metric_crs_for(a)
    d = geo.line_displacement(a, b, crs)
    assert d["mean_m"] == pytest.approx(99.5, abs=1.0)
    assert d["std_m"] < 1.0


class FakeArea:
    def __init__(self):
        self.id = "x"
        self.geometry = {"type": "Point", "coordinates": [-74, 11]}
        self.metric_crs = "EPSG:32618"
        self.baseline = {}
        self.indicators = []


def _ctx(values, start=datetime(2024, 1, 1), step=30, variable="desplazamiento_vertical_mm", **kw):
    ctx = Ctx.__new__(Ctx)
    ctx.area = FakeArea()
    ctx.now = start + timedelta(days=step * len(values))
    obs = [Observation(id=f"o{i}", area_id="x", kind="medicion", variable=variable, value=v, unit="mm",
                       acquisition_date=start + timedelta(days=step * i), quality="buena", superseded=False,
                       nature="observacion_original", cloud_cover_pct=kw.get("cc", [None] * len(values))[i])
           for i, v in enumerate(values)]
    ctx.current = obs
    from app.services.indicators import is_valid

    ctx.valid = [o for o in obs if is_valid(o)[0]]
    ctx.excluded = [{"id": o.id} for o in obs if not is_valid(o)[0]]
    ctx.area_geom = geo.parse_geometry(ctx.area.geometry)
    return ctx


def test_linear_rate_recovers_slope():
    days = [0, 60, 120, 180, 240, 300, 365.25]
    ctx = _ctx([0] * len(days))
    for o, d in zip(ctx.valid, days):
        o.acquisition_date = datetime(2024, 1, 1) + timedelta(days=d)
        o.value = -12.0 * d / 365.25  # −12 mm/año exactos
    r = ALGORITHMS["linear_rate"](ctx, catalog_index()["GEO-VEL-DESPL"])
    assert r.status == "ok"
    assert r.value == pytest.approx(-12.0, abs=1e-6)
    assert r.uncertainty == pytest.approx(0.0, abs=1e-6)


def test_linear_rate_insufficient_series():
    r = ALGORITHMS["linear_rate"](_ctx([1.0, 2.0]), catalog_index()["GEO-VEL-DESPL"])
    assert r.status == "datos_insuficientes"
    assert "≥ 3" in r.details["motivo"]


def test_quadratic_acceleration_and_requires_validation():
    t = [i * 0.25 for i in range(8)]  # años
    ctx = _ctx([0] * 8, step=1)
    for o, ti in zip(ctx.valid, t):
        o.acquisition_date = datetime(2024, 1, 1) + timedelta(days=ti * 365.25)
        o.value = 1.0 + 2.0 * ti + 3.0 * ti * ti  # a = 6 mm/año²
    r = ALGORITHMS["quadratic_accel"](ctx, catalog_index()["GEO-ACEL-DESPL"])
    assert r.value == pytest.approx(6.0, abs=1e-6)
    assert r.status == "requiere_validacion"


def test_cloudy_observation_excluded():
    ctx = _ctx([0.6, 0.1, 0.55], variable="ndvi_medio", cc=[5, 95, 5])
    r = ALGORITHMS["last_value"](ctx, catalog_index()["AGR-NDVI"])
    assert r.value == 0.55
    assert any(e["id"] == "o1" for e in ctx.excluded)


def test_ndvi_delta_season_mismatch_requires_validation():
    ctx = _ctx([0.7, 0.4], variable="ndvi_medio", step=120)
    r = ALGORITHMS["delta_baseline"](ctx, catalog_index()["AGR-NDVI-DELTA"])
    assert r.value == pytest.approx(-0.3)
    assert r.status == "requiere_validacion"
    assert "estacional" in r.details["advertencia"]


def test_priority_confirmed_critical_overrides():
    from app.models import Alert

    crit = Alert(level="critica", status="confirmada", occurrences=1, confidence="baja")
    many = Alert(level="alta", status="asignada", occurrences=10, confidence="alta")
    assert priority(crit)["puntuacion"] > priority(many)["puntuacion"]
    assert priority(crit)["regla_de_seguridad"]
    assert "probabilidad" in priority(many)["nota"]
