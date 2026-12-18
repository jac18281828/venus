import importlib.util
import io
import os
import tempfile
import unittest
from contextlib import redirect_stderr

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
spec = importlib.util.spec_from_file_location("stl2rib", os.path.join(ROOT, "tools", "stl2rib.py"))
stl2rib = importlib.util.module_from_spec(spec)
spec.loader.exec_module(stl2rib)
STATUE = os.path.join(ROOT, "assets", "venus", "geo", "statue.rib")


def read_statue():
    arrays = {}
    with open(STATUE) as f:
        for line in f:
            for name in ('"P"', '"N"', '"st"'):
                if line.startswith(name + " ["):
                    body = line.split("[", 1)[1].rsplit("]", 1)[0]
                    arrays[name.strip('"')] = np.array(body.split(), dtype=float)
            if line.startswith("PointsPolygons"):
                counts, indices = line.split("] [")
                arrays["counts"] = np.array(counts.split("[")[1].split(), dtype=int)
                arrays["indices"] = np.array(indices.rsplit("]", 1)[0].split(), dtype=int)
    return arrays


class StatueTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.geo = read_statue()

    def test_every_polygon_is_a_triangle(self):
        self.assertTrue((self.geo["counts"] == 3).all())
        self.assertEqual(len(self.geo["indices"]), 3 * len(self.geo["counts"]))

    def test_attributes_agree_on_vertex_count(self):
        count = len(self.geo["P"]) // 3
        self.assertEqual(count, len(self.geo["N"]) // 3)
        self.assertEqual(count, len(self.geo["st"]) // 2)
        self.assertEqual(self.geo["indices"].max() + 1, count)

    def test_normals_are_finite_and_unit_length(self):
        normals = self.geo["N"].reshape(-1, 3)
        self.assertTrue(np.isfinite(normals).all())
        self.assertLess(np.abs(np.linalg.norm(normals, axis=1) - 1).max(), 1e-3)

    def test_statue_stands_on_y_zero_and_is_twenty_tall(self):
        heights = self.geo["P"].reshape(-1, 3)[:, 1]
        self.assertAlmostEqual(heights.min(), 0.0, places=1)
        self.assertAlmostEqual(heights.max(), 20.0, places=1)

    def test_no_triangle_is_degenerate(self):
        faces = self.geo["indices"].reshape(-1, 3)
        self.assertTrue((faces[:, 0] != faces[:, 1]).all())
        self.assertTrue((faces[:, 1] != faces[:, 2]).all())
        self.assertTrue((faces[:, 0] != faces[:, 2]).all())

    def test_no_triangle_faces_against_its_normals(self):
        faces = self.geo["indices"].reshape(-1, 3)
        points = self.geo["P"].reshape(-1, 3)[faces]
        normals = self.geo["N"].reshape(-1, 3)[faces].sum(axis=1)
        facet = np.cross(points[:, 1] - points[:, 0], points[:, 2] - points[:, 0])
        against = np.einsum("ij,ij->i", facet, normals) < 0
        self.assertLess(np.linalg.norm(facet[against], axis=1).max(initial=0) / 2, 1e-3)


class DressTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        spec = importlib.util.spec_from_file_location("dress", os.path.join(ROOT, "tools", "dress.py"))
        cls.dress = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.dress)
        cls.geo = {}
        with open(os.path.join(ROOT, "assets", "venus", "geo", "dress.rib")) as f:
            for line in f:
                for name in ('"P"', '"N"'):
                    if line.startswith(name + " ["):
                        body = line.split("[", 1)[1].rsplit("]", 1)[0]
                        cls.geo[name.strip('"')] = np.array(body.split(), dtype=float).reshape(-1, 3)
        cls.fit_to_statue()

    def test_normals_are_finite_and_unit_length(self):
        normals = self.geo["N"]
        self.assertEqual(len(normals), len(self.geo["P"]))
        self.assertTrue(np.isfinite(normals).all())
        self.assertLess(np.abs(np.linalg.norm(normals, axis=1) - 1).max(), 1e-3)

    def test_dress_spans_the_bodice_to_a_hem_below_the_hips(self):
        heights = self.geo["P"][:, 1]
        self.assertGreater(heights.max(), self.dress.TOP - 0.1)
        self.assertLess(heights.min(), self.dress.HIP - 1.0)

    def test_dress_is_cut_to_the_committed_statue(self):
        d = self.dress
        verts, faces = d.grid_mesh(d.dress(*d.read_mesh(STATUE)), True)
        normals = d.vertex_normals(verts, faces)
        self.assertEqual(verts.shape, self.geo["P"].shape)
        self.assertLess(np.abs(verts - self.geo["P"]).max(), 1e-4)
        self.assertLess(np.abs(normals - self.geo["N"]).max(), 2e-4)

    def test_thinned_points_keep_one_vertex_per_cell(self):
        rng = np.random.default_rng(5)
        sparse = rng.uniform(0, 1, size=(200, 3))
        dense = rng.uniform(1, 2, size=(20000, 3))
        thin = self.dress.thinned(np.concatenate([sparse, dense]))
        cells = np.unique(np.floor(thin / self.dress.SKIN_CELL).astype(int), axis=0)
        self.assertEqual(len(cells), len(thin))
        self.assertLess(len(thin), 0.2 * 20200)

    def test_main_without_arguments_prints_usage_and_exits_two(self):
        stderr = io.StringIO()
        with redirect_stderr(stderr):
            self.assertEqual(self.dress.main(["dress.py"]), 2)
        self.assertIn("usage:", stderr.getvalue())

    @classmethod
    def fit_to_statue(cls):
        d = cls.dress
        points, normals, faces = d.read_mesh(STATUE)
        ys = np.arange(d.HIP, d.TOP + 0.01, 0.2)
        centres, _ = d.build_profiles(points, ys)
        label = d.label_skin(points, normals, faces, ys, centres)
        around, down = d.dress.__defaults__
        grid = cls.geo["P"].reshape(down + 1, around, 3)
        rows = grid[: down // 2]
        hub = np.array([[d.lookup(ys, centres, y) for y in row] for row in rows[:, :, 1]])
        dress_r = np.hypot(*(rows[:, :, [0, 2]] - hub).transpose(2, 0, 1))
        band = (points[:, 1] >= d.WAIST) & (points[:, 1] <= rows[0, :, 1].max())
        skin = points[band]
        offset = skin[:, [0, 2]] - np.array([d.lookup(ys, centres, y) for y in skin[:, 1]])
        angle = np.mod(np.arctan2(offset[:, 0], offset[:, 1]), 2 * np.pi)
        column = angle / (2 * np.pi) * around
        left = column.astype(int) % around
        w = column - np.floor(column)
        reach, top = np.zeros(len(skin)), np.zeros(len(skin))
        for j in range(around):
            for side, weight in ((left == j, 1 - w), ((left + 1) % around == j, w)):
                r = np.interp(skin[side, 1], rows[::-1, j, 1], dress_r[::-1, j])
                reach[side] += weight[side] * r
                top[side] += weight[side] * rows[0, j, 1]
        cls.skin, cls.angle, cls.kind = skin, angle, label[band]
        cls.arm_skin = points[label == d.ARM]
        cls.under = skin[:, 1] <= top
        cls.proud = np.hypot(offset[:, 0], offset[:, 1]) - reach

    def test_skirt_has_no_sharp_crease_from_the_knees_to_the_waist(self):
        grid = self.geo["P"].reshape(121, 240, 3)
        turn = np.linalg.norm(grid[2:] - 2 * grid[1:-1] + grid[:-2], axis=2)
        step = np.linalg.norm(grid[2:] - grid[:-2], axis=2) / 2
        bend = turn / np.maximum(step, 1e-9) ** 2
        heights = grid[1:-1, :, 1]
        self.assertLess(bend[(heights > 9) & (heights < 14)].max(), 4.0)

    def test_skirt_follows_the_hips_not_the_forearms(self):
        d = self.dress
        geo = read_statue()
        statue = geo["P"].reshape(-1, 3)
        faces = geo["indices"].reshape(-1, 3)
        normals = geo["N"].reshape(-1, 3)
        ys = np.arange(d.HIP, d.TOP + 0.01, 0.2)
        centres, _ = d.build_profiles(statue, ys)
        skin = d.thinned(statue[d.label_skin(statue, normals, faces, ys, centres) != d.ARM])
        grid = self.geo["P"].reshape(121, 240, 3)
        for y in np.arange(12.0, 13.7, 0.2):
            centre = d.lookup(ys, centres, y)
            _, body = d.slice_profile(skin, y, centre)
            cloth = grid[np.argmin(np.abs(grid[:, :, 1] - y), axis=0), np.arange(240)]
            offset = cloth[:, [0, 2]] - centre
            phi = np.mod(np.arctan2(offset[:, 0], offset[:, 1]), 2 * np.pi)
            gap = np.hypot(offset[:, 0], offset[:, 1]) - body[(phi / (2 * np.pi) * d.BINS).astype(int) % d.BINS]
            with self.subTest(y=round(float(y), 1)):
                self.assertLess(gap.max(), 1.0)

    def test_nothing_below_the_hip_passes_through_the_skirt(self):
        d = self.dress
        statue = read_statue()["P"].reshape(-1, 3)
        ys = np.arange(d.HIP, d.TOP + 0.01, 0.2)
        centres, _ = d.build_profiles(statue, ys)
        grid = self.geo["P"].reshape(121, 240, 3)
        self.assertEqual(d.poking(statue, ys, centres, grid), [])

    def in_arm_seam(self, mask):
        seam = np.zeros(len(mask), bool)
        for k in np.nonzero(mask)[0]:
            seam[k] = np.linalg.norm(self.arm_skin - self.skin[k], axis=1).min() < 0.15
        return seam

    def test_bodice_covers_the_torso_and_leaves_the_arms_outside(self):
        d = self.dress
        torso = self.under & (self.kind == d.TORSO)
        self.assertGreater(torso.sum(), 3000)
        out = torso & (self.proud > 0.005)
        self.assertLess(out.sum(), 0.02 * torso.sum())
        self.assertTrue(self.in_arm_seam(out)[out].all())
        arms = self.under & (self.kind == d.ARM) & (self.skin[:, 1] > 15.2)
        self.assertGreater(arms.sum(), 250)
        self.assertLess((self.proud[arms] < 0).mean(), 0.35)

    def test_bodice_wraps_both_flanks_up_to_the_armpits(self):
        d = self.dress
        torso = self.under & (self.kind == d.TORSO)
        torso &= ~self.in_arm_seam(torso & (self.proud > 0.005))
        for side, facing in (("right", 1.5 * np.pi), ("left", 0.5 * np.pi)):
            flank = torso & (np.abs(self.angle - facing) < np.pi / 6)
            for low in np.arange(14.0, 16.4, 0.2):
                rows = flank & (self.skin[:, 1] >= low) & (self.skin[:, 1] < low + 0.2)
                with self.subTest(side=side, y=round(float(low), 1)):
                    self.assertGreater(rows.sum(), 2)
                    self.assertLess(self.proud[rows].max(), 0.005)


class ImportTest(unittest.TestCase):
    def grid(self, n):
        xs, ys = np.meshgrid(np.arange(n + 1.0), np.arange(n + 1.0))
        points = np.stack([xs.ravel(), ys.ravel(), np.zeros(xs.size)], axis=1)
        faces = []
        for j in range(n):
            for i in range(n):
                a = j * (n + 1) + i
                faces += [[a, a + 1, a + n + 2], [a, a + n + 2, a + n + 1]]
        return points, np.array(faces)

    def test_weld_merges_duplicated_corners(self):
        points, faces = self.grid(4)
        corners = points[faces].reshape(-1, 3)
        welded, indices = stl2rib.weld(corners)
        self.assertEqual(len(welded), len(points))
        self.assertEqual(indices.shape, faces.shape)

    def test_cluster_drops_degenerate_triangles_and_reduces_count(self):
        points, faces = self.grid(16)
        normals = np.tile([0.0, 0.0, 1.0], (len(points), 1))
        merged, averaged, kept = stl2rib.cluster(points, normals, faces, 0.01, cell=4.0)
        self.assertLess(len(kept), len(faces))
        self.assertTrue((kept[:, 0] != kept[:, 1]).all())
        self.assertLess(np.abs(np.linalg.norm(averaged, axis=1) - 1).max(), 1e-9)

    def test_surfaces_facing_apart_never_weld(self):
        points, faces = self.grid(16)
        back = points + [0.0, 0.0, 0.001]
        both = np.concatenate([points, back])
        normals = np.concatenate([np.tile([0.0, 0.0, -1.0], (len(points), 1)), np.tile([0.0, 0.0, 1.0], (len(back), 1))])
        sheets = np.concatenate([faces[:, [0, 2, 1]], faces + len(points)])
        merged, averaged, kept = stl2rib.cluster(both, normals, sheets, 0.01, cell=4.0)
        self.assertEqual(set(np.round(averaged[:, 2]).astype(int)), {-1, 1})
        front = averaged[:, 2] < 0
        self.assertLess(merged[front, 2].max(), merged[~front, 2].min())

    def test_a_few_normals_facing_against_the_rest_never_weld(self):
        rng = np.random.default_rng(7)
        points = rng.uniform(0, 0.01, size=(100, 3))
        normals = np.tile([0.0, 0.0, 1.0], (100, 1))
        normals[:9] = [0.0, 0.0, -1.0]
        faces = np.array([[0, 1, 2]])
        merged, averaged, _ = stl2rib.cluster(points, normals, faces, 1.0, cell=4.0)
        self.assertEqual(set(np.round(averaged[:, 2]).astype(int)), {-1, 1})

    def test_cluster_drops_a_triangle_folded_against_its_normals(self):
        points = np.array([[0.0, 0, 0], [1, 0, 0], [0, 1, 0], [1, 1, 0]])
        normals = np.tile([0.0, 0.0, 1.0], (4, 1))
        faces = np.array([[0, 1, 2], [1, 3, 2], [1, 2, 3]])
        merged, _, kept = stl2rib.cluster(points, normals, faces, 0.01, cell=0.5)
        corners = merged[kept]
        facet = np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])
        self.assertEqual(len(kept), 2)
        self.assertTrue((facet[:, 2] > 0).all())

    def test_curved_skin_clusters_finer_than_flat_skin(self):
        points, faces = self.grid(160)
        points *= 0.01
        points[:, 2] = np.where(points[:, 0] > 0.8, 0.05 * np.sin(points[:, 0] * 40) * np.sin(points[:, 1] * 40), 0.0)
        a, b, c = points[faces[:, 0]], points[faces[:, 1]], points[faces[:, 2]]
        normals = stl2rib.vertex_normals(len(points), faces, np.cross(b - a, c - a))
        merged, _, _ = stl2rib.cluster(points, normals, faces, 0.002)
        flat = (merged[:, 0] < 0.8).sum()
        curved = (merged[:, 0] > 0.8).sum()
        self.assertGreater(curved, 10 * flat)

    def test_cluster_splits_down_to_the_finest_cell_and_no_further(self):
        points, faces = self.grid(64)
        points *= 0.01
        points[:, 2] = 0.1 * np.sin(points[:, 0] * 30)
        a, b, c = points[faces[:, 0]], points[faces[:, 1]], points[faces[:, 2]]
        normals = stl2rib.vertex_normals(len(points), faces, np.cross(b - a, c - a))
        merged, _, _ = stl2rib.cluster(points, normals, faces, 0.0)
        finest = stl2rib.CELL / 2**stl2rib.LEVELS
        occupied = len(np.unique(np.floor((points - points.min(axis=0)) / finest), axis=0))
        self.assertLessEqual(len(merged), occupied)
        self.assertGreater(len(merged), occupied // 2)
        self.assertLess(len(merged), len(points))

    def test_cluster_keeps_one_copy_of_each_triangle(self):
        points = np.array([[0.0, 0, 0], [1, 0, 0], [0, 1, 0]])
        normals = np.tile([0.0, 0.0, 1.0], (3, 1))
        faces = np.array([[0, 1, 2], [1, 2, 0], [2, 0, 1], [0, 1, 2]])
        _, _, kept = stl2rib.cluster(points, normals, faces, 0.01, cell=0.5)
        self.assertEqual(len(kept), 1)

    def test_write_rib_round_trips_counts(self):
        points, faces = self.grid(2)
        normals = np.tile([0.0, 0.0, 1.0], (len(points), 1))
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "x.rib")
            stl2rib.write_rib(path, points, normals, stl2rib.cylinder_st(points), faces)
            with open(path) as f:
                lines = f.read().splitlines()
        counts = lines[1].split("] [")[0].split("[")[1].split()
        self.assertEqual(counts, ["3"] * len(faces))
        self.assertTrue(lines[2].startswith('"P" ['))

    def test_main_without_arguments_prints_usage_and_exits_two(self):
        stderr = io.StringIO()
        with redirect_stderr(stderr):
            self.assertEqual(stl2rib.main(["stl2rib.py"]), 2)
        self.assertIn("usage:", stderr.getvalue())


if __name__ == "__main__":
    unittest.main()
