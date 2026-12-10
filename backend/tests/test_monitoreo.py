"""Inspección desde alertas, sellos de la cadena, anomalías estacionales, timelapse y análisis mensual con aviso."""
import base64
import hashlib
import io
import json
import uuid
import zipfile
from datetime import datetime, timedelta, timezone

import pytest
from PIL import Image

from app.db import SessionLocal
from app.models import Area, LedgerAnchor, MonthlyRun, Notification
from app.services import anchors, expediente as exp, history, ledger, mail, monthly, seasonal, sentinel
from tests.conftest import square
from tests.test_evidencia_verificable import capture

FIX = __import__("pathlib").Path(__file__).resolve().parents[2] / "frontend" / "src" / "__fixtures__"


# ------------------------------------------------------------------ anomalías estacionales

def _series(values_by_month: dict[str, float]):
    return [(datetime.fromisoformat(f"{k}-15T15:00:00"), v, f"id-{k}") for k, v in values_by_month.items()]


def test_estacional_normal_e_inusual():
    vals = {}
    for y in (2019, 2020, 2021, 2022):
        for m in range(1, 13):
            vals[f"{y}-{m:02d}"] = 0.6 + (0.1 if m in (6, 7, 8) else 0) + 0.01 * (y - 2020)
    vals["2023-07"] = 0.71   # normal para julio (temporada alta)
    vals["2023-08"] = 0.45   # muy bajo para agosto
    rows = {r["mes"]: r for r in seasonal.evaluate("ndvi_medio", _series(vals))}
    assert rows["2019-01"]["clase"] in ("normal", "inusual")  # tiene referencia de otros años
    assert rows["2023-07"]["clase"] == "normal"
    assert rows["2023-08"]["clase"] == "muy_inusual" and rows["2023-08"]["direccion"] == "bajo"
    assert rows["2023-08"]["anios_ref"] == [2019, 2020, 2021, 2022]
    assert "por debajo" in seasonal.sentence("verdor", "", rows["2023-08"])


def test_estacional_sin_referencia_con_un_solo_anio():
    rows = seasonal.evaluate("agua_ha", _series({f"2024-{m:02d}": 10.0 + m for m in range(1, 13)}))
    assert all(r["clase"] == "sin_referencia" and r["z"] is None for r in rows)


def test_estacional_fixture_compartido_con_javascript():
    """La misma serie da los mismos z en Python y en frontend/src/seasonal.ts (ver seasonal.test.ts)."""
    fx = json.loads((FIX / "estacional.json").read_text())
    pts = [(datetime.fromisoformat(p["fecha"].replace("Z", "")), p["valor"], p["id"]) for p in fx["puntos"]]
    got = {r["mes"]: r for r in seasonal.evaluate(fx["variable"], pts)}
    for mes, exp_ in fx["esperado"].items():
        r = got[mes]
        assert r["clase"] == exp_["clase"], mes
        if exp_["z"] is None:
            assert r["z"] is None
        else:
            assert abs(r["z"] - exp_["z"]) < 1e-3, mes


def _ndvi_area(client, h, make_area, drop_last=0.3):
    a = make_area(domain="agricultura", name="Cultivo estacional")
    t = datetime(2020, 1, 15)
    for y in range(2020, 2024):
        for m in range(1, 13):
            v = 0.55 + (0.15 if m in (5, 6, 7) else 0)
            body = {"kind": "medicion", "variable": "ndvi_medio", "value": round(v + 0.005 * (y % 2), 3),
                    "unit": "adimensional", "acquisition_date": f"{y}-{m:02d}-15T15:00:00", "uncertainty": 0.02}
            assert client.post(f"/api/areas/{a['id']}/observations", json=body, headers=h).status_code == 201
    body = {"kind": "medicion", "variable": "ndvi_medio", "value": 0.70 - drop_last, "unit": "adimensional",
            "acquisition_date": "2024-06-15T15:00:00", "uncertainty": 0.02}
    assert client.post(f"/api/areas/{a['id']}/observations", json=body, headers=h).status_code == 201
    return a


