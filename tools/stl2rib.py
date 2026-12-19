"""Import the Birth of Venus statue scan from a binary STL as RIB geometry.

usage: uv run --no-project --with numpy --with pyfqmr==0.5.0 python -I \\
           tools/stl2rib.py STL OUTDIR [TRIANGLES]

Welds the STL's duplicated vertices, takes smooth normals from the scan's own facets, then decimates
by edge collapse with pyfqmr 0.5.0 to TRIANGLES triangles (default 900000), with a warning when the
count misses by more than 1%. Edge collapse keeps the surface connected; tests/test_import.py checks
that the statue is closed, with the scan's Euler characteristic. Each scan vertex goes to its
nearest output vertex, and an output vertex's normal is the normalised sum of the scan normals sent
to it, or its nearest scan vertex's normal when none were, so shading keeps detail the geometry
drops. The model is rotated from the STL's z-up to y-up, scaled to HEIGHT units tall, stood on y 0
and centred on x and z. Writes OUTDIR/statue.rib: one PointsPolygons with "P", "N" and "st". A
vertex's "st" is its horizontal direction from the y axis, (x, z) / r, scaled by 0.1 plus its
convexity in [0, 1]: how far it stands out of its surroundings within 0.6 units, along its normal,
as a share of the statue's own range. The marblescar shader reads both halves.
pyfqmr is imported by decimate alone; every other function needs only numpy.
"""
import importlib.util
import os
import struct
import sys

import numpy as np

HEIGHT = 20.0
AGGRESSIVENESS = 5
TRIANGLES = 900000
CONVEXITY_RADIUS = 0.6
CONVEXITY_STEP = 6
SPAN_FLOOR = 0.1
CONVEX_EPSILON = 1e-6
FACET = np.dtype([("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")])


def read_stl(path):
    with open(path, "rb") as f:
        f.seek(80)
        count = struct.unpack("<I", f.read(4))[0]
    facets = np.fromfile(path, dtype=FACET, count=count, offset=84)
    return facets["v"].reshape(-1, 3).astype(np.float64), facets["n"].astype(np.float64)


def weld(corners):
    points, inverse = np.unique(corners, axis=0, return_inverse=True)
    return points, inverse.reshape(-1, 3)


def vertex_normals(count, faces, facet_normals):
    normals = np.zeros((count, 3))
    for corner in range(3):
        np.add.at(normals, faces[:, corner], facet_normals)
    length = np.linalg.norm(normals, axis=1, keepdims=True)
    return normals / np.maximum(length, 1e-12)


def sibling(name):
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), name + ".py")
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def decimate(points, faces, target):
    import pyfqmr

    simplifier = pyfqmr.Simplify()
    simplifier.setMesh(points, faces)
    simplifier.simplify_mesh(target_count=target, aggressiveness=AGGRESSIVENESS, preserve_border=True, verbose=False)
    kept_points, kept_faces, _ = simplifier.getMesh()
    return kept_points, kept_faces.astype(np.int64)


def nearest_index(points, queries):
    if len(points) == 0:
        raise ValueError("no points to search")
    verify = sibling("verify")
    index = np.full(len(queries), -1)
    pending = np.arange(len(queries))
    cell = verify.GRID
    while len(pending):
        distance, found = verify.nearest(points, queries[pending], cell=cell)
        done = (found >= 0) & (distance <= cell)
        index[pending[done]] = found[done]
        pending = pending[~done]
        cell *= 2
    return index


def carry_normals(points, scan_points, scan_normals):
    owner = nearest_index(points, scan_points)
    summed = np.stack([np.bincount(owner, scan_normals[:, axis], len(points)) for axis in range(3)], axis=1)
    length = np.linalg.norm(summed, axis=1)
    bare = length < 1e-12
    if bare.any():
        summed[bare] = scan_normals[nearest_index(scan_points, points[bare])]
        length[bare] = np.linalg.norm(summed[bare], axis=1)
    return summed / np.maximum(length, 1e-12)[:, None]


