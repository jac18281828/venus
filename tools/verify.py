"""Check an imported statue against the scan it came from: closed, true to its shape and true to its shading.

usage: uv run --no-project --with numpy --with scipy python -I tools/verify.py STL STATUE.rib [OVERLAY.rib]

Loads the STL as tools/stl2rib.py does, upright and HEIGHT units tall, and holds the statue to three
kinds of limit. It prints each measure beside its limit and exits 1 when any fails.

Surface. Vertices at one position count as one. Every edge must lie in exactly two triangles that
wind the same way, no vertex may join two surfaces, no triangle may be empty or appear twice, and the
pieces and the Euler characteristic must be the scan's. A statue that passes has no hole.

Shape and shading. SAMPLES points are scattered over the scan by area. Each is matched with the
closest point on the statue, and measured by its distance and by the angle between the scan's smooth
normal and the statue's interpolated "N", which is what the light sees. "smooth" covers the calm
skin; "carved" covers places where a scan facet turns more than stl2rib.CARVED degrees from the
smooth normal. "worst cell" is the 95th percentile inside the worst cube CELL wide, so a small fault
cannot hide in the average; it skips cells with fewer than CROWD samples, which read as noise.

The same is asked the other way, so nothing the scan lacks can stand out from the statue. "vertex off
scan" is the farthest any vertex lies from a scan vertex, and "statue off scan" the farthest any of
VIEWPOINTS on any triangle lies from the scan's surface.

Marks. "stray shading" is the share of the statue's area whose shading turns more than STRAY degrees
from everything in the scan nearby. "slivers" is the share of triangles more than THIN times as long
as they are high that also turn more than LEAN degrees from the normal at a corner; those show as
dark streaks.

OVERLAY.rib, if named, is a drop-in for geo/statue.rib that paints the triangles behind any mark or
large error red.
"""
import importlib.util
import os
import sys

import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from scipy.spatial import cKDTree