def test_indicador_de_anomalia_se_activa_y_dispara_regla(client, analyst, make_area):
    a = _ndvi_area(client, analyst, make_area)
    area = client.get(f"/api/areas/{a['id']}", headers=analyst).json()
    assert "EST-ANOM-NDVI" in area["indicators"]
    ind = {r["indicator_code"]: r for r in client.get(f"/api/areas/{a['id']}/indicators", headers=analyst).json()}
    r = ind["EST-ANOM-NDVI"]
    assert r["status"] == "ok" and r["value"] < -3.5 and r["details"]["clase"] == "muy_inusual"
    rule = {"name": "Verdor muy inusual", "indicator_code": "EST-ANOM-NDVI", "operator": "abs_gt", "threshold": 3.5,
            "level": "preventiva", "alert_type": "anomalia_estacional"}
    assert client.post(f"/api/areas/{a['id']}/rules", json=rule, headers=analyst).status_code == 201
    run = client.post(f"/api/areas/{a['id']}/analysis", headers=analyst).json()
    assert len(run["alerts"]) == 1
    an = client.get(f"/api/areas/{a['id']}/anomalias", headers=analyst).json()
    v = an["variables"][0]
    assert v["variable"] == "ndvi_medio" and v["ultimo"]["clase"] == "muy_inusual" and "junio de 2024" in v["frase"]


# ------------------------------------------------------------------ inspección de campo desde una alerta

@pytest.fixture
def alert_area(client, analyst, make_area):
    a = _ndvi_area(client, analyst, make_area)
    rule = {"name": "Verdor muy inusual", "indicator_code": "EST-ANOM-NDVI", "operator": "abs_gt", "threshold": 3.5,
            "level": "alta", "alert_type": "anomalia_estacional"}
    client.post(f"/api/areas/{a['id']}/rules", json=rule, headers=analyst)
    alert = client.post(f"/api/areas/{a['id']}/analysis", headers=analyst).json()["alerts"][0]
    return a, alert


def test_ciclo_alerta_inspeccion_confirma(client, analyst, admin, alert_area):
    a, alert = alert_area
    people = client.get("/api/inspectors", headers=analyst).json()
    analista_id = next(p["id"] for p in people if p["name"] == "Analista")
    r = client.post(f"/api/alerts/{alert['id']}/inspections", json={
        "instructions": "Fotografiar el lote desde la vía", "radius_m": 300, "assignee_id": analista_id,
        "lat": 11.0, "lon": -74.8}, headers=admin)
    assert r.status_code == 201, r.text
    insp = r.json()
    assert insp["status"] == "pendiente" and insp["alert_code"] == alert["code"]
    # La alerta pasa a revisión y queda el evento
    al = client.get(f"/api/alerts/{alert['id']}", headers=analyst).json()
    assert al["status"] == "en_revision" and any(e["action"] == "inspeccion_solicitada" for e in al["events"])
    # Quien fue asignado la ve en CAPTURAR; el correo queda en la bandeja (sin proveedor configurado)
    mine = client.get("/api/inspections?mine=true&open_only=true", headers=analyst).json()
    assert insp["id"] in [x["id"] for x in mine]
    notes = client.get("/api/notificaciones", headers=analyst).json()
    assert any(n["tipo"] == "inspeccion" and insp["code"] in n["asunto"] and n["estado"] == "no_configurado" for n in notes)
    # Confirmar sin fotos no se puede
    bad = client.post(f"/api/inspections/{insp['id']}/resolve", json={"outcome": "confirma", "comment": "x"}, headers=admin)
    assert bad.status_code == 409 and "foto" in bad.json()["detail"]
    # Foto de campo asociada a la inspección
    rc, data, _ = capture(client, analyst, a["id"], inspection_id=insp["id"])
    assert rc.status_code == 201, rc.text
    body = rc.json()
    assert body["inspeccion"]["codigo"] == insp["code"]
    got = client.get(f"/api/inspections/{insp['id']}", headers=analyst).json()
    assert got["status"] == "con_fotos" and len(got["photos"]) == 1 and got["photo_checks"][0]["distancia_m"] is not None
    assert got["photo_checks"][0]["dentro"] is False  # la foto del ayudante está a ~1,8 km del punto pedido
    # Cierre: confirma la alerta
    r = client.post(f"/api/inspections/{insp['id']}/resolve",
                    json={"outcome": "confirma", "comment": "El lote está cosechado y sin cobertura"}, headers=admin)
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "resuelta" and r.json()["outcome"] == "confirma"
    al = client.get(f"/api/alerts/{alert['id']}", headers=analyst).json()
    assert al["status"] == "confirmada" and insp["code"] in al["events"][-1]["comment"]
    # Solicitud y cierre en el registro encadenado; el expediente los lista y sigue verificando
    with SessionLocal() as db:
        types = [e.entry_type for e in ledger.entries(db, a["id"])]
        assert "inspeccion_solicitada" in types and "inspeccion_resuelta" in types
        area = db.get(Area, a["id"])
        doc = exp.build(db, area, "observador")
    v = exp.verify_dict(doc)
    assert v["cadena_ok"] and v["firma_ok"]
    pres = json.loads(doc["presentacion"])
    assert pres["inspecciones"][0]["codigo"] == insp["code"] and pres["inspecciones"][0]["resultado"] == "confirma"
    # Cerrada no admite más cierres
    assert client.post(f"/api/inspections/{insp['id']}/cancel", json={"reason": "x"}, headers=admin).status_code == 409


