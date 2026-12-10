"""Factores del pasado: lluvias, rachas secas, sequías, calor, vientos, crecientes, oleaje, sismos, ENSO, focos y
cicatrices. Las fuentes se simulan con series que tienen episodios conocidos."""
from datetime import date, datetime, timedelta

import numpy as np
import pytest

from app.config import settings
from app.db import SessionLocal
from app.models import Area, HistoryJob, Observation
from app.services import history, narrative, past_factors
from app.services.indicators import run_analysis

START = date(1980, 1, 1)


def _days(end: date) -> list[str]:
    return [(START + timedelta(days=i)).isoformat() for i in range((end - START).days + 1)]


def fake(params_seen: list | None = None):
    rng = np.random.default_rng(7)

    def get(url, params=None, text=False):
        if params_seen is not None:
            params_seen.append(url)
        if url == past_factors.ARCHIVE:
            t = _days(date.fromisoformat(params["end_date"]))
            N = len(t)
            p = list(rng.exponential(4, N))
            for i in range(200, N, 3000):       # aguaceros cada ~8 años
                p[i:i + 3] = [150.0, 120.0, 90.0]
            for i in range(5000, N, 4000):      # rachas secas largas
                p[i:i + 70] = [0.0] * 70
            tx = [31 + 2 * np.sin(2 * np.pi * k / 365) + 0.00005 * k + rng.normal(0, 0.5) for k in range(N)]
            for i in range(1000, N, 5000):
                tx[i:i + 4] = [40.0] * 4
            g = list(rng.gamma(4, 8, N))
            for i in range(800, N, 3500):
                g[i] = 160.0
            return {"daily": {"time": t, "precipitation_sum": p, "et0_fao_evapotranspiration": [4.0] * N,
                              "temperature_2m_max": tx, "wind_gusts_10m_max": g}}
        if "flood-api" in url:
            t = [(date(1984, 1, 1) + timedelta(days=i)).isoformat() for i in range((date.fromisoformat(params["end_date"]) - date(1984, 1, 1)).days + 1)]
            q = list(rng.gamma(2, 40, len(t)))
            return {"daily": {"time": t, "river_discharge": q}}
        if "marine-api" in url:
            t = _days(date.fromisoformat(params["end_date"]))
            return {"latitude": params["latitude"], "longitude": params["longitude"],
                    "daily": {"time": t, "wave_height_max": list(rng.gamma(4, 0.3, len(t)))}}
        if url == past_factors.USGS:
            return {"features": [
                {"properties": {"mag": 6.4, "time": datetime(1999, 1, 25).timestamp() * 1000},
                 "geometry": {"coordinates": [-75.5, 11.2, 30]}},
                {"properties": {"mag": 4.8, "time": datetime(2015, 3, 10).timestamp() * 1000},
                 "geometry": {"coordinates": [-74.9, 11.1, 12]}}]}
        if url == past_factors.ONI:
            rows = ["SEAS  YR   TOTAL   ANOM"]
            seasons = list(past_factors.SEASON_MONTH)
            for y in range(1979, 2027):
                for k, s in enumerate(seasons):
                    anom = -1.2 if y in (1988, 2010, 2021, 2026) else 1.5 if y in (1997, 2015) else 0.1
                    rows.append(f"{s} {y} 26.0 {anom}")
            return "\n".join(rows)
        if "firms" in url:
            return ("latitude,longitude,bright_ti4,scan,track,acq_date,acq_time,satellite,instrument,confidence,version,bright_ti5,frp,daynight\n"
                    "11.004,-74.794,330,0.4,0.4,2026-03-02,0612,N,VIIRS,n,2.0,290,5.1,N\n")
        raise AssertionError(url)
    return get


def test_cada_factor(monkeypatch):
    monkeypatch.setattr(past_factors, "_get", fake())
    c = past_factors.climate_daily(11.0, -74.8, date(2026, 12, 10))
    r = past_factors.f_lluvias(c)
    assert sum(e["tipo"] == "aguacero" for e in r["eventos"]) >= 5 and "aguaceros" in r["resumen"]
    assert max(e["magnitud"] for e in past_factors.f_rachas_secas(c)["eventos"]) >= 70
    assert past_factors.f_calor(c)["tendencia_c_decada"] > 0
    assert max(e["magnitud"] for e in past_factors.f_vientos(c)["eventos"]) == 160
    seq = past_factors.f_sequias(c)
    assert "sequías" in seq["resumen"]
    cre = past_factors.f_crecientes(11.0, -74.8, date(2026, 12, 10))
    assert cre["eventos"] and cre["q2_m3s"] > 0
    assert past_factors.f_oleaje(11.0, -74.8, date(2026, 12, 10))["eventos"]
    s = past_factors.f_sismos(11.0, -74.8, date(2026, 12, 10))
    assert s["eventos"][1]["magnitud"] == 6.4 or s["eventos"][0]["magnitud"] == 6.4
    e = past_factors.f_enso(date(2026, 12, 10))
    assert e["fase_actual"] == "La Niña" and any(x["tipo"] == "nino" for x in e["eventos"])