def sibling(name):
    spec = importlib.util.spec_from_file_location(name, os.path.join(os.path.dirname(os.path.abspath(__file__)), name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


stl2rib = sibling("stl2rib")
dress = sibling("dress")

SAMPLES = 600000
CELL = 0.5
CROWD = 60
STRAY = 25.0
THIN = 12.0
LEAN = 15.0
EMPTY = 1e-9
LIMITS = {
    "distance, 99%": 0.004,
    "distance, most": 0.01,
    "vertex off scan": 0.0001,
    "statue off scan": 0.01,
    "smooth, 50%": 0.5,
    "smooth, 90%": 1.2,
    "smooth, 99%": 2.5,
    "carved, 50%": 0.8,
    "carved, 90%": 2.5,
    "carved, 99%": 5.0,
    "worst cell": 4.5,
    "stray shading, %": 0.001,
    "slivers, %": 0.1,
}
FAULTS = ("open edges", "crowded edges", "winding breaks", "pinched vertices", "empty triangles", "repeated triangles")
VIEWPOINTS = np.array([[1 / 3, 1 / 3, 1 / 3], [0.7, 0.15, 0.15], [0.15, 0.7, 0.15], [0.15, 0.15, 0.7]])


def surface(points, faces):
    welded, inverse = np.unique(points, axis=0, return_inverse=True)
    faces = inverse.ravel()[faces]
    count, size = len(welded), len(faces)
    edges = stl2rib.edges_of(faces)
    keys = edges.min(axis=1) * count + edges.max(axis=1)
    names, inverse, uses = np.unique(keys, return_inverse=True, return_counts=True)
    inverse = inverse.ravel()
    turn = np.bincount(inverse, np.where(edges[:, 0] < edges[:, 1], 1, -1))
    paired = uses == 2
    order = np.argsort(inverse, kind="stable")
    first = np.cumsum(uses) - uses
    one, two = order[first[paired]], order[first[paired] + 1]

    def corner(edge, vertex):
        face = edge % size
        return size * (faces[face] == vertex[:, None]).argmax(axis=1) + face

    ends = names[paired] // count, names[paired] % count
    here = np.concatenate([corner(one, end) for end in ends])
    there = np.concatenate([corner(two, end) for end in ends])
    fans = connected_components(coo_matrix((np.ones(len(here)), (here, there)), shape=(3 * size, 3 * size)), directed=False)[0]
    links = coo_matrix((np.ones(len(edges)), (edges[:, 0], edges[:, 1])), shape=(count, count))
    used = len(np.unique(faces))
    return {
        "open edges": int((uses == 1).sum()),
        "crowded edges": int((uses > 2).sum()),
        "winding breaks": int((paired & (turn != 0)).sum()),
        "pinched vertices": int(fans - used),
        "empty triangles": int((np.linalg.norm(stl2rib.facets(welded, faces), axis=1) / 2 < EMPTY).sum()),
        "repeated triangles": int(size - len(np.unique(np.sort(faces, axis=1), axis=0))),
        "pieces": int(connected_components(links, directed=False)[0] - (count - used)),
        "Euler characteristic": int(used - len(names) + size),
    }


def aspect(points, faces):
    corners = points[faces]
    longest = np.max([np.linalg.norm(corners[:, i] - corners[:, i - 1], axis=1) for i in range(3)], axis=0)
    return longest ** 2 / np.maximum(np.linalg.norm(stl2rib.facets(points, faces), axis=1), 1e-20)


def off_scan(scan_points, scan_faces, points, faces):
    corners = points[faces]
    places = np.concatenate([np.einsum("i,jik->jk", weights, corners) for weights in VIEWPOINTS])
    distance, _, _ = stl2rib.closest(places, scan_points, scan_faces, candidates=6)
    vertex, _ = cKDTree(scan_points).query(points, workers=-1)
    return vertex[faces].max(axis=1), distance.reshape(len(VIEWPOINTS), -1).max(axis=0)


def stray_shading(scan_points, scan_normals, scan_faces, points, normals, faces):
    tree = cKDTree(scan_points[scan_faces].mean(axis=1))
    facing = stl2rib.unit(stl2rib.facets(scan_points, scan_faces))
    near = min(16, len(scan_faces))
    turn = np.zeros(len(faces))
    for weights in VIEWPOINTS:
        place = np.einsum("i,jik->jk", weights, points[faces])
        shade = stl2rib.unit(np.einsum("i,jik->jk", weights, normals[faces]))
        _, found = tree.query(place, near, workers=-1)
        found = found.reshape(len(faces), near)
        flat = np.einsum("ijk,ik->ij", facing[found], shade).max(axis=1)
        smooth = np.einsum("ijk,ik->ij", scan_normals[scan_faces[found]].reshape(len(faces), -1, 3), shade).max(axis=1)
        turn = np.maximum(turn, stl2rib.degrees(np.maximum(flat, smooth)))
    return turn > STRAY


def worst_cell(places, error):
    cells, inverse = np.unique(np.floor(places / CELL).astype(np.int64), axis=0, return_inverse=True)
    inverse = inverse.ravel()
    order = np.lexsort((error, inverse))
    counts = np.bincount(inverse)
    first = np.cumsum(counts) - counts
    high = np.where(counts >= CROWD, error[order][first + (0.95 * (counts - 1)).astype(np.int64)], 0)
    return high.max(), cells[high.argmax()] * CELL


def measure(scan, statue, samples=SAMPLES):
    scan_points, scan_normals, scan_faces = scan
    points, normals, faces = statue
    places, target, source = stl2rib.scatter(scan_points, scan_normals, scan_faces, samples, seed=1)
    distance, owner, weights = stl2rib.closest(places, points, faces)
    shade = stl2rib.shade_at(normals, faces[owner], weights)
    error = stl2rib.degrees((shade * target).sum(axis=1))
    rough = stl2rib.roughness(scan_points, scan_normals, scan_faces)
    carved = rough[scan_faces[source]].max(axis=1) > stl2rib.CARVED
    stray = stray_shading(*scan, *statue)
    vertex, off = off_scan(scan_points, scan_faces, points, faces)
    area = np.linalg.norm(stl2rib.facets(points, faces), axis=1)
    slivers = (aspect(points, faces) > THIN) & (stl2rib.strain(points, normals, faces) > LEAN)
    cell, where = worst_cell(places, error)

    def percentile(values, share):
        return float(np.percentile(values, share)) if len(values) else 0.0

    scores = {
        "distance, 99%": percentile(distance, 99),
        "distance, most": float(distance.max()),
        "vertex off scan": float(vertex.max()),
        "statue off scan": float(off.max()),
        "smooth, 50%": percentile(error[~carved], 50),
        "smooth, 90%": percentile(error[~carved], 90),
        "smooth, 99%": percentile(error[~carved], 99),
        "carved, 50%": percentile(error[carved], 50),
        "carved, 90%": percentile(error[carved], 90),
        "carved, 99%": percentile(error[carved], 99),
        "worst cell": float(cell),
        "stray shading, %": float(100 * area[stray].sum() / area.sum()),
        "slivers, %": float(100 * slivers.mean()),
    }
    wrong = np.zeros(len(faces), dtype=bool)
    limit = np.where(carved, LIMITS["carved, 99%"], LIMITS["smooth, 99%"])
    wrong[owner[(error > 2 * limit) | (distance > LIMITS["distance, most"])]] = True
    wrong |= (vertex > LIMITS["vertex off scan"]) | (off > LIMITS["statue off scan"])
    return scores, where, wrong | stray | slivers


def write_overlay(path, points, normals, faces, wrong):
    with open(path, "w") as out:
        out.write("## verify overlay: triangles behind a mark or large error in red; generated by tools/verify.py\n")
        for colour, group in (("0.9 0.89 0.87", faces[~wrong]), ("0.9 0.05 0.05", faces[wrong])):
            if len(group) == 0:
                continue
            used, inverse = np.unique(group, return_inverse=True)
            out.write(f"AttributeBegin\nColor [{colour}]\n")
            out.write(f"PointsPolygons [{' '.join(['3'] * len(group))}] [{' '.join(map(str, inverse.ravel()))}]\n")
            out.write(f'"P" [{stl2rib.numbers(points[used], 4)}]\n"N" [{stl2rib.numbers(normals[used], 4)}]\nAttributeEnd\n')


def main(argv):
    if len(argv) < 3:
        print("usage: python3 -I tools/verify.py STL STATUE.rib [OVERLAY.rib]", file=sys.stderr)
        return 2
    scan = stl2rib.load(argv[1])
    statue = dress.read_mesh(argv[2])
    if len(statue[2]) == 0:
        print(f"no triangles in {argv[2]}", file=sys.stderr)
        return 2
    wanted, found = surface(scan[0], scan[2]), surface(statue[0], statue[2])
    wanted.update(dict.fromkeys(FAULTS, 0))
    scores, where, wrong = measure(scan, statue)
    failed = 0
    print(f"{len(statue[2])} triangles, {len(statue[0])} vertices")
    for name, value in found.items():
        ok = value == wanted[name]
        failed += not ok
        print(f"  {'ok  ' if ok else 'FAIL'} {name:22} {value:>10}   must be {wanted[name]}")
    for name, value in scores.items():
        ok = value <= LIMITS[name]
        failed += not ok
        print(f"  {'ok  ' if ok else 'FAIL'} {name:22} {value:>10.5f}   at most {LIMITS[name]}")
    print("  worst cell starts at x {:g} y {:g} z {:g}".format(*where))
    if len(argv) > 3:
        write_overlay(argv[3], *statue, wrong)
    print("FAIL" if failed else "PASS")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
