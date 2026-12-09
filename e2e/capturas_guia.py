"""Capturas de pantalla de la guía de uso (/guia), en español e inglés.

Uso, con el servidor local y los datos de demostración cargados (python -m app.seed --demo):
    python -I e2e/capturas_guia.py http://localhost:8765 frontend/public/guia

Genera <salida>/<es|en>/<nombre>.webp. Las de escritorio se recortan sin el menú lateral (unos 1044 px de ancho) y la del celular mide 390x760.
Se usan áreas con datos reales de satélite (Palomino, Manatíes) para que las capturas no muestren datos inventados.
"""
import io
import json
import sys
import urllib.request
from pathlib import Path

from PIL import Image
from playwright.sync_api import sync_playwright

URL = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8765"
OUT = Path(sys.argv[2] if len(sys.argv) > 2 else "frontend/public/guia")
ZIP = sys.argv[3] if len(sys.argv) > 3 else "/tmp/e2e/pal.zip"
DESK = {"width": 1280, "height": 800}
PHONE = {"width": 390, "height": 760}


def api(path, token=None, body=None):
    req = urllib.request.Request(URL + "/api" + path, data=json.dumps(body).encode() if body else None,
                                 headers={"Content-Type": "application/json", **({"Authorization": "Bearer " + token} if token else {})})
    return json.load(urllib.request.urlopen(req))


login = api("/auth/login", body={"email": "admin@satgrd.local", "password": "satgrd-demo"})
TOKEN, USER = login["token"], {"user": login["user"], "org": login["organization"]}
areas = {a["name"]: a for a in api("/areas", TOKEN)}
PAL, MAN = areas["Litoral de Palomino"]["id"], areas["Ciénaga de los Manatíes"]["id"]
BAN = areas["Bloque de banano, Zona Bananera"]["id"]
alerts = api("/alerts", TOKEN)
alerts = alerts.get("items", alerts) if isinstance(alerts, dict) else alerts
ALERT = next(a["id"] for a in alerts if a["area_id"] == MAN and a["status"] == "nueva")


# Recorte por defecto en escritorio: sin el menú lateral ni la barra superior, que se repiten en todas las capturas.
BODY = (236, 96, 1280, 800)


def save(png: bytes, lang: str, name: str, crop=BODY):
    d = OUT / lang
    d.mkdir(parents=True, exist_ok=True)
    im = Image.open(io.BytesIO(png)).convert("RGB")
    if crop:
        im = im.crop(tuple(int(v) for v in crop))
    im.save(d / f"{name}.webp", "WEBP", quality=80, method=6)
    print(lang, name)


def top(page, selector, offset=115):
    """Lleva el elemento al borde superior de la ventana."""
    page.locator(selector).first.evaluate(f"(e) => window.scrollTo(0, e.getBoundingClientRect().top + window.scrollY - {offset})")
    page.wait_for_timeout(500)


