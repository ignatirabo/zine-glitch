# Rust and WebAssembly prototype · issue 2

Run `python checks/serve.py` from the repository root and open [the local project path](http://127.0.0.1:8312/zine-glitch/). The checked-in binary is ready. A static server can mount the contents of `spike/` under any path. The page starts with a synthetic landscape. Drop a photo, change the pattern, toggle Original or 100%, then download the processed PNG.

## Finding

The Rust pipeline preserves Python's color grain and contour spacing closely. Across 20 cases the mean of the individual RGB mean absolute errors was **0.06225 on a scale of 0–255**. The 16 × 16 operation alone took just 4.35 ms of an 87.7 ms median preview in this desktop run. I would keep JavaScript for the editor and consider the whole Rust worker for fidelity. Moving only that kernel buys little. A decision on maintaining the extra toolchain should use the same-machine sequential comparison with #1. The separate Blood experiment does not ship in this worker.

### Responsibilities

- Browser JavaScript handles file decoding including orientation, Canvas RGBA readback, controls, display and PNG export. The worker validates inputs, computes automatic dot size with ties to even, normalizes phase, loads the local binary and measures each stage. There are no Wasm imports or remote dependencies. Photos never leave the page. Processing works offline after initial load. The app does not cache the site for offline reloads.
- Rust composites straight RGBA onto white, resamples with a separable floating-point Lanczos filter, computes tone percentiles and generates the three noise scales. The implementation follows NumPy SeedSequence, PCG64 and float32 ziggurat sampling, then applies Pillow-style bicubic interpolation. It interleaves pixel pairs, converts to YCbCr, applies the two-pass DCT reduction to both chroma planes with edge extension and sample repetition, performs a real quality-98 4:2:0 JPEG round trip and expands by nearest neighbor.
- The JPEG crates are pure Rust with parallel decoding disabled. This software is based in part on the work of the Independent JPEG Group. [Credits and notices](spike/licenses.txt).
- A module worker takes `{id,width,height,rgba,settings}` where `rgba` is an oriented RGBA8 ArrayBuffer and settings include `period,phase,color,seed,pixel`. A null pixel selects auto. Transfer the buffer with `postMessage(job,[job.rgba])`. A single reply returns the ID, dimensions, transferred output and timings, or an ID and error. The app keeps one edit in flight and coalesces changes with a 40 ms delay. Download uses the last completed full-sized canvas.

## Reproduce

Built on Windows with Rust 1.95.0 and the committed lockfile. No wasm-bindgen, bundler or JavaScript package installation is required. From repository root in PowerShell run

```powershell
rustup target add wasm32-unknown-unknown
cargo build --manifest-path wasm/Cargo.toml --locked --release --target wasm32-unknown-unknown
Copy-Item wasm/target/wasm32-unknown-unknown/release/zine.wasm spike/
```

The stage tests need Node (tested on 24.9.0) and uv. Browser checks use locally installed Chrome via Playwright. The HTTP server in the shared benchmark handles only test fixtures and the worker. It sends the generated test output back to the local Python process for comparison. The application itself has no upload endpoint.

```powershell
uv run --locked python wasm/tests/reference.py
node wasm/tests/check.mjs
uv run --locked --with playwright python checks/ui.py
uv run --locked --with playwright python checks/bench.py --out ../rust-report
uv run --locked --with playwright python checks/bench.py --out ../rust-mobile-report --mobile
uv run --locked python checks/crops.py ../rust-report
```

### Stage checks

The first test passes identical packed YCbCr bytes from Python to the exported Rust reduction before running the remaining stages. On seeded random 1 × 1 and 16 × 16 data all reduced values matched. At 513 × 255, 4 of 392,445 bytes differed by 1. Float32 matrix multiplication order can affect rounding at half-integers. On the same three RGB fixtures, float samples, seed-42 variation, pixel pairs and RGB-to-YCbCr matched exactly. Given identical reduced bytes, the JPEG stage differed by up to 3 levels with RGB MAE 0.07672 at 513 × 255. In these tests the codec accounts for most of the residual error. Pixel-perfect matching is not guaranteed near wave boundaries or across platforms.

### Browser results

Chrome 159.0.8154.113 headless on Windows with an Intel Core Ultra 7 155H, NumPy 2.6.0 and Pillow 13.0.0. Python reference at `5b984e3`. All 20 outputs per run had the expected oriented dimensions and opaque alpha. Each period-5 repeat matched byte for byte. Both runs had the same errors.

| Fixture | Period 3 | Period 5 | Period 12 | Custom |
|---|---:|---:|---:|---:|
| Bloom | 0.07063 | 0.06653 | 0.06350 | 0.06966 |
| Grayscale gradient | 0.06636 | 0.06474 | 0.05940 | 0.06345 |
| Odd transparent image | 0.05020 | 0.05047 | 0.04557 | 0.06286 |
| EXIF 6 JPEG | 0.06834 | 0.06583 | 0.06239 | 0.06990 |
| Landscape | 0.06560 | 0.06117 | 0.05823 | 0.06009 |

Default cases used seed 42, phase 0, color 1 and auto dots. Custom used period 7.25, seed 7, phase 0.25, color 2 and 3 px dots. The 3840 × 2400 landscape is a bicubic enlargement from the repository comparison. The benchmark supplies pre-oriented raw pixels, removing browser file decoding from the comparison.

Period-5 center crops at 100%, Python on the left and Wasm on the right. Rows follow the table. In particular, the gradient bands remain aligned and the alternating colors stay visible after JPEG.

![Five comparisons of 160 × 112 crops](checks/crops.png)

| Milliseconds | Desktop | Pixel 7 emulation |
|---|---:|---:|
| Cold Bloom preview including worker creation | 215.6 | 120.9 |
| Of which Wasm fetch and initialization | 32.6 | 10.1 |
| Median of 10 Bloom phase edits | 87.7 | 52.7 |
| Median resize, variation and pairs | 55.60 | 32.15 |
| Median 16 × 16 kernel only | 4.35 | 2.20 |
| Median JPEG and expansion | 20.05 | 12.30 |
| Landscape repeat through draw | 301.9 | 309.6 |
| Same run through PNG encoding | 425.5 | 448.0 |

These are individual local runs with variable host load. Device emulation uses the desktop CPU. No physical mobile, Safari or Firefox measurements were made. Times start after input preparation and end after canvas draw or PNG encoding, excluding file read, UI debounce, and disk I/O. Kernel times cover both channels. The warm sequence used 924 × 574 Bloom and phases 0 through 0.9. The 1,022,870-byte PNG passed format, size and integrity checks.

The uncompressed transfer was 208,695 bytes for Wasm plus 3,073 bytes for worker.js on this checkout. The benchmark excludes the editor shell. Transfers between main thread and worker reuse the same ArrayBuffer. One copy into Wasm and one back move 4,243,008 bytes per Bloom edit, taking median 0.55 and 0.40 ms respectively on desktop including input allocation. Landscape copies moved 73,728,000 bytes in 6.6 and 2.9 ms. The Wasm linear memory capacity stayed at 5,636,096 bytes over all 10 edits and reached 54,853,632 bytes by export. This is retained capacity, excluding canvas, JavaScript buffers and browser overhead. Whole-process peak memory was not measured.

### Limits

The prototype caps inputs at 24 MP and pattern grids at 6 MP. Choose auto or a larger dot for large files. The UI accepts up to 32,767 pixels per side and only browser-decodable raster formats. Seed values are nonnegative JS safe integers. The UI exposes a convenient subset of period and phase values. Browser color management and premultiplied alpha readback can change real decoded input. The separate UI test checks EXIF dimensions, offline file input, preview, zoom, 20-step slider drag, reset and PNG download on both layouts. It does not measure frame drops. Large previews still reprocess the full input, so caching samples between phase edits is the most promising next optimization.
