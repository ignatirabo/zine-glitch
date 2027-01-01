# <img src="web/public/icon.png" width="40" height="40" align="absmiddle" alt=""> Zine Glitch

**English** · [Español](README.es.md)

Turn photos into patterns of colored dots and waves. Try a sky, a foggy landscape, or a smooth gradient to see the bands clearly. Fine details turn into grain.

[Open the web editor](https://ignatirabo.github.io/zine-glitch/) on a phone or computer. Open an image, choose a pattern and drag the divider to compare. Download PNG saves the full-size result. Your photo stays on your device. See the [web development guide](web/README.md) to run it locally.

The web editor opens HEIC and HEIF camera photos. If your browser needs the extra decoder, connect to the internet the first time you open one. The decoder runs locally and handles files up to 64 MiB and photos up to 25 MP.

![A mountain lake before processing and with three settings, showing the default pattern, fine grain at period 3, and wide bands at period 12.](comparison.png)

[View the full-resolution result](landscape.png)

## Quick start

Install [uv](https://docs.astral.sh/uv/getting-started/installation/) and download or clone this repository. If you downloaded a ZIP file, extract it first.

**On Windows**, double-click `Glitch.bat` and select one or more photos. You can also drag photos onto the launcher.

**From a terminal**, open the project folder and run the following command to open the file picker.

```sh
uv run --locked zine_glitch.py
```

The first run sets up Python 3.14 in `.venv` and installs the versions of NumPy and Pillow pinned in `uv.lock`. This may require an internet connection. The file picker uses Tkinter. You can also pass file paths directly.

Zine Glitch processes everything locally. It saves `trip.jpg` as `trip_glitched.png` in the same folder. If that name is taken, it adds a number, starting with `trip_glitched_2.png`. The original stays intact.

The output keeps the dimensions of the photo after applying its orientation metadata. Transparent areas appear white. For animated images, the program uses the first frame.

## Try different settings

Run these commands in PowerShell from the project folder. Replace the example path with your own photo to try the three settings shown above.

```powershell
.\Glitch.bat "C:\Photos\trip.jpg"
.\Glitch.bat "C:\Photos\trip.jpg" --period 3 -o fine.png
.\Glitch.bat "C:\Photos\trip.jpg" --period 12 -o wide.png
```

You can use the same options with `uv` on any platform.

```sh
uv run --locked zine_glitch.py "photo.jpg" --period 12 -o wide.png
uv run --locked zine_glitch.py "photo.jpg" "trip.jpg" --seed 7
```

| Option | Effect |
| --- | --- |
| `--period 5` | Sets how many tonal levels each cycle spans. Lower values give finer grain, higher values give wider waves. The default is 5. |
| `--pixel 2` | Sets the size of each dot in pixels. By default, the size scales with the photo to match the zine. |
| `--seed 42` | Changes the pattern. Use the same seed and settings to reproduce it. The default is 42. |
| `--phase 0.25` | Shifts the pattern by a quarter cycle. The default is 0. |
| `--color 1` | Controls the offset between color channels. Try 0 for a nearly gray pattern or 2 for more separation. The default is 1. |
| `-o output.png` or `--output output.png` | Sets the output path for a single photo. If the file exists, the program reports an error and leaves it untouched. |

## How it works

Zine Glitch approximates the print pattern found in JPEG images embedded in a zine PDF. It maps the tones of a photo to pairs of pixels with interleaved color channels. Smooth areas form contour lines, while textured areas become grainy. Pure black and white show very little variation.

To reproduce the color waves, the script reduces the high-frequency color detail in 16 × 16 blocks before simulating JPEG compression. It saves the result as a PNG to avoid another round of lossy compression. You don't need the original PDF.

The sample landscape comes from the Windows wallpaper `ThemeC/img29.jpg`.

## Development

Run `uv sync --locked` to prepare the environment without processing photos. Run the tests with `uv run --locked python -m unittest -v`.