def shots(p, lang):
    b = p.chromium.launch(channel="chrome", args=["--use-angle=swiftshader", "--enable-unsafe-swiftshader"])
    init = f"""localStorage.setItem('satgrd.lang','{lang}');localStorage.setItem('satgrd.theme','dark');
      localStorage.setItem('satgrd.token',{json.dumps(TOKEN)});localStorage.setItem('satgrd.user',{json.dumps(json.dumps(USER))});"""
    ctx = b.new_context(viewport=DESK, locale="es-CO" if lang == "es" else "en-US", device_scale_factor=1)
    ctx.add_init_script(init)
    page = ctx.new_page()
    S = lambda name, crop=BODY: save(page.screenshot(), lang, name, crop)

    # Área nueva con un polígono escrito por coordenadas
    page.goto(URL + "/areas/nueva")
    page.wait_for_selector("[data-testid=map]")
    page.locator("details summary").filter(has_text="(").first.click()
    page.locator("details textarea").fill("11.2465, -73.5595\n11.2478, -73.5520\n11.2436, -73.5512\n11.2424, -73.5588")
    page.locator("details button.btn.sm").first.click()
    page.get_by_label("Nombre *" if lang == "es" else "Name *").fill("Casco urbano de Palomino" if lang == "es" else "Palomino town centre")
    page.wait_for_timeout(2500)
    page.evaluate("window.scrollTo(0, 0)")
    page.wait_for_timeout(400)
    S("area-nueva")

    # Línea de tiempo de Palomino
    page.goto(URL + f"/areas/{PAL}")
    page.wait_for_selector(".tl-sat img", timeout=30000)
    page.wait_for_timeout(1500)
    top(page, ".tl-story")
    S("linea-tiempo")

    # Analizar el pasado: formulario abierto
    page.locator(".hist header .btn").first.click()
    page.wait_for_timeout(600)
    top(page, ".hist")
    S("analizar-pasado")
    page.locator(".hist header .btn").first.click()

    # Comparar dos fechas
    page.locator(".tl-sat-tools .btn").first.click()
    page.wait_for_selector(".dc-frame img", timeout=20000)
    page.wait_for_timeout(1200)
    fr = page.locator(".dc-frame").bounding_box()
    page.mouse.move(fr["x"] + fr["width"] * .5, fr["y"] + fr["height"] / 2)
    page.mouse.down(); page.mouse.move(fr["x"] + fr["width"] * .38, fr["y"] + fr["height"] / 2); page.mouse.up()
    top(page, ".dc-frame", 230)
    fb = page.locator(".dc-frame").bounding_box()
    S("comparar", (236, 96, 1280, min(800, fb["y"] + fb["height"] + 130)))

    # Herramientas del área
    page.goto(URL + f"/areas/{PAL}")
    page.wait_for_selector(".tools-grid", timeout=30000)
    top(page, "#tools-h")
    S("herramientas")

    # ¿Es normal para esta época del año? (el bloque de banano tiene varios años de verdor)
    page.goto(URL + f"/areas/{BAN}")
    page.wait_for_selector(".tl-season", timeout=30000)
    page.wait_for_timeout(800)
    if page.locator(".tl-season").count():
        top(page, ".tl-season")
        S("estacional")
    else:
        print("sin panel estacional")

    # Alerta con inspección y decisión
    page.goto(URL + f"/alertas/{ALERT}")
    page.wait_for_selector(".card", timeout=20000)
    page.wait_for_timeout(1200)
    S("alerta")
    ctx.close()

    # CAPTURAR en el celular
    ctx = b.new_context(viewport=PHONE, locale="es-CO" if lang == "es" else "en-US", is_mobile=True, has_touch=True,
                        device_scale_factor=1, geolocation={"latitude": 11.2452, "longitude": -73.5551, "accuracy": 6},
                        permissions=["geolocation"])
    ctx.add_init_script(init)
    page = ctx.new_page()
    page.goto(URL + "/captura")
    page.wait_for_timeout(2500)
    sel = page.locator("select").first
    sel.select_option(label=next(o for o in sel.locator("option").all_inner_texts() if "Palomino" in o))
    page.wait_for_timeout(1500)
    S("captura", None)
    ctx.close()

    # VERIFICAR con un expediente real
    ctx = b.new_context(viewport=DESK, locale="es-CO" if lang == "es" else "en-US")
    ctx.add_init_script(init)
    page = ctx.new_page()
    page.goto(URL + "/verificador.html")
    page.locator("#tab-file").click()
    page.locator("#file").set_input_files(ZIP)
    page.wait_for_timeout(1200)
    page.locator("#run").click()
    page.wait_for_selector("#veredicto h2", timeout=60000)
    page.wait_for_timeout(2500)
    top(page, "#veredicto", 20)
    S("verificar", (0, 0, 1280, 800))
    b.close()


with sync_playwright() as p:
    for lang in ("es", "en"):
        shots(p, lang)
