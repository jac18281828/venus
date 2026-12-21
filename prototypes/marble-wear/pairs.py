"""pairs.py OUT.png BEFORE AFTER x,y... : crop a 96 px box centred on each x,y from both renders, scale 4x, tile before over after."""
import sys
from PIL import Image, ImageDraw
out, a, b = sys.argv[1:4]
pts = [tuple(map(int, s.split(","))) for s in sys.argv[4:]]
h, k = 48, 4
ims = [Image.open(f"out/{n}.pnm").convert("RGB") for n in (a, b)]
w = 2 * h * k
s = Image.new("RGB", (len(pts) * (w + 6) - 6, 2 * w + 6), (40, 40, 40))
for i, (x, y) in enumerate(pts):
    for r, im in enumerate(ims):
        c = im.crop((x - h, y - h, x + h, y + h)).resize((w, w), Image.NEAREST)
        s.paste(c, (i * (w + 6), r * (w + 6)))
s.save(out)
