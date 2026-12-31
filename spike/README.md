# Zine Glitch · TypeScript worker study

**Recommendation for [issue #1](https://github.com/ignatirabo/zine-glitch/issues/1)** — use the static TypeScript worker for an interactive prototype. Chrome reported 0.00000 mean absolute RGB error in every case. The 74 ms median warm preview is fast enough for live changes while the UI coalesces slider events. Test on physical phones before setting a performance budget. If latency needs work, profile the first Lanczos resize for SIMD or WebAssembly first. It took 370 of 703 ms on the 9.2 MP desktop export. Keep full-resolution processing off the UI thread.

## Run from the repository root

```sh
python checks/serve.py
```

Open [localhost under the project path](http://127.0.0.1:8311/zine-glitch/). Drag the yellow handle to compare the original and processed image. Open a local image, change the controls and download the full-size PNG. The browser loads the bundled Bloom sample and static assets. Once loaded, local file processing and downloads work offline. A fresh offline visit requires a local server or browser cache. No service worker, external runtime, photo upload or deployment is involved.

The built ES modules are committed. To regenerate them with Node 24 and npm, run the following commands.

```sh
npm --prefix spike ci
npm --prefix spike run build
```

## Measurements

Windows, Intel Core Ultra 7 155H, headless Chrome 159.0.8154.113, Python 3.14.2, NumPy 2.6.0, Pillow 13.0.0. The second profile uses Playwright's Pixel 7 emulation on the **same computer**. No physical phone was measured. Each column is one local run, subject to machine load.

| Metric | Desktop | Pixel 7 emulation |
|---|---:|---:|
| Static response bodies including Bloom | 229,638 B | 229,638 B |
| Worker module graph alone | 20,172 B | 20,172 B |
| First Bloom preview including worker startup | 292.9 ms | 243.3 ms |
| Median of ten Bloom phase changes | 74.4 ms | 78.05 ms |
| 3840 × 2400 from RGBA to PNG | 703.1 ms | 784.2 ms |
| PNG size | 1,023,189 B | 1,023,189 B |
| Longest frame interval during 30 slider inputs | 17.1 ms | 17.2 ms |
| Aggregate test RSS before navigation → peak | 502 → 1129 MiB | 508 → 1104 MiB |

The benchmark starts after preparing the transferable RGBA copy. Preview ends after canvas drawing. Export includes worker rendering, drawing and PNG encoding, excluding disk I/O. It changes dot size back from custom to auto, forcing a fresh resize. Byte counts exclude headers and compression. The measured working tree had two extra carriage returns across HTML and CSS. A checkout with normalized LF line endings serves 229,636 bytes. UI checks measure aggregate Playwright and Chrome process-tree RSS every 100 ms across file loads and downloads. Shared pages may count multiple times. These are coarse process totals, not isolated worker memory. The slider test uses mouse events in both profiles and measures animation frames, independently of the slower image updates.

## Fidelity

[Per-case results](../checks/results/cases.csv) include all 20 cases in both profiles. Each reported 100.000% exact pixels and MAE 0.00000 at the harness precision. Dimensions and opacity passed throughout. Period 5 output repeated byte-for-byte for all five inputs. The 100% crops below show matching contour spacing, color grain and white background without a visible shift.

![Python and TypeScript side by side at period 5](../checks/results/crops.png)

- Inputs are Bloom (924 × 574), a 256 × 256 gray ramp, 301 × 225 RGBA with transparent and translucent pixels, a JPEG made from Bloom with EXIF orientation 6 and a 3840 × 2400 enlargement of the repository's landscape comparison. The last input measures pixel volume and has limited native detail.
- Periods 3, 5 and 12 use seed 42, automatic dots, phase 0 and color 1. The fourth setting uses period 7.25, seed 7, phase 0.25, color 2 and 3-pixel dots.
- The first detected difference in the 16 smaller stage comparisons was two float32 Lanczos components on auto-size Bloom, maximum absolute difference 0.00001526. Neither changed a pair. The first 200,000 normal draws per seed, interpolated noise, interleaved pairs, YCbCr planes, reduced chroma and JPEG decoded in Pillow matched exactly across those comparisons. Including the browser decoder gave the final results above.
- The shared harness supplies already-oriented straight RGBA8. Separate UI checks loaded actual files, disabled networking after startup and downloaded valid opaque PNGs for alpha, rotated and landscape inputs. Both smaller downloaded images measured MAE 0.0. The rotated output was 574 × 924. Browser color management, alpha premultiplication, JPEG decoder choices, numerical libraries and CPU-specific reduction order can affect other images and platforms.

## Implementation

The module worker accepts one `{id,width,height,rgba,settings}` message per render. Transfer `rgba` as an ArrayBuffer and use `{period,seed,pixel,phase,color}` with null for automatic dot size. It replies with `{id,width,height,rgba,timings}` or `{id,error}`. The previous source, samples and variation can be cached in memory. A full input comparison prevents reusing another photo's pixels. The editor keeps one render in progress and submits the latest settings next. It only enables export for the current result.

- [effect.ts](src/effect.ts) handles white compositing, separable Lanczos and bicubic interpolation, percentile normalization and interleaving. [random.ts](src/random.ts) implements integer SeedSequence, PCG64 and float32 normal sampling with generated Ziggurat strips. See [notices](NOTICES.txt).
- [jpeg.ts](src/jpeg.ts) uses Pillow-style fixed-point RGB conversion, edge-padded 16 × 16 frequency reduction with two float32 accumulator lanes, and a baseline JPEG encoder with integer DCT, quality-98 quantizers and 4:2:0 sampling. Direct chroma input is equivalent to repeating the samples then averaging them. Fixed-length Huffman codes change compressed size without changing coefficient values. Chrome decodes the actual JPEG via createImageBitmap in the worker. The worker expands the pattern with nearest-neighbor dots.
- Limits include browser-supported file formats, browser canvas and memory limits, safe integer seeds, a maximum 16-million-pixel internal pattern and JPEG sides up to 65535. A forced small dot size can cost substantially more than automatic dots. The UI exposes a practical subset of the CLI ranges.

## Reproduce the evidence

Install uv, Node and Google Chrome. Run from the repository root. The benchmark uses loopback HTTP to compare generated test fixtures. Its local test endpoints are separate from the static app. Output directories contain the generated inputs, period-5 references, worker PNGs and timings. Pass `--photo PATH` to bench.py for a different high-resolution input.

```sh
uv run --locked --with playwright python checks/bench.py --out ../ts-final
uv run --locked --with playwright python checks/bench.py --out ../ts-final-mobile --mobile
uv run --locked --with playwright python checks/stages.py
uv run --locked --with playwright --with psutil python checks/ui.py --out ../ts-ui
uv run --locked python checks/report.py ../ts-final ../ts-final-mobile
```

Reference [zine_glitch.py at 5b984e3](https://github.com/ignatirabo/zine-glitch/blob/5b984e3/zine_glitch.py). The original Python CLI is unchanged.
