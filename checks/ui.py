"""Serve the unmodified prototype at the project path and exercise the UI."""
import argparse
import os
import threading
from pathlib import Path

from serve import server as local_server

import numpy as np
import psutil
from PIL import Image, ImageOps
from playwright.sync_api import sync_playwright

from bench import fixtures
from zine_glitch import glitch


def memory(samples, stop):
    # Aggregate RSS of this Python test's browser and Playwright descendants.
    # Shared pages can be counted more than once, unlike private working set.
    here = psutil.Process()
    while not stop.is_set():
        total = 0
        for process in here.children(recursive=True):
            try:
                total += process.memory_info().rss
            except psutil.Error:
                pass
        samples.append(total / 2**20)
        stop.wait(.1)


def ready(page):
    page.locator("#download:enabled").wait_for()


def test(browser, mobile, pw, url, out):
    mode = "mobile" if mobile else "desktop"
    ctx = browser.new_context(**(pw.devices["Pixel 7"] if mobile else {
        "viewport": {"width": 1440, "height": 960}}))
    page = ctx.new_page()
    errors, urls, sizes, samples = [], [], {}, []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on("request", lambda req: urls.append((req.method, req.url)))
    page.on("response", lambda res: sizes.update({res.url: int(res.headers.get("content-length", 0))}))
    stop = threading.Event()
    sampler = threading.Thread(target=memory, args=(samples, stop), daemon=True)
    sampler.start()
    page.goto(url)
    ready(page)
    assert not page.evaluate("document.body.scrollWidth > innerWidth")
    page.screenshot(path=out / (mode + ".png"), full_page=True)
    ctx.set_offline(True)
    count = len(urls)
    assert all(method == "GET" and address.startswith(url) for method, address in urls)
    slider = page.locator("#period")
    rect = slider.bounding_box()
    page.evaluate("""() => {
      window.changes = 0;
      window.frames = [];
      document.querySelector('#period').addEventListener('input', () => window.changes++);
      requestAnimationFrame(function frame(t) {
        window.frames.push(t);
        requestAnimationFrame(frame);
      });
    }""")
    x, y, w = rect["x"], rect["y"] + rect["height"]/2, rect["width"]
    page.mouse.move(x + .25*w, y)
    page.mouse.down()
    page.mouse.move(x + .87*w, y, steps=30)
    page.mouse.up()
    ready(page)
    changes, frames, value, label = page.evaluate("""() => [
      window.changes,window.frames,document.querySelector('#period').value,
      document.querySelector('output[for="period"]').value]""")
    assert changes >= 10 and value == label and value != "5"
    page.locator("#reset").click()
    ready(page)
    assert slider.input_value() == "5"
    for name, image in fixtures(None, out):
        if name not in ("alpha", "rotated", "landscape"):
            continue
        if name == "rotated":
            path = out / "rotated.jpg"
        else:
            path = out / (name + ".png")
            image.save(path)
        page.set_input_files("#file", path)
        page.get_by_text(path.name, exact=True).wait_for()
        ready(page)
        with page.expect_download() as download:
            page.locator("#download").click()
        assert download.value.suggested_filename == name + "_glitched.png"
        with Image.open(download.value.path()) as result:
            assert result.format == "PNG" and result.size == ImageOps.exif_transpose(image).size
            assert result.convert("RGBA").getchannel("A").getextrema() == (255, 255)
            if name == "alpha":
                assert result.getpixel((10, 20))[:3] == (255, 255, 255)
            if name != "landscape":
                delta = np.asarray(result.convert("RGB")).astype(np.int16) - np.asarray(glitch(image))
                print(mode, name, "UI MAE", round(float(np.abs(delta).mean()), 5))
    stop.set()
    sampler.join()
    assert not errors and len(urls) == count, (errors, urls)
    print(mode, "loaded bytes", sum(sizes.values()), "slider events", changes,
          "longest frame interval ms", round(max(np.diff(frames)), 1),
          "RSS MiB baseline/peak", round(samples[0]), round(max(samples)))
    ctx.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    out = parser.parse_args().out
    out.mkdir(exist_ok=True, parents=True)
    with local_server() as server, sync_playwright() as pw:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        for mobile in (False, True):
            browser = pw.chromium.launch(channel=os.environ.get("BENCH_CHANNEL", "chrome") or None)
            try:
                test(browser, mobile, pw, f"http://127.0.0.1:{server.server_port}/zine-glitch/", out)
            finally:
                browser.close()
        server.shutdown()
