"""Datos diarios por dominio: pendiente, lluvia, racha seca, balance de agua, caudal, oleaje, focos de calor,
exposición y señales de campo. Todas las fuentes externas se simulan."""
from datetime import date, timedelta
from types import SimpleNamespace

import numpy as np
import pytest

from app.config import settings
from app.db import SessionLocal
from app.models import Area, Observation
from app.services import exposure, hazards, landslide
from app.services.indicators import run_analysis
from tests.test_evidencia_verificable import capture


def _plane(deg_x: float):
    """Elevaciones de un plano inclinado deg_x grados hacia el este."""
    def fake(points):
        lon0 = points[0][0]
        m = 111_320 * np.cos(np.radians(points[0][1]))
        return [float((p[0] - lon0) * m * np.tan(np.radians(deg_x))) for p in points]
    return fake


def fake_get(history_mm=5.0, recent=None, forecast=(0.0, 0.0, 0.0), river=True, sea=True, flow_peak=900.0):
    """Simula Open-Meteo (archivo, pronóstico, caudal y oleaje)."""
    recent = list(recent if recent is not None else [0.0] * 89 + [60.0, 70.0, 80.0])

    def get(url, params):
        rng = np.random.default_rng(1)
        if url == hazards.ARCHIVE:
            start, end = date.fromisoformat(params["start_date"]), date.fromisoformat(params["end_date"])
            n = (end - start).days + 1
            times = [(start + timedelta(days=i)).isoformat() for i in range(n)]
            return {"daily": {"time": times, "precipitation_sum": [float(v) for v in rng.exponential(history_mm, n)],
                              "et0_fao_evapotranspiration": [4.0] * n}}
        if url == hazards.FORECAST:
            today = date.today()
            times = [(today - timedelta(days=len(recent) - i)).isoformat() for i in range(len(recent))]
            times += [(today + timedelta(days=i)).isoformat() for i in range(len(forecast))]
            vals = recent + list(forecast)
            return {"utc_offset_seconds": 0, "daily": {"time": times, "precipitation_sum": vals,
                                                       "et0_fao_evapotranspiration": [4.0] * len(vals)}}
        if url == hazards.FLOOD:
            if "start_date" in params:
                start, end = date.fromisoformat(params["start_date"]), date.fromisoformat(params["end_date"])
                n = (end - start).days + 1
                times = [(start + timedelta(days=i)).isoformat() for i in range(n)]
                q = [float(v) for v in (rng.gamma(2, 50, n) if river else np.zeros(n))]
                return {"latitude": 11.0, "longitude": -74.8, "daily": {"time": times, "river_discharge": q}}
            today = date.today()
            times = [(today + timedelta(days=i - 3)).isoformat() for i in range(13)]
            q = [100.0] * 13
            q[6] = flow_peak
            return {"daily": {"time": times, "river_discharge": q, "river_discharge_max": [v * 1.4 for v in q]}}
        if url == hazards.MARINE:
            if "start_date" in params:
                start, end = date.fromisoformat(params["start_date"]), date.fromisoformat(params["end_date"])
                n = (end - start).days + 1
                lat = params["latitude"] if sea else params["latitude"] + 3
                return {"latitude": lat, "longitude": params["longitude"],
                        "daily": {"wave_height_max": [float(v) for v in rng.gamma(4, 0.3, n)]}}
            today = date.today()
            return {"daily": {"time": [(today + timedelta(days=i)).isoformat() for i in range(7)],
                              "wave_height_max": [1.0, 1.2, 3.5, 2.0, 1.0, 1.0, 1.0]}}
        raise AssertionError(url)
    return get


