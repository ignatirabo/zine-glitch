# Zine Glitch web editor

[Open the editor](https://ignatirabo.github.io/zine-glitch/). The page loads its fonts, artwork and module workers from the project directory. Local photos are decoded by the browser. The full-size worker processes one render at a time, keeping only the latest pending settings. A second worker makes small preset examples when the image changes.

## Local development

Use Node 24, npm and [uv](https://docs.astral.sh/uv/). From the repository root run

```sh
npm --prefix web ci
npm --prefix web run typecheck
npm --prefix web run build
uv run --locked python -m http.server 8311 --bind 127.0.0.1 --directory web/dist
```

Visit [the local project](http://127.0.0.1:8311/zine-glitch/). Rebuild after changes. The [Pages workflow](../.github/workflows/pages.yml) publishes only `web/dist/zine-glitch` from main. Select GitHub Actions as the Pages source.

With Chrome installed, run the browser tests against the build. The tests start a loopback server automatically. Set `EDITOR_URL` to the deployed URL including the trailing slash to check the live site instead.

```sh
uv run --locked --with playwright python -m unittest -v web.test_editor
```

The processing modules and [algorithm notices](NOTICES.txt) come from [the TypeScript study](https://github.com/ignatirabo/zine-glitch/tree/835ca1c/spike). The build includes the font licenses in the published notices. Bloom and the masthead texture come from [the design assets](../design-previews/patterns/). The landscape example is a JPEG of the study’s 3840 × 2400 fixture, enlarged from the original panel of [the comparison](../comparison.png). Its source is the Windows mountain lake wallpaper credited in the main README.

## HEIC and HEIF imports for [#4](https://github.com/ignatirabo/zine-glitch/issues/4)

The editor first tries native decoding for every file. If that fails and the file header identifies HEIF, a temporary worker loads [libheif-js](https://github.com/catdad-experiments/libheif-js) from the project directory. It decodes the primary still with its HEIF transforms and transfers the RGBA pixels to the editor. Switching files terminates a pending decode. The first fallback load needs access to the site. No photo bytes leave the browser.

The split JS and WebAssembly files total 1,548,193 bytes (about 512 KiB gzipped), compared with 2,035,181 bytes for the embedded module. The build copies both unchanged and publishes the LGPL and GPL texts with [notices and source links](NOTICES.txt). When updating the dependency, check the matching Emscripten build and codec versions and update the notices.

The fallback accepts up to 64 MiB of input and 25 million pixels, covering 24 MP captures. A single 25 MP RGBA buffer takes 100 MB. The decoder also needs its own heap, and the previous edit stays available during import. The existing 16-million-cell pattern limit applies to every format. Increase the dot size or use Auto if the pattern is too large.

The browser tests use two synthetic HEVC files made with Pillow HEIF. `rotated.heic` contains a green 64 × 64 still followed by the primary red and blue 160 × 96 still with a clockwise quarter turn. `oversized.heif` is a solid 5200 × 4900 image. Neither file is published by the build.

### Physical device check

The user reported that the web editor worked well on a PC and on a Samsung Galaxy S25 running Chrome for Android. The phone report did not include the file format, image dimensions, browser version, load time, slider responsiveness, PNG export details or memory observations.

### Emulated camera checks on 2026-12-31

Chrome 159.0.8154.113 on Windows with Playwright Pixel 7 emulation, served from loopback at `/zine-glitch/`. One run per photo, iPhone first. Times include browser automation. Ready means the edited preview enabled download. Slider time runs from releasing Period after a drag to the final preview. Export runs from tapping Download PNG to a saved file.

| Source | Oriented preview and saved PNG | Ready | Slider | Export |
| --- | --- | ---: | ---: | ---: |
| [iPhone 13 Pro Max](https://github.com/ianare/exif-samples/blob/5332a9cf0220e9c6c93f88a187daa90808051e10/heic/mobile/iphone_13_pro_max.HEIC) | 3024 × 4032 | 1.46 s | 0.84 s | 0.64 s |
| [Samsung SM-S906U Motion Photo](https://github.com/immich-app/test-assets/blob/ee92ed3e9e209a07a8a6ed5e7f78e58f73f04034/formats/motionphoto/samsung-one-ui-6.heic) opened as `.heif` | 3000 × 4000 | 1.37 s | 0.86 s | 0.22 s |

Both previews updated and saved without a reload or memory warning. Chrome's summed process working sets rose from about 604 MiB with Bloom to 1,311 MiB after the first export and 1,319 MiB after the second. This includes browser overhead and shared memory and cannot predict Android memory use.

## Device checks for [#3](https://github.com/ignatirabo/zine-glitch/issues/3)

Chrome on Windows, desktop and emulated Pixel 7, 2026-12-31. Both opened a local photo offline, updated the preview after preset and slider changes, retained the photo and settings across language and theme changes, and completed a PNG download. The browser checks also exercise the comparison divider and the 3840 × 2400 landscape sample.

**Physical phone performance measurements are pending.** For each device, record the model, OS and browser version, image dimensions and time to first preview, responsiveness while dragging the period slider, and time from tapping Download PNG to a saved file. Verify the downloaded dimensions and note any memory warnings, reloads or failed saves. Use the same image and settings across devices.
