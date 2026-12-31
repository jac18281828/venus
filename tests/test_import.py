import importlib.util
import io
import os
import struct
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest import mock

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
spec = importlib.util.spec_from_file_location("stl2rib", os.path.join(ROOT, "tools", "stl2rib.py"))
stl2rib = importlib.util.module_from_spec(spec)
spec.loader.exec_module(stl2rib)
STATUE = os.path.join(ROOT, "assets", "venus", "geo", "statue.rib")
SCAN_BEND = 0.361
BEND_FACTOR = 1.3
ARM = (1.0, 3.2, 13.5, 16.5)
SCAN_EULER = -22
EDGE_TOLERANCE = 0.05
SEAM_COLUMNS = (36, 50)
SEAM_FIRST_ROW = 8
SEAM_FLOOR = 13.0
SEAM_FOLD_LIMIT = 20.0
CUBE_CORNERS = np.array([[x, y, z] for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)], dtype=float)


def spline(t):
    return np.array([(1 - t) ** 3, 3 * t**3 - 6 * t**2 + 4, -3 * t**3 + 3 * t**2 + 3 * t + 1, t**3]) / 6


def limit_surface(cage, per_row, per_column):
    padded = np.concatenate([2 * cage[:1] - cage[1:2], cage, 2 * cage[-1:] - cage[-2:-1]])
    spans = len(cage) - 1
    places = [(i, k / per_row) for i in range(spans) for k in range(per_row)] + [(spans - 1, 1.0)]
    down = np.array([np.tensordot(spline(t), padded[i : i + 4], 1) for i, t in places])
    surface = np.zeros((len(down), cage.shape[1] * per_column, 3))
    for k in range(per_column):
        weights = spline(k / per_column)
        surface[:, k::per_column] = sum(weights[m] * np.roll(down, 1 - m, axis=1) for m in range(4))
    return surface


def read_rib(path):
    arrays = {}
    with open(path) as f:
        for line in f:
            for name in ('"P"', '"N"'):
                if line.startswith(name + " ["):
                    body = line.split("[", 1)[1].rsplit("]", 1)[0]
                    arrays[name.strip('"')] = np.array(body.split(), dtype=float)
            if line.startswith("PointsPolygons"):
                counts, indices = line.split("] [")
                arrays["counts"] = np.array(counts.split("[")[1].split(), dtype=int)
                arrays["indices"] = np.array(indices.rsplit("]", 1)[0].split(), dtype=int)
    return arrays


def read_statue():
    return read_rib(STATUE)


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


def sagitta_ratios(points, faces, radius):
    count = len(points)
    squared = np.zeros(count)
    ends = np.zeros(count)
    for a, b in ((0, 1), (1, 2), (2, 0)):
        length = np.linalg.norm(points[faces[:, a]] - points[faces[:, b]], axis=1) ** 2
        for end in (faces[:, a], faces[:, b]):
            squared += np.bincount(end, length, count)
            ends += np.bincount(end, minlength=count)
    height, used = umbrella_heights(points, faces)
    sagitta = squared / np.maximum(ends, 1) / (2 * radius)
    return (height / np.maximum(sagitta, 1e-12))[used]


def facet_normals(points, faces):
    a, b, c = points[faces[:, 0]], points[faces[:, 1]], points[faces[:, 2]]
    return np.cross(b - a, c - a)


def facing_out(points, faces, inside):
    centroids = points[faces].mean(axis=1)
    return np.einsum("ij,ij->i", facet_normals(points, faces), centroids - inside) > 0


def grid(n):
    xs, ys = np.meshgrid(np.arange(n + 1.0), np.arange(n + 1.0))
    points = np.stack([xs.ravel(), ys.ravel(), np.zeros(xs.size)], axis=1)
    faces = []
    for j in range(n):
        for i in range(n):
            a = j * (n + 1) + i
            faces += [[a, a + 1, a + n + 2], [a, a + n + 2, a + n + 1]]
    return points, np.array(faces)


def folded_sheet():
    points, faces = grid(12)
    across = points[:, 0] + points[:, 1] - 12
    points[:, 2] = 2 * np.cos(across / 4)
    slope = 0.5 * np.sin(across / 4)
    return points, stl2rib.unit(np.stack([slope, slope, np.ones(len(points))], axis=1)), faces


def icosphere(levels):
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


def rippled_radius(directions):
    weight = np.clip(directions[:, 0] * 4, 0, 1)
    return 1 + 0.06 * weight * np.sin(12 * directions[:, 1]) * np.sin(12 * directions[:, 2])


def rippled():
    points, faces = icosphere(5)
    return points * rippled_radius(points)[:, None], faces


def marked(depth, spread, height, width):
    points, faces = icosphere(5)
    pit = np.arccos(np.clip(points[:, 2], -1, 1))
    radius = 1 - depth * np.exp(-0.5 * (pit / spread) ** 2)
    radius += height * np.exp(-0.5 * (points[:, 1] / width) ** 2) * (points[:, 0] < -0.3)
    return points * radius[:, None], faces


def torus(around, across, major=1.0, minor=0.35):
    u, v = np.meshgrid(np.arange(around) * 2 * np.pi / around, np.arange(across) * 2 * np.pi / across, indexing="ij")
    ring = major + minor * np.cos(v)
    points = np.stack([ring * np.cos(u), ring * np.sin(u), minor * np.sin(v)], axis=-1).reshape(-1, 3)
    faces = []
    for i in range(around):
        for j in range(across):
            a, b = i * across + j, (i + 1) % around * across + j
            c, d = (i + 1) % around * across + (j + 1) % across, i * across + (j + 1) % across
            faces += [[a, b, c], [a, c, d]]
    return points, np.array(faces)


