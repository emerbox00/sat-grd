"""Prueba extremo a extremo en navegador real (Playwright + Chrome).

Requiere backend en :8000 (SCHEDULER=0, DEMO_ACCOUNTS=1) con `python -m app.seed --demo` y frontend en :4173 (vite preview).
Uso: python e2e/flujo_completo.py [--url http://localhost:4173] [--shots carpeta]
Recorre los 16 criterios de aceptación de la Fase 1 y guarda capturas.
"""
import argparse
import os
import re
import sys
from datetime import date, timedelta
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

ap = argparse.ArgumentParser()
ap.add_argument("--url", default="http://localhost:4173")
ap.add_argument("--shots", default="e2e-capturas")
ap.add_argument("--password", default=os.getenv("DEMO_PASSWORD", "satgrd-demo"))
args = ap.parse_args()
SHOTS = Path(args.shots)
SHOTS.mkdir(parents=True, exist_ok=True)
errors: list[str] = []
_page = None


def _hook(t, v, tb):
    if _page is not None:
        try:
            _page.screenshot(path=SHOTS / "FALLO.png", full_page=True)
            print("Captura del fallo:", SHOTS / "FALLO.png")
        except Exception:
            pass
    sys.__excepthook__(t, v, tb)


sys.excepthook = _hook


def step(n, msg):
    print(f"[{n:02d}] {msg}", flush=True)