def test_inspeccion_no_concluyente_sin_fotos_y_permisos(client, analyst, viewer, alert_area):
    a, alert = alert_area
    assert client.post(f"/api/alerts/{alert['id']}/inspections", json={}, headers=viewer).status_code == 403
    insp = client.post(f"/api/alerts/{alert['id']}/inspections", json={}, headers=analyst).json()
    assert insp["lat"] and insp["lon"]  # sin punto: el de la alerta
    assert client.post(f"/api/inspections/{insp['id']}/resolve", json={"outcome": "no_concluyente", "comment": ""},
                       headers=analyst).status_code == 409
    r = client.post(f"/api/inspections/{insp['id']}/resolve",
                    json={"outcome": "no_concluyente", "comment": "No se pudo llegar por la creciente"}, headers=analyst)
    assert r.status_code == 200
    al = client.get(f"/api/alerts/{alert['id']}", headers=analyst).json()
    assert al["status"] == "en_revision"  # sigue abierta
    # Foto para una inspección de otra área: rechazada
    other = client.post("/api/areas", json={"name": "Otra", "domain": "otro", "geometry": square(-74.9, 11.1, 0.002)},
                        headers=analyst).json()
    rc, _, _ = capture(client, analyst, other["id"], inspection_id=insp["id"])
    assert rc.status_code == 422


# ------------------------------------------------------------------ sellos OpenTimestamps de la cadena

def fake_ots(data: bytes) -> bytes:
    from opentimestamps.core.notary import PendingAttestation
    from opentimestamps.core.op import OpAppend, OpSHA256
    from opentimestamps.core.serialize import StreamSerializationContext
    from opentimestamps.core.timestamp import DetachedTimestampFile

    dtf = DetachedTimestampFile.from_fd(OpSHA256(), io.BytesIO(data))
    s = dtf.timestamp.ops.add(OpAppend(b"\x01" * 16)).ops.add(OpSHA256())
    s.attestations.add(PendingAttestation("https://calendario.prueba"))
    buf = io.BytesIO()
    dtf.serialize(StreamSerializationContext(buf))
    return buf.getvalue()


def fake_upgrade(ots: bytes):
    from opentimestamps.core.notary import BitcoinBlockHeaderAttestation, PendingAttestation
    from opentimestamps.core.serialize import StreamDeserializationContext, StreamSerializationContext
    from opentimestamps.core.timestamp import DetachedTimestampFile

    def walk(ts):
        for att in ts.attestations:
            yield ts, att
        for sub_ts in ts.ops.values():
            yield from walk(sub_ts)

    dtf = DetachedTimestampFile.deserialize(StreamDeserializationContext(io.BytesIO(ots)))
    for sub, att in list(walk(dtf.timestamp)):
        if isinstance(att, PendingAttestation):
            sub.attestations.add(BitcoinBlockHeaderAttestation(870123))
    buf = io.BytesIO()
    dtf.serialize(StreamSerializationContext(buf))
    return buf.getvalue(), True


@pytest.fixture
def offline_ots(monkeypatch):
    monkeypatch.setattr(anchors, "SUBMIT", lambda data: (fake_ots(data), ["https://calendario.prueba"], []))
    monkeypatch.setattr(anchors, "UPGRADE", fake_upgrade)


