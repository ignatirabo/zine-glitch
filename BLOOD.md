# Blood + WebAssembly experiment for issue #2

Run `uv run --locked python checks/serve.py` from the repository root and open
[the local editor](http://127.0.0.1:8313/zine-glitch/). The build is checked in.
Only `spike/` is served. Open or drop a local image, adjust the controls,
toggle the original and download the full-size PNG. Input stays in the tab and
worker. The default Bloom file is copied from the existing design previews.
No deployment or Python implementation changes.

## What runs where

* Blood implements white compositing, separable Lanczos resampling, luma,
  bicubic variation grids and blending, interleaved pixel pairs, Pillow-style
  fixed-point YCbCr, two 16×16 chroma reductions with edge replication and
  ties-to-even rounding, integer 4:2:0 JPEG DCT and Q98 quantization, and final
  nearest-neighbor scaling. See [kernel](kernel/).
* The JS module worker generates filter and cosine tables, sorts percentiles,
  fills noise grids using the TypeScript experiment's shared PCG64/Ziggurat
  generator ([notices](spike/NOTICES.txt)), and entropy-codes the quantized
  blocks with simple fixed-length Huffman tables. The browser decodes this
  temporary JPEG. This keeps the intended chroma sampling independent of canvas
  encoder defaults. The UI handles EXIF-aware file decode and PNG output.
* Wasm has zero imports. The worker initializes constructors once, allocates
  aligned scratch memory, refreshes views after growth and frees allocations
  after each job. A trap discards the instance. Worker buffers transfer ownership.
  Index arithmetic uses wrapping operations within the worker's validated sizes.
  Call the JS worker rather than passing unchecked dimensions to raw exports.
* Inputs are limited to 32 MP, 65,535 px per side, 4 MP after dot scaling and
  nonnegative safe integer seeds. Browser canvas limits may be lower.
  The editor debounces changes for 70 ms and coalesces work while busy.

## Rebuild

Tested on Windows x64 with the official portable
[Blood v0.0.29](https://github.com/anomalyco/blood/releases/tag/v0.0.29)
(`1d5852f2`, pinned in `kernel/package.blood`), Clang and wasm-ld 22.1.5.
The Windows x86_64 zip SHA-256 was
`d171ec135ccffc0ef69a218c25bcb349578775ad614adc26799cbc832d1388bb`.
Extract the release and put its bin directory on the current shell PATH.
The [interop guide](https://github.com/anomalyco/blood/blob/v0.0.29/docs/guide/ffi.md#webassembly)
describes the slice ABI and Wasm allocation rules.

```sh
cd kernel
blood check
blood test
blood lint
blood build kernel.chroma --release --target wasm32-unknown-unknown --emit cdylib -o ../spike/kernel.wasm
cd ..
```

A second build on this machine produced the same SHA-256
`b0f79c9a0ea90e626826c7170da8727a367e272b312552831d329ac0ed445451`.

## Reproduce

Requires uv, Node (tested 24.9.0) and local Chrome. The benchmark routes
pre-oriented RGBA fixtures through the same worker API used by issue #1.
Only the separate loopback test harness sends generated test pixels to its
own local HTTP server. The UI smoke test exercises the file picker, mobile
layout, a burst of 40 range changes, reset, EXIF rotation and PNG download.

```sh
uv run --locked python -m unittest
uv run --locked python tests/channel.py
uv run --locked --with playwright python checks/ui.py
uv run --locked --with playwright python checks/bench.py --out ../blood-report
uv run --locked --with playwright python checks/bench.py --mobile --out ../blood-mobile
uv run --locked python checks/summary.py ../blood-report ../blood-mobile
```

## Results

Windows, Intel Core Ultra 7 155H, Chrome 159.0.8154.113, NumPy 2.6.0 and
Pillow 13.0.0. The mobile run uses Playwright Pixel 7 emulation on the same
machine. Real phone performance and other browsers remain untested.

The standalone planar benchmark starts from identical random bytes. Median
of ten warm runs, excluding Wasm allocation and input copy, in milliseconds.

| One channel | Python NumPy | Blood / Node | Differing bytes |
|---|---:|---:|---:|
| 1 × 1 | 0.046 | 0.015 | 0 |
| 16 × 16 | 0.039 | 0.014 | 0 |
| 17 × 31 | 0.061 | 0.098 | 0 |
| 540 × 339 | 2.61 | 6.02 | 0 |
| 1024 × 1024 | 13.40 | 33.04 | 0 |

A simple sequential float32 dot product originally differed by one level
in 16 of 1,048,576 samples. Two alternating accumulators and one float32
rounding per multiply-add matched this host's NumPy reduction order.
The full pipeline also needed integer JPEG rounding. Using floating-point
DCT gave mean RGB error 0.43138 over the same 20 desktop cases. Different
BLAS libraries and JPEG decoders may change these results.

| Worker | Raw bytes | Cold preview ms | Warm preview ms | PNG ms | Mean RGB error |
|---|---:|---:|---:|---:|---:|
| Blood desktop | 36,811 | 165.1 | 71.7 | 488.1 | 0 |
| Blood emulated | 36,811 | 161.9 | 77.85 | 504.9 | 0 |
| [TypeScript #1](https://github.com/ignatirabo/zine-glitch/tree/spike/typescript) desktop, companion run | 20,172 | 292.9 | 74.4 | 703.1 | 0 |

All 20 cases in each Blood run matched the reference RGB and were opaque.
The five period-5 reruns were byte-identical in both runs. Fixtures include
Bloom, grayscale gradient, odd transparent RGBA, EXIF-rotated Bloom and a
3840×2400 enlargement of the repository landscape crop. Periods 5, 3 and 12
use seed 42 and auto scaling. The fourth setting uses period 7.25, seed 7,
phase 0.25, color 2 and pixel 3. Compare the 100% center crops below, Python
left and Blood right, in fixture order. Contour spacing and grain coincide.

![Period 5 reference and worker crops](checks/crops.png)

[Detailed results](checks/results.json) include per-stage medians. Cold time
includes loading the worker and the 23,814-byte Wasm module (8.4 ms desktop
and 8.9 ms emulated for fetch plus initialization). Warm preview includes
drawing the frame, across ten phase changes on Bloom. Both chroma channels
took a median 8.75 / 9.10 ms. Worker bytes exclude the UI and sample photo.
The local benchmark starts from decoded pixels, excludes input cloning and
debounce, and includes worker transfer. PNG time includes another render,
canvas draw and validated 1,023,189-byte encoding, excluding disk I/O.

Wasm capacity stayed at 8,454,144 bytes across ten warm previews and peaked
at 84,082,688 after the custom landscape case. The worker counted 5,210,572
bytes explicitly copied between JS and Wasm per warm preview and 75,277,872
per export (source, filter tables, percentile copy and scaled image paths).
Wasm capacity excludes browser, JS heap, canvas and codec allocations.
Total process peak was not measured.

**Recommendation.** Keep the JavaScript worker for the editor. These single
runs suggest a possible export benefit worth retesting in isolation. Warm
preview times were close and Blood showed no fidelity advantage. The extra
compiler, larger worker, early pre-alpha language and lack of physical phone
measurements make a production switch premature.