def fake_overpass(area_lon=-74.795, area_lat=11.005):
    """Tres edificaciones dentro, una a 20 m de un río, una escuela cerca, una vía."""
    def fetch(q):
        b = lambda i, lo, la: {"type": "way", "id": i, "center": {"lon": lo, "lat": la}, "tags": {"building": "yes"}}
        return {"elements": [
            b(1, area_lon, area_lat), b(2, area_lon + 0.001, area_lat), b(3, area_lon - 0.001, area_lat + 0.001),
            b(4, area_lon + 0.002, area_lat + 0.0002),
            {"type": "node", "id": 9, "lon": area_lon, "lat": area_lat + 0.002, "tags": {"amenity": "school", "name": "IE El Cerro"}},
            {"type": "way", "id": 20, "tags": {"highway": "residential"},
             "geometry": [{"lon": -74.80, "lat": area_lat}, {"lon": -74.79, "lat": area_lat}]},
            {"type": "way", "id": 30, "tags": {"waterway": "stream"},
             "geometry": [{"lon": area_lon + 0.002, "lat": 11.00}, {"lon": area_lon + 0.002, "lat": 11.01}]},
        ]}
    return fetch


def fake_official(slide="ALTA", hydro=2, level=2.4, ungrd=True):
    """Simula datos.gov.co, el IDEAM y Nominatim para Barranquilla."""
    today = date.today()
    days = [(today - timedelta(days=13 - i)) for i in range(14)]

    def http(url, params=None, timeout=90, text=False):
        params = params or {}
        if "reverse" in url:
            return {"address": {"city": "Barranquilla", "state": "Atlántico", "country_code": "co"}}
        if "gdxc-w37w" in url:
            return [{"cod_dpto": "08", "dpto": "ATLÁNTICO", "cod_mpio": "08001", "nom_mpio": "BARRANQUILLA",
                     "latitud": "10,96", "longitud": "-74,80"},
                    {"cod_dpto": "05", "dpto": "ANTIOQUIA", "cod_mpio": "05001", "nom_mpio": "MEDELLÍN",
                     "latitud": "6,24", "longitud": "-75,58"}]
        if "5kjg-nuda" in url:
            return [{"cod_szh": "2904", "nom_szh": "Directos al Bajo Magdalena", "nom_zh": "Bajo Magdalena", "nom_ah": "Magdalena Cauca"}]
        if "Alertas_Hidrologicas" in url:
            head = "CODIGO;ÁREA HIDROGRÁFICA;NOMBRE SZH;" + ";".join(f"{d.day}/{d.month:02d}/{d.year} 0:00" for d in days)
            return head + "\n2904;Magdalena Cauca;Directos;" + ";".join(["0"] * 13 + [str(hydro)]) + "\n"
        if "Alertas_Deslizamientos" in url or "Alertas_Incendios" in url:
            rows = ["OBJECTID;REGION;DEPARTAMENTO;MUNICIPIO;COD_DANE;TEXTO_AMENAZA;FECHA_EJECUCION"]
            rows += [f"{i};Caribe;ATLANTICO;BARRANQUILLA;8001;{'BAJA' if i < 13 else slide};{d.day:02d}/{d.month:02d}/{d.year}"
                     for i, d in enumerate(days)]
            return "\n".join(rows)
        if "bdmn-sqnh" in url:
            sel = params.get("$select", "")
            if "nombreestacion" in sel:
                return [{"codigoestacion": "0029047000", "nombreestacion": "TEBSA BQUILLA AUT", "latitud": "10.94",
                         "longitud": "-74.76", "municipio": "Soledad", "ultima": today.isoformat()}]
            if "date_trunc_ymd" in sel:
                return [{"d": (today - timedelta(days=400 - i)).isoformat() + "T00:00:00.000", "v": str(1 + (i % 10) / 10)}
                        for i in range(400)]
            return [{"v": str(level), "t": today.isoformat() + "T06:00:00.000"}]
        if any(ds in url for ds in ("wwkg-r6te", "rgre-6ak4", "2343-nuqp")):
            if not ungrd or "2343-nuqp" not in url:
                return []
            return [{"fecha": "2025-09-08T00:00:00.000", "departamento": "ATLANTICO", "municipio": "BARRANQUILLA",
                     "evento": "CRECIENTE SUBITA", "personas": "12", "familias": "3", "viviendas_averiadas": "2",
                     "codigo_emergencia": "5009", "comentarios": "Arroyo Orinoco"},
                    {"fecha": "2024-05-01T00:00:00.000", "departamento": "ATLANTICO", "municipio": "BARRANQUILLA",
                     "evento": "ACCIDENTE DE TRANSITO", "personas": "2"},
                    {"fecha": "2024-06-01T00:00:00.000", "departamento": "BOLIVAR", "municipio": "BARRANQUILLA",
                     "evento": "INUNDACION", "personas": "2"}]
        raise AssertionError(f"URL no simulada: {url}")
    return http


