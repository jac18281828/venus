"""shape.py NAME [CH]: split the marks in out/NAME.pnm (a showmask render) into round and elongated by their inertia ratio."""
import sys
import numpy as np
from PIL import Image
from scipy import ndimage
a = np.asarray(Image.open(f"out/{sys.argv[1]}.pnm").convert("RGB")).astype(int)
ch = int(sys.argv[2]) if len(sys.argv) > 2 else 1
m = (a[..., ch] > 60) & (a[..., 1 - ch] < 8) & (a[..., 2] < 8)
lab, n = ndimage.label(m)
rounds, longs = 0, 0
for i, s in enumerate(ndimage.find_objects(lab), 1):
    yy, xx = np.nonzero(lab[s] == i)
    if len(xx) < 6:
        tiny = globals().get("tiny", 0) + 1; globals()["tiny"] = tiny
        rounds += 1
        continue
    ev = np.linalg.eigvalsh(np.cov(np.vstack([xx, yy])) + 1e-3 * np.eye(2))
    if np.sqrt(ev[1] / ev[0]) < 2.5:
        rounds += 1
    else:
        longs += 1
print(f"{sys.argv[1]}: {n} marks, {rounds} round ({globals().get('tiny', 0)} under 6 px), {longs} elongated")
