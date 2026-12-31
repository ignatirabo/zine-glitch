"""Cross-branch worker comparison. Run in the repository root, see --help."""
import argparse
import io
import json
import os
import platform
import statistics
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

import numpy as np
from PIL import Image, ImageOps
from playwright.sync_api import sync_playwright

ROOT = Path.cwd()
sys.path.insert(0, str(ROOT))
from zine_glitch import glitch

BASE = dict(period=5, seed=42, phase=0, color=1, pixel=None)
CASES = {str(k): dict(BASE, period=k) for k in [5, 3, 12]}
CASES["custom"] = dict(period=7.25, seed=7, phase=.25, color=2, pixel=3)


def fixtures(photo, out):
    bloom = Image.open(ROOT / "design-previews/patterns/bloom-source.png").convert("RGB")
    yield "bloom", bloom
    yield "gradient", Image.linear_gradient("L")
    y, x = np.indices((225, 301))
    a = np.stack([x % 256, y, (x + 2*y) % 256, np.where(x < 60, 0, x % 256)], axis=-1)
    yield "alpha", Image.fromarray(a.astype(np.uint8))
    exif = Image.Exif()
    exif[274] = 6
    jpg = io.BytesIO()
    bloom.save(jpg, "JPEG", quality=93, exif=exif)
    if out:
        (out / "rotated.jpg").write_bytes(jpg.getvalue())
    yield "rotated", Image.open(io.BytesIO(jpg.getvalue()))
    if photo:
        with Image.open(photo) as img:
            yield "landscape", img.copy()
    else:
        # The default landscape is reproducible from the checked-in reference photo.
        source = Image.open(ROOT / "comparison.png").crop((18, 44, 566, 386))
        yield "landscape", source.resize((3840, 2400), Image.Resampling.BICUBIC)


class LocalSite(BaseHTTPRequestHandler):
    """Serve only the prototype and one in-memory input at a time."""
    def log_message(self, *args):
        pass

    def do_GET(self):
        url = urlsplit(self.path).path
        if url == "/bench":
            body, mime = b"<!doctype html><body></body>", "text/html"
        elif url == "/input":
            body, mime = self.server.rgba, "application/octet-stream"
        elif url.startswith("/zine-glitch/"):
            root = (ROOT / "spike").resolve()
            path = (root / url.removeprefix("/zine-glitch/")).resolve()
            if root not in path.parents or not path.is_file():
                return self.send_error(404)
            body = path.read_bytes()
            mime = {".wasm": "application/wasm", ".js": "text/javascript",
                    ".mjs": "text/javascript", ".json": "application/json"}.get(
                        path.suffix.lower(), "application/octet-stream")
            self.server.files[url] = len(body)
        else:
            return self.send_error(404)
        self.send_response(200)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        if self.path != "/result":
            return self.send_error(404)
        size = int(self.headers["Content-Length"])
        if size > 256 * 1024 * 1024:
            return self.send_error(413)
        self.server.output = self.rfile.read(size)
        self.send_response(204)
        self.end_headers()


WORKER = """
() => {
  let worker, index = 0, broken;
  const canvas = document.createElement("canvas");
  document.body.append(canvas);
  const ctx = canvas.getContext("2d");
  window.loadPixels = async ([w,h]) => {
    canvas.width = w; canvas.height = h;
    window.input = await (await fetch('/input')).arrayBuffer();
  };
  window.run = async ({settings, capture=true, png=false}) => {
    const width=canvas.width, height=canvas.height;
    const id=++index, rgba=window.input.slice(0);
    const start=performance.now();
    if (broken) throw Error(broken);
    if (!worker) worker = new Worker('/zine-glitch/worker.js', {type:'module'});
    const answer=await new Promise((resolve,reject)=>{
      const timeout=setTimeout(()=>reject(Error('Worker timed out')),30000);
      worker.onerror = e => {
        clearTimeout(timeout);
        broken=e.message || 'Worker failed to load'; reject(Error(broken));
      };
      worker.onmessage = ({data})=>{
        if (data.id!==id) return;
        clearTimeout(timeout);
        if (data.error) reject(Error(data.error)); else resolve(data);
      };
      worker.postMessage({id, width, height, rgba, settings}, [rgba]);
    });
    const end=performance.now();
    if (answer.width!==width || answer.height!==height ||
        !(answer.rgba instanceof ArrayBuffer) || answer.rgba.byteLength!==4*width*height)
      throw Error("Output must be a matching width, height and RGBA ArrayBuffer");
    const arr=new Uint8ClampedArray(answer.rgba);
    ctx.putImageData(new ImageData(arr,width,height),0,0);
    const drawn=performance.now();
    let encoded;
    if(png) encoded=await new Promise(resolve=>canvas.toBlob(resolve,'image/png'));
    const done=performance.now();
    if (capture) await fetch('/result',{method:'POST',body:encoded || answer.rgba});
    return {worker_ms:end-start, preview_ms:drawn-start, total_ms:done-start,
            ...(png?{png_bytes:encoded.size}:{}), timings:answer.timings || {}};
  };
}
"""


