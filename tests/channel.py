"""Compare identical channel bytes through NumPy and the compiled Blood module."""
import json
from pathlib import Path
import subprocess
import sys
import time

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from zine_glitch import _DOWNSAMPLE


def reference(data):
    h, w = data.shape
    padded = np.pad(data, ((0, -h % 16), (0, -w % 16)), mode="edge")
    H, W = padded.shape
    blocks = padded.reshape(H // 16, 16, W // 16, 16).swapaxes(1, 2)
    low = _DOWNSAMPLE @ blocks @ _DOWNSAMPLE.T
    out = low.swapaxes(1, 2).reshape(H // 2, W // 2)
    return out.round().clip(0, 255).astype(np.uint8).repeat(2, 0).repeat(2, 1)[:h, :w]


for w, h in [(1, 1), (16, 16), (17, 31), (540, 339), (1024, 1024)]:
    data = np.random.default_rng(42).integers(256, size=(h, w), dtype=np.uint8)
    timings = []
    for _ in range(11):
        start = time.perf_counter_ns()
        expected = reference(data)
        timings.append((time.perf_counter_ns() - start) / 1e6)
    proc = subprocess.run(["node", "tests/channel.mjs", str(w), str(h)],
                          input=data.tobytes() + _DOWNSAMPLE.tobytes(),
                          capture_output=True)
    if proc.returncode:
        raise RuntimeError(proc.stderr.decode())
    delta = np.abs(expected.astype(int) - np.frombuffer(proc.stdout, np.uint8).reshape(h, w))
    assert delta.max() <= 1
    print(w, h, "different", np.count_nonzero(delta), "max", delta.max(),
          "Python ms", round(np.median(timings[1:]), 4), "Blood ms", json.loads(proc.stderr))
