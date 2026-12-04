"""Clima y relieve: se prueban con respuestas grabadas; nunca se inventan valores si la fuente falla."""
from datetime import date, timedelta

import pytest

from app.services import external


def _fake_get(url, params):
    if url == external.ARCHIVE:
        start, end = date.fromisoformat(params["start_date"]), date.fromisoformat(params["end_date"])
        days = [(start + timedelta(days=i)).isoformat() for i in range((end - start).days + 1)]
        n = len(days)
        return {"latitude": 10.95, "longitude": -74.8, "elevation": 12.0, "daily": {
            "time": days, "precipitation_sum": [10.0 if i % 10 == 0 else 0.0 for i in range(n)],
            "temperature_2m_max": [32.0] * n, "temperature_2m_min": [24.0] * n,
            "et0_fao_evapotranspiration": [5.0] * n}}
    if url == external.FORECAST:
        days = [(date.today() + timedelta(days=i)).isoformat() for i in range(7)]
        return {"daily": {"time": days, "precipitation_sum": [1.0] * 7, "precipitation_probability_max": [40] * 7,
                          "temperature_2m_max": [33.0] * 7}}
    if url == external.ELEVATION:
        lats = params["latitude"].split(",")
        return {"elevation": [round(float(x) * 100 % 50, 1) for x in lats]}
    raise AssertionError(url)


@pytest.fixture
def fake_sources(monkeypatch):
    monkeypatch.setattr(external, "_get", _fake_get)


def test_clima_resume_lluvia_y_cita_la_fuente(client, analyst, make_area, fake_sources):
    a = make_area(domain="urbano", name="Clima de prueba")
    end = date.today() - timedelta(days=10)
    r = client.get(f"/api/areas/{a['id']}/clima", params={"desde": (end - timedelta(days=99)).isoformat(),
                                                           "hasta": end.isoformat()}, headers=analyst)
    assert r.status_code == 200, r.text
    c = r.json()
    assert len(c["diario"]) == 100 and c["resumen"]["lluvia_total_mm"] == 100.0
    assert c["resumen"]["dias_con_lluvia"] == 10 and c["resumen"]["max_3_dias"]["mm"] == 10.0
    assert len(c["pronostico_7_dias"]) == 7
    assert "Open-Meteo" in c["atribucion"] and c["limitaciones"] and c["consultado_en"].endswith("Z")


def test_relieve_da_perfil_y_estadisticas(client, analyst, make_area, fake_sources):
    a = make_area(domain="infraestructura", name="Relieve de prueba",
                  geometry={"type": "LineString", "coordinates": [[-74.80, 10.95], [-74.79, 10.96]]})
    r = client.get(f"/api/areas/{a['id']}/relieve", headers=analyst)
    assert r.status_code == 200, r.text
    d = r.json()
    assert len(d["perfil"]) == 80 and d["perfil"][0]["distancia_m"] == 0
    assert d["perfil"][-1]["distancia_m"] == pytest.approx(1550, rel=0.05)
    s = d["estadisticas"]
    assert s["min_m"] <= s["media_m"] <= s["max_m"] and "GLO-90" in d["fuente"]


def test_fuente_caida_responde_502_sin_datos(client, analyst, make_area, monkeypatch):
    def down(url, params):
        raise external.ExternalError("Sin respuesta de prueba")

    monkeypatch.setattr(external, "_get", down)
    a = make_area(domain="agricultura", name="Sin red")
    for path in ("clima", "relieve"):
        r = client.get(f"/api/areas/{a['id']}/{path}", headers=analyst)
        assert r.status_code == 502 and "Sin respuesta" in r.json()["detail"]


def test_verificacion_de_fuentes_nuevas(client, analyst, monkeypatch, fake_sources):
    names = {s["code"]: s for s in client.get("/api/sources", headers=analyst).json()}
    assert names["meteo"]["adapter"] == "open_meteo" and names["dem"]["adapter"] == "copernicus_dem"
    for code in ("meteo", "dem"):
        r = client.post(f"/api/sources/{code}/check", headers=analyst)
        assert r.status_code == 200 and r.json()["last_status"] == "conectada", r.text
