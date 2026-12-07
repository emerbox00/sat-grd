"""Registro encadenado, firma, expediente y captura en campo."""
import copy
import hashlib
import io
import json
import uuid
import zipfile
from datetime import datetime, timedelta, timezone

from PIL import Image

from app.api.capture import canonical_record
from app.services import expediente as exp
from app.services import ledger
from tests.conftest import square


def jpeg(color=(30, 90, 140)) -> bytes:
    b = io.BytesIO()
    Image.new("RGB", (32, 24), color).save(b, "JPEG")
    return b.getvalue()


def capture(client, h, area_id, photo=None, tamper_file=False, tamper_record=False, captured=None, **over):
    photo = photo or jpeg()
    cid = over.pop("client_uuid", str(uuid.uuid4()))
    captured = captured or (datetime.now(timezone.utc) - timedelta(hours=2)).isoformat(timespec="milliseconds").replace("+00:00", "Z")
    lat, lon, acc, note = "10.9878123", "-74.7889456", "6.5", over.pop("note", "Grieta en el muro de contención")
    sha = hashlib.sha256(photo).hexdigest()
    rec = hashlib.sha256(canonical_record(cid, area_id, captured, lat, lon, acc, sha, note).encode()).hexdigest()
    sent = photo + b"x" if tamper_file else photo
    data = {"client_uuid": cid, "captured_at": captured, "lat": lat, "lon": lon, "accuracy": acc,
            "note": note + (" (editada)" if tamper_record else ""), "device_sha256": sha,
            "device_record_hash": rec, "device_info": "pytest", **over}
    r = client.post(f"/api/areas/{area_id}/field-captures", data=data,
                    files={"file": ("foto.jpg", sent, "image/jpeg")}, headers=h)
    return r, data, photo


def test_capture_hash_match_and_times(client, analyst, make_area):
    a = make_area(domain="hidrologia", name="Ciénaga de prueba")
    r, data, photo = capture(client, analyst, a["id"])
    assert r.status_code == 201, r.text
    body = r.json()
    o = body["observation"]
    assert body["hash_coincide"] is True and body["marcas"] == []
    assert o["origin"] == "captura_campo" and o["kind"] == "captura_campo"
    assert o["geometry"] == {"type": "Point", "coordinates": [-74.7889456, 10.9878123]}
    assert o["acquisition_date"].startswith(data["captured_at"][:19])
    assert o["received_at"] > o["acquisition_date"]
    assert o["evidence"][0]["sha256"] == data["device_sha256"] and o["evidence"][0]["hash_match"] is True
    # Reintento de sincronización: idempotente, sin duplicar
    again = client.post(f"/api/areas/{a['id']}/field-captures", data=data,
                        files={"file": ("foto.jpg", photo, "image/jpeg")}, headers=analyst)
    assert again.status_code == 201 and again.json()["duplicado"] is True
    assert len(client.get(f"/api/areas/{a['id']}/observations", headers=analyst).json()) == 1


def test_capture_mismatch_is_kept_and_flagged(client, analyst, make_area):
    a = make_area()
    r, _, _ = capture(client, analyst, a["id"], tamper_file=True)
    assert r.status_code == 201
    assert r.json()["hash_coincide"] is False and "hash_archivo_no_coincide" in r.json()["marcas"]
    r2, _, _ = capture(client, analyst, a["id"], tamper_record=True)
    assert "hash_registro_no_coincide" in r2.json()["marcas"]
    future = (datetime.now(timezone.utc) + timedelta(hours=3)).isoformat(timespec="milliseconds").replace("+00:00", "Z")
    r3, d3, _ = capture(client, analyst, a["id"], captured=future)
    assert "hora_dispositivo_en_el_futuro" in r3.json()["marcas"]
    assert r3.json()["observation"]["acquisition_date"].startswith(future[:19])  # la hora declarada no se altera


def test_capture_validation(client, analyst, viewer, make_area):
    a = make_area()
    r, _, _ = capture(client, analyst, a["id"], lat="95")
    assert r.status_code == 422
    r, _, _ = capture(client, analyst, a["id"], captured="2026-01-01T10:00:00")
    assert r.status_code == 422 and "zona horaria" in r.json()["detail"]
    r, _, _ = capture(client, analyst, a["id"], device_sha256="abc")
    assert r.status_code == 422
    r, _, _ = capture(client, viewer, a["id"])
    assert r.status_code == 403
    r = client.post(f"/api/areas/{a['id']}/field-captures", data={"client_uuid": str(uuid.uuid4()),
                    "captured_at": "2026-01-01T10:00:00Z", "lat": "1", "lon": "1", "device_sha256": "0" * 64,
                    "device_record_hash": "0" * 64}, files={"file": ("x.pdf", b"%PDF-1.4", "application/pdf")},
                    headers=analyst)
    assert r.status_code == 422