def test_sellos_de_la_cadena(client, analyst, make_area, offline_ots):
    a = make_area(domain="hidrologia", name="Área sellada")
    capture(client, analyst, a["id"])
    r = client.post(f"/api/areas/{a['id']}/sellos", headers=analyst)
    assert r.status_code == 200 and r.json()["estado"] == "sellado"
    n1 = r.json()["secuencia"]
    # Sin registros nuevos no se vuelve a sellar
    with SessionLocal() as db:
        assert anchors.seal_area(db, db.get(Area, a["id"]))["estado"] == "sin_cambios"
    capture(client, analyst, a["id"])
    with SessionLocal() as db:
        assert anchors.seal_area(db, db.get(Area, a["id"]))["estado"] == "reciente"  # menos de ANCHOR_MIN_HOURS
        assert anchors.seal_area(db, db.get(Area, a["id"]), force=True)["estado"] == "sellado"
        db.commit()
        # Confirmación en Bitcoin
        db.query(LedgerAnchor).update({LedgerAnchor.requested_at: datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(hours=3)})
        db.commit()
        assert anchors.upgrade_pending(db)["confirmados"] == 2
        doc = exp.build(db, db.get(Area, a["id"]), "observador")
    seals = doc["sellos_cadena"]
    assert [s["secuencia"] for s in seals][0] == n1 and all(s["estado"] == "confirmado" for s in seals)
    assert seals[0]["bloque_bitcoin"] == 870123
    v = exp.verify_dict(doc)
    assert v["cadena_ok"] and v["firma_ok"] and all(s["ok"] and s["confirmado"] for s in v["sellos_cadena"])
    # Si alguien rehace la cadena (aquí: cambia un registro ya sellado y recalcula todo), el sello lo delata.
    forged = json.loads(json.dumps(doc))
    ch = forged["cadena"]["entradas"]
    c = json.loads(ch[1]["contenido"])
    c["observacion"]["notas"] = "nota cambiada"
    ch[1]["contenido"] = ledger.canonical(c)
    prev = ch[0]["hash"]
    for e in ch[1:]:
        e["hash_anterior"] = prev
        e["hash"] = ledger.entry_hash(prev, e["contenido"])
        prev = e["hash"]
    v2 = exp.verify_dict(forged)
    assert v2["cadena_ok"]  # la cadena rehecha es coherente consigo misma...
    assert not v2["sellos_cadena"][0]["ok"] and "rehízo" in v2["sellos_cadena"][0]["motivo"]  # ...pero no con el sello
    # El ZIP lleva cada sello para comprobarlo en opentimestamps.org
    zr = client.get(f"/api/areas/{a['id']}/expediente.zip", headers=analyst)
    z = zipfile.ZipFile(io.BytesIO(zr.content))
    names = z.namelist()
    txt = f"sellos/cadena-{n1:06d}.txt"
    assert txt in names and f"{txt}.ots" in names
    assert hashlib.sha256(z.read(txt)).digest() == z.read(f"{txt}.ots")[33:65]


def test_confirmacion_real_del_sello_fusiona_la_respuesta_del_calendario(monkeypatch):
    """dossier.upgrade_timestamp pide al calendario el sello confirmado y lo fusiona en el sub-sello pendiente."""
    from opentimestamps.core.notary import BitcoinBlockHeaderAttestation
    from opentimestamps.core.timestamp import Timestamp

    from app.services import dossier

    class FakeCal:
        def __init__(self, uri, user_agent=None):
            self.uri = uri
        def get_timestamp(self, msg, timeout=None):
            t = Timestamp(msg)
            t.attestations.add(BitcoinBlockHeaderAttestation(870200))
            return t
    monkeypatch.setattr("opentimestamps.calendar.RemoteCalendar", FakeCal)
    new, done = dossier.upgrade_timestamp(fake_ots(b"expediente"))
    assert done and anchors.bitcoin_height(new) == 870200


def test_sellos_fixture_para_javascript(client, analyst, make_area, offline_ots):
    """Genera un expediente con sellos para la prueba cruzada del verificador web (verify.test.ts)."""
    a = make_area(domain="hidrologia", name="Área sellada para JS")
    capture(client, analyst, a["id"])
    with SessionLocal() as db:
        anchors.seal_area(db, db.get(Area, a["id"]), force=True)
        db.commit()
        doc = exp.build(db, db.get(Area, a["id"]), "observador")
    assert exp.verify_dict(doc)["sellos_cadena"][0]["ok"]
    out = FIX / "expediente-sellos.json"
    if not out.exists():  # se genera una vez y se versiona
        out.write_text(json.dumps(doc, ensure_ascii=False, indent=1))


