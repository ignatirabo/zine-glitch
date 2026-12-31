"""Apply zine-style dithering and waves of color to photos."""

import argparse
import io
import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps


def _dct(n):
    """Return the orthonormal basis for a type-II discrete cosine transform."""
    k = np.arange(n)
    matrix = np.cos(np.pi / n * np.outer(k, k + 0.5)) * np.sqrt(2 / n)
    matrix[0] /= np.sqrt(2)
    return matrix


# Keep the eight lowest frequencies in each group of 16 samples.
_DOWNSAMPLE = (_dct(8).T @ _dct(16)[:8] / np.sqrt(2)).astype(np.float32)


def _jpeg(rgb):
    """Simulate the zine's frequency-domain 4:2:0 chroma subsampling."""
    h, w = rgb.shape[:2]
    data = np.array(Image.fromarray(rgb).convert("YCbCr"))
    for c in (1, 2):
        channel = np.pad(data[:, :, c], ((0, -h % 16), (0, -w % 16)), mode="edge")
        height, width = channel.shape
        blocks = channel.reshape(height // 16, 16, width // 16, 16).swapaxes(1, 2)
        low_freq = _DOWNSAMPLE @ blocks @ _DOWNSAMPLE.T
        downsampled = low_freq.swapaxes(1, 2).reshape(height // 2, width // 2)
        # Repeat samples so libjpeg's internal averaging preserves the color
        # pattern at the edges of each block.
        channel = downsampled.round().clip(0, 255).astype(np.uint8)
        data[:, :, c] = channel.repeat(2, 0).repeat(2, 1)[:h, :w]

    image = Image.frombytes("YCbCr", (w, h), data.tobytes())
    with io.BytesIO() as buf:
        image.save(buf, "JPEG", quality=98, subsampling=2)
        buf.seek(0)
        with Image.open(buf) as jpeg:
            return jpeg.convert("RGB")


def _variation(h, w, seed):
    """Add subtle, smooth variations to break up banding in uniform gradients."""
    rng = np.random.default_rng(seed)
    field = np.zeros((h, w, 3), np.float32)
    for step, amplitude in ((36, 1.3), (12, 0.52), (5, 0.22)):
        shape = (max(2, h // step + 1), max(2, 2 * w // step + 1))
        for c in range(3):
            noise = Image.fromarray(rng.standard_normal(shape, dtype=np.float32))
            smoothed = noise.resize((w, h), Image.Resampling.BICUBIC)
            field[:, :, c] += amplitude * np.asarray(smoothed)
    return field


def _pixel_pairs(samples, period, phase, color, seed):
    """Expand each sample into two pixels with interleaved brightness and color."""
    luma = samples @ np.array([0.299, 0.587, 0.114], dtype=np.float32)
    black_point, white_point = np.percentile(luma, (1, 96))
    black_point = min(black_point, 35)
    tone = np.clip((luma - black_point) / (max(white_point, 115) - black_point), 0, 1).astype(np.float32)
    high = np.minimum(255, 20 + 300 * tone**0.78)
    # In the reference sky, gray pairs alternate between (255, 28, 255) /
    # (28, 255, 28), (255, 159, 255) / (159, 255, 159), and white.
    low = np.maximum(0, high * 0.13 - 5)
    mid = 75 + high * 0.33
    h, w = luma.shape
    field = _variation(h, w, seed)
    field *= np.clip(np.minimum(luma, 255 - luma) / 15, 0, 1)[..., None]
    ripple = field.mean(axis=-1)
    offset = 0.2 * (samples - luma[..., None]) + 0.6 * (field - ripple[..., None])
    # Shorten the cycle in shadows to add grain to detailed areas.
    value = luma - 0.003 * np.maximum(0, 200 - luma) ** 2 + 1.45 * ripple
    wave = (value[..., None] + color * offset) / period + phase - 0.18
    index = np.floor(wave * 4).astype(np.int32) % 4
    index[luma >= 254.99] = 3
    index[luma <= 0.01] = 0
    bits = np.where(index == 0, low[..., None],
                    np.where(index == 1, mid[..., None], 255))
    pairs = np.empty((h, w, 6), dtype=np.uint8)
    pairs[:, :, ::2] = high[..., None].round()
    pairs[:, :, 1::2] = bits.round()
    return pairs.reshape(h, 2 * w, 3)


def glitch(image, *, pixel=None, period=5.0, phase=0.0, color=1.0, seed=42):
    """Return a new RGB image that preserves the dimensions after EXIF rotation."""
    if pixel is not None and (not isinstance(pixel, int) or pixel < 1):
        raise ValueError("Pixel size must be a positive integer.")
    if not 0.01 <= period <= 1000 or not 0 <= color <= 10 or not math.isfinite(phase):
        raise ValueError("Period must be 0.01 to 1000, color must be 0 to 10, and phase must be finite.")
    if seed < 0:
        raise ValueError("Seed must be a non-negative integer.")
    image = ImageOps.exif_transpose(image)
    if "A" in image.getbands() or "transparency" in image.info:
        background = Image.new("RGBA", image.size, "white")
        image = Image.alpha_composite(background, image.convert("RGBA"))
    image = image.convert("RGB")
    w, h = image.size
    if pixel is None:
        pixel = max(1, round(max(w, h) / 540))
    pixel = min(pixel, max(w, h))
    width, height = math.ceil(w / pixel), math.ceil(h / pixel)
    # Avoid rounding gradients to 8 bits before evaluating the wave.
    size = ((width + 1) // 2, height)
    samples = np.stack([
        np.asarray(image.getchannel(c).convert("F").resize(size, Image.Resampling.LANCZOS))
        for c in "RGB"
    ], axis=-1)
    pattern = _jpeg(_pixel_pairs(samples, period, phase % 1, color, seed)[:, :width])
    if pixel == 1:
        return pattern
    return pattern.resize((w, h), Image.Resampling.NEAREST, box=(0, 0, w / pixel, h / pixel))


def _save(image, source, output):
    """Save to an unused filename to protect the source and earlier results."""
    if output is not None and output.suffix.lower() != ".png":
        raise ValueError("The output filename must end in .png.")
    number = 1
    while True:
        extra = "" if number == 1 else f"_{number}"
        path = output or source.with_name(f"{source.stem}_glitched{extra}.png")
        try:
            file = path.open("xb")
        except FileExistsError:
            if output is not None:
                raise ValueError(f"{path} already exists. Choose a different output file.") from None
            number += 1
            continue
        try:
            with file:
                image.save(file, "PNG")
        except BaseException:
            path.unlink(missing_ok=True)
            raise
        return path


def _select_images():
    from tkinter import Tk, filedialog

    window = Tk()
    window.withdraw()
    try:
        paths = filedialog.askopenfilenames(
            parent=window, title="Select photos to glitch",
            filetypes=[("Images", "*.jpg *.jpeg *.png *.webp *.bmp *.tif *.tiff"), ("All files", "*.*")],
        )
        return [Path(path) for path in paths]
    finally:
        window.destroy()


def main():
    parser = argparse.ArgumentParser(description=__doc__, epilog="Example: python zine_glitch.py photo.jpg")
    parser.add_argument("images", nargs="*", type=Path, help="Photos to process. Omit to open the file picker.")
    parser.add_argument("-o", "--output", type=Path, help="Output PNG filename for a single photo")
    parser.add_argument("--pixel", type=int, help="Dot size in pixels (default: automatic)")
    parser.add_argument("--period", type=float, default=5, help="Tonal band width (default: 5)")
    parser.add_argument("--phase", type=float, default=0, help="Band shift in cycles (default: 0)")
    parser.add_argument("--color", type=float, default=1, help="Channel separation from 0 to 10 (default: 1)")
    parser.add_argument("--seed", type=int, default=42, help="Random seed for a repeatable pattern (default: 42)")

    # Keep commands from the original Spanish release working.
    parser.add_argument("--salida", dest="output", type=Path, help=argparse.SUPPRESS)
    parser.add_argument("--periodo", dest="period", type=float, help=argparse.SUPPRESS)
    parser.add_argument("--fase", dest="phase", type=float, help=argparse.SUPPRESS)
    parser.add_argument("--semilla", dest="seed", type=int, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if not args.images:
        args.images = _select_images()
    if args.output and len(args.images) > 1:
        parser.error("Use --output with a single photo.")
    errors = 0
    for path in args.images:
        try:
            with Image.open(path) as original:
                result = glitch(original, pixel=args.pixel, period=args.period,
                                phase=args.phase, color=args.color, seed=args.seed)
            print(_save(result, path, args.output).resolve())
        except (OSError, ValueError, Image.DecompressionBombError) as exc:
            print(f"Error processing {path}: {exc}", file=sys.stderr)
            errors += 1
    return int(errors > 0)


if __name__ == "__main__":
    sys.exit(main())
