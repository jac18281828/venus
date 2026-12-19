"""Check an imported statue against the scan it came from, in both directions.

usage: python3 -I tools/verify.py STL STATUE.rib [OVERLAY.rib]

Loads the STL as tools/stl2rib.py does, upright and HEIGHT units tall, then measures the statue's
mesh against it. The scan's surface is its vertices, plus points every SPACING across those of its
facets longer than LARGE. Each triangle of the mesh is sampled at its centroid and three inner
points, and is flagged when a sample lies farther than STRAY from the scan's surface, or when the
triangle faces more than TURN degrees away from the scan there: a flap, a bridge or a step the scan
does not have. Each scan vertex is then measured to the mesh, sampled every SPACING along each
triangle, and is uncovered when no sample lies within GAP: a hole or a tear. Prints the flagged
share of the mesh's area, the uncovered scan vertices and the WORST unit cells by flagged area,
and exits 1 when the flagged area exceeds AREA_LIMIT or any scan vertex is uncovered. OVERLAY.rib,
if named, is a drop-in for geo/statue.rib that paints flagged triangles red and uncovered scan
triangles blue.
"""
import importlib.util
import os
import sys

import numpy as np



def sibling(name):
    spec = importlib.util.spec_from_file_location(name, os.path.join(os.path.dirname(os.path.abspath(__file__)), name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


stl2rib = sibling("stl2rib")
dress = sibling("dress")

STRAY = 0.02
TURN = 45.0
GAP = 0.03
SPACING = 0.02
LARGE = 0.05
GRID = 0.05
AREA_LIMIT = 0.0005
WORST = 10
INNER = np.array([[1 / 3, 1 / 3, 1 / 3], [2 / 3, 1 / 6, 1 / 6], [1 / 6, 2 / 3, 1 / 6], [1 / 6, 1 / 6, 2 / 3]])


def corners(points, faces):
    return points[faces[:, 0]], points[faces[:, 1]], points[faces[:, 2]]


def longest_edges(points, faces):
    a, b, c = corners(points, faces)
    return np.maximum.reduce([np.linalg.norm(b - a, axis=1), np.linalg.norm(c - b, axis=1), np.linalg.norm(a - c, axis=1)])


def unit_normals(points, faces):
    a, b, c = corners(points, faces)
    facet = np.cross(b - a, c - a)
    return facet / np.maximum(np.linalg.norm(facet, axis=1, keepdims=True), 1e-12)


def nearest(points, queries, cell=GRID, chunk=50000):
    distance = np.full(len(queries), np.inf)
    index = np.full(len(queries), -1)
    if len(points) == 0:
        return distance, index
    cells = np.floor(points / cell).astype(np.int64)
    lo = cells.min(axis=0) - 1
    span = cells.max(axis=0) - lo + 2

    def key(c):
        c = np.clip(c - lo, 0, span - 1)
        return (c[:, 0] * span[1] + c[:, 1]) * span[2] + c[:, 2]

    keys = key(cells)
    order = np.argsort(keys, kind="stable")
    unique, start, counts = np.unique(keys[order], return_index=True, return_counts=True)
    for first in range(0, len(queries), chunk):
        q = queries[first:first + chunk]
        qc = np.floor(q / cell).astype(np.int64)
        best = np.full(len(q), np.inf)
        which = np.full(len(q), -1)
        for offset in np.stack(np.meshgrid([-1, 0, 1], [-1, 0, 1], [-1, 0, 1]), axis=-1).reshape(-1, 3):
            k = key(qc + offset)
            slot = np.minimum(np.searchsorted(unique, k), len(unique) - 1)
            hit = np.nonzero(unique[slot] == k)[0]
            if len(hit) == 0:
                continue
            n = counts[slot[hit]]
            owner = np.repeat(hit, n)
            within = np.arange(n.sum()) - np.repeat(np.cumsum(n) - n, n)
            candidate = order[np.repeat(start[slot[hit]], n) + within]
            gap = q[owner] - points[candidate]
            d = np.einsum("ij,ij->i", gap, gap)
            sort = np.lexsort((d, owner))
            owner, d, candidate = owner[sort], d[sort], candidate[sort]
            head = np.r_[True, owner[1:] != owner[:-1]]
            owner, d, candidate = owner[head], d[head], candidate[head]
            better = d < best[owner]
            best[owner[better]] = d[better]
            which[owner[better]] = candidate[better]
        distance[first:first + chunk] = np.sqrt(best)
        index[first:first + chunk] = which
    return distance, index


def deviations(scan_points, scan_normals, scan_faces, points, faces):
    large = scan_faces[longest_edges(scan_points, scan_faces) > LARGE]
    inner, owner = surface_samples(scan_points, large)
    surface = np.concatenate([scan_points, inner])
    scan_normals = np.concatenate([scan_normals, unit_normals(scan_points, large)[owner]])
    a, b, c = corners(points, faces)
    facet = unit_normals(points, faces)
    stray = np.zeros(len(faces))
    turn = np.zeros(len(faces))
    for w in INNER:
        sample = w[0] * a + w[1] * b + w[2] * c
        distance, index = nearest(surface, sample)
        found = index >= 0
        index[~found] = 0
        plane = np.abs(np.einsum("ij,ij->i", sample - surface[index], scan_normals[index]))
        distance = np.where(found & (distance < GAP), plane, distance)
        stray = np.maximum(stray, distance)
        cosine = np.clip(np.einsum("ij,ij->i", facet, scan_normals[index]), -1, 1)
        turn = np.maximum(turn, np.where(found, np.degrees(np.arccos(cosine)), 180.0))
    return stray, turn


def surface_samples(points, faces):
    a, b, c = corners(points, faces)
    steps = np.clip(np.ceil(longest_edges(points, faces) / SPACING).astype(np.int64), 1, 64)
    samples = [np.zeros((0, 3))]
    owners = [np.zeros(0, dtype=np.int64)]
    for k in np.unique(steps):
        pick = steps == k
        i, j = np.meshgrid(np.arange(k + 1), np.arange(k + 1))
        inside = i + j <= k
        u, v = i[inside] / k, j[inside] / k
        w = 1 - u - v
        samples.append((w[None, :, None] * a[pick][:, None] + u[None, :, None] * b[pick][:, None] + v[None, :, None] * c[pick][:, None]).reshape(-1, 3))
        owners.append(np.repeat(np.nonzero(pick)[0], len(u)))
    return np.concatenate(samples), np.concatenate(owners)


def coverage(scan_points, points, faces):
    distance, _ = nearest(surface_samples(points, faces)[0], scan_points)
    return distance


def areas(points, faces):
    a, b, c = corners(points, faces)
    return np.linalg.norm(np.cross(b - a, c - a), axis=1) / 2


def write_overlay(path, points, normals, faces, flagged, scan_points, scan_faces, uncovered):
    def group(out, colour, positions, polygon, shading=None):
        if len(polygon) == 0:
            return
        used, inverse = np.unique(polygon, return_inverse=True)
        out.write(f"AttributeBegin\nColor [{colour}]\n")
        out.write(f"PointsPolygons [{' '.join(['3'] * len(polygon))}] [{' '.join(map(str, inverse.ravel()))}]\n")
        out.write(f'"P" [{stl2rib.numbers(positions[used], 4)}]\n')
        if shading is not None:
            out.write(f'"N" [{stl2rib.numbers(shading[used], 4)}]\n')
        out.write("AttributeEnd\n")

    with open(path, "w") as out:
        out.write("## verify overlay: flagged triangles red, uncovered scan triangles blue; generated by tools/verify.py\n")
        group(out, "0.9 0.89 0.87", points, faces[~flagged], normals)
        group(out, "0.9 0.05 0.05", points, faces[flagged], normals)
        group(out, "0.1 0.3 1", scan_points, scan_faces[uncovered[scan_faces].all(axis=1)])


def main(argv):
    if len(argv) < 3:
        print("usage: python3 -I tools/verify.py STL STATUE.rib [OVERLAY.rib]", file=sys.stderr)
        return 2
    scan_points, scan_normals, scan_faces = stl2rib.load(argv[1])
    points, normals, faces = dress.read_mesh(argv[2])
    if len(faces) == 0:
        print(f"no triangles in {argv[2]}", file=sys.stderr)
        return 2
    stray, turn = deviations(scan_points, scan_normals, scan_faces, points, faces)
    flagged = (stray > STRAY) | (turn > TURN)
    area = areas(points, faces)
    share = area[flagged].sum() / area.sum()
    uncovered = coverage(scan_points, points, faces) > GAP
    print(f"{len(faces)} triangles, {flagged.sum()} flagged: {100 * share:.2f}% of the area (limit {100 * AREA_LIMIT:.2f}%)")
    print(f"{len(scan_points)} scan vertices, {uncovered.sum()} uncovered")
    centre = points[faces[flagged]].mean(axis=1)
    cells, inverse = np.unique(np.floor(centre).astype(np.int64), axis=0, return_inverse=True)
    total = np.bincount(inverse.ravel(), area[flagged], len(cells))
    for i in np.argsort(-total)[:WORST]:
        x, y, z = cells[i]
        print(f"  flagged {total[i]:.4f} in x {x}..{x + 1} y {y}..{y + 1} z {z}..{z + 1}")
    if uncovered.any():
        cells, counts = np.unique(np.floor(scan_points[uncovered]).astype(np.int64), axis=0, return_counts=True)
        for i in np.argsort(-counts)[:WORST]:
            x, y, z = cells[i]
            print(f"  uncovered {counts[i]} in x {x}..{x + 1} y {y}..{y + 1} z {z}..{z + 1}")
    if len(argv) > 3:
        write_overlay(argv[3], points, normals, faces, flagged, scan_points, scan_faces, uncovered)
    return 0 if share <= AREA_LIMIT and not uncovered.any() else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