# ------------------------------------------------------------------ timelapse

def _jpeg(color):
    b = io.BytesIO()
    Image.new("RGB", (40, 30), color).save(b, "JPEG")
    return b.getvalue()


def _item(day, sid):
    return {"id": sid, "properties": {"datetime": f"{day}T15:30:00Z", "eo:cloud_cover": 3}}


@pytest.fixture
def fake_history(monkeypatch):
    """Escenas grabadas: el análisis del pasado y el mensual no salen a Internet."""
    state = {"items": [_item("2024-01-18", "S2A_1"), _item("2024-03-01", "S2A_2"), _item("2024-05-02", "S2A_3")]}
    monkeypatch.setattr(sentinel, "search", lambda *a, **k: state["items"])
    colors = iter([(20, 80, 120), (60, 120, 60), (140, 110, 60), (30, 30, 160), (90, 90, 90)] * 10)

    def fake_analyze(item, geom, analyses, client, state_=None):
        vals = {"verdor": ("ndvi", 0.6), "agua": ("agua_ha", 1.5), "suelo": ("suelo_pct", 8.0)}
        return {"scene_id": item["id"], "fecha": item["properties"]["datetime"], "nubes_pct": 2.0,
                "pixeles_limpios": 880, "pixeles_area": 900, **{k: v for a, (k, v) in vals.items() if a in analyses},
                "imagen": _jpeg(next(colors)), "imagen_bounds": list(geom.bounds)}
    monkeypatch.setattr(history, "analyze_scene", fake_analyze)
    monkeypatch.setattr(history, "start", lambda job_id: None)  # la prueba lo corre en primer plano
    return state


def test_timelapse_gif_mp4_y_expediente(client, analyst, make_area, fake_history):
    a = make_area(domain="agricultura", name="Lote con timelapse")
    r = client.post(f"/api/areas/{a['id']}/historico", json={"analisis": ["verdor"], "desde_anio": 2024}, headers=analyst)
    assert r.status_code == 202, r.text
    with SessionLocal() as db:
        from app.models import HistoryJob
        job = db.query(HistoryJob).filter(HistoryJob.area_id == a["id"]).one()
    history.run_job(job.id)  # el hilo de fondo puede no haber terminado: se corre aquí (no repite escenas)
    info = client.get(f"/api/areas/{a['id']}/timelapse/info", headers=analyst).json()
    assert info["cuadros"] == 3
    g = client.get(f"/api/areas/{a['id']}/timelapse?formato=gif&ms=400", headers=analyst)
    assert g.status_code == 200 and g.content[:6] == b"GIF89a"
    im = Image.open(io.BytesIO(g.content))
    assert im.n_frames == 3 and im.size[0] == 640
    assert g.headers["x-sha256"] == hashlib.sha256(g.content).hexdigest()
    # Determinista: mismos cuadros, mismos bytes
    assert client.get(f"/api/areas/{a['id']}/timelapse?formato=gif&ms=400", headers=analyst).content == g.content
    if info["mp4"]:
        m = client.get(f"/api/areas/{a['id']}/timelapse?formato=mp4", headers=analyst)
        assert m.status_code == 200 and m.content[4:8] == b"ftyp"
    # Va en el expediente: archivo en el ZIP, hash y cuadros en la presentación firmada
    zr = client.get(f"/api/areas/{a['id']}/expediente.zip", headers=analyst)
    z = zipfile.ZipFile(io.BytesIO(zr.content))
    doc = json.loads(z.read("expediente.json"))
    tl = json.loads(doc["presentacion"])["timelapse"]
    data = z.read(tl["archivo"])
    assert hashlib.sha256(data).hexdigest() == tl["sha256"] and len(tl["cuadros"]) == 3
    files = {n.split("/")[-1]: z.read(n) for n in z.namelist() if n.startswith(("evidencias/", "timelapse/"))}
    v = exp.verify_dict(doc, files)
    assert v["firma_ok"] and v["timelapse_ok"] is True
    files[tl["archivo"].split("/")[-1]] = data + b"x"
    assert exp.verify_dict(doc, files)["timelapse_ok"] is False


