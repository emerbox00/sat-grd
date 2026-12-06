"""Pruebas de API: flujo completo de los criterios de aceptación, errores y ausencia de datos."""
import io
import json
from datetime import datetime, timedelta

import httpx
from fastapi.testclient import TestClient

from app.main import app
from app.security import hash_password
from tests.conftest import square

NOW = datetime.utcnow().replace(microsecond=0)


def iso(days_ago):
    return (NOW - timedelta(days=days_ago)).isoformat()


def obs(client, h, area_id, days_ago, value, variable="desplazamiento_vertical_mm", **kw):
    body = {"kind": kw.pop("kind", "medicion"), "variable": variable, "value": value, "unit": kw.pop("unit", "mm"),
            "acquisition_date": iso(days_ago), "quality": kw.pop("quality", "buena"), **kw}
    r = client.post(f"/api/areas/{area_id}/observations", json=body, headers=h)
    assert r.status_code == 201, r.text
    return r.json()


def test_auth(client):
    assert client.get("/api/areas").status_code == 401
    assert client.get("/api/areas", headers={"Authorization": "Bearer basura.firma"}).status_code == 401
    r = client.post("/api/auth/login", json={"email": "analista@satgrd.local", "password": "mal"})
    assert r.status_code == 401


def test_viewer_cannot_write(client, viewer):
    r = client.post("/api/areas", json={"name": "X área", "domain": "otro", "geometry": square(0, 0, 0.01)},
                    headers=viewer)
    assert r.status_code == 403
    assert client.get("/api/areas", headers=viewer).status_code == 200


def test_area_validation_errors(client, analyst):
    r = client.post("/api/areas", json={"name": "Invertida", "domain": "otro",
                                        "geometry": {"type": "Point", "coordinates": [11.0, -174.8]}}, headers=analyst)
    assert r.status_code == 422 and "rango" in r.json()["detail"]
    r = client.post("/api/areas", json={"name": "Dominio", "domain": "inventado", "geometry": square(0, 0, 0.01)},
                    headers=analyst)
    assert r.status_code == 422 and r.json()["errores"]
    r = client.post("/api/areas", json={"name": "Fechas", "domain": "otro", "geometry": square(0, 0, 0.01),
                                        "monitoring_start": "2026-01-01T00:00:00", "monitoring_end": "2025-01-01T00:00:00"},
                    headers=analyst)
    assert r.status_code == 422


def test_empty_area_has_no_fabricated_values(client, analyst, make_area):
    a = make_area(domain="agricultura", name="Vacía")
    assert a["metric_crs"] == "EPSG:32618"
    assert a["metrics"]["area_m2"] > 0
    res = {r["indicator_code"]: r for r in client.get(f"/api/areas/{a['id']}/indicators", headers=analyst).json()}
    assert res["GEN-SUPERFICIE"]["status"] == "ok"
    for code in ("CAL-DIAS-ULTIMA-OBS", "AGR-NDVI", "AGR-NDVI-DELTA"):
        assert res[code]["status"] == "datos_insuficientes" and res[code]["value"] is None
    assert client.get(f"/api/areas/{a['id']}/observations", headers=analyst).json() == []
    assert client.get(f"/api/areas/{a['id']}/variables", headers=analyst).json() == []
    r = client.get(f"/api/areas/{a['id']}/expediente.pdf", headers=analyst)
    assert r.status_code == 200 and r.content.startswith(b"%PDF")
    assert client.post(f"/api/areas/{a['id']}/analysis", headers=analyst).json()["alerts"] == []


