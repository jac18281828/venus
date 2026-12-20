"""Pins the look of the marblescar shader's scars by rendering two frames of the statue with gman.

Needs the built shader in build/cmake (make shader) and gman, from GMAN or PATH; it fails when
either is missing. Run with
uv run --no-project --with numpy --with pyfqmr==0.5.0 python -I -m unittest discover -s tests -p test_scars.py -v
"""

import os
import shutil
import subprocess
import tempfile
import unittest

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SHADER_DIR = os.path.join(ROOT, "build", "cmake")
STATUE_COLOR = "0.95 0.95 0.94"
PLINTH_COLOR = "0.42 0.40 0.38"
LOOK = '"Ka" [0.55] "Kd" [0.80] "Ks" [0.15] "roughness" [0.22]'
DENSITY = 2.5
FRAME_SIZE = 500
FRAMES = {"neck": (8, "-0.3 -18.6 46"), "arms": (9, "0 -14.8 46")}
MARK_STEP = 8
MARK_MIN_PIXELS = 4
ARMS_MIN_BRIGHT = 150
MIN_MARKS = 40
MIN_MEDIAN_ELONGATION = 2.2

FRAME_RIB = """Display "{out}" "file" "rgba"
Option "raytracer" "integer lightsamples" [16]
Quantize "rgba" 255 0 255 0.5
Format {size} {size} 1
PixelSamples 2 2
PixelFilter "box" 1 1
Projection "perspective" "fov" [{fov}]
Clipping 1 500
Translate {translate}
WorldBegin
ReadArchive "{root}/lights/lark.rib"
ReadArchive "{root}/assets/venus/backdrop.rib"
AttributeBegin
Rotate 25 0 1 0
Sides 2
AttributeBegin
Color [{plinth_color}]
Surface "plastic" "Ka" [0.5] "Kd" [0.8] "Ks" [0.1]
ReadArchive "{root}/assets/venus/plinth.rib"
AttributeEnd
AttributeBegin
Translate 0 1.5 0
Color [{statue_color}]
{surface}
ReadArchive "{root}/assets/venus/geo/statue.rib"
AttributeEnd
AttributeEnd
WorldEnd
"""


def find_gman():
    gman = shutil.which(os.environ.get("GMAN", "gman"))
    if gman is None:
        raise AssertionError("gman not found: put it on PATH or set GMAN")
    return gman


def read_pnm(path):
    with open(path, "rb") as handle:
        data = handle.read()
    fields, at = [], 0
    while len(fields) < 4:
        while data[at : at + 1].isspace():
            at += 1
        if data[at : at + 1] == b"#":
            while data[at : at + 1] != b"\n":
                at += 1
            continue
        end = at
        while not data[end : end + 1].isspace():
            end += 1
        fields.append(data[at:end])
        at = end
    magic, width, height, top = fields[0], int(fields[1]), int(fields[2]), int(fields[3])
    if magic != b"P6" or top != 255:
        raise AssertionError(f"{path} is not an 8-bit binary PPM: {fields}")
    pixels = np.frombuffer(data, dtype=np.uint8, offset=at + 1)
    return pixels.reshape(height, width, 3).astype(np.int16)


def render(gman, directory, frame, surface):
    fov, translate = FRAMES[frame]
    stem = os.path.join(directory, f"{frame}_{len(os.listdir(directory))}")
    with open(stem + ".rib", "w") as handle:
        handle.write(
            FRAME_RIB.format(
                out=stem + ".pnm",
                size=FRAME_SIZE,
                fov=fov,
                translate=translate,
                root=ROOT,
                plinth_color=PLINTH_COLOR,
                statue_color=STATUE_COLOR,
                surface=surface,
            )
        )
    env = dict(os.environ, DYLD_LIBRARY_PATH=SHADER_DIR, LD_LIBRARY_PATH=SHADER_DIR)
    done = subprocess.run([gman, "-r", "gmanraytracer", stem + ".rib"], env=env, capture_output=True, text=True)
    if done.returncode != 0:
        raise AssertionError(f"gman failed on {frame}: {done.stderr}{done.stdout}")
    return read_pnm(stem + ".pnm")


def marks(difference):
    bright = (difference >= MARK_STEP).any(axis=2)
    height, width = bright.shape
    seen = np.zeros_like(bright)
    found = []
    for y in range(height):
        for x in range(width):
            if not bright[y, x] or seen[y, x]:
                continue
            seen[y, x] = True
            stack, pixels = [(y, x)], []
            while stack:
                cy, cx = stack.pop()
                pixels.append((cy, cx))
                for ny in range(cy - 1, cy + 2):
                    for nx in range(cx - 1, cx + 2):
                        if 0 <= ny < height and 0 <= nx < width and bright[ny, nx] and not seen[ny, nx]:
                            seen[ny, nx] = True
                            stack.append((ny, nx))
            if len(pixels) >= MARK_MIN_PIXELS:
                found.append(np.array(pixels, dtype=float))
    return found


def elongation(pixels):
    covariance = np.cov(pixels.T) + np.eye(2) / 12.0
    small, large = np.linalg.eigvalsh(covariance)
    return float(np.sqrt(large / small))


class ScarsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        shader = os.path.join(SHADER_DIR, "libmarblescar.so")
        if not os.path.isfile(shader):
            raise AssertionError(f"{shader} is missing: run make shader")
        gman = find_gman()
        cls.directory = tempfile.mkdtemp(prefix="scars")
        cls.addClassCleanup(shutil.rmtree, cls.directory, True)
        plastic = f'Surface "plastic" {LOOK}'
        marble = 'Surface "marblescar" ' + LOOK + ' "float density" [{}]'
        cls.plain, cls.zero, cls.scarred = {}, {}, {}
        for frame in FRAMES:
            cls.plain[frame] = render(gman, cls.directory, frame, plastic)
            cls.zero[frame] = render(gman, cls.directory, frame, marble.format(0))
            cls.scarred[frame] = render(gman, cls.directory, frame, marble.format(DENSITY))

    def difference(self, frame):
        return self.scarred[frame] - self.zero[frame]

    def test_density_zero_is_plastic(self):
        for frame in FRAMES:
            self.assertTrue(np.array_equal(self.zero[frame], self.plain[frame]), f"{frame} differs from plastic")

    def test_scars_never_darken(self):
        for frame in FRAMES:
            darkest = int(self.difference(frame).min())
            self.assertGreaterEqual(darkest, 0, f"{frame}: a channel is {-darkest} darker than the polish")

    def test_arms_brighten(self):
        bright = int((self.difference("arms") >= MARK_STEP).any(axis=2).sum())
        self.assertGreaterEqual(bright, ARMS_MIN_BRIGHT, f"arms: {bright} pixels brighter by {MARK_STEP}")

    def found_marks(self):
        return [mark for frame in FRAMES for mark in marks(self.difference(frame))]

    def test_marks_are_many(self):
        found = self.found_marks()
        self.assertGreaterEqual(len(found), MIN_MARKS, f"{len(found)} marks")

    def test_marks_are_needles(self):
        found = self.found_marks()
        median = float(np.median([elongation(mark) for mark in found])) if found else 0.0
        self.assertGreaterEqual(median, MIN_MEDIAN_ELONGATION, f"median elongation {median:.2f}")


if __name__ == "__main__":
    unittest.main()