def test_trabajo_del_pasado_y_el_informe(client, analyst, make_area, monkeypatch):
    monkeypatch.setattr(past_factors, "_get", fake())
    monkeypatch.setattr(settings, "firms_map_key", "clave")
    monkeypatch.setattr(history, "start", history.run_job)  # síncrono en las pruebas
    a = make_area(domain="hidrologia", name="Ciénaga con historia")
    st = client.get(f"/api/areas/{a['id']}/historico", headers=analyst).json()
    assert "crecientes" in st["factores_sugeridos"] and "hidrologia" in st["factores"]["oleaje"]["dominios"]
    # Solo registros del pasado: corre aunque el área sea grande para las imágenes.
    r = client.post(f"/api/areas/{a['id']}/historico", json={"desde_anio": 2020, "analisis": ["lluvias", "crecientes", "sismos", "enso", "oleaje", "focos"]},
                    headers=analyst)
    assert r.status_code == 202, r.text
    with SessionLocal() as db:
        job = db.get(HistoryJob, r.json()["id"])
        assert job.status == "terminado", job.message
        assert "6 de 6 registros del pasado" in job.message
        o = db.query(Observation).filter_by(area_id=a["id"], variable="pasado_crecientes").one()
        assert o.details["dominios"] and o.details["eventos"] and o.value == len(o.details["eventos"])
        area = db.get(Area, a["id"])
        run_analysis(db, area, "prueba")
        inf = narrative.build(db, area)
        db.rollback()
    cambio = " ".join(p["texto"] for p in inf["secciones"][1]["parrafos"])
    assert "veces la crecida de 2 años" in cambio and "sismos" in cambio
    escen = " ".join(p["texto"] for p in inf["secciones"][2]["parrafos"])
    assert "fase La Niña" in escen and "una cada" in escen
    assert any("plan de respuesta a crecientes" in x["accion"] for x in inf["recomendaciones"])
    # Repetir reemplaza el cálculo anterior en vez de duplicarlo.
    client.post(f"/api/areas/{a['id']}/historico", json={"desde_anio": 2020, "analisis": ["crecientes"]}, headers=analyst)
    with SessionLocal() as db:
        vig = db.query(Observation).filter_by(area_id=a["id"], variable="pasado_crecientes", superseded=False).count()
        assert vig == 1


def test_cicatrices_y_coincidencias(client, analyst, make_area, monkeypatch):
    a = make_area(domain="geodinamica", name="Ladera con cicatriz")
    base = datetime(2024, 1, 15)
    with SessionLocal() as db:
        area = db.get(Area, a["id"])
        from app.services.hazards import add_obs
        for k in range(8):
            when = base + timedelta(days=30 * k)
            scar = k >= 5
            add_obs(db, area, None, "suelo_desnudo_pct", 25.0 if scar else 5.0, "%", "sentinel2", "prueba", {}, "medicion_calculada", when)
            add_obs(db, area, None, "ndvi_medio", 0.45 if scar else 0.7, "adimensional", "sentinel2", "prueba", {}, "medicion_calculada", when)
        # Un aguacero justo antes del salto
        add_obs(db, area, None, "pasado_lluvias", 1.0, "eventos", "meteo", "Desde 1980 hubo 1 aguacero.",
                {"eventos": [{"fecha": "2024-06-01", "tipo": "aguacero", "magnitud": 210, "unidad": "mm", "texto": "Aguacero: 210 mm en 3 días"}]},
                "estimacion", datetime(2026, 12, 1))
        r = past_factors.f_cicatrices(db, area)
        assert len(r["eventos"]) == 1 and r["eventos"][0]["fecha"].startswith("2024-06")
        db.commit()
        run_analysis(db, area, "prueba")
        inf = narrative.build(db, area)
        db.rollback()
    cambio = " ".join(p["texto"] for p in inf["secciones"][1]["parrafos"])
    assert "el suelo desnudo subió de 5 % a 25 %" in cambio and "aguacero: 210 mm" in cambio


def test_rechaza_factor_desconocido(client, analyst, make_area):
    a = make_area()
    r = client.post(f"/api/areas/{a['id']}/historico", json={"desde_anio": 2020, "analisis": ["tsunamis"]}, headers=analyst)
    assert r.status_code == 422
