"""count.py NAME [CH]: count and list the marks in out/NAME.pnm, a showmask render; CH 0 dings, 1 slivers."""
import sys
import numpy as np
from PIL import Image
from scipy import ndimage
a = np.asarray(Image.open(f"out/{sys.argv[1]}.pnm").convert("RGB")).astype(int)
ch = int(sys.argv[2]) if len(sys.argv) > 2 else 0
m = (a[..., ch] > 60) & (a[..., 1 - ch] < 8) & (a[..., 2] < 8)
lab, n = ndimage.label(m)
print("dings", n)
for s in ndimage.find_objects(lab):
    print(f"  x{s[1].start} y{s[0].start} w{s[1].stop - s[1].start} h{s[0].stop - s[0].start}")
