"""Create the small evidence files from two completed benchmark runs."""
import json
from pathlib import Path
from statistics import median
import sys

from PIL import Image

desktop, mobile = map(Path, sys.argv[1:])
out = Path("checks")
reports = {}
for key, folder in (("desktop", desktop), ("emulated", mobile)):
    data = json.loads((folder / "results.json").read_text())
    warm = data["warm_runs"]
    assert data["assets"]["/zine-glitch/kernel.wasm"] == Path("spike/kernel.wasm").stat().st_size
    reports[key] = {
        "browser": data["browser"],
        "assets": data["assets"],
        "mean_case_mae": data["mean_case_mae"],
        "cases": [{k: v for k, v in row.items() if k in (
            "case", "size", "mae", "exact_pct", "opaque", "repeatable"
        )} for row in data["cases"]],
        "cold_ms": round(data["first_preview_ms"], 2),
        "init_ms": round(data["cases"][0]["timings"]["init_ms"], 2),
        "warm_median_ms": round(data["warm_preview_ms"], 2),
        "warm_preview_ms": [round(w["preview_ms"], 2) for w in warm],
        "warm_stage_medians": {
            k: round(median(w["timings"][k] for w in warm), 2)
            for k in warm[0]["timings"]
        },
        "peak_wasm_bytes": max(w["timings"]["wasm_bytes"] for w in data["cases"]),
        "export": data["export"],
    }
    for k,v in reports[key].items():
        if k != "cases":
            print(key, k, v)
(out / "results.json").write_text(json.dumps(reports, indent=2) + "\n")

crops = Image.new("RGB", (320, 5*96))
for row, name in enumerate(("bloom", "gradient", "alpha", "rotated", "landscape")):
    for col, suffix in enumerate(("python", "worker")):
        with Image.open(desktop / f"{name}-{suffix}.png") as im:
            x, y = (im.width - 160)//2, (im.height - 96)//2
            crops.paste(im.crop((x,y,x+160,y+96)), (col*160,row*96))
crops.save(out / "crops.png")
