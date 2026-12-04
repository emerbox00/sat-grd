"""Análisis del pasado: se prueba con escenas grabadas; el servidor nunca rellena meses sin dato."""
import io

import pytest
from PIL import Image

from app.services import history, sentinel
from tests.conftest import square


def _item(day, cloud, sid=None):
    return {"id": sid or f"S2_{day}_{cloud}", "properties": {"datetime": f"{day}T15:30:00Z", "eo:cloud_cover": cloud}}


def test_una_escena_por_mes_la_menos_nublada():
    items = [_item("2024-01-03", 40), _item("2024-01-18", 5), _item("2024-02-07", 70), _item("2024-03-01", 12)]
    picked = history.pick_scenes(items)
    assert [p["properties"]["datetime"][:10] for p in picked] == ["2024-01-18", "2024-02-07", "2024-03-01"]


def _jpeg():
    b = io.BytesIO()
    Image.new("RGB", (8, 8), (20, 80, 120)).save(b, "JPEG")
    return b.getvalue()


@pytest.fixture
def fake_scenes(monkeypatch):
    items = [_item("2024-01-18", 5), _item("2024-02-07", 90), _item("2024-03-01", 12)]
    monkeypatch.setattr(sentinel, "search", lambda *a, **k: items)

    def fake_analyze(item, geom, analyses, client):
        day = item["properties"]["datetime"]
        if item["properties"]["eo:cloud_cover"] > 80:  # escena tapada: sin valores, como haría el cálculo real
            return {"scene_id": item["id"], "fecha": day, "nubes_pct": 95.0, "pixeles_limpios": 3, "pixeles_area": 900}
        x0, y0 = geom.bounds[:2]
        return {"scene_id": item["id"], "fecha": day, "nubes_pct": 2.0, "pixeles_limpios": 880, "pixeles_area": 900,
                "ndvi": 0.61, "agua_ha": 1.5, "suelo_pct": 8.0,
                "orilla": {"type": "LineString", "coordinates": [[x0, y0], [x0 + .001, y0 + .001]]},
                "imagen": _jpeg(), "imagen_bounds": list(geom.bounds)}

    monkeypatch.setattr(history, "analyze_scene", fake_analyze)
    monkeypatch.setattr(history, "start", history.run_job)  # síncrono en las pruebas


def test_analisis_del_pasado_registra_mediciones_y_evidencia(client, analyst, make_area, fake_scenes):
    a = make_area(domain="riesgos", name="Pasado de prueba")
    r = client.post(f"/api/areas/{a['id']}/historico", json={"desde_anio": 2024,
                    "analisis": ["verdor", "agua", "orilla", "suelo"]}, headers=analyst)
    assert r.status_code == 202, r.text
    st = client.get(f"/api/areas/{a['id']}/historico", headers=analyst).json()
    job = st["trabajos"][0]
    assert job["estado"] == "terminado", job
    assert job["total"] == 3 and job["resumen"]["sin_dato"] == 1 and job["resumen"]["verdor"] == 2
    obs = client.get(f"/api/areas/{a['id']}/observations", headers=analyst).json()
    obs = obs.get("items", obs) if isinstance(obs, dict) else obs
    variables = sorted(o["variable"] for o in obs)
    assert variables.count("ndvi_medio") == 2 and variables.count("linea_costa") == 2
    assert all(o["origin"] == "sentinel2" for o in obs)
    assert not any(o["acquisition_date"].startswith("2024-02") for o in obs)  # el mes nublado queda vacío
    # Repetir no duplica escenas ya analizadas.
    client.post(f"/api/areas/{a['id']}/historico", json={"desde_anio": 2024, "analisis": ["verdor"]}, headers=analyst)
    obs2 = client.get(f"/api/areas/{a['id']}/observations", headers=analyst).json()
    obs2 = obs2.get("items", obs2) if isinstance(obs2, dict) else obs2
    assert len(obs2) == len(obs)


def test_rechaza_areas_grandes_y_analisis_desconocidos(client, analyst, make_area, viewer):
    big = make_area(name="Área grande", geometry=square(-74.8, 11.0, 0.03))  # ~6,6 km de lado
    r = client.post(f"/api/areas/{big['id']}/historico", json={"desde_anio": 2020, "analisis": ["verdor"]},
                    headers=analyst)
    assert r.status_code == 422 and "km²" in r.json()["detail"]
    small = make_area(name="Área chica")
    r = client.post(f"/api/areas/{small['id']}/historico", json={"desde_anio": 2020, "analisis": ["edificado"]},
                    headers=analyst)
    assert r.status_code == 422
    r = client.post(f"/api/areas/{small['id']}/historico", json={"desde_anio": 2020, "analisis": ["verdor"]},
                    headers=viewer)
    assert r.status_code == 403
