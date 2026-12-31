"""Exercise the app itself, including local EXIF and the PNG download."""
from io import BytesIO
import os
import threading

from PIL import Image
from playwright.sync_api import sync_playwright

from serve import Site, ThreadingHTTPServer


with ThreadingHTTPServer(("127.0.0.1", 0), Site) as server, sync_playwright() as pw:
    threading.Thread(target=server.serve_forever, daemon=True).start()
    browser = pw.chromium.launch(channel=os.environ.get("BENCH_CHANNEL", "chrome") or None)
    page = browser.new_page()
    errors = []
    page.on("pageerror", lambda ex: errors.append(str(ex)))
    page.set_default_timeout(10000)
    page.goto(f"http://127.0.0.1:{server.server_port}/zine-glitch/")
    page.wait_for_selector("#save:enabled")
    assert page.locator("#status").text_content().startswith("Chroma")
    page.set_viewport_size(dict(width=390, height=800))
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.evaluate("""() => {
        const input = document.getElementById("period");
        for (let i = 0; i < 40; i++) {
            input.value = 0.25 + i / 4;
            input.dispatchEvent(new Event("input", {bubbles:true}));
        }
    }""")
    page.wait_for_selector("#save:enabled")
    assert page.locator("output").first.inner_text() == "10"
    page.locator("button[type=reset]").click()
    page.wait_for_selector("#save:enabled")
    source = Image.open("spike/bloom.png")
    exif = Image.Exif()
    exif[274] = 6
    jpg = BytesIO()
    source.convert("RGB").save(jpg, "JPEG", exif=exif)
    page.set_input_files("#file", dict(name="test.jpg", mimeType="image/jpeg", buffer=jpg.getvalue()))
    page.wait_for_selector("#save:enabled")
    assert page.locator("#dimensions").inner_text() == f"{source.height} × {source.width}"
    page.locator("#compare").click()
    with page.expect_download() as event:
        page.locator("#save").click()
    with Image.open(event.value.path()) as result:
        assert result.size == (source.height, source.width) and result.format == "PNG"
        result.verify()
    assert not errors, errors
    browser.close()
    server.shutdown()
    print("UI OK")
