"""Import the Birth of Venus statue scan from a binary STL as RIB geometry.

usage: python3 -I tools/stl2rib.py STL OUTDIR [TRIANGLES]

Welds the STL's duplicated vertices, takes smooth normals from the scan's own facets, then
decimates by adaptive vertex clustering to about TRIANGLES triangles (default 450000). Clustering
starts from cells CELL wide and splits a cell into eight, up to LEVELS times, while the scan inside
it strays from the plane through its centroid by more than a tolerance, or while its normals face
apart, their mean shorter than COHERENCE or any one of them facing against it: curved and thin detail such as the face, the toes and the
cloth's edges clusters finely, and smooth skin coarsely. The tolerance is searched to meet the
triangle count, with a warning when the count misses it by more than 1%. A cell whose normals
still face apart at the finest level splits by the axis its skin faces most, so surfaces that face
apart, such as an arm and the chest it nearly touches, never weld into one vertex. A triangle that
clustering folds over to face against its own normals is dropped, and so is a second copy of a
triangle. Clusters carry the scan's normals, so shading keeps detail the geometry drops. The model
is rotated from the STL's z-up to y-up, scaled to HEIGHT units tall, stood on y 0 and centred on x
and z.
Writes OUTDIR/statue.rib: one PointsPolygons with "P", "N" and "st" (a cylinder around y).
"""
import math
import struct
import sys

import numpy as np

HEIGHT = 20.0
CELL = 0.8
LEVELS = 5
COHERENCE = 0.8
FACING_SLOTS = 7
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


def cluster_keys(points, normals, tolerance, cell=CELL):
    if len(points) == 0:
        raise ValueError("no points to cluster")
    lo = points.min(axis=0)
    span = np.floor((points.max(axis=0) - lo) / (cell / 2**LEVELS)).astype(np.int64) + 1
    keys = np.zeros(len(points), dtype=np.int64)
    active = np.arange(len(points))
    for level in range(LEVELS + 1):
        p, n = points[active], normals[active]
        cells = np.floor((p - lo) / (cell / 2**level)).astype(np.int64)
        key = ((level * span[0] + cells[:, 0]) * span[1] + cells[:, 1]) * span[2] + cells[:, 2]
        unique, inverse, counts = np.unique(key, return_inverse=True, return_counts=True)
        centre = np.stack([np.bincount(inverse, p[:, a], len(unique)) for a in range(3)], axis=1)
        summed = np.stack([np.bincount(inverse, n[:, a], len(unique)) for a in range(3)], axis=1)
        length = np.linalg.norm(summed, axis=1)
        plane = summed / np.maximum(length, 1e-12)[:, None]
        agree = np.ones(len(unique))
        np.minimum.at(agree, inverse, np.einsum("ij,ij->i", n, plane[inverse]))
        apart = (length / counts < COHERENCE) | (agree < 0)
        offset = np.abs(np.einsum("ij,ij->i", p - (centre / counts[:, None])[inverse], plane[inverse]))
        stray = np.zeros(len(unique))
        np.maximum.at(stray, inverse, offset)
        if level == LEVELS:
            dominant = np.argmax(np.abs(n), axis=1)
            facing = 2 * dominant + (n[np.arange(len(n)), dominant] < 0) + 1
            keys[active] = key * FACING_SLOTS + np.where(apart[inverse], facing, 0)
            break
        done = ~(apart | (stray > tolerance))[inverse]
        keys[active[done]] = key[done] * FACING_SLOTS
        active = active[~done]
    return keys


def cluster(points, normals, faces, tolerance, cell=CELL):
    unique, inverse, counts = np.unique(cluster_keys(points, normals, tolerance, cell), return_inverse=True, return_counts=True)
    merged = np.zeros((len(unique), 3))
    averaged = np.zeros((len(unique), 3))
    for axis in range(3):
        merged[:, axis] = np.bincount(inverse, points[:, axis], len(unique)) / counts
        averaged[:, axis] = np.bincount(inverse, normals[:, axis], len(unique))
    averaged /= np.maximum(np.linalg.norm(averaged, axis=1, keepdims=True), 1e-12)
    faces = inverse[faces]
    keep = (faces[:, 0] != faces[:, 1]) & (faces[:, 1] != faces[:, 2]) & (faces[:, 0] != faces[:, 2])
    faces = faces[keep]
    a, b, c = merged[faces[:, 0]], merged[faces[:, 1]], merged[faces[:, 2]]
    folded = np.einsum("ij,ij->i", np.cross(b - a, c - a), averaged[faces].sum(axis=1)) < 0
    faces = faces[~folded]
    first = np.argmin(faces, axis=1)
    turned = np.stack([faces[np.arange(len(faces)), (first + k) % 3] for k in range(3)], axis=1)
    _, single = np.unique(turned, axis=0, return_index=True)
    return merged, averaged, faces[np.sort(single)]


def decimate(points, normals, faces, target):
    lo, hi = 1e-4, 0.5
    result = None
    for _ in range(14):
        mid = math.sqrt(lo * hi)
        result = cluster(points, normals, faces, mid)
        if len(result[2]) > target:
            lo = mid
        else:
            hi = mid
    return result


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


def compact(points, normals, faces):
    used, inverse = np.unique(faces, return_inverse=True)
    return points[used], normals[used], inverse.reshape(-1, 3)


def cylinder_st(points):
    u = np.arctan2(points[:, 0], points[:, 2]) / (2 * math.pi) + 0.5
    v = points[:, 1] / HEIGHT
    return np.stack([u, v], axis=1)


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
    target = int(argv[3]) if len(argv) > 3 else 450000
    upright, normals, faces = load(stl)
    merged, averaged, kept = decimate(upright, normals, faces, target)
    if abs(len(kept) - target) > 0.01 * target:
        print(f"warning: {len(kept)} triangles is more than 1% from the target {target}", file=sys.stderr)
    merged, averaged, kept = compact(merged, averaged, kept)
    write_rib(f"{outdir}/statue.rib", merged, averaged, cylinder_st(merged), kept)
    print(f"{len(merged)} vertices, {len(kept)} triangles")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
