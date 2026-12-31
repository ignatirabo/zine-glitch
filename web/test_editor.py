"""Browser workflows against the build or a deployed project URL."""
import os
import threading
import unittest
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

WEB = Path(__file__).resolve().parent
PHOTO = WEB.parent / "design-previews/patterns/tide-source.png"


def button(page, name):
    return page.get_by_role("button", name=name, exact=True)


class StaticFiles(SimpleHTTPRequestHandler):
    def log_message(self, *_):
        pass


class Editor(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.url = os.getenv("EDITOR_URL")
        if not cls.url:
            server = ThreadingHTTPServer(
                ("127.0.0.1", 0), partial(StaticFiles, directory=str(WEB / "dist"))
            )
            threading.Thread(target=server.serve_forever, daemon=True).start()
            cls.addClassCleanup(server.server_close)
            cls.addClassCleanup(server.shutdown)
            cls.url = f"http://127.0.0.1:{server.server_port}/zine-glitch/"
        cls.pw = sync_playwright().start()
        cls.addClassCleanup(cls.pw.stop)
        cls.browser = cls.pw.chromium.launch(channel="chrome")
        cls.addClassCleanup(cls.browser.close)

    def open_editor(self, mobile=False, locale="en-US"):
        options = self.pw.devices["Pixel 7"] if mobile else {"viewport": {"width": 1440, "height": 960}}
        page = self.browser.new_page(**options, locale=locale)
        self.addCleanup(page.close)
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.on("response", lambda r: errors.append(r.url) if r.status >= 400 else None)
        self.addCleanup(self.assertEqual, errors, [])
        page.goto(self.url)
        return page

    def test_switch_appearance_and_export(self):
        for mobile in (False, True):
            with self.subTest(mobile=mobile):
                page = self.open_editor(mobile)
                def press(locator):
                    if mobile:
                        locator.tap()
                    else:
                        locator.click()

                expect(button(page, "Download PNG")).to_be_enabled()
                page.context.set_offline(True)
                with page.expect_file_chooser() as picker:
                    press(button(page, "Open image"))
                picker.value.set_files(PHOTO)
                expect(page.get_by_text(PHOTO.name, exact=True)).to_be_visible()
                press(button(page, "Wide"))
                sliders = page.get_by_role("slider")
                for slider in sliders.all():
                    slider.press("ArrowRight")
                page.get_by_role("spinbutton").fill("73")
                expect(button(page, "Download PNG")).to_be_enabled()
                values = [slider.input_value() for slider in sliders.all()]
                self.assertEqual(values, ["29", "12.25", "1", "0.01", "1.1"])
                press(button(page, "Español"))
                expect(page.locator("html")).to_have_attribute("lang", "es-AR")
                press(button(page, "Cambiar al tema oscuro"))
                expect(button(page, "Cambiar al tema claro")).to_be_visible()
                expect(page.get_by_text("12,25")).to_be_visible()
                expect(page.get_by_text(PHOTO.name, exact=True)).to_be_visible()
                self.assertEqual([slider.input_value() for slider in sliders.all()], values)
                expect(page.get_by_role("spinbutton", name="Semilla")).to_have_value("73")
                with page.expect_download() as download:
                    press(button(page, "Descargar PNG"))
                self.assertEqual(download.value.suggested_filename, "tide-source_glitched.png")
                self.assertIsNone(download.value.failure())
                press(button(page, "English"))
                press(button(page, "Switch to light theme"))
                expect(button(page, "Download PNG")).to_be_enabled()
                self.assertEqual([slider.input_value() for slider in sliders.all()], values)

    def test_samples_and_comparison(self):
        page = self.open_editor()
        button(page, "Switch to landscape.jpg").click()
        expect(page.get_by_text("3840 × 2400 px")).to_be_visible(timeout=15000)
        expect(button(page, "Download PNG")).to_be_enabled(timeout=15000)
        button(page, "Switch to Bloom").click()
        expect(page.get_by_text("924 × 574 px")).to_be_visible()
        compare = page.get_by_role("slider", name="Reveal original")
        compare.press("Home")
        expect(page.get_by_text("ORIGINAL", exact=True)).to_be_hidden()
        compare.press("End")
        expect(page.get_by_text("GLITCH", exact=True)).to_be_hidden()
        button(page, "Zoom in").click()
        expect(button(page, "Fit")).to_be_enabled()
        button(page, "Expand preview").click()
        expect(button(page, "Close expanded preview")).to_be_visible()
        page.keyboard.press("Escape")
        expect(button(page, "Expand preview")).to_be_visible()

    def test_mobile_instructions_and_seed_controls(self):
        page = self.open_editor(mobile=True, locale="es-AR")
        button(page, "Menú").tap()
        expect(button(page, "Cómo funciona")).to_be_visible(timeout=1500)
        button(page, "Cómo funciona").tap()
        expect(page.get_by_role("dialog")).to_contain_text("Arrastrá")
        button(page, "Cerrar").tap()
        expect(page.get_by_role("dialog")).to_be_hidden()
        button(page, "Semilla aleatoria").tap()
        seed = page.get_by_role("spinbutton")
        expect(seed).not_to_have_value("42", timeout=1500)
        seed.fill("-3")
        expect(button(page, "Descargar PNG")).to_be_disabled()
        expect(page.get_by_text("Ingresá un número", exact=False)).to_be_visible()
        button(page, "Restablecer").tap()
        expect(seed).to_have_value("42")
        expect(button(page, "Descargar PNG")).to_be_enabled()

    def test_project_assets_and_tablet_layout(self):
        page = self.open_editor()
        page.set_viewport_size({"width": 880, "height": 900})
        expect(button(page, "Download PNG")).to_be_enabled()
        resources = page.evaluate("performance.getEntriesByType('resource').map(r => r.name)")
        self.assertTrue(any(url.endswith("/worker.js") for url in resources))
        self.assertTrue(all(url.startswith(self.url) for url in resources), resources)
        preview = page.get_by_role("slider", name="Reveal original").bounding_box()
        self.assertAlmostEqual(preview["width"] / preview["height"], 924 / 574, delta=.02)
        for width in (320, 420, 851, 1440):
            page.set_viewport_size({"width": width, "height": 900})
            self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth"), width)

    def test_unreadable_file_keeps_last_photo_available(self):
        page = self.open_editor(locale="es-AR")
        download = button(page, "Descargar PNG")
        expect(download).to_be_enabled()
        with page.expect_file_chooser() as picker:
            button(page, "Abrir imagen").click()
        picker.value.set_files({"name": "bad.jpg", "mimeType": "image/jpeg", "buffer": b"broken"})
        expect(page.get_by_text("No se pudo abrir", exact=False)).to_be_visible()
        expect(download).to_be_enabled(timeout=1500)
        button(page, "English").click()
        expect(page.get_by_text("Cannot read this image", exact=False)).to_be_visible()
        expect(page.get_by_text("Bloom", exact=True)).to_be_visible()

    def test_slider_names_follow_language(self):
        page = self.open_editor()
        for language, names in [
            ("English", ["Period", "Dot size", "Phase", "Color separation"]),
            ("Español", ["Período", "Tamaño del punto", "Fase", "Separación de color"]),
        ]:
            page.get_by_role("button", name=language).click()
            for name in names:
                expect(page.get_by_role("slider", name=name, exact=True)).to_be_visible(timeout=1500)
