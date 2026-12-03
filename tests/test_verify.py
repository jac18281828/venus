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


def sheet(n=100, step=0.01):
    xs, ys = np.meshgrid(np.arange(n + 1) * step, np.arange(n + 1) * step)
    points = np.stack([xs.ravel(), ys.ravel(), 0.03 * np.sin(xs.ravel() * 6)], axis=1)
    faces = []
    for j in range(n):
        for i in range(n):
            a = j * (n + 1) + i
            faces += [[a, a + 1, a + n + 2], [a, a + n + 2, a + n + 1]]
    faces = np.array(faces)
    a, b, c = points[faces[:, 0]], points[faces[:, 1]], points[faces[:, 2]]
    return points, stl2rib.vertex_normals(len(points), faces, np.cross(b - a, c - a)), faces


class VerifyTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.scan = sheet()
        points, normals, faces = stl2rib.cluster(*cls.scan, 0.002, cell=0.4)
        cls.mesh = stl2rib.compact(points, normals, faces)
        cls.inside = (np.abs(cls.scan[0][:, :2] - 0.5) < 0.35).all(axis=1)

    def test_a_faithful_mesh_has_no_flags_and_no_holes(self):
        points, _, faces = self.mesh
        stray, turn = verify.deviations(*self.scan, points, faces)
        self.assertLess(stray.max(), verify.STRAY)
        self.assertLess(turn.max(), verify.TURN)
        self.assertLess(verify.coverage(self.scan[0], points, faces)[self.inside].max(), verify.GAP)

    def test_a_flap_the_scan_does_not_have_is_flagged(self):
        points, _, faces = self.mesh
        flap = np.array([[0.5, 0.5, 0.0], [0.6, 0.5, 0.0], [0.55, 0.5, 0.2]])
        points = np.concatenate([points, flap])
        faces = np.concatenate([faces, [[len(points) - 3, len(points) - 2, len(points) - 1]]])
        stray, turn = verify.deviations(*self.scan, points, faces)
        self.assertGreater(stray[-1], verify.STRAY)
        self.assertGreater(turn[-1], verify.TURN)
        self.assertLess(stray[:-1].max(), verify.STRAY)

    def test_a_triangle_wound_against_the_scan_is_flagged(self):
        points, _, faces = self.mesh
        faces = np.concatenate([faces, faces[len(faces) // 2][None, ::-1]])
        stray, turn = verify.deviations(*self.scan, points, faces)
        self.assertLess(stray[-1], verify.STRAY)
        self.assertGreater(turn[-1], verify.TURN)
        self.assertLess(turn[:-1].max(), verify.TURN)

    def test_main_passes_a_faithful_mesh_and_fails_one_with_a_hole(self):
        points, _, faces = sheet(20, 0.05)
        upright = np.stack([points[:, 0], points[:, 2], points[:, 1]], axis=1)
        facets = np.zeros(len(faces), dtype=stl2rib.FACET)
        facets["v"] = upright[faces[:, [0, 2, 1]]]
        with tempfile.TemporaryDirectory() as tmp:
            stl = os.path.join(tmp, "scan.stl")
            with open(stl, "wb") as f:
                f.write(b"\0" * 80 + np.uint32(len(faces)).tobytes() + facets.tobytes())
            scan_points, scan_normals, scan_faces = stl2rib.load(stl)
            centre = scan_points[scan_faces].mean(axis=1)
            hole = np.linalg.norm(centre[:, [0, 1]] - [0, 10], axis=1) < 3
            for name, kept, expected in (("whole", scan_faces, 0), ("holed", scan_faces[~hole], 1)):
                with self.subTest(mesh=name):
                    rib = os.path.join(tmp, name + ".rib")
                    overlay = os.path.join(tmp, name + "-overlay.rib")
                    stl2rib.write_rib(rib, scan_points, scan_normals, stl2rib.cylinder_st(scan_points), kept)
                    with redirect_stdout(io.StringIO()):
                        self.assertEqual(verify.main(["verify.py", stl, rib, overlay]), expected)
                    with open(overlay) as f:
                        text = f.read()
                    self.assertNotIn("PointsPolygons []", text)
                    self.assertEqual(text.count("PointsPolygons"), 1 + expected)

    def test_a_hole_leaves_scan_vertices_uncovered(self):
        points, _, faces = self.mesh
        centre = points[faces].mean(axis=1)
        hole = np.linalg.norm(centre[:, :2] - 0.5, axis=1) < 0.1
        uncovered = (verify.coverage(self.scan[0], points, faces[~hole]) > verify.GAP) & self.inside
        self.assertGreater(uncovered.sum(), 0)
        self.assertLess(np.linalg.norm(self.scan[0][uncovered, :2] - 0.5, axis=1).max(), 0.15)

    def test_nearest_finds_the_closest_point(self):
        rng = np.random.default_rng(5)
        points = rng.uniform(0, 1, size=(2000, 3))
        queries = rng.uniform(0, 1, size=(300, 3))
        distance, index = verify.nearest(points, queries, cell=0.2)
        brute = np.linalg.norm(queries[:, None] - points[None], axis=2)
        close = brute.min(axis=1) < 0.2
        self.assertTrue(np.allclose(distance[close], brute.min(axis=1)[close]))
        self.assertTrue((index[close] == brute.argmin(axis=1)[close]).all())

    def test_main_without_arguments_prints_usage_and_exits_two(self):
        stderr = io.StringIO()
        with redirect_stderr(stderr):
            self.assertEqual(verify.main(["verify.py"]), 2)
        self.assertIn("usage:", stderr.getvalue())


if __name__ == "__main__":
    unittest.main()
