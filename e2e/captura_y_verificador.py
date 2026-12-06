"""E2E de la Fase 1b: captura en campo sin conexión (emulación móvil) y verificador público.

Requiere backend en :8000 con `python -m app.seed --demo` y frontend construido servido en :4173.
Uso: python e2e/captura_y_verificador.py [--url http://localhost:4173] [--shots carpeta]
"""
import argparse
import io
import os
import re
import sys
import zipfile
from pathlib import Path

from PIL import Image, ImageDraw
from playwright.sync_api import expect, sync_playwright

ap = argparse.ArgumentParser()
ap.add_argument("--url", default="http://localhost:4173")
ap.add_argument("--shots", default="e2e-capturas")
ap.add_argument("--password", default=os.getenv("DEMO_PASSWORD", "satgrd-demo"))
args = ap.parse_args()
SHOTS = Path(args.shots)
SHOTS.mkdir(parents=True, exist_ok=True)
errors: list[str] = []


def step(n, msg):
    print(f"[{n}] {msg}", flush=True)


def photo(color, label) -> bytes:
    img = Image.new("RGB", (800, 600), color)
    d = ImageDraw.Draw(img)
    d.rectangle([0, 420, 800, 600], fill=(40, 96, 140))
    d.text((20, 20), f"Foto de prueba E2E - {label}", fill=(255, 255, 255))
    b = io.BytesIO()
    img.save(b, "JPEG", quality=85)
    return b.getvalue()


P1, P2 = photo((150, 130, 90), "orilla"), photo((90, 120, 80), "canal")
(SHOTS / "foto_orilla.jpg").write_bytes(P1)
(SHOTS / "foto_canal.jpg").write_bytes(P2)


def watch(page):
    page.on("pageerror", lambda e: errors.append(f"pageerror: {e}"))
    page.on("console", lambda m: m.type == "error" and not re.search(r"tile\.openstreetmap|Failed to load resource|ERR_INTERNET_DISCONNECTED|net::ERR", m.text) and errors.append(f"console: {m.text}"))


