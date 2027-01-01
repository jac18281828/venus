"""Check the lace overskirt and veil against the dress and statue they hang over.

Run from the repository root:

    uv run python -I -m unittest discover -s tests -p test_lace.py -v
"""

import glob
import os
import re
import sys
import tempfile
import unittest

import numpy as np
from scipy.spatial import cKDTree

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASSET = os.path.join(ROOT, "assets", "venus")
GEO = os.path.join(ASSET, "geo")
sys.path.insert(0, os.path.join(ROOT, "tools"))
import drape  # noqa: E402
import dress  # noqa: E402
import lace  # noqa: E402

COLUMNS = lace.COLUMNS + 1


def read(name):
    with open(os.path.join(GEO, name + ".rib")) as f:
        text = f.read()
    points = [np.array(p.split(), dtype=float).reshape(-1, COLUMNS, 3) for p in re.findall(r'"P" \[([^\]]*)\]', text)]
    charts = [np.array(p.split(), dtype=float).reshape(-1, COLUMNS, 2) for p in re.findall(r'"st" \[([^\]]*)\]', text)]
    return points, charts


class LaceTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.garments = {name: read(name) for name in ("overskirt", "veil", "veil_draped")}
        cls.statue, cls.normals = dress.read_mesh(os.path.join(GEO, "statue.rib"))[:2]
        cls.tree = cKDTree(cls.statue)

    def depth(self, points):
        """How far each point stands off the marble, negative inside it."""
        _, near = self.tree.query(points)
        return ((points - self.statue[near]) * self.normals[near]).sum(axis=1)

    def test_every_number_is_finite(self):
        for name, (points, charts) in self.garments.items():
            with self.subTest(name):
                self.assertTrue(all(np.isfinite(a).all() for a in points + charts))

    def test_meshes_join_and_close_around_her(self):
        for name, (points, _) in self.garments.items():
            with self.subTest(name):
                for a in points:
                    np.testing.assert_allclose(a[:, 0], a[:, -1], atol=1e-4)
                edge, field = points[-1], points[-2]
                np.testing.assert_allclose(edge[0], field[-1], atol=2e-4)

    def test_edging_repeats_whole_times(self):
        for name, (_, charts) in self.garments.items():
            with self.subTest(name):
                self.assertEqual(charts[-1][0, -1, 0] % lace.REPEAT, 0)

    def test_overskirt_hangs_outside_the_dress_and_above_its_hem(self):
        cloth = lace.read_dress(os.path.join(GEO, "dress.rib"))
        points = np.concatenate(self.garments["overskirt"][0])
        self.assertGreater(cKDTree(cloth.reshape(-1, 3)).query(points.reshape(-1, 3))[0].min(), 0.03)
        gap = points[-1, :-1, 1] - cloth[-1, :, 1]
        self.assertGreater(gap.min(), 0.3)

    def test_veil_clears_her_head_and_face(self):
        for name in ("veil", "veil_draped"):
            with self.subTest(name):
                points = np.concatenate(self.garments[name][0]).reshape(-1, 3)
                above = points[points[:, 1] > 17.3]
                self.assertGreater(self.depth(above).min(), 0.0)

    def test_draped_veil_keeps_its_shape_before_her_face(self):
        hung = lace.veil(self.statue, back=drape.BACK)[0][0][:, :-1]
        fallen = self.garments["veil_draped"][0][0][:, :-1]
        angles = np.linspace(0, 2 * np.pi, lace.COLUMNS, endpoint=False) + np.pi / 2
        face = np.abs(np.angle(np.exp(1j * (angles - drape.FACE)))) < drape.FACE_HELD
        np.testing.assert_allclose(fallen[:, face], hung[:, face], atol=1e-4)
        self.assertGreater(np.abs(fallen[:, ~face] - hung[:, ~face]).max(), 0.3)

    def test_a_new_cut_writes_the_same_bytes(self):
        with tempfile.TemporaryDirectory() as directory:
            out = [os.path.join(directory, name) for name in ("overskirt.rib", "veil.rib")]
            argv = ["lace.py", os.path.join(GEO, "statue.rib"), os.path.join(GEO, "dress.rib"), *out]
            self.assertEqual(lace.main(argv), 0)
            for path in out:
                with open(path, "rb") as new, open(os.path.join(GEO, os.path.basename(path)), "rb") as old:
                    self.assertEqual(new.read(), old.read())

    def test_every_outfit_reads_files_that_exist(self):
        outfits = glob.glob(os.path.join(ASSET, "outfits", "*.rib"))
        self.assertGreater(len(outfits), 1)
        for path in outfits:
            with open(path) as f:
                for garment in re.findall(r'^ReadArchive "([^"]*)"', f.read(), re.M):
                    with self.subTest(outfit=os.path.basename(path), garment=garment):
                        self.assertTrue(os.path.isfile(os.path.join(os.path.dirname(path), garment)))


if __name__ == "__main__":
    unittest.main()
