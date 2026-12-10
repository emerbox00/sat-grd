"""Archivar y eliminar un área: solo quien la creó. Cambio de dominio."""
from tests.conftest import PWD, _login, square
from tests.test_evidencia_verificable import capture
from app.db import SessionLocal
from app.models import Area, AuditLog, Blob, Evidence, Observation, User
from app.security import hash_password


def _otro_observador(client):
    with SessionLocal() as db:
        if not db.query(User).filter_by(email="otra@satgrd.local").first():
            org = db.query(User).filter_by(email="analista@satgrd.local").one().org_id
            db.add(User(org_id=org, email="otra@satgrd.local", name="Otra observadora", role="observador,capturador",
                        password_hash=hash_password(PWD)))
            db.commit()
    return _login(client, "otra@satgrd.local")


def _area(client, h, name, lon):
    r = client.post("/api/areas", json={"name": name, "domain": "otro", "geometry": square(lon, 10.2, 0.002)}, headers=h)
    assert r.status_code == 201, r.text
    return r.json()


def test_archivar_solo_quien_la_creo(client, analyst, admin):
    otra = _otro_observador(client)
    a = _area(client, analyst, "Para archivar", -74.21)
    assert a["created_by"]
    assert client.post(f"/api/areas/{a['id']}/archivar", headers=otra).status_code == 403
    assert client.post(f"/api/areas/{a['id']}/archivar", headers=admin).status_code == 403
    assert client.post(f"/api/areas/{a['id']}/archivar", headers=analyst).status_code == 200
    assert client.get(f"/api/areas/{a['id']}", headers=analyst).status_code == 404
    with SessionLocal() as db:
        assert db.get(Area, a["id"]).archived is True
    # Quien la creó la ve en sus archivadas y la puede restaurar; otra persona no la ve
    assert any(x["id"] == a["id"] for x in client.get("/api/areas/archivadas", headers=analyst).json())
    assert not any(x["id"] == a["id"] for x in client.get("/api/areas/archivadas", headers=otra).json())
    assert client.post(f"/api/areas/{a['id']}/restaurar", headers=otra).status_code == 403
    assert client.post(f"/api/areas/{a['id']}/restaurar", headers=analyst).status_code == 200


def test_eliminar_borra_todo_y_solo_quien_la_creo(client, analyst, admin):
    otra = _otro_observador(client)
    a = _area(client, analyst, "Para eliminar", -74.22)
    assert capture(client, analyst, a["id"])[0].status_code == 201
    with SessionLocal() as db:
        keys = [e.storage_path for e in db.query(Evidence).filter_by(area_id=a["id"])]
    assert keys
    assert client.delete(f"/api/areas/{a['id']}", headers=otra).status_code == 403
    assert client.delete(f"/api/areas/{a['id']}", headers=admin).status_code == 403
    assert client.delete(f"/api/areas/{a['id']}", headers=analyst).status_code == 204
    with SessionLocal() as db:
        assert db.get(Area, a["id"]) is None
        assert db.query(Observation).filter_by(area_id=a["id"]).count() == 0
        assert db.query(Evidence).filter_by(area_id=a["id"]).count() == 0
        assert all(db.get(Blob, k) is None for k in keys)
        assert db.query(AuditLog).filter_by(entity_id=a["id"], action="eliminada").count() == 1


def test_no_se_elimina_si_tiene_fotos_de_otras_personas(client, analyst):
    otra = _otro_observador(client)
    a = _area(client, analyst, "Con fotos ajenas", -74.23)
    assert capture(client, otra, a["id"])[0].status_code == 201
    r = client.delete(f"/api/areas/{a['id']}", headers=analyst)
    assert r.status_code == 409 and "otras personas" in r.json()["detail"]
    assert client.post(f"/api/areas/{a['id']}/archivar", headers=analyst).status_code == 200


def test_cambiar_el_dominio_suma_sus_indicadores_y_queda_en_la_bitacora(client, analyst):
    a = _area(client, analyst, "Recategorizar", -74.3)
    antes = set(a["indicators"])
    r = client.patch(f"/api/areas/{a['id']}", json={"domain": "agricultura"}, headers=analyst)
    assert r.status_code == 200, r.text
    b = r.json()
    assert b["domain"] == "agricultura"
    assert antes <= set(b["indicators"]) and "AGR-NDVI" in b["indicators"]
    with SessionLocal() as db:
        log = db.query(AuditLog).filter_by(entity_id=a["id"], action="editada").one()
        assert log.details["cambios"]["domain"] == {"antes": "otro", "despues": "agricultura"}


def test_buscar_alertas_por_codigo_titulo_o_area(client, analyst):
    todas = client.get("/api/alerts", headers=analyst).json()
    if not todas:
        return
    a = todas[0]
    for q in (a["code"], a["title"][:8], (a.get("area_name") or "")[:6]):
        if q:
            r = client.get("/api/alerts", params={"q": q, "limit": 5}, headers=analyst).json()
            assert any(x["id"] == a["id"] for x in r) and len(r) <= 5


def test_sugerencias_de_lugares_con_photon(client, analyst, monkeypatch):
    import httpx
    from app.api import misc

    class R:
        def raise_for_status(self): pass
        def json(self):
            return {"features": [{"geometry": {"coordinates": [-74.85, 11.03]},
                                  "properties": {"name": "Ciénaga de Mallorquín", "city": "Barranquilla", "state": "Atlántico",
                                                 "country": "Colombia", "extent": [-74.9, 11.05, -74.8, 11.0]}}]}
    seen = {}
    monkeypatch.setattr(misc.httpx, "get", lambda url, params=None, **k: seen.update(url=url, params=params) or R())
    misc._SUGGEST_CACHE.clear()
    assert client.get("/api/geocode/sugerencias", params={"q": "Ci"}, headers=analyst).json() == []  # menos de 3 letras
    r = client.get("/api/geocode/sugerencias", params={"q": "Ciénaga de Mall", "lat": 10.9, "lon": -74.8}, headers=analyst).json()
    assert seen["url"].startswith("https://photon.komoot.io") and seen["params"]["lat"] == 10.9
    assert r[0]["name"] == "Ciénaga de Mallorquín" and r[0]["detalle"] == "Barranquilla, Atlántico, Colombia"
    assert r[0]["bbox"] == [-74.9, 11.0, -74.8, 11.05]
    # Si Photon falla, lista vacía (la búsqueda con «Buscar» sigue funcionando)
    def boom(*a, **k): raise httpx.ConnectError("sin red")
    monkeypatch.setattr(misc.httpx, "get", boom)
    misc._SUGGEST_CACHE.clear()
    assert client.get("/api/geocode/sugerencias", params={"q": "Otro lugar"}, headers=analyst).json() == []