def _expediente(client, h, area_id):
    r = client.get(f"/api/areas/{area_id}/expediente.json", headers=h)
    assert r.status_code == 200
    return r.json()


def test_expediente_chain_signature_and_versions(client, analyst, make_area):
    a = make_area(domain="geodinamica")
    _, _, photo = capture(client, analyst, a["id"])
    r = client.post(f"/api/areas/{a['id']}/observations", headers=analyst, json={
        "kind": "medicion", "variable": "desplazamiento_vertical_mm", "value": 3.0, "unit": "mm",
        "acquisition_date": (datetime.utcnow() - timedelta(days=3)).isoformat()})
    first = r.json()["observation"]
    client.post(f"/api/observations/{first['id']}/correct", headers=analyst, json={
        "kind": "medicion", "variable": "desplazamiento_vertical_mm", "value": 3.4, "unit": "mm",
        "acquisition_date": first["acquisition_date"], "notes": "Corrección de lectura"})
    doc = _expediente(client, analyst, a["id"])
    types = [e["tipo"] for e in doc["cadena"]["entradas"]]
    assert types == ["area_creada", "observacion", "evidencia", "observacion", "observacion"]
    res = exp.verify_dict(doc, {"foto.jpg": photo, "otra.jpg": jpeg((1, 2, 3))})
    assert res["cadena_ok"] and res["firma_ok"]
    assert res["archivos"]["foto.jpg"]["registrado"] is True and res["archivos"]["otra.jpg"]["registrado"] is False
    versions = [(o["version"], o["reemplazada"]) for o in doc["observaciones"] if o["variable"] == "desplazamiento_vertical_mm"]
    assert sorted(versions) == [(1, True), (2, False)]
    assert any("GPS" in lim for lim in doc["limites"])
    # La clave pública también está disponible sin autenticación
    pk = client.get("/api/public/signing-key").json()
    assert pk["clave_publica"] == doc["firma"]["clave_publica"]


def test_tampering_is_detected(client, analyst, make_area):
    a = make_area()
    capture(client, analyst, a["id"])
    capture(client, analyst, a["id"], note="Segunda foto")
    doc = _expediente(client, analyst, a["id"])
    assert exp.verify_dict(doc)["cadena_ok"]
    # 1) cambiar el contenido de una entrada
    d1 = copy.deepcopy(doc)
    c = json.loads(d1["cadena"]["entradas"][1]["contenido"])
    c["observacion"]["notas"] = "texto cambiado"
    d1["cadena"]["entradas"][1]["contenido"] = ledger.canonical(c)
    assert not exp.verify_dict(d1)["cadena_ok"]
    # 2) borrar una entrada
    d2 = copy.deepcopy(doc)
    del d2["cadena"]["entradas"][2]
    r2 = exp.verify_dict(d2)
    assert not r2["cadena_ok"] and not r2["firma_ok"]
    # 3) rehacer la cadena completa sin la clave privada: la firma deja de valer
    d3 = copy.deepcopy(doc)
    prev = ledger.GENESIS
    for i, e in enumerate(d3["cadena"]["entradas"]):
        if i == 1:
            cc = json.loads(e["contenido"])
            cc["observacion"]["notas"] = "otra cosa"
            e["contenido"] = ledger.canonical(cc)
        e["hash_anterior"] = prev
        e["hash"] = ledger.entry_hash(prev, e["contenido"])
        prev = e["hash"]
    r3 = exp.verify_dict(d3)
    assert r3["cadena_ok"] and not r3["firma_ok"]


def test_expediente_zip_and_pdf(client, analyst, make_area):
    a = make_area()
    _, _, photo = capture(client, analyst, a["id"])
    z = client.get(f"/api/areas/{a['id']}/expediente.zip", headers=analyst)
    assert z.status_code == 200
    with zipfile.ZipFile(io.BytesIO(z.content)) as zf:
        names = zf.namelist()
        assert {"expediente.json", "expediente.pdf", "LEEME.txt"} <= set(names)
        ev = [n for n in names if n.startswith("evidencias/")]
        assert len(ev) == 1 and zf.read(ev[0]) == photo
        doc = json.loads(zf.read("expediente.json"))
    assert exp.verify_dict(doc, {"f": photo})["archivos"]["f"]["registrado"]
    pdf = client.get(f"/api/areas/{a['id']}/expediente.pdf", headers=analyst)
    assert pdf.content.startswith(b"%PDF") and len(pdf.content) > 3000


