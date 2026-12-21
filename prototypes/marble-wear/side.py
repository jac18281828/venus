"""side.py OUT.png x0 y0 x1 y1 scale A B ... : crop one box from each named image (out/NAME.pnm, or a path), scale, label, tile."""
import sys
from pathlib import Path
from PIL import Image, ImageDraw
x0, y0, x1, y1 = map(int, sys.argv[2:6]); k = float(sys.argv[6])
w, h = int((x1 - x0) * k), int((y1 - y0) * k)
names = sys.argv[7:]
s = Image.new("RGB", (len(names) * (w + 6) - 6, h + 20), (40, 40, 40))
for i, n in enumerate(names):
    f = Path(n) if "/" in n else Path(f"out/{n}.pnm")
    c = Image.open(f).convert("RGB").crop((x0, y0, x1, y1)).resize((w, h), Image.LANCZOS)
    s.paste(c, (i * (w + 6), 20)); ImageDraw.Draw(s).text((i * (w + 6) + 4, 4), f.stem, fill=(255, 255, 255))
s.save(sys.argv[1])