def test_full_workflow(client, analyst, admin, make_area):
    # 3-4. Crear área con metadatos
    a = make_area(domain="geodinamica", name="Ladera de prueba", responsible="Ing. Pérez", periodicity_days=90,
                  purpose="Control de desplazamiento")
    aid = a["id"]
    assert a["code"].startswith("AR-") and a["geometry_type"] == "Polygon"
    # 10. Umbral configurable
    r = client.post(f"/api/areas/{aid}/rules", json={"name": "Desplazamiento > 10 mm", "indicator_code": "INF-DESPL-VERTICAL",
                                                     "operator": "abs_gt", "threshold": 10, "level": "alta"}, headers=analyst)
    assert r.status_code == 201
    r = client.post(f"/api/areas/{aid}/rules", json={"name": "No activo", "indicator_code": "AGR-NDVI",
                                                     "operator": "gt", "threshold": 1, "level": "alta"}, headers=analyst)
    assert r.status_code == 422
    # 5-6. Dos observaciones con fechas distintas
    o1 = obs(client, analyst, aid, 200, 0.0, uncertainty=1.0)
    assert o1["alerts"] == []
    o2 = obs(client, analyst, aid, 100, -14.0, uncertainty=1.5)
    assert len(o2["alerts"]) == 1
    alert_id = o2["alerts"][0]["id"]
    # 9. Indicadores calculados con incertidumbre propagada
    res = {r["indicator_code"]: r for r in client.get(f"/api/areas/{aid}/indicators", headers=analyst).json()}
    d = res["INF-DESPL-VERTICAL"]
    assert d["value"] == -14.0 and abs(d["uncertainty"] - (1 + 1.5**2) ** 0.5) < 1e-9
    assert set(d["input_observation_ids"]) == {o1["observation"]["id"], o2["observation"]["id"]}
    assert res["GEO-VEL-DESPL"]["status"] == "datos_insuficientes"
    # Reproducible y sin duplicados
    again = client.post(f"/api/areas/{aid}/analysis", headers=analyst).json()
    assert again["alerts"] == []
    o3 = obs(client, analyst, aid, 10, -18.0)
    assert [x["id"] for x in o3["alerts"]] == [alert_id]
    al = client.get(f"/api/alerts/{alert_id}", headers=analyst).json()
    assert al["occurrences"] == 2 and al["observed_value"] == -18.0 and al["previous_value"] == -14.0
    assert [e["action"] for e in al["events"]] == ["creada", "repeticion"]
    assert al["priority"]["componentes"] and "probabilidad" in al["priority"]["nota"]
    # 7. Comparación de dos fechas
    cmp = client.get(f"/api/areas/{aid}/compare", params={"a": o3["observation"]["id"], "b": o1["observation"]["id"]},
                     headers=analyst).json()
    assert cmp["diferencia"] == -18.0 and cmp["dias"] == 190
    # 8. Línea de tiempo
    var = client.get(f"/api/areas/{aid}/variables", headers=analyst).json()
    assert var[0]["variable"] == "desplazamiento_vertical_mm" and len(var[0]["points"]) == 3
    # 11. Evidencia que originó la alerta
    assert set(al["evidence_observation_ids"]) == {o1["observation"]["id"], o3["observation"]["id"]}
    # Máquina de estados
    assert client.post(f"/api/alerts/{alert_id}/status", json={"status": "resuelta"}, headers=analyst).status_code == 409
    assert client.post(f"/api/alerts/{alert_id}/status", json={"status": "confirmada"}, headers=analyst).status_code == 409
    assert client.post("/api/plans", json={"title": "Plan", "alert_id": alert_id}, headers=analyst).status_code == 409
    r = client.post(f"/api/alerts/{alert_id}/status", json={"status": "confirmada", "comment": "Verificado con GNSS"},
                    headers=analyst)
    assert r.status_code == 200 and r.json()["status"] == "confirmada"
    # 12. Plan de acción
    r = client.post("/api/plans", json={"title": "Inspección geotécnica", "alert_id": alert_id,
                                        "tasks": [{"title": "Visita de campo"}]}, headers=analyst)
    assert r.status_code == 201
    plan = r.json()
    assert plan["origin"] == "recomendacion_automatica" and "Inspección" in plan["recommended_actions"]
    assert plan["priority"] == "alta" and plan["tracking_indicators"] == ["INF-DESPL-VERTICAL"]
    pid = plan["id"]
    assert client.patch(f"/api/plans/{pid}", json={"estimated_cost": 1000}, headers=analyst).status_code == 422
    # 13. Cambiar estado
    assert client.post(f"/api/plans/{pid}/status", json={"status": "aprobado"}, headers=analyst).status_code == 409
    client.post(f"/api/plans/{pid}/status", json={"status": "propuesto"}, headers=analyst)
    assert client.post(f"/api/plans/{pid}/status", json={"status": "aprobado"}, headers=analyst).status_code == 422
    client.patch(f"/api/plans/{pid}", json={"responsible": "Ing. Pérez", "estimated_cost": 1200, "cost_currency": "COP",
                                            "cost_origin": "introducido"}, headers=analyst)
    r = client.post(f"/api/plans/{pid}/status", json={"status": "aprobado"}, headers=admin)
    assert r.json()["origin"] == "decision_profesional" and r.json()["approved_by"] == "Administración"
    client.post(f"/api/plans/{pid}/status", json={"status": "en_ejecucion"}, headers=analyst)
    assert client.get(f"/api/alerts/{alert_id}", headers=analyst).json()["status"] == "en_intervencion"
    assert client.post(f"/api/plans/{pid}/status", json={"status": "completado"}, headers=analyst).status_code == 409
    client.post(f"/api/plans/{pid}/tasks/{plan['tasks'][0]['id']}/toggle", headers=analyst)
    assert client.post(f"/api/plans/{pid}/status", json={"status": "completado"}, headers=analyst).status_code == 422
    client.patch(f"/api/plans/{pid}", json={"closure_criteria": "Informe geotécnico entregado"}, headers=analyst)
    assert client.post(f"/api/plans/{pid}/status", json={"status": "completado"}, headers=analyst).json()["status"] == "completado"
    # 14. Historial
    hist = client.get(f"/api/areas/{aid}/history", headers=analyst).json()
    actions = {h["accion"] for h in hist}
    assert {"creada", "registrada", "estado", "repeticion"} <= actions
    # 15. Exportación
    r = client.get(f"/api/areas/{aid}/export/observations.csv", headers=analyst)
    assert r.status_code == 200 and r.text.count("desplazamiento_vertical_mm") == 3
    r = client.get(f"/api/areas/{aid}/export/indicators.csv", headers=analyst)
    assert "INF-DESPL-VERTICAL" in r.text
    gj = client.get(f"/api/areas/{aid}/export/geojson", headers=analyst).json()
    assert gj["features"][0]["properties"]["codigo"] == a["code"]
    r = client.get(f"/api/areas/{aid}/expediente.pdf", headers=analyst)
    assert r.content.startswith(b"%PDF") and len(r.content) > 3000
    # 16. Persistencia: un cliente nuevo lee lo mismo
    fresh = TestClient(app)
    assert fresh.get(f"/api/alerts/{alert_id}", headers=analyst).json()["status"] == "en_intervencion"
    # Dashboard con cifras reales
    s = client.get("/api/dashboard/summary", headers=analyst).json()
    assert s["areas"] >= 1 and s["observaciones"] >= 3 and s["alertas_activas"]["alta"] >= 1


