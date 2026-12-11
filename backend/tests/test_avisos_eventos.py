"""Fuentes oficiales, población, avisos a contactos, eventos ocurridos, calibración y mapa de riesgo."""
from datetime import date, datetime, timedelta

import numpy as np
import pytest

from app.db import SessionLocal
from app.models import AlertRule, Area, DisasterEvent, Notice, Notification
from app.services import calibration, hazards, notices, official
from app.services.history import mask_polygons
from app.services.indicators import run_analysis

from .test_deslizamiento import fake_get, fake_official, sources  # noqa: F401 - fixture

SQUARE = {"type": "Polygon", "coordinates": [[[-74.80, 11.00], [-74.79, 11.00], [-74.79, 11.01], [-74.80, 11.01], [-74.80, 11.00]]]}


def test_alertas_ideam_por_municipio_y_subzona(sources):  # noqa: F811
    with SessionLocal() as db:
        class A:
            geometry, code = SQUARE, "T"
        place = official.resolve(db, A())
        assert place["en_colombia"] and place["cod_dane"] == "08001" and place["szh_cod"] == "2904"
        assert "nombre del municipio" in place["metodo_municipio"]
        r = official.alert_for(place, "deslizamiento", official.ideam_alerts(db, "deslizamiento"))
        assert r["nivel"] == 3 and r["nivel_texto"] == "alta" and r["dias_con_alerta_14"] == 14
        h = official.alert_for(place, "hidrologica", official.ideam_alerts(db, "hidrologica"))
        assert h["nivel"] == 2 and "naranja" in h["resumen"] and "Directos al Bajo Magdalena" in h["resumen"]
        ev = official.ungrd_events(place)
        # Solo eventos de origen natural del mismo departamento.
        assert [(e["fecha"], e["tipo"]) for e in ev] == [("2025-09-08", "creciente")]
        db.rollback()


def test_fuera_de_colombia(monkeypatch, sources):  # noqa: F811
    base = fake_official()

    def http(url, params=None, timeout=90, text=False):
        if "reverse" in url:
            return {"address": {"city": "Quito", "country_code": "ec"}}
        return base(url, params, timeout, text)
    monkeypatch.setattr(official, "_http", http)
    with SessionLocal() as db:
        class A:
            geometry, code = {"type": "Point", "coordinates": [-78.5, -0.2]}, "Q"
        assert official.resolve(db, A())["en_colombia"] is False
        db.rollback()


def test_poblacion_y_alertas_entran_a_los_indicadores(make_area, sources):  # noqa: F811
    a = make_area(domain="geodinamica", name="Ladera", geometry=SQUARE)
    with SessionLocal() as db:
        hazards.run_due(db)
        res = {r.indicator_code: r for r in run_analysis(db, db.get(Area, a["id"]), "prueba").results}
        assert res["OFI-ALERTA-DESLIZAMIENTO"].value == 3
        assert res["EXP-POBLACION"].value == 2500 and res["EXP-POBLACION"].details["menores_5"] is not None
        assert res["EXP-POBLACION"].details["crecimiento_pct"] == 25
        db.rollback()


