"""Assemble 1:1 center crops from the period-5 measurements."""
from pathlib import Path
import sys
from PIL import Image

folder = Path(sys.argv[1])
sheet = Image.new("RGB", (320, 560))
for row, name in enumerate(["bloom", "gradient", "alpha", "rotated", "landscape"]):
    for col, stage in enumerate(["python", "worker"]):
        with Image.open(folder / f"{name}-{stage}.png") as im:
            x = (im.width - 160) // 2
            y = (im.height - 112) // 2
            sheet.paste(im.crop((x, y, x + 160, y + 112)), (160 * col, 112 * row))
sheet.save("checks/crops.png")