def test_org_isolation(client, analyst, make_area):
    from app.db import SessionLocal
    from app.models import Organization, User

    a = make_area(name="Privada")
    with SessionLocal() as db:
        org = Organization(name="Otra organización")
        db.add(org)
        db.flush()
        db.add(User(org_id=org.id, email="intruso@otra.org", name="Intruso", role="administrador",
                    password_hash=hash_password("x-pass-123")))
        db.commit()
    tok = client.post("/api/auth/login", json={"email": "intruso@otra.org", "password": "x-pass-123"}).json()["token"]
    h = {"Authorization": f"Bearer {tok}"}
    assert client.get(f"/api/areas/{a['id']}", headers=h).status_code == 404
    assert client.get(f"/api/areas/{a['id']}/expediente.pdf", headers=h).status_code == 404
    assert all(x["id"] != a["id"] for x in client.get("/api/areas", headers=h).json())
    assert client.get("/api/alerts", headers=h).json() == []


def test_corrections_are_versioned(client, analyst, make_area):
    a = make_area()
    first = obs(client, analyst, a["id"], 50, 5.0)["observation"]
    client.put(f"/api/areas/{a['id']}/baseline", json={"variable": "desplazamiento_vertical_mm",
                                                        "observation_id": first["id"]}, headers=analyst)
    r = client.post(f"/api/observations/{first['id']}/correct",
                    json={"kind": "medicion", "variable": "desplazamiento_vertical_mm", "value": 4.2, "unit": "mm",
                          "acquisition_date": iso(50), "notes": "Error de transcripción"}, headers=analyst)
    assert r.status_code == 201
    new = r.json()["observation"]
    assert new["version"] == 2 and new["supersedes_id"] == first["id"]
    assert [o["id"] for o in client.get(f"/api/areas/{a['id']}/observations", headers=analyst).json()] == [new["id"]]
    allv = client.get(f"/api/areas/{a['id']}/observations?include_superseded=true", headers=analyst).json()
    assert {o["id"] for o in allv} == {first["id"], new["id"]}
    assert client.get(f"/api/areas/{a['id']}", headers=analyst).json()["baseline"]["desplazamiento_vertical_mm"] == new["id"]
    assert client.post(f"/api/observations/{first['id']}/correct", json={**new, "kind": "medicion"},
                       headers=analyst).status_code in (409, 422)


