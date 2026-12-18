"""Acceso de revisión: sin cuenta, solo lectura y sin fotos que nadie haya revisado."""
import pytest

from tests.test_evidencia_verificable import capture


@pytest.fixture()
def guest(client):
    r = client.post("/api/auth/visita")
    assert r.status_code == 200, r.text
    assert r.json()["user"]["guest"] is True and r.json()["user"]["roles"] == ["revisor"]
    return {"Authorization": f"Bearer {r.json()['token']}"}


def _ids(client, h):
    return {a["id"] for a in client.get("/api/areas", headers=h).json()}


def test_no_puede_cambiar_nada(client, guest, make_area):
    a = make_area(domain="riesgos", name="Área sin fotos")
    assert a["id"] in _ids(client, guest)
    assert client.get("/api/dashboard/summary", headers=guest).status_code == 200
    for m, u in (("patch", "/api/auth/me"), ("patch", f"/api/areas/{a['id']}"), ("post", f"/api/areas/{a['id']}/archivar"),
                 ("post", "/api/areas"), ("post", f"/api/areas/{a['id']}/publicaciones"), ("post", "/api/field-captures")):
        assert getattr(client, m)(u, json={}, headers=guest).status_code == 403, u
    assert client.delete(f"/api/areas/{a['id']}", headers=guest).status_code == 403
    for u in (f"/api/areas/{a['id']}/expediente.zip", "/api/export/areas.geojson", "/api/field-captures/loose",
              "/api/users", "/api/notificaciones", f"/api/areas/{a['id']}/timelapse?formato=mp4"):
        assert client.get(u, headers=guest).status_code == 403, u


def test_no_se_entra_con_contrasena(client, guest):
    assert client.post("/api/auth/login", json={"email": "visita@satgrd.invalid", "password": "x"}).status_code == 401


def test_fotos_solo_despues_de_publicar(client, analyst, guest, make_area):
    a = make_area(domain="riesgos", name="Orilla con fotos")
    capture(client, analyst, a["id"])
    url = f"/api/areas/{a['id']}/observations"
    ev = next(o for o in client.get(url, headers=analyst).json() if o["origin"] == "captura_campo")["evidence"][0]["id"]
    assert a["id"] not in _ids(client, guest)
    for u in (url, f"/api/areas/{a['id']}", f"/api/areas/{a['id']}/participantes", f"/api/evidence/{ev}/file"):
        assert client.get(u, headers=guest).status_code == 404, u

    slug = client.post(f"/api/areas/{a['id']}/publicaciones", json={"confirmo_revision": True}, headers=analyst).json()["slug"]
    assert a["id"] in _ids(client, guest)
    assert client.get(f"/api/evidence/{ev}/file", headers=guest).status_code == 200
    p = client.get(f"/api/areas/{a['id']}/participantes", headers=guest).json()
    assert "personas" not in p and "autor_por_foto" not in p
    assert all(e["usuario"] == "" and e["tipo"] == "alerta" for e in
               client.get(f"/api/areas/{a['id']}/history", headers=guest).json())

    # Una foto nueva no se muestra hasta la siguiente publicación.
    capture(client, analyst, a["id"])
    mine = [o for o in client.get(url, headers=analyst).json() if o["origin"] == "captura_campo"]
    seen = [o for o in client.get(url, headers=guest).json() if o["origin"] == "captura_campo"]
    assert len(mine) == 2 and len(seen) == 1
    new = next(o for o in mine if o["id"] != seen[0]["id"])
    assert client.get(f"/api/evidence/{new['evidence'][0]['id']}/file", headers=guest).status_code == 404

    client.post(f"/api/publicaciones/{slug}/retirar", json={"motivo": "Aparece una persona"}, headers=analyst)
    assert a["id"] not in _ids(client, guest)


def test_administracion_puede_cerrarlo(client, admin, guest):
    u = next(x for x in client.get("/api/users", headers=admin).json() if x["email"] == "visita@satgrd.invalid")
    assert client.patch(f"/api/users/{u['id']}", json={"roles": ["observador"]}, headers=admin).status_code == 409
    client.patch(f"/api/users/{u['id']}", json={"active": False}, headers=admin)
    try:
        assert client.post("/api/auth/visita").status_code == 403
        assert client.get("/api/areas", headers=guest).status_code == 401
    finally:
        client.patch(f"/api/users/{u['id']}", json={"active": True}, headers=admin)