def fake_population(geom, service, variable, year=0):
    if variable == "Total Population":
        return 2000.0 if year == 946684800000 else (300.0 if geom.area < 1e-6 else 2500.0)
    return 40.0


@pytest.fixture
def sources(monkeypatch):
    from app.services import official, population

    monkeypatch.setattr(official, "_http", fake_official())
    monkeypatch.setattr(population, "zonal_sum", fake_population)
    monkeypatch.setattr(hazards, "_get", fake_get())
    monkeypatch.setattr(landslide, "elevations", _plane(25))
    monkeypatch.setattr(exposure, "fetch", fake_overpass())
    monkeypatch.setattr(settings, "firms_map_key", "clave-de-prueba")
    csv_text = ("latitude,longitude,bright_ti4,scan,track,acq_date,acq_time,satellite,instrument,confidence,version,bright_ti5,frp,daynight\n"
                "11.004,-74.794,330,0.4,0.4,2026-12-09,0612,N20,VIIRS,n,2.0NRT,290,5.1,N\n"
                "11.030,-74.794,331,0.4,0.4,2026-12-09,0612,N20,VIIRS,h,2.0NRT,290,9.0,N\n"
                "11.004,-74.794,330,0.4,0.4,2026-12-08,0612,N20,VIIRS,l,2.0NRT,290,1.0,N\n")
    monkeypatch.setattr(hazards.httpx, "get", lambda url, timeout=60: SimpleNamespace(text=csv_text))


def test_pendiente_de_un_plano(monkeypatch):
    monkeypatch.setattr(landslide, "elevations", _plane(20))
    s = landslide.slope_stats({"type": "Polygon", "coordinates": [[[-74.8, 11], [-74.79, 11], [-74.79, 11.01], [-74.8, 11.01], [-74.8, 11]]]})
    assert s["media_grados"] == pytest.approx(20, abs=0.5) and s["aplica"] is True
    assert len(s["malla"]["grados"]) == len(s["malla"]["lon"])
    monkeypatch.setattr(landslide, "elevations", _plane(2))
    s = landslide.slope_stats({"type": "Point", "coordinates": [-74.8, 11]})
    assert s["max_grados"] < landslide.FLAT_MAX_DEG and s["aplica"] is False and s["puntos"] >= 9


def test_referencias_de_clima(monkeypatch):
    monkeypatch.setattr(hazards, "_get", fake_get())
    with SessionLocal() as db:
        ref = hazards.climate_reference(db, 11.0, -74.8)
        db.rollback()
    rec = hazards.recent_weather(11.0, -74.8)
    r = hazards.rain_index(ref, rec)
    w3 = next(w for w in r["ventanas"] if w["dias"] == 3)
    assert w3["mm"] == 210.0 and r["indice"] >= 1 and "por encima" in hazards.rain_summary(r)
    d = hazards.dry_spell(ref, rec)
    assert d["dias_sin_lluvia"] == 0
    b = hazards.water_balance(ref, rec)
    # 89 días secos con 4 mm diarios de evapotranspiración: mucho más seco que un clima con 5 mm de lluvia media.
    assert b["mm_90"] < 0 and b["percentil_90"] <= 10 and "seco" in hazards.balance_summary(b)
    monkeypatch.setattr(hazards, "_get", fake_get(recent=[0.0] * 92))
    d = hazards.dry_spell(ref, hazards.recent_weather(11.0, -74.8))
    assert d["dias_sin_lluvia"] == 92 and d["indice"] > 1 and "días seguidos sin lluvia" in hazards.dry_summary(d)