def test_observation_validation(client, analyst, make_area):
    a = make_area()
    base = {"kind": "medicion", "variable": "x_mm", "value": 1, "acquisition_date": iso(1)}
    future = {**base, "acquisition_date": (NOW + timedelta(days=3)).isoformat()}
    assert client.post(f"/api/areas/{a['id']}/observations", json=future, headers=analyst).status_code == 422
    assert client.post(f"/api/areas/{a['id']}/observations", json={**base, "variable": "Con Espacio"},
                       headers=analyst).status_code == 422
    assert client.post(f"/api/areas/{a['id']}/observations", json={**base, "value": None},
                       headers=analyst).status_code == 422
    assert client.post(f"/api/areas/{a['id']}/observations", json={**base, "source_code": "nada"},
                       headers=analyst).status_code == 422
    assert client.post(f"/api/areas/{a['id']}/observations", json={**base, "image_bounds": [1, 1, 0, 0]},
                       headers=analyst).status_code == 422


def test_evidence_upload_validation(client, analyst, make_area):
    from PIL import Image

    a = make_area()
    o = obs(client, analyst, a["id"], 5, 1.0, kind="imagen")["observation"]
    b = io.BytesIO()
    Image.new("RGB", (8, 8)).save(b, "PNG")
    r = client.post(f"/api/observations/{o['id']}/evidence", files={"file": ("foto.png", b.getvalue(), "image/png")},
                    headers=analyst)
    assert r.status_code == 201
    ev = r.json()
    listed = client.get(f"/api/areas/{a['id']}/observations", headers=analyst)
    assert listed.status_code == 200 and listed.json()[0]["evidence"][0]["sha256"] == ev["sha256"]
    f = client.get(f"/api/evidence/{ev['id']}/file", headers=analyst)
    assert f.status_code == 200 and f.content == b.getvalue()
    bad = client.post(f"/api/observations/{o['id']}/evidence", files={"file": ("x.png", b"no soy png", "image/png")},
                      headers=analyst)
    assert bad.status_code == 422
    exe = client.post(f"/api/observations/{o['id']}/evidence",
                      files={"file": ("x.exe", b"MZ...", "application/x-msdownload")}, headers=analyst)
    assert exe.status_code == 422
    assert client.get(f"/api/evidence/{ev['id']}/file").status_code == 401


def test_csv_import_all_or_nothing(client, analyst, make_area):
    a = make_area(domain="agricultura")
    good = "fecha_adquisicion;variable;valor;unidad;nubosidad_pct\n" \
           f"{iso(60)[:10]};ndvi_medio;0,61;adimensional;5\n{iso(30)[:10]};ndvi_medio;0,58;adimensional;12\n"
    r = client.post(f"/api/areas/{a['id']}/observations/import-csv",
                    files={"file": ("ndvi.csv", good.encode(), "text/csv")}, headers=analyst)
    assert r.status_code == 201 and r.json()["importadas"] == 2
    bad = f"fecha_adquisicion,variable,valor\n{iso(10)[:10]},ndvi_medio,0.5\nno-es-fecha,ndvi_medio,0.4\n"
    r = client.post(f"/api/areas/{a['id']}/observations/import-csv",
                    files={"file": ("ndvi.csv", bad.encode(), "text/csv")}, headers=analyst)
    assert r.status_code == 422 and r.json()["detail"]["errores"][0]["fila"] == 3
    assert len(client.get(f"/api/areas/{a['id']}/observations", headers=analyst).json()) == 2
    r = client.post(f"/api/areas/{a['id']}/observations/import-csv",
                    files={"file": ("x.csv", b"a,b\n1,2\n", "text/csv")}, headers=analyst)
    assert r.status_code == 422 and "Faltan columnas" in r.json()["detail"]


