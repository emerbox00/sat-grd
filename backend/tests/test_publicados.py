"""Expedientes publicados: copia congelada, pública, verificable y retirable."""
from app.api.published import zip_json
from app.services import expediente as exp
from tests.test_evidencia_verificable import capture


def test_publicar_listar_descargar_y_retirar(client, analyst, viewer, make_area):
    a = make_area(domain="riesgos", name="Ladera publicada")
    capture(client, analyst, a["id"])
    assert client.post(f"/api/areas/{a['id']}/publicaciones", json={}, headers=analyst).status_code == 422
    assert client.post(f"/api/areas/{a['id']}/publicaciones", json={"confirmo_revision": True},
                       headers=viewer).status_code == 403
    r = client.post(f"/api/areas/{a['id']}/publicaciones", json={"confirmo_revision": True, "nota": "Para la junta"},
                    headers=analyst)
    assert r.status_code == 201, r.text
    pub = r.json()
    slug = pub["slug"]
    assert pub["evidencias"] == 1 and pub["registros"] >= 3

    # Público: sin encabezado de sesión.
    lst = client.get("/api/public/expedientes").json()
    assert any(x["slug"] == slug for x in lst)
    assert client.get("/api/public/expedientes?q=Ladera").json()[0]["slug"] == slug
    assert client.get("/api/public/expedientes?q=nada-que-ver").json() == []
    z = client.get(f"/api/public/expedientes/{slug}/expediente.zip")
    assert z.status_code == 200 and z.headers["content-type"] == "application/zip"
    doc = zip_json(z.content)
    v = exp.verify_dict(doc)
    assert v["cadena_ok"] and v["firma_ok"] and doc["cadena"]["cabeza"] == pub["cabeza"]

    # La copia queda congelada: datos nuevos del área no cambian lo publicado.
    capture(client, analyst, a["id"])
    again = zip_json(client.get(f"/api/public/expedientes/{slug}/expediente.zip").content)
    assert again["cadena"]["cabeza"] == pub["cabeza"]
    second = client.post(f"/api/areas/{a['id']}/publicaciones", json={"confirmo_revision": True}, headers=analyst).json()
    assert second["slug"] != slug and second["cabeza"] != pub["cabeza"]

    # Retirar: sale del listado y el enlace responde 410 con el motivo.
    w = client.post(f"/api/publicaciones/{slug}/retirar", json={"motivo": "Aparece una persona"}, headers=analyst)
    assert w.status_code == 200
    assert all(x["slug"] != slug for x in client.get("/api/public/expedientes").json())
    gone = client.get(f"/api/public/expedientes/{slug}/expediente.zip")
    assert gone.status_code == 410 and "Aparece una persona" in gone.json()["detail"]
    mine = client.get(f"/api/areas/{a['id']}/publicaciones", headers=analyst).json()
    assert len(mine) == 2 and any(x["retirado_en"] for x in mine)