def test_caudal_y_oleaje(monkeypatch):
    monkeypatch.setattr(hazards, "_get", fake_get(flow_peak=900.0))
    with SessionLocal() as db:
        fr = hazards.flow_reference(db, 11.0, -74.8)
        assert fr["aplica"] and fr["q2_m3s"] > 0
        f = hazards.flow_forecast(fr, 11.0, -74.8)
        assert f["indice"] == pytest.approx(900 / fr["q2_m3s"], rel=0.01) and f["escenario_alto_7d_m3s"] == pytest.approx(1260)
        assert "crecida que se alcanza en promedio cada 2 años" in hazards.flow_summary(f) and "," in hazards.flow_summary(f)
        wr = hazards.wave_reference(db, 11.0, -74.8)
        w = hazards.wave_forecast(wr, 11.0, -74.8)
        assert w["pico_m"] == 3.5 and w["indice"] > 1
        db.rollback()
    monkeypatch.setattr(hazards, "_get", fake_get(river=False, sea=False))
    with SessionLocal() as db:
        assert hazards.flow_reference(db, 12.0, -73.0)["aplica"] is False
        assert hazards.wave_reference(db, 12.0, -73.0)["aplica"] is False
        db.rollback()


def test_exposicion_con_ronda_y_ladera():
    geom = {"type": "Polygon", "coordinates": [[[-74.80, 11.00], [-74.79, 11.00], [-74.79, 11.01], [-74.80, 11.01], [-74.80, 11.00]]]}
    grid = {"lon": [-74.795, -74.793], "lat": [11.005, 11.005], "grados": [5.0, 20.0]}
    x = exposure.compute(geom, "EPSG:32618", grid, fetcher=fake_overpass())
    assert x["edificaciones_dentro"] == 4 and x["edificaciones_alrededor"] == 4
    assert x["servicios_total"] == 1 and x["servicios"][0]["nombre"] == "IE El Cerro"
    assert x["vias_km"] > 1 and x["edificaciones_ronda"] == 1 and x["edificaciones_ladera"] == 1
    assert "edificaciones a 30 m o menos" in exposure.summary(x)


def test_flujo_todos_los_dominios(client, analyst, make_area, sources):
    ids = {d: make_area(domain=d, name=f"Área {d}", geometry={"type": "Polygon", "coordinates": [[[-74.80, 11.00], [-74.79, 11.00], [-74.79, 11.01], [-74.80, 11.01], [-74.80, 11.00]]]})["id"]
           for d in ("geodinamica", "hidrologia", "riesgos", "agricultura", "urbano", "infraestructura")}
    with SessionLocal() as db:
        out = hazards.run_due(db)
        assert out["fallidas"] == 0, out
        assert not any(out["errores"].get(c) for c in out["errores"]), out["errores"]
        res = {}
        for d, aid in ids.items():
            area = db.get(Area, aid)
            res[d] = {r.indicator_code: r for r in run_analysis(db, area, "prueba").results}
        g = res["geodinamica"]
        assert g["GEO-PENDIENTE"].value == pytest.approx(25, abs=0.5) and g["GEO-LLUVIA-ACUM"].value >= 1
        assert g["EXP-EDIFICACIONES"].value == 4 and g["EXP-SERVICIOS"].value == 1
        h = res["hidrologia"]
        assert h["HID-CAUDAL-PRONOSTICO"].status == "ok" and h["HID-CAUDAL-PRONOSTICO"].value > 1
        assert h["HID-OLEAJE"].status == "ok" and h["HID-LLUVIA-ACUM"].value >= 1
        assert h["EXP-EDIF-RONDA"].value == 1
        r = res["riesgos"]
        assert r["RIE-FOCOS-CALOR"].value == 1 and r["RIE-DIAS-SECOS"].status == "ok"
        assert res["agricultura"]["AGR-BALANCE-HIDRICO"].value <= 10
        u = res["urbano"]
        assert u["URB-EDIF-LADERA"].status == "ok" and u["URB-EDIF-LADERA"].value == 4
        assert res["infraestructura"]["HID-CAUDAL-PRONOSTICO"].status == "ok"
        # Una segunda pasada el mismo día no repite consultas.
        assert hazards.update_area(db, db.get(Area, ids["hidrologia"]))["agregadas"] == []
        db.commit()

    # Señales de campo de varios grupos en una sola foto; cada indicador cuenta las de su grupo.
    r, _, _ = capture(client, analyst, ids["hidrologia"], signals="agua_alta,cauce_obstruido,humo")
    assert r.status_code == 201, r.text
    with SessionLocal() as db:
        res = {x.indicator_code: x for x in run_analysis(db, db.get(Area, ids["hidrologia"]), "prueba").results}
        assert res["HID-SENALES-CAMPO"].value == 2
        assert "El agua está más alta de lo normal" in res["HID-SENALES-CAMPO"].details["resumen"]
        sig = db.query(Observation).filter_by(area_id=ids["hidrologia"], variable="senales_campo").one()
        assert sig.details["grupos"] == ["incendio", "inundacion"]
        db.rollback()