def test_polygon_and_line_comparison(client, analyst, make_area):
    a = make_area(domain="hidrologia", geometry=square(-74.9, 11.0, 0.01))
    p1 = obs(client, analyst, a["id"], 400, None, variable="superficie_agua", kind="geometria",
             geometry=square(-74.9, 11.0, 0.002))["observation"]
    p2 = obs(client, analyst, a["id"], 20, None, variable="superficie_agua", kind="geometria",
             geometry=square(-74.9, 11.0, 0.003))["observation"]
    c = client.get(f"/api/areas/{a['id']}/compare", params={"a": p1["id"], "b": p2["id"]}, headers=analyst).json()
    assert c["geometria"]["tipo"] == "poligonos"
    assert c["geometria"]["diferencia_ha"] > 0 and c["geometria"]["perdida_ha"] == 0
    assert any("época" in w for w in c["advertencias"]) or c["advertencias"] == []
    client.patch(f"/api/areas/{a['id']}", json={"indicators": a["indicators"] + ["HID-CAMBIO-SUP-AGUA"]}, headers=analyst)
    res = {r["indicator_code"]: r for r in client.get(f"/api/areas/{a['id']}/indicators", headers=analyst).json()}
    assert res["HID-CAMBIO-SUP-AGUA"]["value"] > 0


def test_geojson_import_and_bbox(client, analyst):
    fc = {"type": "FeatureCollection", "features": [
        {"type": "Feature", "properties": {"name": "Río tramo 1"},
         "geometry": {"type": "LineString", "coordinates": [[-75.5, 10.4], [-75.49, 10.41]]}},
        {"type": "Feature", "properties": {"nombre": "Lote 2", "domain": "agricultura"},
         "geometry": square(-75.6, 10.3, 0.002)}]}
    r = client.post("/api/areas/import", json={"geojson": fc, "domain": "hidrologia"}, headers=analyst)
    assert r.status_code == 201
    names = {x["name"]: x for x in r.json()}
    assert names["Lote 2"]["domain"] == "agricultura" and names["Río tramo 1"]["geometry_type"] == "LineString"
    inside = client.get("/api/areas", params={"bbox": "-75.52,10.39,-75.48,10.42"}, headers=analyst).json()
    assert [x["name"] for x in inside] == ["Río tramo 1"]
    bad = client.post("/api/areas/import", json={"geojson": {"type": "FeatureCollection", "features": [
        {"type": "Feature", "geometry": {"type": "Point", "coordinates": [500, 0]}}]}}, headers=analyst)
    assert bad.status_code == 422


def test_sources_never_fake_success(client, analyst, monkeypatch):
    r = client.post("/api/sources/manual/check", headers=analyst)
    assert r.json()["last_status"] == "conectada"

    def boom(*a, **k):
        raise httpx.ConnectError("sin red")

    monkeypatch.setattr(httpx, "get", boom)
    r = client.post("/api/sources/copernicus_stac/check", headers=analyst).json()
    assert r["last_status"] == "desconectada" and "sin red" in r["last_status_detail"]
    assert client.post("/api/sources/sentinel1_insar/check", headers=analyst).json()["last_status"] == "no_configurada"
    assert client.get("/api/geocode", params={"q": "Barranquilla"}, headers=analyst).status_code == 503
    g = client.get("/api/geocode", params={"q": "10.9878, -74.7889"}, headers=analyst).json()
    assert g[0]["lat"] == 10.9878 and g[0]["lon"] == -74.7889
    assert client.get("/api/geocode", params={"q": "95, 10"}, headers=analyst).status_code == 422