def test_timelapse_necesita_dos_imagenes(client, analyst, make_area):
    a = make_area(name="Sin imágenes")
    r = client.get(f"/api/areas/{a['id']}/timelapse", headers=analyst)
    assert r.status_code == 422 and "dos imágenes" in r.json()["detail"]


# ------------------------------------------------------------------ análisis mensual automático con aviso

def test_mensual_se_activa_corre_y_avisa(client, analyst, viewer, make_area, fake_history, monkeypatch):
    a = make_area(domain="agricultura", name="Lote mensual")
    st = client.get(f"/api/areas/{a['id']}/mensual", headers=analyst).json()
    assert st["activo"] is False and st["puede_activar"] and st["correo_configurado"] is False
    assert client.put(f"/api/areas/{a['id']}/mensual", json={"activo": True}, headers=viewer).status_code == 403
    st = client.put(f"/api/areas/{a['id']}/mensual", json={"activo": True}, headers=analyst).json()
    assert st["activo"] and st["suscriptores"] == 1 and st["analisis"] == ["suelo", "verdor"]
    # Antes del día del mes no corre; desde ese día, sí (una vez por mes)
    monkeypatch.setattr(monthly.settings, "monthly_day", 3)
    with SessionLocal() as db:
        assert a["id"] not in [x.id for x in monthly.due_areas(db, today=datetime(2026, 12, 2).date())]
        assert a["id"] in [x.id for x in monthly.due_areas(db, today=datetime(2026, 12, 5).date())]
        run = monthly.run_area(db, db.get(Area, a["id"]), period="2026-12")
        assert run.status == "terminado", run.message
        assert len(run.summary["escenas_nuevas"]) == 3
        assert a["id"] not in [x.id for x in monthly.due_areas(db, today=datetime(2026, 12, 20).date())]
        n = db.query(Notification).filter(Notification.area_id == a["id"], Notification.kind == "informe_mensual").one()
        assert n.to_email == "analista@satgrd.local" and n.status == "no_configurado"
        assert "Lote mensual" in n.subject and "diciembre de 2026" in n.subject
        assert "Imágenes nuevas analizadas: 3" in n.body_text and "desactívelo" in n.body_text
        # Segunda pasada del mismo mes: no repite ni reenvía
        again = monthly.run_area(db, db.get(Area, a["id"]), period="2026-12")
        assert again.id == run.id
        assert db.query(Notification).filter(Notification.area_id == a["id"]).count() == 1
        # Mes siguiente con una escena nueva: solo esa cuenta como nueva
        fake_history["items"].append(_item("2026-12-01", "S2A_4"))
        run2 = monthly.run_area(db, db.get(Area, a["id"]), period="2027-01")
        assert run2.summary["escenas_nuevas"] == ["2026-12-01"]
    # Desactivar: deja de estar entre las áreas pendientes
    client.put(f"/api/areas/{a['id']}/mensual", json={"activo": False}, headers=analyst)
    with SessionLocal() as db:
        assert a["id"] not in [x.id for x in monthly.due_areas(db, today=datetime(2027, 2, 5).date())]
    hist = client.get(f"/api/areas/{a['id']}/mensual", headers=analyst).json()
    assert hist["activo"] is False and hist["ejecuciones"][0]["periodo"] == "2027-01"