def test_llano_sin_rio_y_sin_clave(client, analyst, make_area, monkeypatch, sources):
    monkeypatch.setattr(landslide, "elevations", _plane(1))
    monkeypatch.setattr(hazards, "_get", fake_get(river=False, sea=False))
    monkeypatch.setattr(settings, "firms_map_key", None)
    geo = make_area(domain="geodinamica", name="Llano", geometry={"type": "Point", "coordinates": [-73.0, 12.0]})["id"]
    hid = make_area(domain="hidrologia", name="Lejos del mar", geometry={"type": "Point", "coordinates": [-73.0, 12.0]})["id"]
    rie = make_area(domain="riesgos", name="Sin clave", geometry={"type": "Point", "coordinates": [-73.0, 12.0]})["id"]
    with SessionLocal() as db:
        out = hazards.run_due(db)
        assert "Falta la clave FIRMS_MAP_KEY" in out["errores"][db.get(Area, rie).code]["fuego"]
        g = {r.indicator_code: r for r in run_analysis(db, db.get(Area, geo), "prueba").results}
        assert g["GEO-LLUVIA-ACUM"].status == "no_aplica"
        h = {r.indicator_code: r for r in run_analysis(db, db.get(Area, hid), "prueba").results}
        assert h["HID-CAUDAL-PRONOSTICO"].status == "no_aplica" and h["HID-OLEAJE"].status == "no_aplica"
        rr = {r.indicator_code: r for r in run_analysis(db, db.get(Area, rie), "prueba").results}
        assert rr["RIE-FOCOS-CALOR"].status == "datos_insuficientes" and "FIRMS_MAP_KEY" in rr["RIE-FOCOS-CALOR"].details["motivo"]
        db.commit()
    # Una señal de deslizamiento en el llano vuelve a activar la lluvia; una de incendio, no.
    capture(client, analyst, geo, signals="humo")
    with SessionLocal() as db:
        g = {r.indicator_code: r for r in run_analysis(db, db.get(Area, geo), "prueba").results}
        assert g["GEO-LLUVIA-ACUM"].status == "no_aplica"
        db.rollback()
    capture(client, analyst, geo, signals="grietas_suelo")
    with SessionLocal() as db:
        g = {r.indicator_code: r for r in run_analysis(db, db.get(Area, geo), "prueba").results}
        assert g["GEO-LLUVIA-ACUM"].status == "ok" and g["GEO-SENALES-CAMPO"].value == 1
        db.rollback()


def test_senal_desconocida(client, analyst, make_area):
    a = make_area(domain="geodinamica")
    r, _, _ = capture(client, analyst, a["id"], signals="ovnis")
    assert r.status_code == 422


