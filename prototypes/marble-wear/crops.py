"""Crop one box from several renders, scale it and tile the crops side by side, each labelled.

    uv run --no-project --with pillow python -I crops.py OUT.png X0 Y0 X1 Y1 SCALE IMAGE...

Use it to compare a look across versions: the same box from renders/head/head_v001.png and
renders/head/head_v002.png, scaled 4x, shows what a parameter change did to her cheek.
"""

import sys
from pathlib import Path

from PIL import Image, ImageDraw

GAP = 6
LABEL = 20


def main():
    out = sys.argv[1]
    x0, y0, x1, y1 = map(int, sys.argv[2:6])
    scale = float(sys.argv[6])
    paths = [Path(p) for p in sys.argv[7:]]
    w, h = int((x1 - x0) * scale), int((y1 - y0) * scale)
    sheet = Image.new("RGB", (len(paths) * (w + GAP) - GAP, h + LABEL), (40, 40, 40))
    draw = ImageDraw.Draw(sheet)
    for i, path in enumerate(paths):
        crop = Image.open(path).convert("RGB").crop((x0, y0, x1, y1)).resize((w, h), Image.LANCZOS)
        sheet.paste(crop, (i * (w + GAP), LABEL))
        draw.text((i * (w + GAP) + 4, 4), path.stem, fill=(255, 255, 255))
    sheet.save(out)


if __name__ == "__main__":
    main()
