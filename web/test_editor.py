"""Browser workflows against the build or a deployed project URL."""
import os
import threading
import unittest
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO
from pathlib import Path

from PIL import Image
from playwright.sync_api import expect, sync_playwright

WEB = Path(__file__).resolve().parent
PHOTO = WEB.parent / "design-previews/patterns/tide-source.png"
HEIC = WEB / "rotated.heic"


def button(page, name):
    return page.get_by_role("button", name=name, exact=True)


def choose_photo(page, file, *, mobile=False, label="Open image"):
    with page.expect_file_chooser() as picker:
        opener = button(page, label)
        if mobile:
            opener.tap()
        else:
            opener.click()
    picker.value.set_files(file)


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

    def open_editor(self, mobile=False, locale="en-US", requests=None):
        options = self.pw.devices["Pixel 7"] if mobile else {"viewport": {"width": 1440, "height": 960}}
        page = self.browser.new_page(**options, locale=locale)
        if requests is not None:
            page.context.on("request", lambda r: requests.append((r.method, r.url)))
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
                choose_photo(page, PHOTO, mobile=mobile)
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

    def test_edit_primary_heif_photo_and_export(self):
        # The first still is green. The primary still is encoded landscape
        # with a rotation that puts the red half above the blue half.
        for mobile, name, mime in [(True, "camera.heif", "application/octet-stream"),
                                   (False, "IMG_001.HEIC", "image/heic")]:
            with self.subTest(name=name):
                requests = []
                page = self.open_editor(mobile, requests=requests)
                save = button(page, "Download PNG")
                expect(save).to_be_enabled()
                choose_photo(page, {"name": name, "mimeType": mime, "buffer": HEIC.read_bytes()},
                             mobile=mobile)
                expect(page.get_by_text("96 × 160 px")).to_be_visible()
                expect(save).to_be_enabled()
                compare = page.get_by_role("slider", name="Reveal original")
                compare.press("End")
                expect(page.get_by_text("GLITCH", exact=True)).to_be_hidden()
                colors = page.locator("canvas[aria-label=Original]").evaluate(
                    """c => [20, 140].map(y => Array.from(
                        c.getContext('2d').getImageData(48, y, 1, 1).data))"""
                )
                self.assertGreater(colors[0][0], 240)
                self.assertGreater(colors[1][2], 240)
                compare.press("Home")
                before = page.locator("canvas[aria-label=Glitch]").evaluate("c => c.toDataURL()")
                button(page, "Wide").click()
                expect(save).to_be_enabled()
                after = page.locator("canvas[aria-label=Glitch]").evaluate("c => c.toDataURL()")
                self.assertNotEqual(before, after)
                self.assertTrue(all(method == "GET" and url.startswith(self.url)
                                    for method, url in requests), requests)
                self.assertIn(("GET", self.url + "libheif.wasm"), requests)
                with page.expect_download() as download:
                    save.click()
                self.assertEqual(download.value.suggested_filename, Path(name).stem + "_glitched.png")
                with Image.open(download.value.path()) as png:
                    self.assertEqual((png.format, png.size), ("PNG", (96, 160)))
                    png.verify()

    def test_native_photos_and_unrelated_files_skip_heif_decoder(self):
        requests = []
        page = self.open_editor(requests=requests)
        save = button(page, "Download PNG")
        expect(save).to_be_enabled()
        for path in (WEB / "public/landscape.jpg", PHOTO):
            choose_photo(page, path)
            expect(page.get_by_text(path.name, exact=True)).to_be_visible()
            expect(save).to_be_enabled(timeout=15000)
        choose_photo(page, {"name": "wrong.heif", "mimeType": "image/heif", "buffer": b"not HEIF"})
        expect(page.get_by_text("Cannot read this image", exact=False)).to_be_visible()
        self.assertFalse(any("heif" in url for _, url in requests), requests)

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

    def test_photo_too_large_for_current_dot_size_keeps_previous_export(self):
        page = self.open_editor()
        save = button(page, "Download PNG")
        expect(save).to_be_enabled()
        dots = page.get_by_role("slider", name="Dot size", exact=True)
        dots.press("ArrowRight")
        expect(save).to_be_enabled()
        # The square exceeds the pattern budget. The strip fits that budget
        # but exceeds Chrome's JPEG decoder limit during the first render.
        for size in [(4096, 4096), (65501, 16)]:
            with self.subTest(size=size):
                photo = BytesIO()
                Image.new("RGB", size, "red").save(photo, "PNG")
                choose_photo(page, {"name": "large.png", "mimeType": "image/png", "buffer": photo.getvalue()})
                expect(page.get_by_text("Increase the dot size", exact=False)).to_be_visible()
                expect(page.get_by_text("Bloom", exact=True)).to_be_visible(timeout=1000)
                expect(dots).to_have_value("1")
                expect(save).to_be_enabled()
                with page.expect_download() as download:
                    save.click()
                self.assertEqual(download.value.suggested_filename, "Bloom_glitched.png")

    def test_failed_heif_import_preserves_previous_edit_and_download(self):
        page = self.open_editor(mobile=True)
        save = button(page, "Download PNG")
        expect(save).to_be_enabled()
        button(page, "Wide").tap()
        expect(save).to_be_enabled()
        for data, english, spanish in [
            ((WEB / "oversized.heif").read_bytes(), "up to 25 MP", "hasta 25 MP"),
            (HEIC.read_bytes()[:48], "JPEG or PNG", "JPEG o PNG"),
        ]:
            choose_photo(page, {"name": "bad.heic", "mimeType": "image/heic", "buffer": data},
                         mobile=True)
            expect(page.get_by_text(english, exact=False)).to_be_visible()
            button(page, "Español").tap()
            expect(page.get_by_text(spanish, exact=False)).to_be_visible()
            button(page, "English").tap()
            expect(page.get_by_text("Bloom", exact=True)).to_be_visible()
            expect(page.get_by_role("slider", name="Period", exact=True)).to_have_value("12")
            with page.expect_download() as download:
                save.tap()
            self.assertEqual(download.value.suggested_filename, "Bloom_glitched.png")
            with Image.open(download.value.path()) as png:
                self.assertEqual(png.size, (924, 574))

    def test_unreadable_file_keeps_last_photo_available(self):
        page = self.open_editor(locale="es-AR")
        download = button(page, "Descargar PNG")
        expect(download).to_be_enabled()
        choose_photo(page, {"name": "bad.jpg", "mimeType": "image/jpeg", "buffer": b"broken"},
                     label="Abrir imagen")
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