def load(path):
    corners, facet_normals = read_stl(path)
    points, faces = weld(corners)
    faces = faces[:, [0, 2, 1]]
    upright = np.stack([points[:, 0], points[:, 2], points[:, 1]], axis=1)
    swapped = np.stack([facet_normals[:, 0], facet_normals[:, 2], facet_normals[:, 1]], axis=1)
    normals = vertex_normals(len(points), faces, swapped)
    upright[:, 1] -= upright[:, 1].min()
    upright *= HEIGHT / upright[:, 1].max()
    upright[:, 0] -= (upright[:, 0].max() + upright[:, 0].min()) / 2
    upright[:, 2] -= (upright[:, 2].max() + upright[:, 2].min()) / 2
    return upright, normals, faces


def convexity(points, normals, radius=CONVEXITY_RADIUS, step=CONVEXITY_STEP):
    unit_normals = normals / np.maximum(np.linalg.norm(normals, axis=1, keepdims=True), 1e-12)
    sample = points[::step]
    keys = np.floor(points / radius).astype(np.int64)
    sample_keys = np.floor(sample / radius).astype(np.int64)
    cells = {}
    for i, key in enumerate(map(tuple, sample_keys)):
        cells.setdefault(key, []).append(i)
    cells = {key: np.array(members) for key, members in cells.items()}
    order = np.lexsort(keys.T[::-1])
    bounds = np.flatnonzero(np.any(np.diff(keys[order], axis=0), axis=1)) + 1
    out = np.zeros(len(points))
    for group in np.split(order, bounds):
        k = keys[group[0]]
        near = [
            cells[(k[0] + dx, k[1] + dy, k[2] + dz)]
            for dx in (-1, 0, 1)
            for dy in (-1, 0, 1)
            for dz in (-1, 0, 1)
            if (k[0] + dx, k[1] + dy, k[2] + dz) in cells
        ]
        if not near:
            continue
        found = sample[np.concatenate(near)]
        offset = points[group][:, None, :] - found[None, :, :]
        weight = np.exp(-np.sum(offset * offset, axis=2) / (0.5 * radius * radius))
        centroid = weight @ found / np.maximum(weight.sum(axis=1), 1e-12)[:, None]
        out[group] = np.sum((points[group] - centroid) * unit_normals[group], axis=1) / (radius * radius)
    return out


def scar_st(points, normals):
    bulge = convexity(points, normals)
    positive = bulge[bulge > CONVEX_EPSILON]
    scale = np.percentile(positive, 75) if len(positive) else 1.0
    span = SPAN_FLOOR + np.clip(bulge / scale, 0, 2) / 2
    radius = np.hypot(points[:, 0], points[:, 2])
    safe = np.maximum(radius, 1e-12)
    s = np.where(radius > 1e-12, points[:, 0] / safe, 0.0)
    t = np.where(radius > 1e-12, points[:, 2] / safe, 1.0)
    return np.stack([s * span, t * span], axis=1)


def numbers(array, places):
    return " ".join(f"{x:.{places}f}" for x in array.ravel())


def write_rib(path, points, normals, st, faces):
    with open(path, "w") as out:
        out.write(
            f"## statue: {len(points)} vertices, {len(faces)} triangles; "
            "generated by tools/stl2rib.py\n"
        )
        out.write("PointsPolygons [" + " ".join(["3"] * len(faces)) + "] [")
        out.write(" ".join(map(str, faces.ravel())) + "]\n")
        out.write('"P" [' + numbers(points, 4) + "]\n")
        out.write('"N" [' + numbers(normals, 4) + "]\n")
        out.write('"st" [' + numbers(st, 5) + "]\n")


def main(argv):
    if len(argv) < 3:
        print("usage: python3 -I tools/stl2rib.py STL OUTDIR [TRIANGLES]", file=sys.stderr)
        return 2
    stl, outdir = argv[1], argv[2]
    target = int(argv[3]) if len(argv) > 3 else TRIANGLES
    upright, scan_normals, faces = load(stl)
    points, kept = decimate(upright, faces, target)
    if abs(len(kept) - target) > 0.01 * target:
        print(f"warning: {len(kept)} triangles is more than 1% from the target {target}", file=sys.stderr)
    normals = carry_normals(points, upright, scan_normals)
    write_rib(f"{outdir}/statue.rib", points, normals, scar_st(points, normals), kept)
    print(f"{len(points)} vertices, {len(kept)} triangles")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