with sync_playwright() as p:
    browser = p.chromium.launch(channel="chrome", args=["--use-angle=swiftshader", "--enable-unsafe-swiftshader"])
    phone = p.devices["Pixel 7"]
    ctx = browser.new_context(**phone, geolocation={"latitude": 11.0071234, "longitude": -74.9598765, "accuracy": 7},
                              permissions=["geolocation"], locale="es-CO", timezone_id="America/Bogota")
    page = ctx.new_page()
    watch(page)
    try:
        step(1, "Abrir /captura en un teléfono emulado (Pixel 7) e iniciar sesión con conexión")
        page.goto(args.url + "/captura")
        page.get_by_label("Correo").fill("analista@satgrd.local")
        page.get_by_label("Contraseña").fill(args.password)
        page.get_by_role("button", name="Entrar").click()
        expect(page.get_by_role("heading", name="Captura en campo")).to_be_visible()
        expect(page.get_by_text("Con conexión")).to_be_visible()
        import time
        token = page.evaluate("localStorage.getItem('satgrd.token')")
        AREA = f"E2E Ciénaga {int(time.time())}"
        r = ctx.request.post(args.url + "/api/areas", headers={"Authorization": f"Bearer {token}"}, data={
            "name": AREA, "domain": "hidrologia", "responsible": "Junta de Acción Comunal (prueba)",
            "geometry": {"type": "Polygon", "coordinates": [[[-74.965, 11.003], [-74.955, 11.003], [-74.955, 11.011], [-74.965, 11.011], [-74.965, 11.003]]]}})
        assert r.status == 201, r.text()
        aid = r.json()["id"]
        page.wait_for_function("navigator.serviceWorker && navigator.serviceWorker.ready.then(() => true)")
        page.reload()  # la página queda controlada por el service worker
        page.wait_for_function("!!navigator.serviceWorker.controller", timeout=15000)
        expect(page.get_by_role("heading", name="Captura en campo")).to_be_visible()
        page.get_by_label("Área").select_option(aid)
        page.wait_for_timeout(500)

        step(2, "Cortar la red y recargar la aplicación: debe abrir desde el teléfono")
        ctx.set_offline(True)
        page.reload()
        expect(page.get_by_role("heading", name="Captura en campo")).to_be_visible()
        expect(page.get_by_text("Sin conexión: se guarda en el teléfono")).to_be_visible()
        assert page.eval_on_selector("select", "s => s.value") == aid, "Se perdió el área elegida al recargar"

        step(3, "Capturar dos fotos sin señal (hash calculado en el teléfono)")
        hashes = []
        for f, note in ((SHOTS / "foto_orilla.jpg", "Escarpe de erosión frente a la casa 12"),
                        (SHOTS / "foto_canal.jpg", "Canal con sedimento, sin mantenimiento")):
            page.locator("input[type=file]").set_input_files(str(f))
            expect(page.get_by_text("SHA-256 calculado en este teléfono")).to_be_visible()
            hashes.append(page.locator("p.mono").inner_text().split(": ")[1].strip())
            expect(page.locator(".gps.ok")).to_contain_text("11.007123")
            page.get_by_label(re.compile("Nota corta")).fill(note)
            page.get_by_role("radio", name="Habitante").check()
            page.get_by_role("button", name="Guardar captura").click()
            expect(page.locator(".notice.ok")).to_contain_text("Se enviará cuando haya señal")
        import hashlib
        assert hashes == [hashlib.sha256(P1).hexdigest(), hashlib.sha256(P2).hexdigest()], "El hash del teléfono no es el SHA-256 del archivo"
        expect(page.locator(".cap-list li.pendiente")).to_have_count(2)
        stored = page.evaluate("""() => new Promise(r => { const q = indexedDB.open('satgrd-captura'); q.onsuccess = () => {
            const t = q.result.transaction('captures').objectStore('captures').getAll(); t.onsuccess = () => r(t.result.map(c => [c.status, c.photo.size, c.captured_at])); }; })""")
        assert len(stored) == 2 and all(s[0] == "pendiente" and s[1] > 1000 for s in stored), stored
        page.screenshot(path=SHOTS / "c1_sin_conexion.png", full_page=True)

        step(4, "Recargar todavía sin red: las capturas siguen guardadas")
        page.reload()
        expect(page.locator(".cap-list li.pendiente")).to_have_count(2)

        step(5, "Volver a tener señal: sincronización automática")
        ctx.set_offline(False)
        expect(page.locator(".cap-list li.enviada")).to_have_count(2, timeout=20000)
        expect(page.locator(".cap-list li.enviada").first).to_contain_text("hash verificado por el servidor")
        page.screenshot(path=SHOTS / "c2_sincronizado.png", full_page=True)

        step(6, "El servidor guardó hora de captura y de recepción, y comparó los hashes")
        api = ctx.request
        obs = api.get(args.url + f"/api/areas/{aid}/observations", headers={"Authorization": f"Bearer {token}"}).json()
        caps = [o for o in obs if o["origin"] == "captura_campo"]
        assert len(caps) == 2, caps
        for o in caps:
            assert o["evidence"][0]["hash_match"] is True and o["integrity_flags"] == []
            assert o["received_at"] > o["acquisition_date"], (o["received_at"], o["acquisition_date"])
        assert {o["evidence"][0]["sha256"] for o in caps} == set(hashes)
    except Exception:
        page.screenshot(path=SHOTS / "FALLO_movil.png", full_page=True)
        raise

    step(7, "Escritorio: descargar el expediente del área desde la ficha")
    desk = browser.new_context(viewport={"width": 1366, "height": 860}, accept_downloads=True, locale="es-CO")
    dp = desk.new_page()
    watch(dp)
    try:
        dp.goto(args.url + "/observar")
        dp.get_by_label("Correo").fill("analista@satgrd.local")
        dp.get_by_label("Contraseña").fill(args.password)
        dp.get_by_role("button", name="Entrar").click()
        expect(dp.get_by_role("heading", name="Resumen general")).to_be_visible()
        dp.goto(args.url + f"/areas/{aid}")
        dp.get_by_role("tab", name="Observaciones y línea de tiempo").click()
        expect(dp.locator(".timeline li", has_text="Captura en campo")).to_have_count(2)
        expect(dp.get_by_text("✔ hash del teléfono").first).to_be_visible()
        dp.screenshot(path=SHOTS / "c3_ficha_capturas.png", full_page=True)
        dp.get_by_role("tab", name="Expediente", exact=True).click()
        with dp.expect_download(timeout=120000) as dl:
            dp.get_by_role("button", name=re.compile("Expediente completo")).click()
        zpath = SHOTS / "expediente.zip"
        dl.value.save_as(zpath)
        with dp.expect_download(timeout=120000) as dl2:
            dp.get_by_role("button", name="Solo el PDF").click()
        assert open(dl2.value.path(), "rb").read(4) == b"%PDF"
        dl2.value.save_as(SHOTS / "expediente.pdf")
    except Exception:
        dp.screenshot(path=SHOTS / "FALLO_escritorio.png", full_page=True)
        raise
    with zipfile.ZipFile(zpath) as z:
        names = z.namelist()
        assert "expediente.json" in names and sum(n.startswith("evidencias/") for n in names) == 2
        assert "datos/observaciones.csv" in names and "expediente.pdf" in names
        z.extractall(SHOTS / "expediente")

    step(8, "Verificador público, sin sesión: el expediente íntegro pasa")
    pub = browser.new_context(viewport={"width": 1280, "height": 900}, locale="es-CO")
    vp = pub.new_page()
    watch(vp)
    try:
        vp.goto(args.url + "/verificador.html")
        expect(vp.get_by_role("heading", name="VERIFICAR")).to_be_visible()
        vp.locator("#file").set_input_files(str(zpath))
        expect(vp.locator("#pending")).to_contain_text("Expediente cargado")
        vp.get_by_role("button", name="Verificar", exact=True).click()
        expect(vp.locator(".verdict.ok")).to_contain_text("pasó todas las comprobaciones")
        expect(vp.get_by_text("Que la ubicación GPS sea verdadera")).to_be_visible()
        expect(vp.locator(".it.ok", has_text="es idéntico al registrado")).to_have_count(2)
        vp.screenshot(path=SHOTS / "c4_verificador_ok.png", full_page=True)

        step(9, "Verificador: una foto alterada en un solo píxel no pasa")
        tampered = bytearray(P1)
        tampered[len(tampered) // 2] ^= 0x01
        (SHOTS / "foto_orilla_alterada.jpg").write_bytes(bytes(tampered))
        vp.get_by_role("button", name="Empezar de nuevo").click()
        vp.locator("#file").set_input_files([str(SHOTS / "expediente" / "expediente.json"), str(SHOTS / "foto_orilla_alterada.jpg")])
        vp.get_by_role("button", name="Verificar", exact=True).click()
        expect(vp.locator(".verdict.bad")).to_be_visible()
        expect(vp.locator(".it.bad", has_text="foto_orilla_alterada.jpg")).to_contain_text("no corresponde a ninguna evidencia")
        vp.screenshot(path=SHOTS / "c5_verificador_alterado.png", full_page=True)

        step(10, "Verificador: un registro editado dentro del expediente rompe la cadena y la firma")
        raw = (SHOTS / "expediente" / "expediente.json").read_text(encoding="utf-8")
        edited = raw.replace("Escarpe de erosión frente a la casa 12", "Escarpe de erosión frente a la casa 15", 1)
        assert edited != raw
        (SHOTS / "expediente_editado.json").write_text(edited, encoding="utf-8")
        vp.get_by_role("button", name="Empezar de nuevo").click()
        vp.locator("#file").set_input_files(str(SHOTS / "expediente_editado.json"))
        vp.get_by_role("button", name="Verificar", exact=True).click()
        expect(vp.locator(".it.bad", has_text="La cadena de registros está alterada")).to_contain_text("fue modificado")

        step(11, "Verificador: el expediente de ejemplo (simulado) carga y pasa")
        vp.get_by_role("button", name="Probar con un expediente de ejemplo").click()
        expect(vp.locator(".verdict.ok")).to_contain_text("DATOS SIMULADOS")
        expect(vp.locator(".it.ok", has_text="es idéntico al registrado")).to_have_count(12)
        # Las cinco vistas del expediente se arman en el navegador con lo verificado.
        expect(vp.locator(".vista-cert")).to_contain_text("9 de 9 imágenes comprobadas")
        expect(vp.locator(".vista-cert")).to_contain_text("3 de 3 fotos comprobadas")
        expect(vp.get_by_role("heading", name="Vista satelital")).to_be_visible()
        expect(vp.get_by_role("heading", name="Datos del área")).to_be_visible()
    except Exception:
        vp.screenshot(path=SHOTS / "FALLO_verificador.png", full_page=True)
        raise
    browser.close()

if errors:
    print("Errores del navegador:\n  " + "\n  ".join(errors))
    sys.exit(1)
print("E2E 1b OK: captura sin conexión, sincronización, expediente y verificador.")
