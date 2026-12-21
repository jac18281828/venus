"""Count the wear marks in a showmask render and split them into round and elongated.

    uv run --no-project --with numpy --with pillow --with scipy python -I marks.py IMAGE [CHANNEL]

IMAGE is a frame rendered with marbleworn's "float showmask" [1]. CHANNEL 0 counts dings (red), 1
counts slivers (green, the default). A mark under 6 px, or one whose axes differ by less than 2.5x,
counts as round: a pock rather than a sliver.
"""

import sys

import numpy as np
from PIL import Image
from scipy import ndimage

TINY = 6
ELONGATION = 2.5


def main():
    path = sys.argv[1]
    channel = int(sys.argv[2]) if len(sys.argv) > 2 else 1
    a = np.asarray(Image.open(path).convert("RGB")).astype(int)
    mask = (a[..., channel] > 60) & (a[..., 1 - channel] < 8) & (a[..., 2] < 8)
    labels, count = ndimage.label(mask)
    tiny = rounds = longs = 0
    for i, box in enumerate(ndimage.find_objects(labels), 1):
        ys, xs = np.nonzero(labels[box] == i)
        if len(xs) < TINY:
            tiny += 1
            continue
        ev = np.linalg.eigvalsh(np.cov(np.vstack([xs, ys])) + 1e-3 * np.eye(2))
        if np.sqrt(ev[1] / ev[0]) < ELONGATION:
            rounds += 1
        else:
            longs += 1
    print(f"{path}: {count} marks, {tiny + rounds} round ({tiny} under {TINY} px), {longs} elongated")


if __name__ == "__main__":
    main()
