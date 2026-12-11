"""dominios.json: cada código que nombra existe en el catálogo o entre las fuentes, y cubre todos los dominios."""
from app.models import DOMAINS
from app.seed import SOURCES
from app.services.indicators import catalog_index, default_indicators_for, load_domains


def test_dominios_coherentes():
    d = load_domains()
    cat = catalog_index()
    fuentes = {s["code"] for s in SOURCES}
    assert set(d["dominios"]) == set(DOMAINS)
    implementados = {c for c, i in cat.items() if i["implemented"]}
    # Cada indicador implementado dice de qué fuentes sale (aunque sea ninguna, cuando se calcula del dibujo).
    assert set(d["fuentes_por_indicador"]) == implementados
    for c in d["base"]:
        assert c in implementados
    for dom, v in d["dominios"].items():
        for c in v["indicadores"]:
            assert c in implementados, (dom, c)
        assert set(v["complementarias"]) <= fuentes
    for c, fs in d["fuentes_por_indicador"].items():
        assert set(fs) <= fuentes, c
    assert set(d["siempre"]) <= fuentes


def test_default_indicators_sigue_dominios():
    base = load_domains()["base"]
    assert default_indicators_for("hidrologia")[:len(base)] == base
    assert "HID-DESPL-COSTA" in default_indicators_for("hidrologia")
    assert default_indicators_for("otro") == load_domains()["base"]


def test_fuentes_caben_en_la_tabla():
    """Los textos de cada fuente caben en sus columnas (PostgreSQL no recorta: falla el arranque)."""
    from app.models import DataSource

    for s in SOURCES:
        for k, v in s.items():
            col = DataSource.__table__.columns.get(k)
            if isinstance(v, str) and col is not None and getattr(col.type, "length", None):
                assert len(v) <= col.type.length, (s["code"], k, len(v))
