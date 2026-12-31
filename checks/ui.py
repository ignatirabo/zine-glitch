"""Exercise actual controls, browser EXIF decoding and offline PNG export."""
import io
import threading

from PIL import Image
from playwright.sync_api import sync_playwright

from serve import Project, ThreadingHTTPServer

with ThreadingHTTPServer(("127.0.0.1", 0), Project) as server, sync_playwright() as pw:
    threading.Thread(target=server.serve_forever, daemon=True).start()
    browser = pw.chromium.launch(channel="chrome")
    for mobile in [False, True]:
        ctx = browser.new_context(**(pw.devices["Pixel 7"] if mobile else {}))
        page = ctx.new_page()
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(f"http://127.0.0.1:{server.server_port}/zine-glitch/")
        page.wait_for_selector("#save:enabled")
        assert page.evaluate("document.body.scrollWidth <= innerWidth")
        page.screenshot(path=f"wasm/target/ui-{mobile}.png", full_page=True)
        ctx.set_offline(True)
        page.locator("#compare").click()
        assert page.locator("#source").is_visible()
        page.locator("#compare").click()
        page.locator("#zoom").click()
        assert page.locator("#preview").bounding_box()["width"] == 960
        page.locator("#zoom").click()
        source = io.BytesIO()
        exif = Image.Exif()
        exif[274] = 6
        Image.new("RGB", (101, 57), "#ff7733").save(source, "JPEG", exif=exif)
        page.locator("#file").set_input_files(
            dict(name="rotation.jpg", mimeType="image/jpeg", buffer=source.getvalue()))
        page.get_by_text("57 × 101").wait_for()
        page.locator("[name=seed]").fill("7")
        page.locator("[name=pixel]").fill("3")
        slider = page.locator("[name=period]")
        slider.scroll_into_view_if_needed()
        box = slider.bounding_box()
        y = box["y"] + box["height"]/2
        page.mouse.move(box["x"]+10, y)
        page.mouse.down()
        page.mouse.move(box["x"]+box["width"]-10, y, steps=20)
        page.mouse.up()
        assert float(slider.input_value()) > 20
        page.wait_for_selector("#save:enabled")
        page.locator("[type=reset]").click()
        assert slider.input_value() == "5"
        with page.expect_download() as download:
            page.locator("#save").click()
        assert download.value.suggested_filename == "rotation_glitched.png"
        with Image.open(download.value.path()) as png:
            assert png.format == "PNG" and png.size == (57, 101)
            png.verify()
        assert not errors, errors
        print("Passed", "Pixel 7 emulation" if mobile else "desktop")
        ctx.close()
    browser.close()
    server.shutdown()
