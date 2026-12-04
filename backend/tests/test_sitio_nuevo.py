"""Fotos de «sitio nuevo»: llegan sin área, se agrupan por cercanía y pasan a un área sin perder su verificación."""
import hashlib
import uuid
from datetime import datetime, timedelta, timezone

from app.api.capture import canonical_record, proposed_polygon
from tests.test_evidencia_verificable import jpeg


def loose(client, h, lat, lon, note="Talud con grietas", distance="cerca", color=(30, 90, 140), tamper=False):
    photo = jpeg(color)
    cid = str(uuid.uuid4())
    captured = (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat(timespec="milliseconds").replace("+00:00", "Z")
    sha = hashlib.sha256(photo).hexdigest()
    rec = hashlib.sha256(canonical_record(cid, "", captured, lat, lon, "8", sha, note).encode()).hexdigest()
    data = {"client_uuid": cid, "captured_at": captured, "lat": lat, "lon": lon, "accuracy": "8", "note": note,
            "device_sha256": sha, "device_record_hash": rec, "device_info": "pytest", "distance": distance}
    r = client.post("/api/field-captures", data=data, files={"file": ("f.jpg", photo + (b"x" if tamper else b""), "image/jpeg")},
                    headers=h)
    return r, data


def test_poligono_propuesto_minimo_100_m():
    g = proposed_polygon([(11.0, -74.8)])
    ring = g["coordinates"][0]
    width_deg = ring[1][0] - ring[0][0]
    height_deg = ring[2][1] - ring[1][1]
    assert abs(height_deg * 111_320 - 100) < 1
    assert abs(width_deg * 111_320 * 0.9816 - 100) < 2  # cos(11°)


def test_sitio_nuevo_agrupa_sugiere_y_asigna(client, analyst):
    # Dos fotos a ~60 m entre sí (un sitio) y una a varios km (otro sitio).
    r1, d1 = loose(client, analyst, "11.0200000", "-74.9000000")
    assert r1.status_code == 201, r1.text
    assert r1.json()["hash_coincide"] is True and r1.json()["marcas"] == []
    r2, _ = loose(client, analyst, "11.0205000", "-74.9002000", color=(90, 30, 30), distance="media")
    r3, _ = loose(client, analyst, "11.0800000", "-74.8500000", color=(30, 140, 30))
    again = client.post("/api/field-captures", data=d1, files={"file": ("f.jpg", jpeg(), "image/jpeg")}, headers=analyst)
    assert again.json()["duplicado"] is True

    lst = client.get("/api/field-captures/loose", headers=analyst).json()
    sizes = sorted(len(g["capturas"]) for g in lst["grupos"])
    assert lst["total"] == 3 and sizes == [1, 2]
    pair = next(g for g in lst["grupos"] if len(g["capturas"]) == 2)
    ring = pair["poligono_propuesto"]["coordinates"][0]
    for c in pair["capturas"]:
        assert ring[0][0] < c["lon"] < ring[1][0] and ring[0][1] < c["lat"] < ring[2][1]
    assert pair["area_cercana"] is None

    img = client.get(f"/api/field-captures/loose/{pair['capturas'][0]['id']}/file", headers=analyst)
    assert img.status_code == 200 and img.headers["content-type"] == "image/jpeg"

    # Se crea el área con el polígono propuesto y se le asignan las dos fotos.
    a = client.post("/api/areas", json={"name": "Talud nuevo", "domain": "riesgos", "geometry": pair["poligono_propuesto"]},
                    headers=analyst).json()
    ids = [c["id"] for c in pair["capturas"]]
    asg = client.post("/api/field-captures/loose/assign", json={"ids": ids, "area_id": a["id"]}, headers=analyst)
    assert asg.status_code == 200 and asg.json()["asignadas"] == 2
    obs = client.get(f"/api/areas/{a['id']}/observations", headers=analyst).json()
    assert len(obs) == 2 and all(o["origin"] == "captura_campo" for o in obs)
    assert all(o["evidence"][0]["hash_match"] is True for o in obs)
    assert any("entre 10 y 30 m" in o["method"] for o in obs)
    assert client.post("/api/field-captures/loose/assign", json={"ids": ids, "area_id": a["id"]},
                       headers=analyst).status_code == 409

    # La tercera foto queda sola; si cae junto al área nueva, se sugiere esa área.
    r4, _ = loose(client, analyst, "11.0203000", "-74.9010000", color=(10, 10, 10))
    lst = client.get("/api/field-captures/loose", headers=analyst).json()
    near = next(g for g in lst["grupos"] if g["capturas"][0]["id"] == r4.json()["captura"]["id"])
    assert near["area_cercana"]["id"] == a["id"]
    assert lst["total"] == 2

    # El expediente del área verifica con las fotos asignadas.
    ok = client.get(f"/api/areas/{a['id']}/expediente.json", headers=analyst)
    assert ok.status_code == 200


def test_sitio_nuevo_marca_alteraciones_y_permisos(client, analyst, viewer):
    r, _ = loose(client, analyst, "11.1", "-74.7", tamper=True)
    assert r.status_code == 201 and "hash_archivo_no_coincide" in r.json()["marcas"]
    r, _ = loose(client, viewer, "11.1", "-74.7")
    assert r.status_code == 403
    r, _ = loose(client, analyst, "11.1", "-74.7", distance="otra")
    assert r.status_code == 422
