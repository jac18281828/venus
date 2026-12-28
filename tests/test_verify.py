import importlib.util
import io
import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
spec = importlib.util.spec_from_file_location("verify", os.path.join(ROOT, "tools", "verify.py"))
verify = importlib.util.module_from_spec(spec)
spec.loader.exec_module(verify)
stl2rib = verify.stl2rib
TETRAHEDRON = np.array([[0, 2, 1], [0, 1, 3], [0, 3, 2], [1, 2, 3]])
SAMPLES = 20000


def ball(rows=60, columns=120, radius=1.0):
    polar = np.arange(1, rows) * np.pi / rows
    around = np.arange(columns) * 2 * np.pi / columns
    p, a = np.meshgrid(polar, around, indexing="ij")
    middle = np.stack([np.sin(p) * np.cos(a), np.cos(p), np.sin(p) * np.sin(a)], axis=-1).reshape(-1, 3)
    points = radius * np.concatenate([[[0, 1, 0]], middle, [[0, -1, 0]]])
    faces = []
    for j in range(columns):
        k = (j + 1) % columns
        faces += [[0, 1 + k, 1 + j], [len(points) - 1, len(middle) - columns + 1 + j, len(middle) - columns + 1 + k]]
        for i in range(rows - 2):
            a, b, c, d = 1 + i * columns + j, 1 + i * columns + k, 1 + (i + 1) * columns + k, 1 + (i + 1) * columns + j
            faces += [[a, b, c], [a, c, d]]
    return points, points / radius, np.array(faces)


def tetrahedron(shift=0.0):
    return np.array([[0.0, 0, 0], [1, 0, 0], [0, 1, 0], [0, 0, 1]]) + shift


class SurfaceTest(unittest.TestCase):
    def test_a_closed_surface_has_no_fault(self):
        found = verify.surface(tetrahedron(), TETRAHEDRON)
        self.assertEqual({name: found[name] for name in verify.FAULTS}, dict.fromkeys(verify.FAULTS, 0))
        self.assertEqual((found["pieces"], found["Euler characteristic"]), (1, 2))

    def test_a_ring_has_euler_characteristic_zero(self):
        around, across = np.meshgrid(np.arange(8) * np.pi / 4, np.arange(6) * np.pi / 3, indexing="ij")
        ring = 2 + np.cos(across)
        points = np.stack([ring * np.cos(around), ring * np.sin(around), np.sin(across)], axis=-1).reshape(-1, 3)
        i, j = (x.ravel() for x in np.meshgrid(np.arange(8), np.arange(6), indexing="ij"))
        a, b, c, d = i * 6 + j, (i + 1) % 8 * 6 + j, (i + 1) % 8 * 6 + (j + 1) % 6, i * 6 + (j + 1) % 6
        found = verify.surface(points, np.concatenate([np.stack([a, b, c], axis=1), np.stack([a, c, d], axis=1)]))
        self.assertEqual((found["Euler characteristic"], found["open edges"], found["pinched vertices"]), (0, 0, 0))

    def test_a_missing_triangle_opens_three_edges(self):
        self.assertEqual(verify.surface(tetrahedron(), TETRAHEDRON[1:])["open edges"], 3)

    def test_a_triangle_wound_backwards_breaks_three_edges(self):
        faces = TETRAHEDRON.copy()
        faces[0] = faces[0, ::-1]
        self.assertEqual(verify.surface(tetrahedron(), faces)["winding breaks"], 3)

    def test_two_surfaces_that_meet_at_a_vertex_pinch_it(self):
        points = np.concatenate([tetrahedron(), -tetrahedron()])
        faces = np.concatenate([TETRAHEDRON, 4 + TETRAHEDRON[:, ::-1]])
        found = verify.surface(points, faces)
        self.assertEqual((found["pinched vertices"], found["open edges"], found["pieces"]), (1, 0, 1))

    def test_a_flap_crowds_an_edge(self):
        points = np.concatenate([tetrahedron(), [[1.0, 1, 1]]])
        found = verify.surface(points, np.concatenate([TETRAHEDRON, [[0, 1, 4]]]))
        self.assertEqual((found["crowded edges"], found["open edges"]), (1, 2))

    def test_repeated_and_empty_triangles_are_counted(self):
        found = verify.surface(tetrahedron(), np.concatenate([TETRAHEDRON, TETRAHEDRON[:1]]))
        self.assertEqual(found["repeated triangles"], 1)
        points = np.concatenate([tetrahedron(), [[0.5, 0, 0]]])
        self.assertEqual(verify.surface(points, np.concatenate([TETRAHEDRON, [[0, 4, 1]]]))["empty triangles"], 1)

    def test_vertices_split_at_one_position_count_as_one(self):
        points = tetrahedron()[TETRAHEDRON].reshape(-1, 3)
        found = verify.surface(points, np.arange(12).reshape(-1, 3))
        self.assertEqual((found["open edges"], found["pieces"], found["Euler characteristic"]), (0, 1, 2))

    def test_separate_surfaces_are_counted_as_pieces(self):
        points = np.concatenate([tetrahedron(), tetrahedron(5.0)])
        self.assertEqual(verify.surface(points, np.concatenate([TETRAHEDRON, 4 + TETRAHEDRON]))["pieces"], 2)


class MeasureTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.scan = ball()

    def failures(self, statue):
        scores, _, wrong = verify.measure(self.scan, statue, samples=SAMPLES)
        self.assertTrue(all(np.isfinite(score) for score in scores.values()))
        return {name for name, score in scores.items() if score > verify.LIMITS[name]}, wrong

    def test_the_scan_passes_against_itself(self):
        failures, wrong = self.failures(self.scan)
        self.assertEqual(failures, set())
        self.assertFalse(wrong.any())

    def test_a_statue_off_the_scan_fails_on_distance(self):
        points, normals, faces = self.scan
        failures, _ = self.failures((1.02 * points, normals, faces))
        self.assertIn("distance, 99%", failures)
        self.assertIn("distance, most", failures)

    def test_one_vertex_pulled_out_of_the_surface_fails(self):
        points, normals, faces = self.scan
        spiked = points.copy()
        spiked[500] *= 1.03
        failures, wrong = self.failures((spiked, normals, faces))
        self.assertLessEqual({"vertex off scan", "statue off scan"}, failures)
        self.assertTrue((faces[wrong] == 500).any())

    def test_a_vertex_moved_along_the_surface_is_not_the_scans(self):
        points, normals, faces = self.scan
        slid = points.copy()
        slid[500] = 0.9 * points[500] + 0.1 * points[501]
        failures, wrong = self.failures((slid, normals, faces))
        self.assertEqual(failures, {"vertex off scan"})
        self.assertTrue(np.array_equal(wrong, (faces == 500).any(axis=1)))

    def test_slivers_that_lean_from_the_surface_fail(self):
        points, normals, faces = self.scan
        crooked = points.copy()
        crooked[1:121] = points[0] + 0.02 * (points[1:121] - points[0])
        failures, _ = self.failures((crooked, stl2rib.unit(normals + [0.5, 0, 0]), faces))
        self.assertIn("slivers, %", failures)

    def test_shading_lost_in_the_carving_alone_fails_the_carved_limits(self):
        points, normals, faces = self.scan
        ridged = points * (1 + 0.02 * (np.abs(points[:, 1]) < 0.02))[:, None]
        carved_normals = stl2rib.vertex_normals(len(points), faces, stl2rib.facets(ridged, faces))
        scores, _, _ = verify.measure((ridged, carved_normals, faces), (ridged, normals, faces), samples=SAMPLES)
        for name in ("carved, 50%", "carved, 90%", "carved, 99%"):
            self.assertGreater(scores[name], verify.LIMITS[name])
        self.assertLess(scores["smooth, 50%"], verify.LIMITS["smooth, 50%"])

    def test_flat_shaded_facets_fail_though_the_shape_is_exact(self):
        points, _, faces = ball(24, 48)
        split = points[faces].reshape(-1, 3)
        flat = np.repeat(stl2rib.unit(stl2rib.facets(points, faces)), 3, axis=0)
        scores, _, _ = verify.measure((points, points, faces), (split, flat, np.arange(len(split)).reshape(-1, 3)), samples=SAMPLES)
        self.assertLess(scores["distance, 99%"], 1e-9)
        self.assertGreater(scores["smooth, 90%"], verify.LIMITS["smooth, 90%"])

    def test_one_small_dent_in_the_shading_fails_the_worst_cell_and_not_the_average(self):
        points, normals, faces = self.scan
        near = np.linalg.norm(points - [0, 0, 1], axis=1) < 0.12
        dented = normals.copy()
        dented[near] = stl2rib.unit(normals[near] + [0.4, 0, 0])
        failures, wrong = self.failures((points, dented, faces))
        self.assertIn("worst cell", failures)
        self.assertNotIn("smooth, 90%", failures)
        self.assertTrue(near[faces[wrong]].any(axis=1).all())

    def test_shading_that_matches_nothing_nearby_is_stray(self):
        points, normals, faces = self.scan
        turned = normals.copy()
        turned[500] = -normals[500]
        failures, wrong = self.failures((points, turned, faces))
        self.assertIn("stray shading, %", failures)
        self.assertTrue((faces[wrong] == 500).any())

    def test_a_long_thin_triangle_turned_from_the_surface_is_a_sliver(self):
        points = np.array([[0.0, 0, 0], [1, 0, 0], [0.5, 0.02, 0.01]])
        faces = np.array([[0, 1, 2]])
        self.assertGreater(verify.aspect(points, faces)[0], verify.THIN)
        normals = np.tile([0.0, 0, 1], (3, 1))
        self.assertGreater(stl2rib.strain(points, normals, faces)[0], verify.LEAN)
        self.assertAlmostEqual(verify.aspect(np.array([[0.0, 0, 0], [2, 0, 0], [1, 1, 0]]), faces)[0], 2.0)