def test_informe_cinco_partes(client, analyst, make_area, sources):
    """El informe sale de los datos: cada parte existe, las recomendaciones tienen plazo y urgencia, y entra al expediente."""
    a = make_area(domain="hidrologia", name="Ciénaga con casas en la orilla", geometry={"type": "Polygon", "coordinates": [[[-74.80, 11.00], [-74.79, 11.00], [-74.79, 11.01], [-74.80, 11.01], [-74.80, 11.00]]]})
    with SessionLocal() as db:
        hazards.run_due(db)
        run_analysis(db, db.get(Area, a["id"]), "prueba")
        db.commit()
    r = client.get(f"/api/areas/{a['id']}/informe", headers=analyst)
    assert r.status_code == 200, r.text
    inf = r.json()
    assert [s["id"] for s in inf["secciones"]] == ["hoy", "cambio", "escenarios", "expuestos", "recomendaciones"]
    assert inf["urgencia"] == "inmediata" and "actuar pronto" in inf["titulo"]
    textos = " ".join(p["texto"] for s in inf["secciones"] for p in s["parrafos"])
    assert "puede salirse de su cauce" in textos and "ronda hídrica" in textos and "IE El Cerro" in textos
    primera = inf["recomendaciones"][0]
    assert primera["urgencia"] == "inmediata" and primera["plazo"] == "en las próximas 24 a 72 horas"
    # Manda la alerta oficial del IDEAM (naranja en la subzona); después va la del caudal propio.
    assert "CMGRD" in primera["responsable"] and "OFI-ALERTA-HIDROLOGICA" in primera["indicadores"]
    assert any("HID-CAUDAL-PRONOSTICO" in x["indicadores"] and x["urgencia"] == "inmediata" for x in inf["recomendaciones"])
    hoy = next(s for s in inf["secciones"] if s["id"] == "hoy")["parrafos"]
    assert "alerta hidrológica naranja" in hoy[0]["texto"] and "misma dirección" in hoy[0]["texto"]
    assert any("TEBSA" in p["texto"] and "percentil" in p["texto"] for p in hoy)
    assert "Viven unas 2.500 personas" in textos and "menores de 5 años" in textos
    # Cada párrafo nombra de qué indicadores sale (salvo los avisos generales).
    escen = next(s for s in inf["secciones"] if s["id"] == "escenarios")["parrafos"]
    assert all(p["indicadores"] for p in escen[:-1])

    # Texto humano: queda marcado aparte y entra al expediente firmado.
    assert client.put(f"/api/areas/{a['id']}/informe/nota", json={"texto": "La JAC pidió apoyo al CMGRD."},
                      headers=analyst).status_code == 200
    doc = client.get(f"/api/areas/{a['id']}/expediente.json", headers=analyst).json()
    import json as _json
    pres = _json.loads(doc["presentacion"])
    assert pres["informe"]["secciones"][4]["parrafos"] and pres["redaccion_humana"]["texto"] == "La JAC pidió apoyo al CMGRD."
    assert pres["redaccion_humana"]["autor"]
    pdf = client.get(f"/api/areas/{a['id']}/expediente.pdf", headers=analyst)
    assert pdf.status_code == 200 and pdf.content[:4] == b"%PDF"
    try:
        import io as _io

        from pypdf import PdfReader
    except ImportError:
        return
    text = " ".join(pg.extract_text() for pg in PdfReader(_io.BytesIO(pdf.content)).pages[:4])
    assert "Qué puede pasar" in text and "Qué se recomienda" in text and "La JAC pidió apoyo" in text


def test_informe_area_vacia(client, analyst, make_area):
    a = make_area(domain="agricultura", name="Finca sin datos")
    inf = client.get(f"/api/areas/{a['id']}/informe", headers=analyst).json()
    assert inf["urgencia"] == "seguimiento"
    hoy = inf["secciones"][0]["parrafos"][0]["texto"]
    assert "Todavía no hay datos" in hoy
