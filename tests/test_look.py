"""Render the head camera under the studio lights and assert that her lit stone does not clip.

Run from the repository root:

    uv run --no-project --with numpy python -I -m unittest discover -s tests -p test_look.py -v

The test renders with gman on PATH (GMAN=<path> overrides it) and fails when gman is missing, or
when the statue's shader is unbuilt: run `make shaders` first.
"""

import os
import re
import subprocess
import tempfile
import unittest

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SHADERS = os.path.join(ROOT, "build", "shaders")
GMAN = os.environ.get("GMAN", "gman")
RENDERER = "gmanraytracer"
LIT_FLOOR = 20
CLIP_VALUE = 255
CLIP_LIMIT = 0.01

HEAD_RIB = """Display "{image}" "file" "rgb"
Format 300 300 1
PixelSamples 2 2
Projection "perspective" "fov" [7]
Clipping 1 500
Translate -0.5 -18.3 46
WorldBegin
ReadArchive "{studio}"
AttributeBegin
Sides 2
ReadArchive "{statue}"
AttributeEnd
WorldEnd
"""


def read_pnm(path):
    with open(path, "rb") as f:
        data = f.read()
    match = re.match(rb"P6\s+(?:#[^\n]*\n\s*)*(\d+)\s+(\d+)\s+(\d+)\s", data)
    if match is None:
        raise ValueError(f"{path} is not a binary PNM")
    width, height, maxval = (int(g) for g in match.groups())
    if maxval != 255:
        raise ValueError(f"{path} has maxval {maxval}, not 255")
    pixels = np.frombuffer(data, dtype=np.uint8, offset=match.end())
    return pixels[: width * height * 3].reshape(height, width, 3)


def render_head(directory):
    image = os.path.join(directory, "head.pnm")
    rib = os.path.join(directory, "head.rib")
    with open(rib, "w") as f:
        f.write(
            HEAD_RIB.format(
                image=image,
                studio=os.path.join(ROOT, "lights", "studio.rib"),
                statue=os.path.join(ROOT, "assets", "venus", "lookdev", "statue.rib"),
            )
        )
    if not os.path.exists(os.path.join(SHADERS, "libmarbleworn.so")):
        raise AssertionError(f"no shader in {SHADERS}: run make shaders")
    env = dict(os.environ)
    for name in ("DYLD_LIBRARY_PATH", "LD_LIBRARY_PATH"):
        env[name] = os.pathsep.join(filter(None, [SHADERS, env.get(name)]))
    try:
        done = subprocess.run(
            [GMAN, "-r", RENDERER, rib], capture_output=True, text=True, cwd=directory, env=env
        )
    except FileNotFoundError as error:
        raise AssertionError(f"gman not found: {GMAN}: {error}") from error
    if done.returncode != 0 or not os.path.exists(image):
        raise AssertionError(f"gman failed ({done.returncode}): {done.stdout}{done.stderr}")
    return read_pnm(image)


class LookTest(unittest.TestCase):
    def test_lit_stone_does_not_clip(self):
        with tempfile.TemporaryDirectory() as directory:
            pixels = render_head(directory)
        peak = pixels.max(axis=2)
        lit = int((peak > LIT_FLOOR).sum())
        clipped = int((peak == CLIP_VALUE).sum())
        self.assertGreater(lit, 0, "the head render has no lit pixels")
        share = clipped / lit
        self.assertLessEqual(
            share,
            CLIP_LIMIT,
            f"{clipped} of {lit} lit pixels clip ({share:.2%}); limit {CLIP_LIMIT:.0%}",
        )


if __name__ == "__main__":
    unittest.main()
