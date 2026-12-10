"""Quién puede borrar un área y cómo se cambia su dominio."""
from tests.conftest import PWD, _login, square
from app.db import SessionLocal
from app.models import Area, AuditLog, User
from app.security import hash_password


def _otro_observador(client):
    with SessionLocal() as db:
        if not db.query(User).filter_by(email="otra@satgrd.local").first():
            org = db.query(User).filter_by(email="analista@satgrd.local").one().org_id
            db.add(User(org_id=org, email="otra@satgrd.local", name="Otra observadora", role="observador",
                        password_hash=hash_password(PWD)))
            db.commit()
    return _login(client, "otra@satgrd.local")


def test_quien_creo_el_area_puede_borrarla_y_nadie_mas(client, analyst, admin):
    otra = _otro_observador(client)
    a = client.post("/api/areas", json={"name": "Mía", "domain": "otro", "geometry": square(-74.2, 10.2, 0.002)}, headers=analyst).json()
    assert a["created_by"]
    assert client.delete(f"/api/areas/{a['id']}", headers=otra).status_code == 403
    assert client.delete(f"/api/areas/{a['id']}", headers=analyst).status_code == 204
    assert client.get(f"/api/areas/{a['id']}", headers=analyst).status_code == 404
    with SessionLocal() as db:
        assert db.get(Area, a["id"]).archived is True  # no se elimina: queda archivada y se puede restaurar
        log = db.query(AuditLog).filter_by(entity_id=a["id"], action="archivada").one()
        assert log.details.get("por") == "creador"
    assert client.post(f"/api/areas/{a['id']}/restaurar", headers=admin).status_code == 200
    # La administración puede borrar cualquier área
    assert client.delete(f"/api/areas/{a['id']}", headers=admin).status_code == 204


def test_cambiar_el_dominio_suma_sus_indicadores_y_queda_en_la_cadena(client, analyst):
    a = client.post("/api/areas", json={"name": "Recategorizar", "domain": "otro", "geometry": square(-74.3,10.3, 0.002)}, headers=analyst).json()
    antes = set(a["indicators"])
    r = client.patch(f"/api/areas/{a['id']}", json={"domain": "agricultura"}, headers=analyst)
    assert r.status_code == 200, r.text
    b = r.json()
    assert b["domain"] == "agricultura"
    assert antes <= set(b["indicators"]) and "AGR-NDVI" in b["indicators"]
    with SessionLocal() as db:
        log = db.query(AuditLog).filter_by(entity_id=a["id"], action="editada").one()
        assert log.details["cambios"]["domain"] == {"antes": "otro", "despues": "agricultura"}