def test_demo_seed_is_flagged_and_generates_alerts(client, analyst):
    from sqlalchemy import select

    from app.db import SessionLocal
    from app.models import User
    from app.seed import seed_demo

    with SessionLocal() as db:
        users = {u.email.split("@")[0]: u for u in db.scalars(select(User).where(User.email.like("%@satgrd.local"))).all()}
        seed_demo(db, users)
        db.commit()
    areas = [a for a in client.get("/api/areas", headers=analyst).json() if a["is_simulated"]]
    assert len(areas) == 2 and all(a["name"].endswith("(ejemplo)") for a in areas)
    real = [a for a in client.get("/api/areas", headers=analyst).json() if a["name"] == "Bloque de banano, Zona Bananera"]
    assert len(real) == 1 and not real[0]["is_simulated"]
    obs = client.get(f"/api/areas/{real[0]['id']}/observations", headers=analyst).json()
    assert len(obs) >= 40 and all(o["origin"] == "sentinel2" and not o["is_simulated"] for o in obs)
    alerts = [a for a in client.get("/api/alerts", headers=analyst).json() if a["is_simulated"]]
    types = {a["alert_type"] for a in alerts}
    assert {"umbral_superado", "tendencia_anormal", "aceleracion_desplazamiento", "cambio_fisico",
            "revision_profesional", "inspeccion_pendiente"} <= types
    s = client.get("/api/dashboard/summary", headers=analyst).json()
    assert s["areas_simuladas"] == 2
    json.dumps(s)  # serializable


def test_demo_seed_palomino_real_shoreline(client, analyst):
    """Caso principal: orilla real de Palomino trazada con Sentinel-2, una por año, con alertas de retroceso."""
    from sqlalchemy import select

    from app.db import SessionLocal
    from app.models import User
    from app.seed import seed_demo

    pal = [a for a in client.get("/api/areas", headers=analyst).json() if a["name"] == "Litoral de Palomino"]
    if not pal:  # la base de pruebas es compartida: otra prueba pudo cargar ya la demostración
        with SessionLocal() as db:
            users = {u.email.split("@")[0]: u for u in db.scalars(select(User).where(User.email.like("%@satgrd.local"))).all()}
            seed_demo(db, users)
            db.commit()
        pal = [a for a in client.get("/api/areas", headers=analyst).json() if a["name"] == "Litoral de Palomino"]
    assert len(pal) == 1 and not pal[0]["is_simulated"]
    obs = client.get(f"/api/areas/{pal[0]['id']}/observations", headers=analyst).json()
    lines = [o for o in obs if o["variable"] == "linea_costa"]
    assert len(lines) >= 9 and all(o["origin"] == "sentinel2" and not o["is_simulated"] for o in lines)
    years = sorted({o["acquisition_date"][:4] for o in lines})
    assert years[0] == "2018" and years[-1] == "2026"
    alerts = [a for a in client.get("/api/alerts", headers=analyst).json() if a["area_id"] == pal[0]["id"]]
    assert {"cambio_fisico", "tendencia_anormal"} <= {a["alert_type"] for a in alerts}


def test_demo_seed_manaties_real_series(client, analyst):
    """Caso piloto: Manatíes con orilla de la barra, agua de la laguna y verdor del manglar, todo de Sentinel-2."""
    from sqlalchemy import select

    from app.db import SessionLocal
    from app.models import User
    from app.seed import MANATIES, seed_demo

    found = [a for a in client.get("/api/areas", headers=analyst).json() if a["name"] == MANATIES]
    if not found:
        with SessionLocal() as db:
            users = {u.email.split("@")[0]: u for u in db.scalars(select(User).where(User.email.like("%@satgrd.local"))).all()}
            seed_demo(db, users)
            db.commit()
        found = [a for a in client.get("/api/areas", headers=analyst).json() if a["name"] == MANATIES]
    assert len(found) == 1 and not found[0]["is_simulated"]
    obs = client.get(f"/api/areas/{found[0]['id']}/observations", headers=analyst).json()
    by = {v: [o for o in obs if o["variable"] == v] for v in ("linea_costa", "ndvi_medio", "agua_ha")}
    assert all(len(v) >= 9 for v in by.values())
    assert all(o["origin"] == "sentinel2" and not o["is_simulated"] for v in by.values() for o in v)
    ndvi = [o["value"] for o in sorted(by["ndvi_medio"], key=lambda o: o["acquisition_date"])]
    assert ndvi[-1] < ndvi[0] - 0.3  # el verdor de la vegetación densa de 2018 cae con fuerza