def test_contactos_consentimiento_boletin_y_baja(client, analyst, make_area, sources):  # noqa: F811
    a = make_area(domain="hidrologia", name="Barrio junto al arroyo", geometry=SQUARE)
    url = f"/api/areas/{a['id']}/contactos"
    sin = {"name": "Ana Pérez", "role": "jac", "email": "ana@example.org", "phone": "3001234567",
           "min_level": "prioritaria", "consent": False}
    assert client.post(url, json=sin, headers=analyst).status_code == 422
    assert client.post(url, json={**sin, "consent": True, "email": "no-es-correo"}, headers=analyst).status_code == 422
    r = client.post(url, json={**sin, "consent": True, "consent_note": "Aceptó en la reunión de la JAC"}, headers=analyst)
    assert r.status_code == 201, r.text
    client.post(url, json={**sin, "name": "Solo inmediatas", "email": "b@example.org", "min_level": "inmediata",
                           "consent": True}, headers=analyst)

    with SessionLocal() as db:
        hazards.run_due(db)   # la urgencia sube a inmediata y se emite el aviso automático
        db.commit()
    r = client.get(f"/api/areas/{a['id']}/avisos", headers=analyst)
    assert r.status_code == 200
    av = r.json()["avisos"]
    assert len(av) == 1 and av[0]["level"] == "inmediata" and av[0]["trigger"] == "automatico"
    assert av[0]["whatsapp"][0]["enlace"].startswith("https://wa.me/573001234567?text=")
    with SessionLocal() as db:
        mails = db.query(Notification).filter_by(area_id=a["id"], kind="aviso").all()
        assert {m.to_email for m in mails} == {"ana@example.org", "b@example.org"}
        assert all("/api/public/avisos/baja/" in m.body_text and "QUÉ HACER" in m.body_text for m in mails)
        # Una segunda pasada el mismo día no repite el aviso.
        area = db.get(Area, a["id"])
        assert notices.check_and_notify(db, area) is None
        token = db.query(Notice).filter_by(area_id=a["id"]).one().token
        from app.models import AreaContact
        ctoken = db.query(AreaContact).filter_by(email="ana@example.org").one().token

    page = client.get(f"/api/public/boletin/{token}")
    assert page.status_code == 200 and "Qué hacer" in page.text and "123" in page.text
    pdf = client.get(f"/api/public/boletin/{token}.pdf")
    assert pdf.status_code == 200 and pdf.content[:4] == b"%PDF"
    # La baja pide confirmar (los lectores de correo abren enlaces solos) y se hace con POST.
    assert "Dejar de recibir" in client.get(f"/api/public/avisos/baja/{ctoken}").text
    assert "No recibirá más" in client.post(f"/api/public/avisos/baja/{ctoken}").text
    cs = client.get(url, headers=analyst).json()
    assert next(c for c in cs if c["email"] == "ana@example.org")["active"] is False

    # Aviso manual: solo con confirmación; la persona dada de baja ya no lo recibe.
    assert client.post(f"/api/areas/{a['id']}/avisos", json={"confirm": False}, headers=analyst).status_code == 422
    r = client.post(f"/api/areas/{a['id']}/avisos", json={"confirm": True}, headers=analyst)
    assert r.status_code == 201
    with SessionLocal() as db:
        n = db.query(Notice).filter_by(area_id=a["id"], trigger="manual").one()
        last = db.query(Notification).filter_by(area_id=a["id"], kind="aviso").order_by(Notification.created_at.desc()).first()
        assert last.to_email == "b@example.org" and n.emails_sent + n.emails_failed == 1


def test_decision_de_avisar():
    now = datetime(2026, 12, 11)
    n = lambda lvl, days: Notice(level=lvl, created_at=now - timedelta(days=days))  # noqa: E731
    assert notices.decide("inmediata", None, now) == "inmediata"
    assert notices.decide("inmediata", n("prioritaria", 0), now) == "inmediata"
    assert notices.decide("prioritaria", n("inmediata", 0), now) is None
    assert notices.decide("inmediata", n("inmediata", 1), now) is None
    assert notices.decide("inmediata", n("inmediata", 3), now) == "inmediata"
    assert notices.decide("seguimiento", n("inmediata", 1), now) == "normalidad"
    assert notices.decide("seguimiento", n("normalidad", 1), now) is None
    assert notices.decide("programada", None, now) is None