class MainTest(unittest.TestCase):
    def test_main_passes_the_scan_and_fails_a_hole_or_bad_shading_in_red(self):
        points, _, faces = ball(30, 60)
        upright = points[:, [0, 2, 1]]
        facets = np.zeros(len(faces), dtype=stl2rib.FACET)
        facets["v"] = upright[faces[:, [0, 2, 1]]]
        facets["n"] = stl2rib.unit(stl2rib.facets(facets["v"].reshape(-1, 3).astype(float), np.arange(3 * len(faces)).reshape(-1, 3)))
        with tempfile.TemporaryDirectory() as tmp:
            stl = os.path.join(tmp, "scan.stl")
            with open(stl, "wb") as f:
                f.write(b"\0" * 80 + np.uint32(len(faces)).tobytes() + facets.tobytes())
            scan_points, scan_normals, scan_faces = stl2rib.load(stl)
            holed = scan_faces[np.linalg.norm(scan_points[scan_faces].mean(axis=1) - [0, 10, 10], axis=1) > 2]
            turned = scan_normals.copy()
            turned[500] = -turned[500]
            cases = (
                ("whole", scan_faces, scan_normals, 0, None),
                ("holed", holed, scan_normals, 1, "FAIL open edges"),
                ("turned", scan_faces, turned, 1, "FAIL stray shading"),
            )
            for name, kept, normals, expected, line in cases:
                with self.subTest(mesh=name):
                    rib, overlay = os.path.join(tmp, name + ".rib"), os.path.join(tmp, name + "-overlay.rib")
                    used, renumbered = np.unique(kept, return_inverse=True)
                    stl2rib.write_rib(rib, scan_points[used], normals[used], renumbered.reshape(-1, 3))
                    stdout = io.StringIO()
                    with redirect_stdout(stdout):
                        self.assertEqual(verify.main(["verify.py", stl, rib, overlay]), expected)
                    self.assertEqual("FAIL" in stdout.getvalue(), bool(expected))
                    self.assertIn(line or "PASS", stdout.getvalue())
                    with open(overlay) as f:
                        text = f.read()
                    self.assertNotIn("PointsPolygons []", text)
                    self.assertEqual(text.count("PointsPolygons"), 1 + expected)

    def test_main_without_arguments_prints_usage_and_exits_two(self):
        stderr = io.StringIO()
        with redirect_stderr(stderr):
            self.assertEqual(verify.main(["verify.py"]), 2)
        self.assertIn("usage:", stderr.getvalue())


if __name__ == "__main__":
    unittest.main()