def compare(page, server, out, photo, quick):
    rows = []
    for name, source in fixtures(photo, out):
        raw = ImageOps.exif_transpose(source).convert("RGBA")
        server.rgba = raw.tobytes()
        page.evaluate("size=>loadPixels(size)", list(raw.size))
        for code, settings in CASES.items():
            if quick and code != "5":
                continue
            key = name + "-" + code
            timing = page.evaluate("job=>run(job)", dict(settings=settings))
            reference = glitch(source, **settings)
            assert raw.size == reference.size
            rgba = np.frombuffer(server.output, dtype=np.uint8).reshape(raw.height, raw.width, 4)
            rgb = rgba[:, :, :3]
            delta = np.abs(rgb.astype(np.int16) - np.asarray(reference))
            row = dict(case=key, size=raw.size, mae=round(float(delta.mean()), 5),
                       exact_pct=round(100 * float((delta.max(axis=2) == 0).mean()), 3),
                       opaque=bool(rgba[:, :, 3].min() == 255), **timing)
            if code == "5":
                first = server.output
                page.evaluate("job=>run(job)", dict(settings=settings))
                row["repeatable"] = (first == server.output)
                if out:
                    raw.save(out / (name + "-input.png"))
                    reference.save(out / (name + "-python.png"))
                    Image.frombytes("RGBA", raw.size, first).save(out / (name + "-worker.png"))
            rows.append(row)
            print(key, "MAE", row["mae"], "preview ms", round(timing["preview_ms"], 2), flush=True)
        if name == "bloom":
            timings = [page.evaluate("job=>run(job)", dict(
                settings=dict(BASE, phase=i/10), capture=False)) for i in range(10)]
        if name == "landscape":
            export = page.evaluate("job=>run(job)", dict(settings=BASE, png=True))
            with Image.open(io.BytesIO(server.output)) as png:
                assert png.format == "PNG" and png.size == raw.size
                png.verify()
    return dict(cases=rows, mean_case_mae=round(statistics.mean(r["mae"] for r in rows), 5),
                first_preview_ms=rows[0]["preview_ms"], warm_preview_ms=statistics.median(
                    t["preview_ms"] for t in timings), warm_runs=timings, export=export,
                assets=server.files, worker_bytes=sum(server.files.values()))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, help="Write results and period-5 PNGs here")
    p.add_argument("--photo", type=Path, help="Local high-res landscape instead of enlarged project sample")
    p.add_argument("--quick", action="store_true", help="Only compare period 5")
    p.add_argument("--mobile", action="store_true", help="Chromium device emulation only")
    args = p.parse_args()
    if args.out:
        args.out.mkdir(exist_ok=True, parents=True)
    assert (ROOT / "spike/worker.js").is_file(), "Run from repository root with spike/worker.js built"
    with ThreadingHTTPServer(("127.0.0.1", 0), LocalSite) as server, sync_playwright() as pw:
        server.files = {}
        threading.Thread(target=server.serve_forever, daemon=True).start()
        browser = pw.chromium.launch(channel=os.environ.get("BENCH_CHANNEL", "chrome") or None)
        try:
            ctx = browser.new_context(**(pw.devices["Pixel 7"] if args.mobile else {}))
            page = ctx.new_page()
            page.on("pageerror", lambda err: print("Browser error", err))
            page.goto(f"http://127.0.0.1:{server.server_port}/bench")
            page.evaluate(WORKER)
            data = compare(page, server, args.out, args.photo, args.quick)
            data.update(browser=browser.version, platform=platform.system(), mobile_emulation=args.mobile,
                        photo=args.photo.name if args.photo else "comparison.png enlarged",
                        numpy=np.__version__, pillow=Image.__version__, settings=CASES)
            print(json.dumps({k: v for k,v in data.items() if k not in ("cases","warm_runs","settings")},indent=2))
            if args.out:
                (args.out / "results.json").write_text(json.dumps(data, indent=2), encoding="utf-8")
        finally:
            browser.close()
            server.shutdown()


if __name__ == "__main__":
    main()
