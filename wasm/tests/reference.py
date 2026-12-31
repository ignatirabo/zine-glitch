"""Generate deterministic stage checks with the original Python dependencies."""
from pathlib import Path
import sys

import numpy as np
from PIL import Image

root = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(root))
import zine_glitch as z

out = root / "wasm/target/checks"
out.mkdir(parents=True, exist_ok=True)
for w, h in [(1, 1), (16, 16), (513, 255)]:
    p = out / str(w)
    p.mkdir(exist_ok=True)
    rng = np.random.default_rng(77)
    rgb = rng.integers(0, 256, (h, w, 3), np.uint8)
    data = np.array(Image.fromarray(rgb).convert("YCbCr"))
    rgb.tofile(p / "rgb")
    data.tofile(p / "ycc")
    for c in (1, 2):
        a = np.pad(data[:, :, c], ((0, -h % 16), (0, -w % 16)), mode="edge")
        b = a.reshape(a.shape[0]//16, 16, -1, 16).swapaxes(1, 2)
        lo = z._DOWNSAMPLE @ b @ z._DOWNSAMPLE.T
        x = lo.swapaxes(1, 2).reshape(a.shape[0]//2, -1).round().clip(0, 255)
        data[:, :, c] = x.repeat(2, 0).repeat(2, 1)[:h, :w]
    data.tofile(p / "reduced")
    np.asarray(z._jpeg(rgb)).tofile(p / "jpeg")
    image = Image.fromarray(rgb)
    np.asarray(image.convert("RGBA")).tofile(p / "rgba")
    size = ((w+1)//2, h)
    samples = np.stack([np.asarray(image.getchannel(c).convert("F").resize(
        size, Image.Resampling.LANCZOS)) for c in "RGB"], axis=-1)
    samples.tofile(p / "samples")
    z._variation(h, size[0], 42).tofile(p / "variation")
    z._pixel_pairs(samples, 5., .0, 1., 42)[:, :w].tofile(p / "pairs")
    np.asarray(z.glitch(image, pixel=1).convert("RGBA")).tofile(p / "result")
