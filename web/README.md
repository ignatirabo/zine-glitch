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

## Device checks for [#3](https://github.com/ignatirabo/zine-glitch/issues/3)

Chrome on Windows, desktop and emulated Pixel 7, 2026-12-31. Both opened a local photo offline, updated the preview after preset and slider changes, retained the photo and settings across language and theme changes, and completed a PNG download. The browser checks also exercise the comparison divider and the 3840 × 2400 landscape sample.

**Physical phones are pending.** No phone was available. For each device, record the model, OS and browser version, image dimensions and time to first preview, responsiveness while dragging the period slider, and time from tapping Download PNG to a saved file. Verify the downloaded dimensions and note any memory warnings, reloads or failed saves. Use the same image and settings across devices.