def test_ledger_survives_edits_and_empty_area(client, analyst, make_area):
    a = make_area(geometry=square(-74.5, 10.5, 0.002))
    client.patch(f"/api/areas/{a['id']}", json={"name": "Nombre nuevo"}, headers=analyst)
    doc = _expediente(client, analyst, a["id"])
    assert [e["tipo"] for e in doc["cadena"]["entradas"]] == ["area_creada", "area_editada"]
    assert exp.verify_dict(doc)["cadena_ok"] and exp.verify_dict(doc)["firma_ok"]
    assert doc["observaciones"] == []


def test_postgres_ledger_is_append_only(client, analyst, make_area):
    import pytest
    from sqlalchemy import text

    from app.db import engine

    if engine.dialect.name != "postgresql":
        pytest.skip("El trigger de solo anexión existe únicamente en PostgreSQL")
    a = make_area()
    with pytest.raises(Exception, match="solo anexión"):
        with engine.begin() as c:
            c.execute(text("UPDATE ledger_entries SET payload='x' WHERE area_id=:a"), {"a": a["id"]})
    with pytest.raises(Exception, match="solo anexión"):
        with engine.begin() as c:
            c.execute(text("DELETE FROM ledger_entries WHERE area_id=:a"), {"a": a["id"]})


def test_expediente_presentacion_firmada(client, analyst, make_area):
    a = make_area(domain="riesgos", name="Presentación firmada")
    capture(client, analyst, a["id"])
    doc = client.get(f"/api/areas/{a['id']}/expediente.json", headers=analyst).json()
    assert doc["version_formato"] == "1.3" and "presentacion:" in doc["firma"]["mensaje"]
    pres = json.loads(doc["presentacion"])
    assert set(pres) >= {"imagenes", "linea_costa", "alertas", "validas"}
    assert exp.verify_dict(doc)["firma_ok"]
    # Cambiar la presentación (p. ej., mover una imagen o borrar una alerta) invalida la firma.
    pres["alertas"] = []
    pres["nota"] = "editada"
    bad = copy.deepcopy(doc)
    bad["presentacion"] = json.dumps(pres)
    assert not exp.verify_dict(bad)["firma_ok"]
    # Un expediente 1.0 (sin presentación) se sigue verificando con su propio mensaje.
    old = copy.deepcopy(doc)
    old["version_formato"] = "1.0"
    old.pop("presentacion")
    assert not exp.verify_dict(old)["firma_ok"]  # el mensaje firmado era el de 1.1


def test_expediente_completo_zip_y_pdf(client, analyst, make_area):
    import io as _io
    import json as _json
    import zipfile as _zip

    a = make_area(name="Expediente completo")
    r = client.patch(f"/api/areas/{a['id']}", headers=analyst,
                     json={"petition": "Solicitamos una inspección técnica del borde de la ciénaga."})
    assert r.status_code == 200 and r.json()["petition"].startswith("Solicitamos")
    z = _zip.ZipFile(_io.BytesIO(client.get(f"/api/areas/{a['id']}/expediente.zip", headers=analyst).content))
    names = set(z.namelist())
    assert {"expediente.json", "expediente.pdf", "datos/observaciones.csv", "datos/indicadores.csv",
            "datos/alertas.csv", "datos/area.geojson", "LEEME.txt"} <= names
    doc = _json.loads(z.read("expediente.json"))
    pres = _json.loads(doc["presentacion"])
    for k in ("resumen", "identificacion", "exposicion", "contexto", "participacion", "fuentes", "programa"):
        assert k in pres, k
    assert pres["solicitud"].startswith("Solicitamos")
    # Sin red en las pruebas: la exposición queda marcada como no disponible, nunca inventada.
    assert pres["exposicion"]["estado"] == "no_disponible"
    pdf = z.read("expediente.pdf")
    assert pdf.startswith(b"%PDF") and len(pdf) > 20000
    from pypdf import PdfReader
    text = " ".join(p.extract_text() for p in PdfReader(_io.BytesIO(pdf)).pages)
    for t in ("Resumen para quien decide", "Cadena de custodia", "Sello de tiempo", "Lo que se solicita",
              "Solicitamos una inspección", "Anexos de datos"):
        assert t in text, t
