"""Las fotos HEIC (iPhone) se guardan intactas y se muestran como JPEG en el navegador."""
import io

from PIL import Image

from tests.test_api_flow import obs


def _heic() -> bytes:
    import pillow_heif

    im = Image.new("RGB", (64, 40), (30, 120, 200))
    b = io.BytesIO()
    pillow_heif.from_pillow(im).save(b, format="HEIF")
    return b.getvalue()


def test_heic_se_ve_como_jpeg_y_el_original_no_cambia(client, analyst, make_area):
    a = make_area()
    o = obs(client, analyst, a["id"], 5, 1.0, kind="imagen")["observation"]
    raw = _heic()
    r = client.post(f"/api/observations/{o['id']}/evidence", files={"file": ("IMG_0001.HEIC", raw, "image/heic")},
                    headers=analyst)
    assert r.status_code == 201, r.text
    ev = r.json()
    original = client.get(f"/api/evidence/{ev['id']}/file", headers=analyst)
    assert original.content == raw and original.headers["content-type"].startswith("image/heic")
    vista = client.get(f"/api/evidence/{ev['id']}/file?vista=1", headers=analyst)
    assert vista.status_code == 200 and vista.headers["content-type"] == "image/jpeg"
    assert Image.open(io.BytesIO(vista.content)).size == (64, 40)
    # La segunda vez sale de la caché y es igual.
    assert client.get(f"/api/evidence/{ev['id']}/file?vista=1", headers=analyst).content == vista.content


def test_png_no_se_convierte(client, analyst, make_area):
    a = make_area()
    o = obs(client, analyst, a["id"], 5, 1.0, kind="imagen")["observation"]
    b = io.BytesIO()
    Image.new("RGB", (8, 8)).save(b, "PNG")
    ev = client.post(f"/api/observations/{o['id']}/evidence", files={"file": ("f.png", b.getvalue(), "image/png")},
                     headers=analyst).json()
    v = client.get(f"/api/evidence/{ev['id']}/file?vista=1", headers=analyst)
    assert v.content == b.getvalue() and v.headers["content-type"] == "image/png"


def test_lugar_detecta_el_area_por_coordenadas(client, analyst, make_area):
    a = make_area(name="Área GPS", geometry={"type": "Polygon", "coordinates": [[[-60.01, -3.0], [-60.0, -3.0], [-60.0, -2.99], [-60.01, -2.99], [-60.01, -3.0]]]})
    r = client.get("/api/geo/lugar?lat=-2.995&lon=-60.005", headers=analyst).json()
    assert r["area"]["id"] == a["id"] and r["area"]["dentro"] is True
    cerca = client.get("/api/geo/lugar?lat=-2.9895&lon=-60.005", headers=analyst).json()  # ~55 m al norte
    assert cerca["area"]["id"] == a["id"] and cerca["area"]["dentro"] is False
    lejos = client.get("/api/geo/lugar?lat=-2.8&lon=-60.005", headers=analyst).json()
    assert lejos["area"] is None


def test_miniatura(client, analyst, make_area):
    a = make_area(name="Mini", geometry={"type": "Polygon", "coordinates": [[[-61.01, -3.0], [-61.0, -3.0], [-61.0, -2.99], [-61.01, -2.99], [-61.01, -3.0]]]})
    o = obs(client, analyst, a["id"], 5, 1.0, kind="imagen")["observation"]
    b = io.BytesIO()
    Image.new("RGB", (1200, 800)).save(b, "PNG")
    ev = client.post(f"/api/observations/{o['id']}/evidence", files={"file": ("g.png", b.getvalue(), "image/png")},
                     headers=analyst).json()
    m = client.get(f"/api/evidence/{ev['id']}/file?mini=1", headers=analyst)
    assert m.headers["content-type"] == "image/jpeg" and max(Image.open(io.BytesIO(m.content)).size) == 360