def tube_centres(points, major=1.0):
    flat = points * [1, 1, 0]
    return major * flat / np.linalg.norm(flat, axis=1, keepdims=True)


def cube(n):
    index = {}
    faces = []
    steps = np.linspace(-1, 1, n + 1)

    def vertex(p):
        return index.setdefault(tuple(np.round(p, 9)), len(index))

    for axis in range(3):
        for sign in (-1.0, 1.0):
            for i in range(n):
                for j in range(n):
                    quad = []
                    for a, b in ((i, j), (i + 1, j), (i + 1, j + 1), (i, j + 1)):
                        p = np.zeros(3)
                        p[axis], p[(axis + 1) % 3], p[(axis + 2) % 3] = sign, steps[a], steps[b]
                        quad.append(vertex(p))
                    if sign > 0:
                        faces += [[quad[0], quad[1], quad[2]], [quad[0], quad[2], quad[3]]]
                    else:
                        faces += [[quad[0], quad[2], quad[1]], [quad[0], quad[3], quad[2]]]
    points = np.zeros((len(index), 3))
    for p, i in index.items():
        points[i] = p
    return points, np.array(faces)


def smooth_normals(points, faces):
    return stl2rib.vertex_normals(len(points), faces, facet_normals(points, faces))


def thin(points, faces, target):
    kept = stl2rib.decimate(points, smooth_normals(points, faces), faces, target)
    used, faces = np.unique(kept, return_inverse=True)
    return points[used], faces.reshape(-1, 3)


def write_stl(path, points, faces):
    normals = facet_normals(points, faces)
    normals /= np.linalg.norm(normals, axis=1, keepdims=True)
    facets = np.zeros(len(faces), dtype=stl2rib.FACET)
    facets["n"] = normals
    facets["v"] = points[faces]
    with open(path, "wb") as out:
        out.write(b"\0" * 80 + struct.pack("<I", len(faces)))
        facets.tofile(out)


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

    def test_no_two_vertices_share_a_position(self):
        points = self.geo["P"].reshape(-1, 3)
        self.assertEqual(len(np.unique(points, axis=0)), len(points))

    def test_no_triangle_has_zero_area(self):
        points = self.geo["P"].reshape(-1, 3)
        area = np.linalg.norm(facet_normals(points, self.geo["indices"].reshape(-1, 3)), axis=1) / 2
        self.assertGreater(area.min(), 1e-8)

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
        bend = sagitta_ratios(points, self.geo["indices"].reshape(-1, 3), radius=0.5)
        x, y = points[:, 0], points[:, 1]
        arm = (x > ARM[0]) & (x < ARM[1]) & (y > ARM[2]) & (y < ARM[3])
        self.assertGreater(arm.sum(), 1000)
        self.assertLessEqual(np.median(bend[arm]), BEND_FACTOR * SCAN_BEND)


class DressTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        spec = importlib.util.spec_from_file_location("dress", os.path.join(ROOT, "tools", "dress.py"))
        cls.dress = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.dress)
        with open(os.path.join(ROOT, "assets", "venus", "geo", "dress.rib")) as f:
            cls.rib = f.read().splitlines()
        cls.around, cls.down = cls.dress.dress.__defaults__
        body = cls.rib[4].split("[", 1)[1].rsplit("]", 1)[0]
        cls.cage = np.array(body.split(), dtype=float).reshape(-1, cls.around, 3)
        cls.cloth = limit_surface(cls.cage, cls.dress.CAGE_ROWS, 1)
        cls.fine = limit_surface(cls.cage, 2 * cls.dress.CAGE_ROWS, 2)
        cls.points, cls.normals, cls.faces = cls.dress.read_mesh(STATUE)
        cls.designed = cls.dress.dress(cls.points, cls.normals, cls.faces)
        cls.marble, cls.owner = cls.dress.stl2rib.surface_samples(cls.points, cls.faces, cls.dress.SURFACE_STEP)
        cls.fit_to_statue()

    def test_dress_is_one_subdivision_mesh_of_quads_that_keeps_its_open_edges(self):
        rows, cols = self.cage.shape[:2]
        self.assertEqual((rows, cols), (self.down // self.dress.CAGE_ROWS + 1, self.around))
        self.assertTrue(np.isfinite(self.cage).all())
        self.assertEqual(len(self.rib), 5)
        self.assertTrue(self.rib[1].startswith('SubdivisionMesh "catmull-clark" ['))
        self.assertEqual(self.rib[1].split("[")[1].rstrip("]").split(), ["4"] * ((rows - 1) * cols))
        self.assertEqual(self.rib[3].strip(), '["interpolateboundary"] [0 0] [] []')
        faces = np.array(self.rib[2].strip(" []").split(), dtype=int).reshape(-1, 4)
        self.assertEqual(len(faces), (rows - 1) * cols)
        sides = np.stack([faces, np.roll(faces, -1, axis=1)], axis=2).reshape(-1, 2)
        self.assertEqual(len(np.unique(sides, axis=0)), len(sides))
        counts = np.unique(np.sort(sides, axis=1), axis=0, return_counts=True)[1]
        self.assertEqual((int((counts == 1).sum()), int((counts > 2).sum())), (2 * cols, 0))

    def test_smooth_surface_passes_through_the_designed_cloth(self):
        off = np.linalg.norm(self.cloth - self.designed, axis=2)
        self.assertLess(off[:: self.dress.CAGE_ROWS].max(), 2e-4)
        self.assertLess(off[[0, -1]].max(), 2e-4)
        self.assertLess(off.max(), EDGE_TOLERANCE)

    def test_smooth_surface_keeps_the_neckline_and_hem_between_the_designed_points(self):
        for row in (0, -1):
            edge = self.designed[row]
            middle = (edge + np.roll(edge, -1, axis=0)) / 2
            self.assertLess(np.abs(self.fine[row, 1::2] - middle).max(), EDGE_TOLERANCE)

    def test_dress_spans_the_bodice_to_a_hem_below_the_hips(self):
        heights = self.cloth[:, :, 1]
        self.assertGreater(heights.max(), self.dress.TOP - 0.1)
        self.assertLess(heights.min(), self.dress.HIP - 1.0)

    def test_neckline_and_hem_stay_within_tolerance_of_the_pinned_edges(self):
        grid = self.cloth
        with open(os.path.join(ROOT, "tests", "dress_edges.txt")) as f:
            neckline, hem = (np.array(line.split(), dtype=float) for line in f)
        self.assertEqual(neckline.shape, (240,))
        self.assertEqual(hem.shape, (240,))
        for name, row, pinned in (("neckline", 0, neckline), ("hem", 120, hem)):
            with self.subTest(edge=name):
                self.assertLessEqual(np.abs(grid[row, :, 1] - pinned).max(), EDGE_TOLERANCE)

    def test_dress_is_cut_to_the_committed_statue(self):
        self.assertLess(np.abs(self.dress.cage(self.designed) - self.cage).max(), 1e-4)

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
        points, normals, faces = cls.points, cls.normals, cls.faces
        ys = np.arange(d.HIP, d.TOP + 0.01, 0.2)
        centres, _ = d.build_profiles(cls.marble, ys)
        label = d.label_skin(points, normals, faces, ys, centres)
        around = cls.fine.shape[1]
        rows = cls.fine[: len(cls.fine) // 2]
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
        grid = self.cloth
        turn = np.linalg.norm(grid[2:] - 2 * grid[1:-1] + grid[:-2], axis=2)
        step = np.linalg.norm(grid[2:] - grid[:-2], axis=2) / 2
        bend = turn / np.maximum(step, 1e-9) ** 2
        heights = grid[1:-1, :, 1]
        self.assertLess(bend[(heights > 9) & (heights < 14)].max(), 4.0)

    def test_skirt_follows_the_hips_not_the_forearms(self):
        d = self.dress
        ys = np.arange(d.HIP, d.TOP + 0.01, 0.2)
        centres, _ = d.build_profiles(self.marble, ys)
        bare = d.label_skin(self.points, self.normals, self.faces, ys, centres) != d.ARM
        skin = d.thinned(self.marble[bare[self.faces].all(axis=1)[self.owner]])
        grid = self.cloth
        for y in np.arange(12.0, 13.7, 0.2):
            centre = d.lookup(ys, centres, y)
            _, body = d.slice_profile(skin, y, centre)
            cloth = grid[np.argmin(np.abs(grid[:, :, 1] - y), axis=0), np.arange(240)]
            offset = cloth[:, [0, 2]] - centre
            phi = np.mod(np.arctan2(offset[:, 0], offset[:, 1]), 2 * np.pi)
            gap = np.hypot(offset[:, 0], offset[:, 1]) - body[(phi / (2 * np.pi) * d.BINS).astype(int) % d.BINS]
            with self.subTest(y=round(float(y), 1)):
                self.assertLess(gap.max(), 1.0)

    def test_bodice_keeps_no_seam_behind_the_left_armpit(self):
        grid = self.cloth
        wrapped = np.concatenate([grid, grid[:, :1]], axis=1)
        normals = np.cross(wrapped[1:, 1:] - wrapped[:-1, :-1], wrapped[1:, :-1] - wrapped[:-1, 1:])
        normals /= np.linalg.norm(normals, axis=2, keepdims=True)
        cosine = (normals * np.roll(normals, -1, axis=1)).sum(axis=2)
        fold = np.degrees(np.arccos(np.clip(cosine, -1, 1)))
        height = (grid[:-1, :, 1] + grid[1:, :, 1]) / 2
        first, last = SEAM_COLUMNS
        band = np.zeros(fold.shape, bool)
        band[SEAM_FIRST_ROW:, first : last + 1] = True
        band &= height > SEAM_FLOOR
        self.assertGreater(band.sum(), 100)
        self.assertLessEqual(fold[band].max(), SEAM_FOLD_LIMIT)

    def test_nothing_below_the_hip_passes_through_the_skirt(self):
        d = self.dress
        ys = np.arange(d.HIP, d.TOP + 0.01, 0.2)
        centres, _ = d.build_profiles(self.marble, ys)
        self.assertEqual(d.poking(self.marble, ys, centres, self.fine), [])

    def test_profiles_follow_the_surface_and_not_where_its_vertices_fall(self):
        d = self.dress
        ys = np.arange(d.HIP, d.TOP + 0.01, 0.2)

        def column(angles):
            heights = np.linspace(d.HIP - 1, d.TOP + 1, 30)
            a, y = np.meshgrid(angles, heights)
            points = np.stack([1.5 * np.sin(a), y, 1.5 * np.cos(a)], axis=-1).reshape(-1, 3)
            n, i, j = len(angles), *(x.ravel() for x in np.meshgrid(np.arange(29), np.arange(len(angles)), indexing="ij"))
            p, q, r, s = i * n + j, i * n + (j + 1) % n, (i + 1) * n + (j + 1) % n, (i + 1) * n + j
            faces = np.concatenate([np.stack([p, q, r], axis=1), np.stack([p, r, s], axis=1)])
            return d.build_profiles(d.stl2rib.surface_samples(points, faces, d.SURFACE_STEP)[0], ys)

        even = column(np.arange(120) * np.pi / 60)
        lopsided = column(np.concatenate([np.arange(24) * np.pi / 24, np.pi + np.arange(200) * np.pi / 200]))
        self.assertLess(np.abs(even[0] - lopsided[0]).max(), 0.02)
        self.assertLess(np.abs(even[1] - lopsided[1]).max(), 0.02)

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
        self.assertLess(out.sum(), 0.005 * torso.sum())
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


class MeasureTest(unittest.TestCase):
    def test_a_tetrahedron_has_six_edges_each_in_two_triangles(self):
        faces = np.array([[0, 1, 2], [0, 3, 1], [0, 2, 3], [1, 3, 2]])
        counts = edge_counts(faces)
        self.assertEqual(len(counts), 6)
        self.assertTrue((counts == 2).all())
        self.assertEqual(euler_characteristic(faces), 2)

    def test_an_open_grid_has_its_rim_in_one_triangle_and_euler_one(self):
        counts = edge_counts(grid(4)[1])
        self.assertEqual(int((counts == 1).sum()), 16)
        self.assertEqual(int((counts > 2).sum()), 0)
        self.assertEqual(euler_characteristic(grid(4)[1]), 1)

    def test_a_torus_has_euler_zero_and_a_folded_sheet_shows_non_manifold_edges(self):
        self.assertEqual(euler_characteristic(torus(12, 8)[1]), 0)
        faces = np.array([[0, 1, 2], [0, 1, 3], [0, 1, 4]])
        self.assertEqual(int((edge_counts(faces) > 2).sum()), 1)

    def test_umbrella_height_is_zero_on_a_plane_and_the_lift_of_a_raised_vertex(self):
        points, faces = grid(6)
        height, used = umbrella_heights(points, faces)
        self.assertTrue(used.all())
        self.assertLess(height.max(), 1e-12)
        points[24, 2] = 0.1
        height, _ = umbrella_heights(points, faces)
        self.assertAlmostEqual(height[24], 0.1, places=12)

    def test_umbrella_height_on_a_fine_sphere_is_its_curvature_sagitta(self):
        ratios = sagitta_ratios(*icosphere(4), radius=1.0)
        self.assertLess(np.abs(ratios - 1).max(), 0.02)


class DecimationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sphere = icosphere(5)
        cls.rippled = rippled()
        cls.marked = marked(depth=0.01, spread=0.08, height=0.01, width=0.04)

    def test_decimation_reaches_the_target_and_keeps_a_closed_sphere_closed(self):
        points, faces = self.sphere
        self.assertEqual(euler_characteristic(faces), 2)
        target = len(faces) // 4
        kept_points, kept = thin(points, faces, target)
        self.assertLessEqual(abs(len(kept) - target), 0.01 * target)
        self.assertTrue((edge_counts(kept) == 2).all())
        self.assertEqual(euler_characteristic(kept), 2)
        self.assertEqual(len(np.unique(kept)), len(kept_points))

    def test_decimation_reaches_every_target_it_is_given(self):
        for (points, faces), target in ((self.sphere, 500), (self.sphere, 2000), (self.rippled, 8000), (self.rippled, 15000)):
            with self.subTest(target=target):
                _, kept = thin(points, faces, target)
                self.assertLessEqual(abs(len(kept) - target), 0.01 * target)
                self.assertTrue((edge_counts(kept) == 2).all())

    def test_decimation_returns_the_whole_mesh_when_the_target_exceeds_it(self):
        points, faces = self.sphere
        kept_points, kept = thin(points, faces, 2 * len(faces))
        self.assertEqual(len(kept), len(faces))
        self.assertEqual(len(kept_points), len(points))

    def test_decimation_keeps_every_vertex_where_the_scan_is_carved(self):
        points, faces = self.rippled
        normals = smooth_normals(points, faces)
        carved = np.nonzero(stl2rib.roughness(points, normals, faces) > stl2rib.CARVED)[0]
        self.assertGreater(len(carved), 100)
        kept = stl2rib.decimate(points, normals, faces, len(faces) // 8)
        self.assertTrue(np.isin(carved, kept).all())

    def test_decimation_holds_the_scan_around_a_pinch_and_goes_again(self):
        points, faces = self.sphere
        normals, tried = smooth_normals(points, faces), []
        real = stl2rib.simplify

        def pinching(points, normals, faces, target, held):
            tried.append(held.copy())
            kept = real(points, normals, faces, target, held)
            return kept[1:] if len(tried) == 1 else kept

        with mock.patch.object(stl2rib, "simplify", pinching):
            kept = stl2rib.decimate(points, normals, faces, len(faces) // 4)
        self.assertEqual(len(tried), 2)
        self.assertGreater(tried[1].sum(), tried[0].sum() + 10)
        self.assertTrue((edge_counts(kept) == 2).all())

    def test_an_edge_in_three_triangles_is_pinched_and_a_rim_edge_is_not(self):
        kept = np.array([[0, 1, 2], [1, 0, 3], [0, 1, 4]])
        keys, uses = stl2rib.edge_uses(kept, 5)
        self.assertEqual(stl2rib.pinched_edges(kept, keys[uses == 1], 5).tolist(), [1])
        self.assertEqual(len(stl2rib.pinched_edges(kept, np.array([], dtype=np.int64), 5)), 7)

    def test_decimation_gives_up_rather_than_return_a_hole(self):
        points, faces = self.sphere
        with mock.patch.object(stl2rib, "simplify", lambda points, normals, faces, target, held: faces[1:]):
            with self.assertRaises(RuntimeError):
                stl2rib.decimate(points, smooth_normals(points, faces), faces, len(faces) // 4)

    def test_decimation_is_deterministic_and_leaves_its_input_untouched(self):
        points, faces = self.rippled
        before = points.copy(), faces.copy()
        first = thin(points, faces, len(faces) // 4)
        second = thin(points, faces, len(faces) // 4)
        self.assertTrue(np.array_equal(first[0], second[0]))
        self.assertTrue(np.array_equal(first[1], second[1]))
        self.assertTrue(np.array_equal(points, before[0]))
        self.assertTrue(np.array_equal(faces, before[1]))

    def test_decimation_flips_no_triangle(self):
        points, faces = self.sphere
        self.assertTrue(facing_out(points, faces, 0).all())
        kept_points, kept = thin(points, faces, len(faces) // 4)
        self.assertTrue(facing_out(kept_points, kept, 0).all())

    def test_decimation_keeps_every_rim_edge_of_an_open_sheet(self):
        points, faces = grid(60)
        points[:, 2] = 3 * np.sin(points[:, 0] / 9) * np.cos(points[:, 1] / 11)
        kept_points, kept = thin(points, faces, len(faces) // 8)
        self.assertEqual(int((edge_counts(kept) == 1).sum()), int((edge_counts(faces) == 1).sum()))
        rim = (points[:, :2] % 60 == 0).any(axis=1)
        self.assertEqual(len(np.unique(np.concatenate([kept_points, points[rim]]), axis=0)), len(kept_points))

    def test_decimation_keeps_a_torus_closed_on_its_surface_and_facing_out(self):
        points, faces = torus(120, 60)
        self.assertTrue(facing_out(points, faces, tube_centres(points[faces].mean(axis=1))).all())
        kept_points, kept = thin(points, faces, len(faces) // 4)
        self.assertTrue((edge_counts(kept) == 2).all())
        self.assertEqual(euler_characteristic(kept), 0)
        off = np.abs(np.linalg.norm(kept_points - tube_centres(kept_points), axis=1) - 0.35)
        self.assertLess(off.max(), 0.003)
        self.assertTrue(facing_out(kept_points, kept, tube_centres(kept_points[kept].mean(axis=1))).all())

    def test_decimation_keeps_a_cubes_corners_and_edges_exact(self):
        points, faces = cube(24)
        for ratio in (4, 10, 50):
            with self.subTest(ratio=ratio):
                kept_points, kept = thin(points, faces, len(faces) // ratio)
                self.assertLess(np.abs(np.abs(kept_points).max(axis=1) - 1).max(), 1e-9)
                miss = np.linalg.norm(kept_points[:, None] - CUBE_CORNERS[None], axis=2).min(axis=0)
                self.assertLess(miss.max(), 1e-9)
                self.assertEqual(euler_characteristic(kept), 2)
                area = np.linalg.norm(facet_normals(kept_points, kept), axis=1)
                self.assertTrue(facing_out(kept_points, kept, 0)[area > 1e-12].all())
                rounded = np.round(kept_points[kept[area <= 1e-12]], 9)
                self.assertTrue((np.abs(rounded) == 1).all(axis=-1).any(axis=-1).all())

    def test_decimating_a_curved_surface_pinches_no_vertex_and_leaves_no_empty_triangle(self):
        for name, (points, faces) in (("sphere", self.sphere), ("rippled", self.rippled)):
            for ratio in (2, 4, 8):
                with self.subTest(surface=name, ratio=ratio):
                    kept_points, kept = thin(points, faces, len(faces) // ratio)
                    self.assertEqual(len(np.unique(kept_points, axis=0)), len(kept_points))
                    area = np.linalg.norm(facet_normals(kept_points, kept), axis=1) / 2
                    self.assertGreater(area.min(), 0.001 * np.median(area))

    def test_decimated_sphere_stays_on_the_sphere(self):
        points, faces = self.sphere
        kept_points, kept = thin(points, faces, len(faces) // 4)
        self.assertLess(np.abs(np.linalg.norm(kept_points, axis=1) - 1).max(), 0.002)
        self.assertGreater(np.linalg.norm(kept_points[kept].mean(axis=1), axis=1).min(), 0.995)

    def test_decimated_ripples_stay_on_the_rippled_surface(self):
        points, faces = self.rippled
        kept_points, kept = thin(points, faces, len(faces) // 4)
        radius = np.linalg.norm(kept_points, axis=1)
        error = np.abs(radius - rippled_radius(kept_points / radius[:, None]))
        self.assertLess(error.max(), 0.004)
        self.assertLess(np.median(error), 0.001)

    def test_decimation_spends_triangles_where_the_surface_curves(self):
        points, faces = self.rippled
        kept_points, kept = thin(points, faces, len(faces) // 8)
        centre = kept_points[kept].mean(axis=1)[:, 0]
        self.assertGreater((centre > 0.3).sum(), 1.5 * (centre < -0.3).sum())

    def test_a_pock_mark_keeps_its_depth_and_place(self):
        points, faces = self.marked
        kept_points, _ = thin(points, faces, len(faces) // 4)
        radius = np.linalg.norm(kept_points, axis=1)
        deepest = radius.argmin()
        self.assertGreater(1 - radius[deepest], 0.9 * 0.01)
        self.assertGreater(kept_points[deepest, 2] / radius[deepest], np.cos(0.08))

    def test_a_raised_line_keeps_its_height(self):
        points, faces = self.marked
        kept_points, _ = thin(points, faces, len(faces) // 4)
        directions = kept_points / np.linalg.norm(kept_points, axis=1, keepdims=True)
        crest = (directions[:, 0] < -0.5) & (np.abs(directions[:, 1]) < 0.02)
        self.assertGreater(crest.sum(), 10)
        self.assertGreater(np.linalg.norm(kept_points[crest], axis=1).max() - 1, 0.9 * 0.01)

    def test_decimation_adds_no_roughness_to_a_smooth_surface(self):
        points, faces = self.sphere
        for ratio in (2, 4, 8):
            with self.subTest(ratio=ratio):
                kept_points, kept = thin(points, faces, len(faces) // ratio)
                self.assertLess(np.percentile(sagitta_ratios(kept_points, kept, 1.0), 99), 1.25)

    def test_decimation_does_not_roughen_a_noisy_surface(self):
        points, faces = self.sphere
        noisy = points * (1 + np.random.default_rng(1).normal(0, 0.002, len(points)))[:, None]
        kept_points, kept = thin(noisy, faces, len(faces) // 4)
        before = np.median(sagitta_ratios(noisy, faces, 1.0))
        self.assertLess(np.median(sagitta_ratios(kept_points, kept, 1.0)), before)


class NormalTest(unittest.TestCase):
    def test_vertex_normals_of_a_sphere_are_unit_and_radial(self):
        points, faces = icosphere(3)
        normals = stl2rib.vertex_normals(len(points), faces, facet_normals(points, faces))
        self.assertLess(np.abs(np.linalg.norm(normals, axis=1) - 1).max(), 1e-12)
        self.assertGreater(np.einsum("ij,ij->i", normals, points).min(), 0.999)

    def test_fitted_normals_shade_a_thinned_surface_truer_than_sampled_ones(self):
        points, faces = rippled()
        normals = smooth_normals(points, faces)
        kept = stl2rib.decimate(points, normals, faces, len(faces) // 16)
        used, thinned = np.unique(kept, return_inverse=True)
        thinned = thinned.reshape(-1, 3)
        fitted = stl2rib.fit_normals(points[used], normals[used], thinned, points, normals, faces, samples=60000)
        self.assertLess(np.abs(np.linalg.norm(fitted, axis=1) - 1).max(), 1e-9)
        places, target, _ = stl2rib.scatter(points, normals, faces, 20000, seed=3)
        _, owner, weights = stl2rib.closest(places, points[used], thinned)

        def error(shading):
            shade = stl2rib.unit((weights[:, :, None] * shading[thinned[owner]]).sum(axis=1))
            return np.sqrt(np.mean(stl2rib.degrees((shade * target).sum(axis=1)) ** 2))

        self.assertLess(error(fitted), 0.9 * error(normals[used]))

    def test_fitted_normals_on_the_whole_scan_are_the_scans(self):
        points, faces = icosphere(3)
        normals = smooth_normals(points, faces)
        fitted = stl2rib.fit_normals(points, normals, faces, points, normals, faces, samples=20000)
        self.assertGreater((fitted * normals).sum(axis=1).min(), 0.99999)

    def test_fitted_normals_ignore_a_second_sheet_facing_away(self):
        points, faces = grid(10)
        up = np.tile([0.0, 0, 1], (len(points), 1))
        away = np.tile([0.6, 0, -0.8], (len(points), 1))
        scan = np.concatenate([points, points - [0, 0, 0.001]]), np.concatenate([up, away]), np.concatenate([faces, len(points) + faces[:, ::-1]])
        fitted = stl2rib.fit_normals(points, up, faces, *scan, samples=20000)
        self.assertLess(np.abs(fitted - up).max(), 1e-6)

    def test_fitted_normals_that_do_not_settle_are_refused(self):
        points, faces = icosphere(2)
        normals = smooth_normals(points, faces)
        with mock.patch.object(stl2rib, "cg", lambda system, wanted, **_: (0 * wanted, 0)):
            with self.assertRaises(RuntimeError):
                stl2rib.fit_normals(points, normals, faces, points, normals, faces, samples=5000)

    def test_roughness_is_the_widest_turn_of_a_facet_at_each_vertex(self):
        points, faces = cube(4)
        rough = stl2rib.roughness(points, smooth_normals(points, faces), faces)
        inside = (np.abs(points) > 0.99).sum(axis=1)
        self.assertLess(rough[inside == 1].max(), 1e-3)
        self.assertGreater(rough[inside >= 2].min(), 30)


class RelaxTest(unittest.TestCase):
    def test_relax_turns_a_bad_diagonal_back_onto_the_surface(self):
        points, normals, faces = folded_sheet()
        relaxed = stl2rib.relax(points, normals, faces, np.zeros((0, 3), dtype=np.int64))
        ends = points[relaxed][:, :, :2].sum(axis=2)
        self.assertGreater((np.ptp(ends, axis=1) == 1).mean(), 0.25)
        self.assertEqual(euler_characteristic(relaxed), 1)
        before, after = (stl2rib.strain(points, normals, x).mean() for x in (faces, relaxed))
        self.assertLess(after, 0.8 * before)

    def test_relax_leaves_the_scans_own_triangles_alone(self):
        points, normals, faces = folded_sheet()
        self.assertGreater(stl2rib.strain(points, normals, faces).max(), stl2rib.STRAIN + 1)
        self.assertTrue(np.array_equal(stl2rib.relax(points, normals, faces, faces), faces))

    def test_relax_may_flip_an_edge_between_a_scan_triangle_and_another(self):
        points, normals, faces = folded_sheet()
        index, tension = stl2rib.EdgeIndex(faces, len(points)), stl2rib.strain(points, normals, faces)
        mixed = np.arange(len(faces)) % 2 == 0
        found = {name: len(stl2rib.strained_pairs(index, faces, tension, x)[0]) for name, x in (("none", 0 * mixed > 0), ("mixed", mixed), ("all", mixed | True))}
        self.assertGreater(found["mixed"], 0)
        self.assertGreaterEqual(found["none"], found["mixed"])
        self.assertEqual(found["all"], 0)

    def test_relax_never_makes_an_edge_that_exists(self):
        points, normals, faces = folded_sheet()
        index = stl2rib.EdgeIndex(faces, len(points))
        found = stl2rib.strained_pairs(index, faces, stl2rib.strain(points, normals, faces), np.zeros(len(faces), dtype=bool))
        corners, worst = found[2][:1], found[3][:1]
        tree = stl2rib.cKDTree(points)
        self.assertEqual(len(stl2rib.choose_flips(points, normals, index, corners, worst, tree)[0]), 1)
        crossed = stl2rib.EdgeIndex(np.concatenate([faces, [[corners[0, 2], corners[0, 3], 0]]]), len(points))
        self.assertEqual(len(stl2rib.choose_flips(points, normals, crossed, corners, worst, tree)[0]), 0)

    def test_relax_refuses_a_flip_that_leaves_the_surface_or_empties_a_triangle(self):
        points = np.array([[0.0, 0, 0], [1, 0, 0], [0.5, 1, 0], [0.5, -1, 0]])
        normals = np.tile([0.0, 0, 1], (4, 1))
        index = stl2rib.EdgeIndex(np.array([[0, 1, 2], [1, 0, 3]]), 4)
        corners, worst, tree = np.array([[0, 1, 2, 3]]), np.array([90.0]), stl2rib.cKDTree(points)
        self.assertEqual(len(stl2rib.choose_flips(points, normals, index, corners, worst, tree)[0]), 1)
        lifted = points.copy()
        lifted[2:, 2] = 0.1
        self.assertEqual(len(stl2rib.choose_flips(lifted, normals, index, corners, worst, stl2rib.cKDTree(points))[0]), 0)
        flat = points.copy()
        flat[0] = [0.499999, 0, 0]
        self.assertEqual(len(stl2rib.choose_flips(flat, normals, index, corners, worst, tree)[0]), 0)

    def test_relax_clears_strained_slivers_from_a_thinned_surface_and_keeps_it_closed(self):
        points, faces = rippled()
        normals = smooth_normals(points, faces)
        thinned = stl2rib.decimate(points, normals, faces, len(faces) // 8)
        relaxed = stl2rib.relax(points, normals, thinned, faces)
        before, after = (stl2rib.strain(points, normals, x) for x in (thinned, relaxed))
        self.assertLessEqual(after.max(), before.max())
        self.assertLess((after > stl2rib.STRAIN).sum(), (before > stl2rib.STRAIN).sum())
        self.assertTrue((edge_counts(relaxed) == 2).all())
        self.assertEqual(euler_characteristic(relaxed), 2)


class ClosestTest(unittest.TestCase):
    def test_closest_agrees_with_every_triangle_tried_in_turn(self):
        points, faces = marked(depth=0.01, spread=0.08, height=0.01, width=0.04)
        points, faces = thin(points, faces, 400)
        queries = np.random.default_rng(6).normal(size=(200, 3))
        queries *= 1.02 / np.linalg.norm(queries, axis=1, keepdims=True)
        distance, owner, weights = stl2rib.closest(queries, points, faces)
        brute = np.min([stl2rib.project(queries, np.repeat(points[f][None], 200, axis=0))[0] for f in faces], axis=0)
        self.assertLess(np.abs(distance - brute).max(), 1e-9)
        places = (weights[:, :, None] * points[faces[owner]]).sum(axis=1)
        self.assertLess(np.abs(np.linalg.norm(places - queries, axis=1) - distance).max(), 1e-9)
        self.assertGreaterEqual(weights.min(), 0)

    def test_project_reaches_the_inside_an_edge_and_a_corner(self):
        corners = np.repeat(np.array([[[0.0, 0, 0], [1, 0, 0], [0, 1, 0]]]), 3, axis=0)
        queries = np.array([[0.25, 0.25, 2.0], [0.5, -3.0, 0.0], [-3.0, -4.0, 0.0]])
        distance, weights = stl2rib.project(queries, corners)
        self.assertLess(np.abs(distance - [2, 3, 5]).max(), 1e-12)
        self.assertLess(np.abs(weights - [[0.5, 0.25, 0.25], [0.5, 0.5, 0], [1, 0, 0]]).max(), 1e-12)


class LoadTest(unittest.TestCase):
    def test_read_stl_returns_every_corner_and_facet_normal(self):
        points, faces = icosphere(1)
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "x.stl")
            write_stl(path, points, faces)
            corners, normals = stl2rib.read_stl(path)
        self.assertEqual(corners.shape, (3 * len(faces), 3))
        self.assertLess(np.abs(corners - points[faces].reshape(-1, 3)).max(), 1e-6)
        expected = facet_normals(points, faces)
        expected /= np.linalg.norm(expected, axis=1, keepdims=True)
        self.assertLess(np.abs(normals - expected).max(), 1e-6)

    def test_weld_merges_duplicated_corners_and_rebuilds_them_exactly(self):
        points, faces = grid(4)
        corners = points[faces].reshape(-1, 3)
        welded, indices = stl2rib.weld(corners)
        self.assertEqual(len(welded), len(points))
        self.assertEqual(indices.shape, faces.shape)
        self.assertTrue(np.array_equal(welded[indices].reshape(-1, 3), corners))

    def test_load_stands_a_z_up_scan_upright_twenty_tall_and_centred(self):
        points, faces = icosphere(3)
        stretched = points * [1.0, 2.0, 3.0] + [5.0, 6.0, 7.0]
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "x.stl")
            write_stl(path, stretched, faces)
            upright, normals, loaded = stl2rib.load(path)
        self.assertAlmostEqual(upright[:, 1].min(), 0.0, places=9)
        self.assertAlmostEqual(upright[:, 1].max(), 20.0, places=9)
        for axis in (0, 2):
            self.assertAlmostEqual(upright[:, axis].max() + upright[:, axis].min(), 0.0, places=9)
        self.assertAlmostEqual(np.ptp(upright[:, 0]), 20.0 / 3, places=4)
        self.assertAlmostEqual(np.ptp(upright[:, 2]), 40.0 / 3, places=4)
        self.assertEqual(euler_characteristic(loaded), 2)
        centre = [0.0, 10.0, 0.0]
        self.assertTrue(facing_out(upright, loaded, centre).all())
        self.assertGreater(np.einsum("ij,ij->i", normals, upright - centre).min(), 0)
        self.assertLess(np.abs(np.linalg.norm(normals, axis=1) - 1).max(), 1e-9)


class OutputTest(unittest.TestCase):
    def test_write_rib_round_trips_every_value_to_its_printed_precision(self):
        points, faces = icosphere(2)
        points = points * 7.3 + [0.1, 10.0, -0.2]
        normals = stl2rib.vertex_normals(len(points), faces, facet_normals(points, faces))
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "x.rib")
            stl2rib.write_rib(path, points, normals, faces)
            geo = read_rib(path)
        self.assertTrue((geo["counts"] == 3).all())
        self.assertTrue(np.array_equal(geo["indices"].reshape(-1, 3), faces))
        self.assertLessEqual(np.abs(geo["P"].reshape(-1, 3) - points).max(), 5e-5)
        self.assertLessEqual(np.abs(geo["N"].reshape(-1, 3) - normals).max(), 5e-5)

    def test_main_imports_a_scan_end_to_end(self):
        points, faces = icosphere(4)
        with tempfile.TemporaryDirectory() as tmp:
            stl = os.path.join(tmp, "scan.stl")
            write_stl(stl, points, faces)
            stdout, stderr = io.StringIO(), io.StringIO()
            with redirect_stdout(stdout), redirect_stderr(stderr):
                self.assertEqual(stl2rib.main(["stl2rib.py", stl, tmp, "1280"]), 0)
            geo = read_rib(os.path.join(tmp, "statue.rib"))
        kept = geo["indices"].reshape(-1, 3)
        self.assertLessEqual(abs(len(kept) - 1280), 13)
        self.assertEqual(stderr.getvalue(), "")
        self.assertEqual(stdout.getvalue(), f"{len(geo['P']) // 3} vertices, {len(kept)} triangles\n")
        self.assertTrue((edge_counts(kept) == 2).all())
        self.assertEqual(euler_characteristic(kept), 2)
        upright = geo["P"].reshape(-1, 3)
        self.assertGreaterEqual(upright[:, 1].min(), 0.0)
        self.assertLess(upright[:, 1].min(), 0.05)
        self.assertGreater(upright[:, 1].max(), 19.95)
        self.assertLessEqual(upright[:, 1].max(), 20.0)
        self.assertTrue(facing_out(upright, kept, [0.0, 10.0, 0.0]).all())
        normals = geo["N"].reshape(-1, 3)
        self.assertLess(np.abs(np.linalg.norm(normals, axis=1) - 1).max(), 1e-3)
        self.assertGreater(np.einsum("ij,ij->i", normals, upright - [0.0, 10.0, 0.0]).min(), 0)

    def test_main_writes_the_relaxed_triangles_and_the_fitted_normals(self):
        points, faces = rippled()
        with tempfile.TemporaryDirectory() as tmp:
            stl = os.path.join(tmp, "scan.stl")
            write_stl(stl, points, faces)
            with redirect_stdout(io.StringIO()):
                self.assertEqual(stl2rib.main(["stl2rib.py", stl, tmp, "4000"]), 0)
            geo = read_rib(os.path.join(tmp, "statue.rib"))
            scan = stl2rib.load(stl)
        thinned = stl2rib.decimate(*scan, 4000)
        relaxed = stl2rib.relax(scan[0], scan[1], thinned, scan[2])
        self.assertFalse(np.array_equal(relaxed, thinned))
        used, expected = np.unique(relaxed, return_inverse=True)
        self.assertTrue(np.array_equal(geo["indices"], expected.ravel()))
        fitted = stl2rib.fit_normals(scan[0][used], scan[1][used], expected.reshape(-1, 3), *scan)
        self.assertGreater(np.abs(fitted - scan[1][used]).max(), 1e-2)
        self.assertLessEqual(np.abs(geo["N"].reshape(-1, 3) - fitted).max(), 5.1e-5)

    def test_main_warns_when_the_target_is_out_of_reach(self):
        points, faces = icosphere(2)
        with tempfile.TemporaryDirectory() as tmp:
            stl = os.path.join(tmp, "scan.stl")
            write_stl(stl, points, faces)
            stderr = io.StringIO()
            with redirect_stdout(io.StringIO()), redirect_stderr(stderr):
                self.assertEqual(stl2rib.main(["stl2rib.py", stl, tmp, str(2 * len(faces))]), 0)
        self.assertIn("warning:", stderr.getvalue())

    def test_main_without_arguments_prints_usage_and_exits_two(self):
        stderr = io.StringIO()
        with redirect_stderr(stderr):
            self.assertEqual(stl2rib.main(["stl2rib.py"]), 2)
        self.assertIn("usage:", stderr.getvalue())


if __name__ == "__main__":
    unittest.main()