def test_eventos_ungrd_confirmacion_y_calibracion(client, analyst, make_area, monkeypatch, sources):  # noqa: F811
    a = make_area(domain="geodinamica", name="Ladera con historia", geometry=SQUARE)
    aid = a["id"]
    r = client.post(f"/api/areas/{aid}/eventos/ungrd", headers=analyst)
    assert r.status_code == 200 and r.json()["nuevos"] == 1
    assert client.post(f"/api/areas/{aid}/eventos/ungrd", headers=analyst).json()["nuevos"] == 0
    ev = client.get(f"/api/areas/{aid}/eventos", headers=analyst).json()
    assert ev[0]["status"] == "propuesto" and ev[0]["origin"] == "ungrd"
    assert client.post(f"/eventos/{ev[0]['id']}/revision", json={"status": "confirmado"}).status_code == 404
    r = client.post(f"/api/eventos/{ev[0]['id']}/revision", json={"status": "confirmado"}, headers=analyst)
    assert r.json()["status"] == "confirmado"

    # Tres deslizamientos reportados por la comunidad en días de mucha lluvia.
    days = [date(2024, 10, 10), date(2025, 5, 3), date(2025, 10, 20)]
    for d in days:
        r = client.post(f"/api/areas/{aid}/eventos", json={"occurred_on": d.isoformat(), "kind": "deslizamiento",
                                                            "description": "Caída de tierra sobre la vía", "people": 4},
                        headers=analyst)
        assert r.status_code == 201, r.text
    assert client.post(f"/api/areas/{aid}/eventos", json={"occurred_on": days[0].isoformat(), "kind": "deslizamiento"},
                       headers=analyst).status_code == 409
    assert client.post(f"/api/areas/{aid}/eventos", json={"occurred_on": "2099-01-01", "kind": "deslizamiento"},
                       headers=analyst).status_code == 422

    base = fake_get(history_mm=2.0)
    wet = {d - timedelta(days=k) for d in days for k in range(3)}

    def get(url, params):
        out = base(url, params)
        if url == hazards.ARCHIVE and "precipitation_sum" in params.get("daily", "") and "et0" not in params["daily"]:
            dd = out["daily"]
            dd["precipitation_sum"] = [80.0 if date.fromisoformat(t) in wet else v for t, v in
                                       zip(dd["time"], dd["precipitation_sum"])]
        return out
    monkeypatch.setattr(hazards, "_get", get)
    r = client.get(f"/api/areas/{aid}/calibracion", headers=analyst)
    assert r.status_code == 200, r.text
    cal = r.json()
    lluvia = next(x for x in cal["indices"] if x["indice"] == "lluvia")
    actual = next(t for t in lluvia["tabla"] if t["actual"])
    assert lluvia["eventos_con_dato"] == 4 and actual["aciertos"] == 3   # la creciente de la UNGRD no tuvo lluvia
    assert "propuesto" in lluvia and lluvia["propuesto"] >= 1
    assert client.post(f"/api/areas/{aid}/calibracion/aplicar", json={
        "indicator_code": "GEO-LLUVIA-ACUM", "threshold": lluvia["propuesto"], "confirm": False}, headers=analyst).status_code == 422
    r = client.post(f"/api/areas/{aid}/calibracion/aplicar", json={
        "indicator_code": "GEO-LLUVIA-ACUM", "threshold": lluvia["propuesto"], "confirm": True}, headers=analyst)
    assert r.status_code == 200
    with SessionLocal() as db:
        rule = db.get(AlertRule, r.json()["rule_id"])
        assert rule.threshold == lluvia["propuesto"] and "calibrado" in rule.name
        assert db.query(DisasterEvent).filter_by(area_id=aid, status="confirmado").count() == 4

    # El informe menciona lo que ya ocurrió y el expediente trae los eventos confirmados.
    inf = client.get(f"/api/areas/{aid}/informe", headers=analyst).json()
    textos = " ".join(p["texto"] for s in inf["secciones"] for p in s["parrafos"])
    assert "3 deslizamientos" in textos and "1 creciente súbita" in textos
    import json as _json
    doc = client.get(f"/api/areas/{aid}/expediente.json", headers=analyst).json()
    assert len(_json.loads(doc["presentacion"])["eventos_ocurridos"]) == 4


def test_evaluar_umbral():
    series = {(date(2025, 1, 1) + timedelta(days=i)).isoformat(): 0.3 for i in range(730)}
    for d in ("2025-03-10", "2025-08-01", "2026-02-02"):
        series[d] = 2.2
    series["2025-05-05"] = 1.1   # un día alto sin evento
    out = calibration.evaluate(series, [date(2025, 3, 11), date(2025, 8, 2), date(2026, 2, 2)])
    t1 = next(r for r in out["tabla"] if r["umbral"] == 1.0)
    assert t1["aciertos"] == 3 and t1["dias_alerta_anio"] == 2.0
    assert out["propuesto"] == 2.0   # acierta igual con menos días de alerta


def test_mascara_a_poligonos_y_mapa(client, analyst, make_area, sources):  # noqa: F811
    m = np.zeros((60, 60), bool)
    m[10:30, 10:40] = True
    m[50, 50] = True   # un píxel suelto se descarta
    g = mask_polygons(m, 500000.0, 1200000.0, 10.0, lambda x, y: (x / 1e5 - 80, y / 1e5))
    assert g["type"] == "Polygon"
    xs = [c[0] for c in g["coordinates"][0]]
    assert max(xs) - min(xs) == pytest.approx(0.003, abs=1e-6)

    a = make_area(domain="hidrologia", name="Arroyo", geometry=SQUARE)
    with SessionLocal() as db:
        hazards.run_due(db)
        db.commit()
    r = client.post(f"/api/areas/{a['id']}/observations", json={
        "kind": "medicion", "variable": "agua_ha", "value": 3.2, "unit": "ha", "acquisition_date": "2025-10-01T15:00:00",
        "geometry": {"type": "Polygon", "coordinates": [[[-74.797, 11.004], [-74.795, 11.004], [-74.795, 11.006], [-74.797, 11.004]]]}},
        headers=analyst)
    assert r.status_code == 201, r.text
    mp = client.get(f"/api/areas/{a['id']}/mapa-riesgo", headers=analyst).json()
    capas = mp["capas"]
    assert capas["agua"]["ultima"]["valor"] == 3.2
    pts = capas["edificaciones"]["puntos"]
    assert len(pts) == 4 and pts[0][2] == "r"   # la casa junto al río va primero
    assert capas["ronda"]["geometry"]["type"] in ("Polygon", "MultiPolygon")
