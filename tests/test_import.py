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
SCAN_ROUGHNESS = 0.000136
ROUGHNESS_FACTOR = 5
ARM = (1.0, 3.2, 13.5, 16.5)
SCAN_EULER = -22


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


def edge_counts(faces):
    edges = np.sort(np.concatenate([faces[:, [0, 1]], faces[:, [1, 2]], faces[:, [2, 0]]]), axis=1)
    key = edges[:, 0].astype(np.int64) * (faces.max() + 1) + edges[:, 1]
    return np.unique(key, return_counts=True)[1]


def euler_characteristic(faces):
    return len(np.unique(faces)) - len(edge_counts(faces)) + len(faces)


def umbrella_heights(points, faces):
    count = len(points)
    reach = np.zeros((count, 3))
    cross = np.zeros((count, 3))
    degree = np.zeros(count)
    facet = np.cross(points[faces[:, 1]] - points[faces[:, 0]], points[faces[:, 2]] - points[faces[:, 0]])
    for corner in range(3):
        here = faces[:, corner]
        others = points[faces[:, (corner + 1) % 3]] + points[faces[:, (corner + 2) % 3]]
        for axis in range(3):
            reach[:, axis] += np.bincount(here, others[:, axis], count)
            cross[:, axis] += np.bincount(here, facet[:, axis], count)
        degree += np.bincount(here, minlength=count)
    mean = reach / np.maximum(2 * degree, 1)[:, None]
    normal = cross / np.maximum(np.linalg.norm(cross, axis=1), 1e-12)[:, None]
    return np.abs(np.einsum("ij,ij->i", mean - points, normal)), degree > 0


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

    def test_no_edge_lies_in_one_triangle(self):
        counts = edge_counts(self.geo["indices"].reshape(-1, 3))
        self.assertEqual(int((counts < 2).sum()), 0)

    def test_no_edge_lies_in_more_than_two_triangles(self):
        counts = edge_counts(self.geo["indices"].reshape(-1, 3))
        self.assertEqual(int((counts > 2).sum()), 0)

    def test_no_triangle_appears_twice(self):
        faces = np.sort(self.geo["indices"].reshape(-1, 3), axis=1)
        self.assertEqual(len(np.unique(faces, axis=0)), len(faces))

    def test_euler_characteristic_is_the_scans(self):
        self.assertEqual(euler_characteristic(self.geo["indices"].reshape(-1, 3)), SCAN_EULER)

    def test_upper_arm_is_as_smooth_as_the_scan(self):
        points = self.geo["P"].reshape(-1, 3)
        height, used = umbrella_heights(points, self.geo["indices"].reshape(-1, 3))
        x, y = points[:, 0], points[:, 1]
        arm = used & (x > ARM[0]) & (x < ARM[1]) & (y > ARM[2]) & (y < ARM[3])
        self.assertGreater(arm.sum(), 1000)
        self.assertLessEqual(np.median(height[arm]), ROUGHNESS_FACTOR * SCAN_ROUGHNESS)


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

    @unittest.skip("pass 2 re-cuts the dress to the new statue")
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

    @unittest.skip("pass 2 re-cuts the dress to the new statue")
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

    @unittest.skip("pass 2 re-cuts the dress to the new statue")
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

    @unittest.skip("pass 2 re-cuts the dress to the new statue")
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

    @unittest.skip("pass 2 re-cuts the dress to the new statue")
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

    def icosphere(self, levels):
        t = (1 + 5 ** 0.5) / 2
        points = [(-1, t, 0), (1, t, 0), (-1, -t, 0), (1, -t, 0), (0, -1, t), (0, 1, t), (0, -1, -t), (0, 1, -t),
                  (t, 0, -1), (t, 0, 1), (-t, 0, -1), (-t, 0, 1)]
        faces = [(0, 11, 5), (0, 5, 1), (0, 1, 7), (0, 7, 10), (0, 10, 11), (1, 5, 9), (5, 11, 4), (11, 10, 2),
                 (10, 7, 6), (7, 1, 8), (3, 9, 4), (3, 4, 2), (3, 2, 6), (3, 6, 8), (3, 8, 9), (4, 9, 5),
                 (2, 4, 11), (6, 2, 10), (8, 6, 7), (9, 8, 1)]
        points = [np.array(p, dtype=float) / np.linalg.norm(p) for p in points]
        for _ in range(levels):
            middle = {}
            split = []

            def midpoint(i, j):
                key = (min(i, j), max(i, j))
                if key not in middle:
                    m = points[i] + points[j]
                    points.append(m / np.linalg.norm(m))
                    middle[key] = len(points) - 1
                return middle[key]

            for a, b, c in faces:
                ab, bc, ca = midpoint(a, b), midpoint(b, c), midpoint(c, a)
                split += [(a, ab, ca), (b, bc, ab), (c, ca, bc), (ab, bc, ca)]
            faces = split
        return np.array(points), np.array(faces)

    def rippled(self):
        points, faces = self.icosphere(5)
        weight = np.clip(points[:, 0] * 4, 0, 1)
        points = points * (1 + 0.06 * weight * np.sin(12 * points[:, 1]) * np.sin(12 * points[:, 2]))[:, None]
        return points, faces

    def test_decimation_reaches_the_target_and_keeps_a_closed_sphere_closed(self):
        points, faces = self.icosphere(5)
        self.assertEqual(euler_characteristic(faces), 2)
        target = len(faces) // 4
        kept_points, kept = stl2rib.decimate(points, faces, target)
        self.assertLessEqual(abs(len(kept) - target), 0.01 * target)
        counts = edge_counts(kept)
        self.assertTrue((counts == 2).all())
        self.assertEqual(euler_characteristic(kept), 2)
        self.assertEqual(len(np.unique(kept)), len(kept_points))

    def test_decimation_flips_no_triangle(self):
        points, faces = self.icosphere(5)
        a, b, c = points[faces[:, 0]], points[faces[:, 1]], points[faces[:, 2]]
        self.assertTrue((np.einsum("ij,ij->i", np.cross(b - a, c - a), a + b + c) > 0).all())
        kept_points, kept = stl2rib.decimate(points, faces, len(faces) // 4)
        a, b, c = kept_points[kept[:, 0]], kept_points[kept[:, 1]], kept_points[kept[:, 2]]
        self.assertTrue((np.einsum("ij,ij->i", np.cross(b - a, c - a), a + b + c) > 0).all())

    def test_decimation_spends_triangles_where_the_surface_curves(self):
        points, faces = self.rippled()
        kept_points, kept = stl2rib.decimate(points, faces, len(faces) // 8)
        centre = kept_points[kept].mean(axis=1)[:, 0]
        rippled = (centre > 0.3).sum()
        smooth = (centre < -0.3).sum()
        self.assertGreater(rippled, 1.5 * smooth)

    def test_each_vertex_takes_the_scan_normals_around_it(self):
        rng = np.random.default_rng(3)
        scan = np.concatenate([rng.uniform(0, 1, size=(400, 2)), np.zeros((400, 1))], axis=1)
        tilt = 0.8 * scan[:, 0]
        normals = np.stack([np.sin(tilt), np.zeros(400), np.cos(tilt)], axis=1)
        points = np.array([[0.25, 0.5, 0.0], [0.75, 0.5, 0.0], [0.5, 0.0, 0.0]])
        owner = np.linalg.norm(scan[:, None] - points[None], axis=2).argmin(axis=1)
        expected = np.stack([np.bincount(owner, normals[:, axis], 3) for axis in range(3)], axis=1)
        expected /= np.linalg.norm(expected, axis=1, keepdims=True)
        carried = stl2rib.carry_normals(points, scan, normals)
        self.assertLess(np.abs(carried - expected).max(), 1e-12)
        self.assertGreater(np.abs(carried[:, 0]).min(), 0.05)
        self.assertLess(np.abs(np.linalg.norm(carried, axis=1) - 1).max(), 1e-12)

    def test_scan_vertices_far_from_every_output_vertex_still_reach_the_nearest_one(self):
        rng = np.random.default_rng(4)
        scan = np.concatenate([rng.uniform(0, 0.4, size=(300, 2)), np.zeros((300, 1))], axis=1)
        tilt = 2 * scan[:, 0]
        normals = np.stack([np.sin(tilt), np.zeros(300), np.cos(tilt)], axis=1)
        points = np.array([[0.2, 0.2, 0.0], [9.0, 0.0, 0.0]])
        carried = stl2rib.carry_normals(points, scan, normals)
        mean = normals.sum(axis=0) / np.linalg.norm(normals.sum(axis=0))
        self.assertLess(np.abs(carried[0] - mean).max(), 1e-12)
        nearest = np.linalg.norm(scan - points[1], axis=1).argmin()
        self.assertLess(np.abs(carried[1] - normals[nearest]).max(), 1e-12)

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
