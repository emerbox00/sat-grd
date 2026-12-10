"""Condiciones favorables a deslizamiento: pendiente, lluvia frente al umbral local y señales de campo."""
from datetime import date, timedelta

import numpy as np
import pytest

from app.db import SessionLocal
from app.models import Area, Observation
from app.services import landslide
from app.services.indicators import run_analysis
from tests.test_evidencia_verificable import capture


def _plane(deg_x: float):
    """Elevaciones de un plano inclinado deg_x grados hacia el este."""
    def fake(points):
        lon0 = points[0][0]
        m = 111_320 * np.cos(np.radians(points[0][1]))
        return [float((p[0] - lon0) * m * np.tan(np.radians(deg_x))) for p in points]
    return fake


def test_pendiente_de_un_plano(monkeypatch):
    monkeypatch.setattr(landslide, "elevations", _plane(20))
    s = landslide.slope_stats({"type": "Polygon", "coordinates": [[[-74.8, 11], [-74.79, 11], [-74.79, 11.01], [-74.8, 11.01], [-74.8, 11]]]})
    assert s["media_grados"] == pytest.approx(20, abs=0.5) and s["aplica"] is True
    monkeypatch.setattr(landslide, "elevations", _plane(2))
    # Un punto: la malla se amplía alrededor para tener con qué calcular.
    s = landslide.slope_stats({"type": "Point", "coordinates": [-74.8, 11]})
    assert s["max_grados"] < landslide.FLAT_MAX_DEG and s["aplica"] is False and s["puntos"] >= 9


def _fake_get(history_mm: float, recent: list[float], forecast: list[float]):
    def fake(url, params):
        if url == landslide.ARCHIVE:
            start, end = date.fromisoformat(params["start_date"]), date.fromisoformat(params["end_date"])
            n = (end - start).days + 1
            rng = np.random.default_rng(1)
            vals = [float(v) for v in rng.exponential(history_mm, n)]
            return {"daily": {"precipitation_sum": vals}}
        today = date.today()
        times = [(today - timedelta(days=len(recent) - i)).isoformat() for i in range(len(recent))]
        times += [(today + timedelta(days=i)).isoformat() for i in range(len(forecast))]
        return {"utc_offset_seconds": 0, "daily": {"time": times, "precipitation_sum": recent + forecast}}
    return fake


def test_indice_de_lluvia(monkeypatch):
    monkeypatch.setattr(landslide, "_get", _fake_get(5, [0.0] * 28 + [60, 70, 80], [10, 5, 0]))
    with SessionLocal() as db:
        thr = landslide.thresholds(db, 11.0, -74.8)
        db.rollback()
    assert thr["3"] > 0 and thr["30"] > thr["3"]
    r = landslide.rain_index(thr, landslide.recent_rain(11.0, -74.8))
    w3 = next(w for w in r["ventanas"] if w["dias"] == 3)
    assert w3["mm"] == 210.0 and r["indice"] >= 1 and r["ventana_mayor"] == 3
    assert r["pronostico_3_dias_mm"] == 15.0
    assert "por encima" in landslide.rain_summary(r)


def test_flujo_area_inclinada_y_plana(client, analyst, make_area, monkeypatch):
    monkeypatch.setattr(landslide, "_get", _fake_get(5, [0.0] * 28 + [60, 70, 80], [0, 0, 0]))
    monkeypatch.setattr(landslide, "elevations", _plane(25))
    a = make_area(domain="geodinamica", name="Ladera de prueba")
    assert {"GEO-PENDIENTE", "GEO-LLUVIA-ACUM", "GEO-SENALES-CAMPO"} <= set(a["indicators"])
    with SessionLocal() as db:
        out = landslide.run_due(db)
        assert out["fallidas"] == 0
        area = db.get(Area, a["id"])
        res = {r.indicator_code: r for r in run_analysis(db, area, "prueba").results}
        assert res["GEO-PENDIENTE"].status == "ok" and res["GEO-PENDIENTE"].value == pytest.approx(25, abs=0.5)
        assert res["GEO-LLUVIA-ACUM"].status == "ok" and res["GEO-LLUVIA-ACUM"].value >= 1
        assert "alto aquí" in res["GEO-LLUVIA-ACUM"].details["resumen"]
        assert res["GEO-SENALES-CAMPO"].status == "datos_insuficientes"
        # Una segunda pasada el mismo día no repite la lluvia.
        assert landslide.update_area(db, area) == []
        db.commit()

    monkeypatch.setattr(landslide, "elevations", _plane(1))
    p = make_area(domain="geodinamica", name="Llano de prueba")
    with SessionLocal() as db:
        landslide.run_due(db)
        area = db.get(Area, p["id"])
        res = {r.indicator_code: r for r in run_analysis(db, area, "prueba").results}
        assert res["GEO-LLUVIA-ACUM"].status == "no_aplica" and res["GEO-LLUVIA-ACUM"].value is None
        db.commit()

    # Una señal de campo en el llano vuelve a activar el seguimiento de la lluvia.
    r, _, _ = capture(client, analyst, p["id"], signals="grietas_suelo,inclinados")
    assert r.status_code == 201, r.text
    with SessionLocal() as db:
        area = db.get(Area, p["id"])
        res = {r.indicator_code: r for r in run_analysis(db, area, "prueba").results}
        assert res["GEO-SENALES-CAMPO"].value == 2
        assert "Grietas nuevas en el suelo" in res["GEO-SENALES-CAMPO"].details["resumen"]
        assert res["GEO-LLUVIA-ACUM"].status == "ok"
        sig = db.query(Observation).filter_by(area_id=p["id"], variable="senales_deslizamiento").one()
        assert sig.details["senales"] == ["grietas_suelo", "inclinados"]
        db.rollback()


def test_senal_desconocida(client, analyst, make_area):
    a = make_area(domain="geodinamica")
    r, _, _ = capture(client, analyst, a["id"], signals="ovnis")
    assert r.status_code == 422
