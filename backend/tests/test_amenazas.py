"""Amenazas por dominio: catálogo coherente, se eligen al crear o editar y activan lo que cada una necesita."""
from app.services import amenazas
from app.services.hazards import SIGNAL_GROUP_OF, SIGNAL_INDICATOR
from app.services.history import ANALYSES
from app.services.indicators import catalog_index, load_domains
from app.models import DOMAINS
from tests.conftest import square


def test_catalogo_coherente():
    cat = catalog_index()
    fuentes = load_domains()["fuentes_por_indicador"]
    codes = [h["codigo"] for h in amenazas.catalog()]
    assert len(codes) == len(set(codes))
    for h in amenazas.catalog():
        assert h["dominio"] in DOMAINS
        for i in h["indicadores"]:
            assert i in cat and cat[i]["implemented"] and i in fuentes, (h["codigo"], i)
        assert set(h["satelite"]) | set(h["factores"]) <= ANALYSES, h["codigo"]
        # Cada señal que se pregunta cuenta en un indicador de señales que la amenaza activa.
        grupos = {SIGNAL_INDICATOR[i] for i in h["indicadores"] if i in SIGNAL_INDICATOR}
        for s in h["senales"]:
            assert SIGNAL_GROUP_OF.get(s) in grupos, (h["codigo"], s)
    assert any(h["codigo"] == "desecamiento_rio" and h["dominio"] == "hidrologia" for h in amenazas.catalog())
    # Cada dominio con contenido tiene al menos una amenaza.
    assert {h["dominio"] for h in amenazas.catalog()} == set(DOMAINS) - {"otro"}


def test_crear_area_con_varias_amenazas(client, analyst):
    body = {"name": "Humedal con amenazas", "domain": "hidrologia", "geometry": square(-62.0, -4.0, 0.005),
            "hazards": ["inundacion", "erosion_costera"]}
    a = client.post("/api/areas", json=body, headers=analyst).json()
    assert a["hazards"] == ["erosion_costera", "inundacion"]  # en el orden del catálogo
    for i in ("HID-DESPL-COSTA", "HID-CAMBIO-SUP-AGUA", "HID-CAUDAL-PRONOSTICO"):
        assert i in a["indicators"]
    assert {"sentinel2", "sentinel1_rtc", "glofas"} <= set(a["source_codes"])
    assert a["activacion"]["imagenes"] == ["orilla", "agua", "radar"] and a["activacion"]["lanzado"] is False
    hist = client.get(f"/api/areas/{a['id']}/historico", headers=analyst).json()
    assert hist["imagenes_sugeridas"] == ["orilla", "agua", "radar"] and "oleaje" in hist["factores_sugeridos"]


def test_amenaza_de_otro_dominio_se_rechaza(client, analyst):
    body = {"name": "Mal", "domain": "hidrologia", "geometry": square(-62.1, -4.0, 0.005), "hazards": ["incendio_forestal"]}
    r = client.post("/api/areas", json=body, headers=analyst)
    assert r.status_code == 422 and "Incendio forestal" in r.text


def test_editar_dominio_y_amenaza_conserva_indicadores(client, analyst, make_area):
    a = make_area(domain="riesgos", name="Humedal mal ubicado", geometry=square(-62.2, -4.0, 0.005))
    before = set(a["indicators"])
    r = client.patch(f"/api/areas/{a['id']}", json={"domain": "hidrologia", "hazards": ["desecamiento_humedal"]},
                     headers=analyst).json()
    assert r["domain"] == "hidrologia" and r["hazards"] == ["desecamiento_humedal"]
    assert before <= set(r["indicators"]) and "AGR-BALANCE-HIDRICO" in r["indicators"]
    # Cambiar de dominio sin decir amenazas quita las que eran del anterior.
    r2 = client.patch(f"/api/areas/{a['id']}", json={"domain": "geodinamica"}, headers=analyst).json()
    assert r2["hazards"] == []
    hist = client.get(f"/api/areas/{a['id']}/history", headers=analyst)
    assert hist.status_code == 200
