"""Compare worker intermediates with Python for the four smaller inputs."""
import json
import math
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image, ImageOps

from bench import CASES, fixtures
from zine_glitch import _DOWNSAMPLE, _jpeg, _pixel_pairs, _variation


def check(work, photo, settings):
    rgba = ImageOps.exif_transpose(photo).convert("RGBA")
    width, height = rgba.size
    pixel = settings["pixel"] or max(1, round(max(width, height) / 540))
    w, h = math.ceil(width / pixel), math.ceil(height / pixel)
    half = (w + 1) // 2
    (work / "input").write_bytes(rgba.tobytes())
    job = dict(width=width, height=height, w=w, h=h, settings=settings)
    subprocess.run(["node", "checks/stages.mjs", str(work), json.dumps(job)], check=True)
    diff = {}

    def compare(key, expected):
        actual = np.fromfile(work / key, dtype=expected.dtype).reshape(expected.shape)
        count = int((expected != actual).sum())
        if count:
            diff[key] = count
            if key == "resize":
                print(f"max resize delta {np.max(np.abs(expected - actual)):.8f}", end=" ")

    normals = np.random.default_rng(settings["seed"]).standard_normal(200000, dtype=np.float32)
    compare("normal", normals)
    white = Image.alpha_composite(Image.new("RGBA", rgba.size, "white"), rgba)
    compare("white", np.asarray(white))
    samples = np.stack([np.asarray(white.getchannel(c).convert("F").resize(
        (half, h), Image.Resampling.LANCZOS)) for c in "RGB"], axis=-1)
    compare("resize", samples)
    compare("noise", _variation(h, half, settings["seed"]))
    pairs = _pixel_pairs(samples, **{k: v for k, v in settings.items() if k != "pixel"})[:, :w]
    compare("pairs", pairs)
    ycc = np.asarray(Image.fromarray(pairs).convert("YCbCr"))
    for c, key in enumerate(("y", "cb", "cr")):
        channel = ycc[:, :, c]
        compare(key, channel)
        if c:
            padded = np.pad(channel, ((0, -h % 16), (0, -w % 16)), mode="edge")
            ph, pw = padded.shape
            blocks = padded.reshape(ph // 16, 16, pw // 16, 16).swapaxes(1, 2)
            reduced = _DOWNSAMPLE @ blocks @ _DOWNSAMPLE.T
            flat = reduced.swapaxes(1, 2).reshape(ph // 2, pw // 2)
            compare(key + "2", flat[:(h + 1) // 2, :half].round().clip(0, 255).astype("uint8"))
    with Image.open(work / "jpeg") as jpg:
        compare_jpeg = np.asarray(jpg.convert("RGB"))
    count = int((np.asarray(_jpeg(pairs)) != compare_jpeg).sum())
    if count:
        diff["jpeg"] = count
    print(diff or "exact")
    assert not {"normal", "white"}.intersection(diff)
    assert np.abs(np.asarray(_jpeg(pairs), dtype=np.int16) - compare_jpeg).mean() < .1


if __name__ == "__main__":
    with TemporaryDirectory() as folder:
        for name, source in fixtures(None, None):
            if name == "landscape":
                break
            for key, settings in CASES.items():
                print(name, key, end=" ")
                check(Path(folder), source, settings)
