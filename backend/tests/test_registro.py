"""Registro propio, roles combinables, aprobación del observador y quién ve los datos de las personas."""
import hashlib
import uuid

from app.api.auth import PRIVACY_VERSION
from app.api.capture import canonical_record

from .conftest import square


def _reg(client, email, roles, **kw):
    body = {"name": kw.pop("name", "Persona de prueba"), "email": email, "password": "clave-segura-1",
            "roles": roles, "accepts_privacy": True, "privacy_version": PRIVACY_VERSION, **kw}
    return client.post("/api/auth/register", json=body)


def _h(r):
    return {"Authorization": f"Bearer {r.json()['token']}"}


def test_registro_exige_aviso_y_no_permite_pedir_administrador(client):
    r = _reg(client, "sin-aviso@ejemplo.org", ["capturador"], accepts_privacy=False)
    assert r.status_code == 422
    assert _reg(client, "otra-version@ejemplo.org", ["capturador"], privacy_version="vieja").status_code == 409
    assert _reg(client, "quiere-admin@ejemplo.org", ["administrador"]).status_code == 422
    assert _reg(client, "quiere-revisor@ejemplo.org", ["revisor"]).status_code == 422


def test_capturador_activo_observador_pendiente(client, admin):
    r = _reg(client, "Ana@Ejemplo.org", ["capturador", "observador"], phone="+57 300 000 0000",
             default_relation="habitante", contact_consent=True)
    assert r.status_code == 201, r.text
    u = r.json()["user"]
    assert u["email"] == "ana@ejemplo.org" and u["roles"] == ["capturador"] and u["pending_roles"] == ["observador"]
    h = _h(r)
    assert client.get("/api/areas", headers=h).status_code == 200
    assert client.post("/api/areas", headers=h, json={"name": "No debe", "domain": "costas",
                                                       "geometry": square(-74.9, 11.0, 0.001)}).status_code == 403
    assert _reg(client, "ana@ejemplo.org", ["capturador"]).status_code == 409

    solo = _reg(client, "solo-observador@ejemplo.org", ["observador"])
    hs = _h(solo)
    assert client.get("/api/auth/me", headers=hs).status_code == 200
    assert client.get("/api/areas", headers=hs).status_code == 403  # espera aprobación

    users = client.get("/api/users", headers=admin).json()
    sid = next(x["id"] for x in users if x["email"] == "solo-observador@ejemplo.org")
    r = client.patch(f"/api/users/{sid}", headers=admin, json={"roles": ["observador"]})
    assert r.status_code == 200 and r.json()["roles"] == ["observador"] and r.json()["pending_roles"] == []
    assert client.get("/api/areas", headers=hs).status_code == 200


def test_correo_del_desarrollador_recibe_administrador(client):
    from app.config import settings
    email = settings.admin_emails[0]
    r = _reg(client, email.upper(), ["capturador"])
    assert r.status_code == 201
    assert set(r.json()["user"]["roles"]) == {"administrador", "observador", "capturador"}


def test_revisor_creado_por_admin_solo_lee(client, admin, make_area):
    r = client.post("/api/users", headers=admin, json={"name": "Revisión convocatoria", "email": "jurado@ejemplo.org",
                                                      "password": "clave-del-jurado", "roles": ["revisor"]})
    assert r.status_code == 201, r.text
    login = client.post("/api/auth/login", json={"email": "jurado@ejemplo.org", "password": "clave-del-jurado"})
    h = _h(login)
    a = make_area(name="Área para revisor")
    assert client.get(f"/api/areas/{a['id']}", headers=h).status_code == 200
    assert client.patch(f"/api/areas/{a['id']}", headers=h, json={"name": "Cambio"}).status_code == 403
    assert client.get("/api/users", headers=h).status_code == 403


def _capture(client, h, area_id, relation):
    photo = b"\xff\xd8\xff\xe0" + uuid.uuid4().bytes * 64 + b"\xff\xd9"
    sha = hashlib.sha256(photo).hexdigest()
    cu = str(uuid.uuid4())
    fields = {"client_uuid": cu, "captured_at": "2026-12-01T10:00:00Z", "lat": "11.0", "lon": "-74.9",
              "accuracy": "5", "note": "", "device_sha256": sha, "relation": relation}
    fields["device_record_hash"] = hashlib.sha256(canonical_record(
        cu, area_id, fields["captured_at"], "11.0", "-74.9", "5", sha, "", relation).encode()).hexdigest()
    return client.post(f"/api/areas/{area_id}/field-captures", headers=h, data=fields,
                       files={"file": ("f.jpg", photo, "image/jpeg")})


def test_relacion_firmada_y_quien_ve_nombres(client, admin, viewer, make_area):
    cap = _reg(client, "pescador@ejemplo.org", ["capturador"], name="Pescador de prueba", phone="3000000000",
               default_relation="habitante", contact_consent=True)
    h = _h(cap)
    a = make_area(name="Área con participantes")
    r = _capture(client, h, a["id"], "habitante")
    assert r.status_code == 201, r.text
    o = r.json()["observation"]
    assert r.json()["marcas"] == [] and o["author_relation"] == "habitante"
    assert "habitante del lugar" in o["method"]
    assert _capture(client, h, a["id"], "turista").status_code == 422

    full = client.get(f"/api/areas/{a['id']}/participantes", headers=admin).json()
    p = full["personas"][0]
    assert p["nombre"] == "Pescador de prueba" and p["telefono"] == "3000000000" and p["relaciones"] == ["habitante"]
    assert full["autor_por_foto"][o["id"]] == p["id"]
    limited = client.get(f"/api/areas/{a['id']}/participantes", headers=viewer).json()
    assert limited["fotos_por_relacion"]["habitante"] == 1 and "personas" not in limited

    # El expediente dice «habitante» y no lleva nombres.
    doc = client.get(f"/api/areas/{a['id']}/expediente.json", headers=admin).text
    assert "relacion_autor" in doc and "Pescador de prueba" not in doc and "pescador@ejemplo.org" not in doc


def test_borrar_datos_de_una_persona(client, admin):
    r = _reg(client, "se-retira@ejemplo.org", ["capturador"], phone="123")
    uid = r.json()["user"]["id"]
    assert client.delete(f"/api/users/{uid}", headers=admin).status_code == 204
    u = next(x for x in client.get("/api/users", headers=admin).json() if x["id"] == uid)
    assert u["name"] == "Persona retirada" and u["phone"] == "" and not u["active"]
    assert client.post("/api/auth/login", json={"email": "se-retira@ejemplo.org", "password": "clave-segura-1"}).status_code == 401


def test_observador_no_se_ofrece_si_esta_apagado(client, monkeypatch):
    from app.config import settings
    monkeypatch.setattr(settings, "self_observer", False)
    assert client.get("/api/auth/registro-opciones").json()["roles"] == ["capturador"]
    assert _reg(client, "quiere-observar@ejemplo.org", ["observador"]).status_code == 422
    assert _reg(client, "solo-fotos@ejemplo.org", ["capturador"]).status_code == 201
