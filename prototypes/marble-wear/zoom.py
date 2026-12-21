"""zoom.py OUT.png x0 y0 x1 y1 scale name... : crop the same box from each out/*.pnm, scale it, label, tile."""
import sys
from pathlib import Path
from PIL import Image, ImageDraw
d = Path(__file__).parent / "out"
x0, y0, x1, y1 = map(int, sys.argv[2:6]); k = float(sys.argv[6]); names = sys.argv[7:]
w, h = int((x1 - x0) * k), int((y1 - y0) * k)
s = Image.new("RGB", (len(names) * (w + 6) - 6, h + 22), (40, 40, 40))
for i, n in enumerate(names):
    c = Image.open(d / f"{n}.pnm").convert("RGB").crop((x0, y0, x1, y1)).resize((w, h), Image.LANCZOS)
    s.paste(c, (i * (w + 6), 22)); ImageDraw.Draw(s).text((i * (w + 6) + 4, 4), n, fill=(255, 255, 255))
s.save(sys.argv[1])
