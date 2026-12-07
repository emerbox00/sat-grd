"""Anomalías por estacionalidad.

Pregunta: ¿el valor de este mes es normal para esta época del año en este mismo sitio?

Método (el mismo en frontend/src/seasonal.ts; una prueba cruzada comprueba que coinciden):
1. Se toma un valor por mes: la mediana de las observaciones válidas de ese mes.
2. La referencia de un mes son los valores de los OTROS años en el mismo mes y en los meses vecinos (±1). Se excluye
   el propio año para que un año raro no se compare consigo mismo.
3. Hace falta al menos 4 valores de referencia de al menos 2 años distintos. Si no, el mes queda «sin referencia».
4. Se calcula la mediana de la referencia y una escala robusta: 1,4826 × MAD (desviación absoluta mediana), con un
   mínimo por variable para que una referencia muy estable no convierta cualquier diferencia en anomalía.
5. z = (valor − mediana) / escala. |z| < 2: normal; 2 ≤ |z| < 3,5: inusual; |z| ≥ 3,5: muy inusual.

No dice por qué cambió nada ni corrige marea, nubes residuales o cambios de sensor.
"""
from __future__ import annotations

from datetime import datetime
from statistics import median

METHOD = "seasonal@1"
WINDOW = 1          # meses vecinos a cada lado
MIN_REF = 4         # valores de referencia mínimos
MIN_YEARS = 2       # años distintos mínimos en la referencia
Z_UNUSUAL = 2.0
Z_VERY = 3.5

# Variables con serie mensual y su escala mínima (en las unidades de la variable).
FLOORS: dict[str, tuple[float, float]] = {
    # variable: (mínimo absoluto, fracción de |mediana|) → escala mínima = max(abs, frac·|mediana|)
    "ndvi_medio": (0.02, 0.0),
    "agua_ha": (0.1, 0.05),
    "agua_radar_ha": (0.1, 0.05),
    "suelo_desnudo_pct": (1.0, 0.0),
}
INDICATOR = {"ndvi_medio": "EST-ANOM-NDVI", "agua_ha": "EST-ANOM-AGUA", "agua_radar_ha": "EST-ANOM-AGUA-RADAR",
             "suelo_desnudo_pct": "EST-ANOM-SUELO"}


def _round(v: float, n: int = 6) -> float:
    return float(round(v, n))


def monthly(points: list[tuple[datetime, float, str]]) -> list[dict]:
    """[(fecha, valor, id)] → un valor por mes (mediana), ordenado, con los ids de las observaciones usadas."""
    by: dict[str, list[tuple[datetime, float, str]]] = {}
    for t, v, i in points:
        by.setdefault(f"{t.year:04d}-{t.month:02d}", []).append((t, v, i))
    out = []
    for k in sorted(by):
        rows = by[k]
        out.append({"mes": k, "anio": int(k[:4]), "m": int(k[5:]), "valor": _round(median(r[1] for r in rows)),
                    "fecha": max(r[0] for r in rows), "ids": [r[2] for r in rows]})
    return out


def _near(m1: int, m2: int) -> bool:
    d = abs(m1 - m2) % 12
    return min(d, 12 - d) <= WINDOW


def classify(z: float | None) -> str:
    if z is None:
        return "sin_referencia"
    a = abs(z)
    return "normal" if a < Z_UNUSUAL else "inusual" if a < Z_VERY else "muy_inusual"


def evaluate(variable: str, points: list[tuple[datetime, float, str]]) -> list[dict]:
    """Para cada mes con dato: su referencia estacional, z, clase y dirección."""
    months = monthly(points)
    floor_abs, floor_frac = FLOORS.get(variable, (0.0, 0.0))
    out = []
    for p in months:
        ref = [q for q in months if q["anio"] != p["anio"] and _near(q["m"], p["m"])]
        years = sorted({q["anio"] for q in ref})
        row = {"mes": p["mes"], "fecha": p["fecha"], "valor": p["valor"], "ids": p["ids"], "n_ref": len(ref),
               "anios_ref": years, "mediana": None, "escala": None, "min_ref": None, "max_ref": None, "z": None,
               "clase": "sin_referencia", "direccion": None, "ref_ids": [i for q in ref for i in q["ids"]]}
        if len(ref) >= MIN_REF and len(years) >= MIN_YEARS:
            vals = [q["valor"] for q in ref]
            med = median(vals)
            mad = median(abs(v - med) for v in vals)
            scale = max(1.4826 * mad, floor_abs, floor_frac * abs(med))
            z = (p["valor"] - med) / scale if scale > 0 else 0.0
            row.update(mediana=_round(med), escala=_round(scale), min_ref=_round(min(vals)), max_ref=_round(max(vals)),
                       z=_round(z, 3), clase=classify(z), direccion="alto" if z > 0 else "bajo" if z < 0 else None)
        out.append(row)
    return out


MONTHS_ES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre",
             "noviembre", "diciembre"]


DECIMALS = {"ndvi_medio": 2, "agua_ha": 1, "agua_radar_ha": 1, "suelo_desnudo_pct": 1}


def num(v: float, dec: int) -> str:
    """Número con coma decimal, como se escribe en español."""
    return f"{v:.{dec}f}".replace(".", ",")


def sentence(variable_label: str, unit: str, r: dict, variable: str = "") -> str:
    """Frase en lenguaje sencillo para un mes evaluado."""
    dec = DECIMALS.get(variable, 2)
    f = lambda v: num(v, dec)  # noqa: E731
    label = variable_label[:1].upper() + variable_label[1:]
    mes = f"{MONTHS_ES[int(r['mes'][5:]) - 1]} de {r['mes'][:4]}"
    if r["clase"] == "sin_referencia":
        return (f"{label} en {mes}: {f(r['valor'])}{unit}. Todavía no hay suficientes años con datos de esta época "
                f"para saber si es normal.")
    yrs = r["anios_ref"]
    period = f"{yrs[0]}–{yrs[-1]}" if len(yrs) > 1 else str(yrs[0])
    base = (f"{label} en {mes}: {f(r['valor'])}{unit}. En esta época del año, entre {period}, lo habitual fue "
            f"{f(r['mediana'])}{unit} (de {f(r['min_ref'])} a {f(r['max_ref'])}{unit}).")
    if r["clase"] == "normal":
        return base + " Está dentro de lo normal para la temporada."
    word = "por encima" if r["direccion"] == "alto" else "por debajo"
    strength = "muy inusual" if r["clase"] == "muy_inusual" else "inusual"
    return base + f" Está {word} de lo habitual: es {strength} para la temporada (z = {num(r['z'], 1)})."