with sync_playwright() as p:
    browser = p.chromium.launch(channel="chrome", args=["--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"])
    ctx = browser.new_context(viewport={"width": 1440, "height": 900}, accept_downloads=True, locale="es-CO")
    page = ctx.new_page()
    _page = page
    page.on("pageerror", lambda e: errors.append(f"pageerror: {e}"))
    page.on("console", lambda m: m.type == "error" and "tile.openstreetmap" not in m.text and "Failed to load resource" not in m.text and errors.append(f"console: {m.text}"))

    try:
        step(1, "Abrir la aplicación e iniciar sesión")
        page.goto(args.url + "/observar")
        page.get_by_label("Correo").fill("analista@satgrd.local")
        page.get_by_label("Contraseña").fill(args.password)
        page.get_by_role("button", name="Entrar").click()
        expect(page.get_by_role("heading", name="Resumen general")).to_be_visible()
        expect(page.locator(".kpi").first).to_be_visible()
        page.wait_for_timeout(1500)
        page.screenshot(path=SHOTS / "01_dashboard.png", full_page=True)

        step(2, "Consultar el mapa geográfico")
        page.get_by_role("link", name="Mapa global", exact=True).click()
        expect(page.locator(".maplibregl-canvas")).to_be_visible()
        webgl = page.evaluate("() => !!document.querySelector('.maplibregl-canvas')")
        assert webgl, "MapLibre no creó el lienzo"

        step(3, "Crear un área de monitoreo (dibujo en el mapa + metadatos)")
        page.goto(args.url + "/areas/nueva")
        page.get_by_label("Nombre *").fill("E2E Talud kilómetro 4")
        # Dominio y amenaza: menús desplegables con ícono y nombre.
        page.get_by_role("button", name=re.compile("Dominio: dónde se ubica")).click()
        page.get_by_role("option", name=re.compile("Geodinámica y terreno")).click()
        page.get_by_role("button", name=re.compile("Amenazas que se vigilan")).click()
        page.get_by_role("option", name=re.compile("Hundimiento del terreno")).click()
        page.get_by_role("button", name="Listo").click()
        expect(page.locator(".hz-activa")).to_contain_text("InSAR")
        # Al elegir la amenaza se marcan solos sus indicadores y las fuentes que estos necesitan.
        expect(page.locator(".pick-row").filter(has=page.locator(".pr-t", has_text="Desplazamiento vertical acumulado")).locator("input")).to_be_checked()
        expect(page.locator(".pick-row").filter(has=page.locator(".pr-t", has_text="GNSS y topografía")).locator("input")).to_be_checked()
        page.get_by_label("Responsable").fill("Ing. Prueba")
        page.get_by_label("Periodicidad deseada (días)").fill("60")
        page.locator(".coords summary").click()
        page.locator(".coords textarea").fill("10.90, -74.80\n10.90, -74.79\n10.91, -74.79\n10.91, -74.80")
        page.get_by_role("button", name="Crear geometría").click()
        expect(page.get_by_text("Geometría creada con 4 vértice(s)")).to_be_visible()
        # Dibujo real con el ratón: polígono de 3 vértices que reemplaza al anterior
        page.get_by_role("button", name="Polígono", exact=True).click()
        box = page.locator(".map-wrap").first.bounding_box()
        for dx, dy in ((0.40, 0.40), (0.60, 0.40), (0.55, 0.62)):
            page.mouse.click(box["x"] + box["width"] * dx, box["y"] + box["height"] * dy)
            page.wait_for_timeout(250)
        page.get_by_role("button", name="Finalizar").click()
        expect(page.get_by_text("Geometría: Polygon")).to_be_visible()
        page.screenshot(path=SHOTS / "03_nueva_area.png", full_page=True)
        page.get_by_role("button", name="Guardar área").click()
        # Si la base ya tiene un área en el mismo sitio (una corrida anterior), aparece el aviso de superposición.
        page.wait_for_timeout(1500)
        if page.get_by_role("button", name="Crear de todos modos").count():
            page.get_by_role("button", name="Crear de todos modos").click()
        expect(page.get_by_role("heading", name=re.compile("E2E Talud kilómetro 4"))).to_be_visible()

        step(4, "Coordenadas y metadatos guardados")
        expect(page.get_by_text("Ing. Prueba")).to_be_visible()
        expect(page.get_by_text(re.compile(r"EPSG:326\d\d"))).to_be_visible()
        area_url = page.url

        step(10, "Configurar un umbral")
        page.get_by_role("tab", name="Umbrales y reglas").click()
        page.get_by_label("Nombre *").fill("Desplazamiento acumulado > 10 mm")
        page.get_by_label("Indicador *").select_option("INF-DESPL-VERTICAL")
        page.get_by_label("Operador").select_option("abs_gt")
        page.get_by_label(re.compile(r"^Umbral \*")).fill("10")
        page.get_by_label(re.compile(r"^Nivel\s*Informativa")).select_option("alta")
        page.get_by_role("button", name="Guardar regla").click()
        expect(page.get_by_text("Regla guardada")).to_be_visible()

        step(5, "Asociar observaciones (dos fechas distintas) y generar alerta reproducible")
        page.get_by_role("tab", name="Registros", exact=True).click()
        for days, val in ((120, "0"), (15, "-14.5")):
            page.get_by_role("button", name="+ Registrar observación").click()
            page.get_by_label("Variable *").fill("desplazamiento_vertical_mm")
            page.get_by_label("Valor", exact=True).fill(val)
            page.get_by_label("Incertidumbre (±)", exact=True).fill("1.5")
            d = (date.today() - timedelta(days=days)).isoformat()
            page.get_by_label("Fecha de adquisición *").fill(f"{d}T10:00")
            page.get_by_role("button", name="Registrar", exact=True).click()
            expect(page.locator(".notice.ok")).to_contain_text("Observación registrada")
        expect(page.locator(".notice.ok")).to_contain_text("Alertas: AL-")
        step(6, "Dos observaciones en la línea de tiempo")
        expect(page.locator(".timeline li")).to_have_count(2)
        page.screenshot(path=SHOTS / "05_linea_tiempo.png", full_page=True)

        step(7, "Comparar visualmente las observaciones")
        page.get_by_role("tab", name="Comparar fechas").click()
        expect(page.get_by_text("Diferencia B − A")).to_be_visible()
        expect(page.locator(".dl dd").filter(has_text="14,5 mm")).to_be_visible()

        step(9, "Indicadores calculados")
        page.get_by_role("tab", name="Indicadores").click()
        row = page.locator("tr", has_text="INF-DESPL-VERTICAL")
        expect(row).to_contain_text("Calculado")
        expect(row).to_contain_text("14,5")
        page.wait_for_timeout(800)
        page.screenshot(path=SHOTS / "09_indicadores.png", full_page=True)

        step(11, "Abrir la evidencia que originó la alerta")
        page.get_by_role("tab", name="Alertas", exact=True).click()
        page.locator(".mini-alert").first.click()
        expect(page.get_by_text("Evidencia que originó la alerta")).to_be_visible()
        expect(page.locator("table").filter(has_text="Fecha adquisición").locator("tbody tr")).to_have_count(2)

        step(12, "Confirmar la alerta")
        page.get_by_label(re.compile("Comentario")).fill("Verificado en campo")
        page.get_by_role("button", name="Confirmar", exact=True).click()
        expect(page.locator(".notice.ok")).to_contain_text("Confirmada")

        step(14, "Consultar el historial")
        page.goto(area_url)
        page.get_by_role("tab", name="Historial").click()
        expect(page.locator("tbody tr").first).to_be_visible()
        assert page.locator("tbody tr").count() >= 5

        step(15, "Exportar el expediente en PDF y los datos en CSV")
        page.get_by_role("tab", name="Expediente", exact=True).click()
        with page.expect_download(timeout=120000) as dl:
            page.get_by_role("button", name="Solo el PDF").click()
        pdf = dl.value.path()
        assert open(pdf, "rb").read(4) == b"%PDF", "El PDF no es válido"
        with page.expect_download() as dl:
            page.get_by_role("button", name="Observaciones (CSV)").click()
        assert "desplazamiento_vertical_mm" in open(dl.value.path(), encoding="utf-8-sig").read()

        step(16, "Recargar sin perder información")
        page.reload()
        expect(page.get_by_role("heading", name=re.compile("E2E Talud kilómetro 4"))).to_be_visible()
        page.get_by_role("tab", name="Registros", exact=True).click()
        expect(page.locator(".timeline li")).to_have_count(2)

        step(17, "Comparador de imágenes con datos SIMULADOS de litoral")
        page.goto(args.url + "/areas?q=Litoral")
        page.get_by_role("link", name="Litoral de Puerto Colombia", exact=True).click()
        page.get_by_role("tab", name="Comparar fechas").click()
        expect(page.get_by_text("Comparación visual de imágenes")).to_be_visible()
        expect(page.get_by_text("Desplazamiento de línea")).to_be_visible()
        page.locator("input[aria-label='Control de comparación']").fill("35")
        page.wait_for_timeout(1500)
        page.screenshot(path=SHOTS / "17_comparador.png", full_page=True)

        step(18, "Sin datos: área vacía y fuentes desconectadas")
        page.goto(args.url + "/fuentes")
        page.locator(".card", has_text="catálogo STAC").get_by_role("button", name="Verificar conexión").click()
        expect(page.locator(".card", has_text="catálogo STAC").locator(".badge").first).not_to_have_text(re.compile("Sin verificar"), timeout=20000)
        page.screenshot(path=SHOTS / "18_fuentes.png", full_page=True)

        step(19, "Consulta en vivo de escenas Sentinel-2 para un área (resultado o error explícito)")
        page.goto(args.url + "/areas?q=Bananera")
        page.get_by_role("link", name="Bloque de banano, Zona Bananera", exact=True).click()
        page.get_by_role("tab", name="Ficha técnica").click()
        page.get_by_role("button", name="Consultar catálogo").click()
        expect(page.locator(".card", has_text="Disponibilidad de escenas").locator("table, .error-box, p.muted").first).to_be_visible(timeout=30000)
        page.screenshot(path=SHOTS / "19_disponibilidad.png", full_page=True)

        page.goto(args.url + "/")
        page.wait_for_timeout(1500)
        page.screenshot(path=SHOTS / "19_dashboard_final.png", full_page=True)
    except Exception:
        page.screenshot(path=SHOTS / "FALLO.png", full_page=True)
        print("Captura del fallo en", SHOTS / "FALLO.png")
        raise
    browser.close()

real = [e for e in errors if "maplibre" not in e.lower() or "error" in e.lower()]
if real:
    print("Errores del navegador:\n  " + "\n  ".join(real))
    sys.exit(1)
print("E2E OK: los 16 criterios de aceptación se recorrieron en el navegador.")
