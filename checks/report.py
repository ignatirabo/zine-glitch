"""Create the committed 1:1 period-five contact sheet and compact timing CSV."""
import csv
import json
import sys
from pathlib import Path

from PIL import Image, ImageDraw


def report(desktop, mobile):
    results = Path("checks/results")
    results.mkdir(exist_ok=True)
    sheet = Image.new("RGB", (512, 26 + 5 * 106), "#fffcf2")
    draw = ImageDraw.Draw(sheet)
    draw.text((92, 6), "Python", fill="black")
    draw.text((304, 6), "TypeScript", fill="black")
    for row, name in enumerate(["bloom", "gradient", "alpha", "rotated", "landscape"]):
        y = 26 + row * 106
        draw.text((10, y + 42), name, fill="black")
        for x, tag in [(92, "python"), (304, "worker")]:
            with Image.open(desktop / f"{name}-{tag}.png") as image:
                left = 0 if name == "alpha" else image.width // 2 - 100
                top = image.height // 2 - 50
                sheet.paste(image.crop((left, top, left + 200, top + 100)), (x, y))
    sheet.save(results / "crops.png")
    with (results / "cases.csv").open("w", newline="", encoding="utf8") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(["mode", "case", "width", "height", "mae", "exact_pixels_pct",
                         "opaque", "repeated_identically", "preview_ms"])
        for mode, path in [("desktop", desktop), ("emulated", mobile)]:
            data = json.loads((path / "results.json").read_text())
            assert len(data["cases"]) == 20
            for row in data["cases"]:
                assert row["opaque"] and row.get("repeatable", True)
                writer.writerow([mode, row["case"], *row["size"], row["mae"], row["exact_pct"],
                                 row["opaque"], row.get("repeatable", ""), round(row["preview_ms"], 2)])
            print(mode, data["mean_case_mae"], data["first_preview_ms"], data["warm_preview_ms"],
                  data["export"], data["worker_bytes"])
            print("Warm preview samples", [round(s["preview_ms"], 1) for s in data["warm_runs"]])


if __name__ == "__main__":
    report(*map(Path, sys.argv[1:]))
