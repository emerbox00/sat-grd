"""La evolución año por año da lo mismo en Python (PDF) y en JavaScript (OBSERVAR y VERIFICAR)."""
import json
from datetime import datetime
from pathlib import Path

from app.services import evolution as ev

FX = json.loads((Path(__file__).parents[2] / "frontend/src/__fixtures__/evolucion.json").read_text())


def test_orilla_por_ano_igual_que_en_javascript():
    assert ev.profiles_by_year(FX["costa"]) == FX["esperado"]["perfiles"]


def test_series_anuales_igual_que_en_javascript():
    pts = [(datetime.fromisoformat(t.replace("Z", "+00:00")), v) for t, v in FX["puntos"]]
    assert ev.yearly(pts) == FX["esperado"]["anual"]


def test_sin_valores_por_perfil_no_hay_curvas():
    assert ev.profiles_by_year({"series": [{"fecha": "2020-01-01", "perfiles": 3}]}) is None


def test_marco_a_escala_real_igual_que_en_javascript():
    for case in FX["marcos"]:
        got = ev.plot_frame(case["vals"], case["x1"], case["ex"], 920)
        exp = case["esperado"]
        assert abs(got["lo"] - exp["lo"]) < 1e-6 and abs(got["hi"] - exp["hi"]) < 1e-6
        assert abs(got["h"] - exp["h"]) < 1e-6 and got["clipped"] == exp["clipped"]