def test_correo_por_brevo_y_smtp(monkeypatch):
    sent = {}

    class R:
        status_code = 201
        text = "{}"

    def fake_post(url, json, headers, timeout):
        sent.update(url=url, body=json, key=headers["api-key"])
        return R()
    monkeypatch.setattr(mail.settings, "mail_provider", "brevo")
    monkeypatch.setattr(mail.settings, "brevo_api_key", "clave-de-prueba")
    monkeypatch.setattr(mail.settings, "mail_from", "avisos@ejemplo.org")
    monkeypatch.setattr(mail.httpx, "post", fake_post)
    with SessionLocal() as db:
        org = db.query(Area).first().org_id
        n = mail.send(db, org_id=org, to="persona@ejemplo.org", subject="Prueba", text="Hola", kind="prueba")
        assert n.status == "enviado" and sent["body"]["to"][0]["email"] == "persona@ejemplo.org"
        assert sent["key"] == "clave-de-prueba" and sent["body"]["sender"]["email"] == "avisos@ejemplo.org"
        # Un fallo del proveedor queda registrado, no lanza
        monkeypatch.setattr(mail.httpx, "post", lambda *a, **k: (_ for _ in ()).throw(OSError("sin red")))
        n2 = mail.send(db, org_id=org, to="persona@ejemplo.org", subject="Prueba", text="Hola", kind="prueba")
        assert n2.status == "fallido" and "sin red" in n2.detail
        # SMTP
        msgs = []

        class FakeSMTP:
            def __init__(self, host, port, timeout):
                self.host = host
            def __enter__(self): return self
            def __exit__(self, *a): return False
            def starttls(self, context): pass
            def login(self, u, p): pass
            def send_message(self, m): msgs.append(m)
        monkeypatch.setattr(mail.settings, "mail_provider", "smtp")
        monkeypatch.setattr(mail.settings, "smtp_host", "smtp.ejemplo.org")
        monkeypatch.setattr(mail.smtplib, "SMTP", FakeSMTP)
        n3 = mail.send(db, org_id=org, to="persona@ejemplo.org", subject="Prueba SMTP", text="Hola", html="<p>Hola</p>",
                       kind="prueba")
        assert n3.status == "enviado" and msgs[0]["Subject"] == "Prueba SMTP"
        db.rollback()


def test_tareas_programadas_por_cron(client, monkeypatch):
    assert client.post("/api/tareas/ejecutar").status_code == 503
    monkeypatch.setattr(monthly.settings, "cron_token", "s3creto")
    from app.services import scheduler
    called = []
    monkeypatch.setattr(scheduler, "tick_in_background", lambda: called.append(1) or True)
    assert client.post("/api/tareas/ejecutar", headers={"X-Cron-Token": "otro"}).status_code == 401
    r = client.post("/api/tareas/ejecutar", headers={"X-Cron-Token": "s3creto"})
    assert r.status_code == 202 and called == [1]


def test_pasada_completa_del_programador(offline_ots, monkeypatch):
    from app.services import scheduler
    monkeypatch.setattr(monthly, "run_due", lambda db: {"areas": 0})
    out = scheduler.tick()
    assert "sellos" in out and "confirmaciones" in out and out["mensual"] == {"areas": 0}
    assert scheduler.STATE["ultima_pasada"] is not None


# ------------------------------------------------------------------ áreas de ejemplo con fotos reales

def test_area_de_ejemplo_con_fotos_reales_no_se_oculta(client, admin, analyst, viewer):
    from app.models import AuditLog, Observation
    from app.seed import archive_demo_areas
    a = client.post("/api/areas", json={"name": "Ejemplo con fotos", "domain": "otro", "geometry": square(-74.6, 10.6, 0.002)},
                    headers=analyst).json()
    b = client.post("/api/areas", json={"name": "Ejemplo vacío", "domain": "otro", "geometry": square(-74.61, 10.61, 0.002)},
                    headers=analyst).json()
    with SessionLocal() as db:
        for x in (a, b):
            db.get(Area, x["id"]).is_simulated = True
        db.commit()
    assert capture(client, analyst, a["id"])[0].status_code == 201  # foto real en el área de ejemplo
    with SessionLocal() as db:
        # Como lo hacía la regla anterior: todas las de ejemplo archivadas
        for x in (a, b):
            db.get(Area, x["id"]).archived = True
        db.commit()
        n, m = archive_demo_areas(db)
        db.commit()
        assert db.get(Area, a["id"]).archived is False  # restaurada: tiene una foto real
        assert db.get(Area, b["id"]).archived is True   # sin registros reales: sigue archivada
    # La administración ve las archivadas y puede restaurarlas
    lst = client.get("/api/areas/archivadas", headers=admin).json()
    assert any(x["id"] == b["id"] for x in lst)
    assert client.get("/api/areas/archivadas", headers=viewer).json() == []  # los demás solo ven las que crearon
    assert client.post(f"/api/areas/{b['id']}/restaurar", headers=admin).status_code == 200
    assert client.get(f"/api/areas/{b['id']}", headers=analyst).status_code == 200
    # Un archivado hecho a mano no se deshace solo
    assert client.post(f"/api/areas/{a['id']}/archivar", headers=analyst).status_code == 200
    with SessionLocal() as db:
        archive_demo_areas(db)
        db.commit()
        assert db.get(Area, a["id"]).archived is True
