"""Import the Birth of Venus statue scan from a binary STL as RIB geometry.

usage: uv run --no-project --with numpy --with scipy --with meshoptimizer==0.2.30a0 python -I \\
           tools/stl2rib.py STL OUTDIR [TRIANGLES]

Welds the STL's duplicated vertices, takes smooth normals from the scan's own facets, then thins the
scan to TRIANGLES triangles (default 540000) in three steps.

decimate collapses edges with meshoptimizer, which weighs the change in the normals along with the
change in shape, so triangles go where the curvature changes and leave the calm skin. It holds every
scan vertex where a facet turns more than CARVED degrees from the smooth normal: the hairline, lids,
lips and ears keep all of the scan's own vertices and nearly all the triangles among them. It holds
the scan around any edge a collapse would pinch and goes again, so the surface stays closed. It
calls the library through ctypes, because the 0.2.30a0 package declares no argument types for this
function and its own wrapper crashes.
relax flips the edges of stretched triangles, those turned more than STRAIN degrees from the normal
at a corner. It flips no edge between two of the scan's own triangles.
fit_normals solves for the one normal per vertex that best matches the scan's smooth shading across
every triangle.

A warning follows when the count misses TRIANGLES by more than 1%. The vertices are scan vertices,
unmoved. The model is rotated from the STL's z-up to y-up, scaled to HEIGHT units tall, stood on y 0
and centred on x and z. Writes OUTDIR/statue.rib: one PointsPolygons with "P" and "N".
"""
import ctypes
import struct
import sys

import numpy as np
from scipy.sparse import csr_matrix, identity
from scipy.sparse.linalg import cg
from scipy.spatial import cKDTree

HEIGHT = 20.0
TRIANGLES = 540000
CARVED = 8.0
SHADING = 8.0
STRAIN = 8.0
DRIFT = 0.0025
SLIVER = 4e-6
ATTEMPTS = 6
ROUNDS = 40
SAMPLES = 1600000
STIFFNESS = 0.15
RESIDUAL = 1e-4
SPACING = 0.02
LOCK_BORDER = 1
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


def unit(vectors):
    return vectors / np.maximum(np.linalg.norm(vectors, axis=-1, keepdims=True), 1e-20)


def facets(points, faces):
    a, b, c = points[faces[:, 0]], points[faces[:, 1]], points[faces[:, 2]]
    return np.cross(b - a, c - a)


def degrees(cosine):
    return np.degrees(np.arccos(np.clip(cosine, -1, 1)))


def vertex_normals(count, faces, facet_normals):
    normals = np.zeros((count, 3))
    for corner in range(3):
        np.add.at(normals, faces[:, corner], facet_normals)
    length = np.linalg.norm(normals, axis=1, keepdims=True)
    return normals / np.maximum(length, 1e-12)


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


def strain(points, normals, faces):
    facing = unit(facets(points, faces))
    return degrees(np.einsum("ijk,ik->ij", normals[faces], facing).min(axis=1))


def roughness(points, normals, faces):
    facing = unit(facets(points, faces))
    turn = degrees(np.einsum("ijk,ik->ij", normals[faces], facing))
    widest = np.zeros(len(points))
    np.maximum.at(widest, faces.ravel(), turn.ravel())
    return widest


def edges_of(faces):
    return np.concatenate([faces[:, [0, 1]], faces[:, [1, 2]], faces[:, [2, 0]]])


def shade_at(normals, corners, weights):
    return unit((weights[:, :, None] * normals[corners]).sum(axis=1))


def edge_uses(faces, count):
    edges = np.sort(edges_of(faces), axis=1)
    return np.unique(edges[:, 0] * count + edges[:, 1], return_counts=True)


def simplify(points, normals, faces, target, held):
    from meshoptimizer._loader import lib

    indices = faces.ravel().astype(np.uint32)
    kept = np.zeros(indices.size, np.uint32)
    positions = points.astype(np.float32, order="C")
    attributes = normals.astype(np.float32, order="C")
    weights = np.full(3, SHADING, np.float32)
    locks = held.astype(np.uint8)
    pointer, size = ctypes.c_void_p, ctypes.c_size_t
    call = lib.meshopt_simplifyWithAttributes
    call.restype = size
    call.argtypes = [
        pointer, pointer, size, pointer, size, size, pointer, size, pointer, size, pointer, size,
        ctypes.c_float, ctypes.c_uint, pointer,
    ]
    count = call(
        kept.ctypes.data, indices.ctypes.data, indices.size, positions.ctypes.data, len(points), 12,
        attributes.ctypes.data, 12, weights.ctypes.data, 3, locks.ctypes.data, 3 * target, 1.0, LOCK_BORDER, None,
    )
    return kept[:count].astype(np.int64).reshape(-1, 3)


def pinched_edges(kept, rim, count):
    keys, uses = edge_uses(kept, count)
    return keys[(uses > 2) | ((uses == 1) & ~np.isin(keys, rim))]


def around(vertices, faces, count, rings=3):
    near = np.zeros(count, dtype=bool)
    near[vertices] = True
    for _ in range(rings):
        near[faces[near[faces].any(axis=1)].ravel()] = True
    return near


def decimate(points, normals, faces, target):
    if target >= len(faces):
        return faces.copy()
    count = len(points)
    keys, uses = edge_uses(faces, count)
    rim = keys[uses == 1]
    held = roughness(points, normals, faces) > CARVED
    for _ in range(ATTEMPTS):
        kept = simplify(points, normals, faces, target, held)
        pinched = pinched_edges(kept, rim, count)
        if len(pinched) == 0:
            return kept
        held |= around(np.concatenate([pinched // count, pinched % count]), faces, count)
    raise RuntimeError(f"{len(pinched)} edges stay open or pinched after {ATTEMPTS} attempts")


def rows_in(rows, table):
    order = np.dtype([("a", np.int64), ("b", np.int64), ("c", np.int64)])
    rows, table = (np.ascontiguousarray(np.sort(x, axis=1), dtype=np.int64).view(order).ravel() for x in (rows, table))
    return np.isin(rows, table)


class EdgeIndex:
    def __init__(self, faces, count):
        self.count = count
        self.edges = edges_of(faces)
        keys = self.edges[:, 0] * count + self.edges[:, 1]
        self.order = np.argsort(keys, kind="stable")
        self.keys = keys[self.order]

    def find(self, a, b):
        wanted = a * self.count + b
        slot = np.minimum(np.searchsorted(self.keys, wanted), len(self.keys) - 1)
        return np.where(self.keys[slot] == wanted, self.order[slot], -1)


def strained_pairs(index, faces, tension, original):
    size = len(faces)
    edge = np.nonzero(index.edges[:, 0] < index.edges[:, 1])[0]
    twin = index.find(index.edges[edge, 1], index.edges[edge, 0])
    left, right = edge % size, twin % size
    worst = np.maximum(tension[left], tension[right])
    use = (twin >= 0) & (worst > STRAIN) & ~(original[left] & original[right])
    left, right = left[use], right[use]
    a, b = index.edges[edge[use]].T
    c = faces[left].sum(axis=1) - a - b
    d = faces[right].sum(axis=1) - a - b
    return left, right, np.stack([a, b, c, d], axis=1), worst[use]


def drift(places, points, normals, tree):
    _, nearest = tree.query(places, workers=-1)
    return np.abs(((places - points[nearest]) * normals[nearest]).sum(axis=1))


def independent(corners, count):
    rank = np.arange(len(corners))
    best = np.full(count, len(corners))
    np.minimum.at(best, corners.ravel(), np.repeat(rank, 4))
    return (best[corners] == rank[:, None]).all(axis=1)


def choose_flips(points, normals, index, corners, worst, tree):
    a, b, c, d = corners.T
    first, second = corners[:, [0, 3, 2]], corners[:, [3, 1, 2]]
    better = np.maximum(strain(points, normals, first), strain(points, normals, second))
    smallest = np.minimum(*(np.linalg.norm(facets(points, x), axis=1) for x in (first, second)))
    free = (c != d) & (index.find(c, d) < 0) & (index.find(d, c) < 0)
    pick = np.nonzero(free & (better < worst - 1) & (smallest > SLIVER))[0]
    before = drift((points[a[pick]] + points[b[pick]]) / 2, points, normals, tree)
    after = drift((points[c[pick]] + points[d[pick]]) / 2, points, normals, tree)
    pick = pick[after <= np.maximum(before, DRIFT)]
    pick = pick[np.argsort(better[pick] - worst[pick], kind="stable")]
    pick = pick[independent(corners[pick], len(points))]
    return pick, first[pick], second[pick]


def relax(points, normals, faces, scan_faces):
    faces = faces.copy()
    original = rows_in(faces, scan_faces)
    tree = cKDTree(points)
    for _ in range(ROUNDS):
        index = EdgeIndex(faces, len(points))
        left, right, corners, worst = strained_pairs(index, faces, strain(points, normals, faces), original)
        pick, first, second = choose_flips(points, normals, index, corners, worst, tree)
        if len(pick) == 0:
            break
        faces[left[pick]], faces[right[pick]] = first, second
        original[left[pick]] = original[right[pick]] = False
    return faces


def surface_samples(points, faces, spacing=SPACING):
    a, b, c = points[faces[:, 0]], points[faces[:, 1]], points[faces[:, 2]]
    longest = np.maximum.reduce([np.linalg.norm(x - y, axis=1) for x, y in ((a, b), (b, c), (c, a))])
    steps = np.clip(np.ceil(longest / spacing).astype(np.int64), 1, 64)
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


def project(queries, corners):
    a, b, c = corners[:, 0], corners[:, 1], corners[:, 2]
    e, f, g = b - a, c - a, queries - a
    ee, ef, ff, ge, gf = ((x * y).sum(axis=1) for x, y in ((e, e), (e, f), (f, f), (g, e), (g, f)))
    scale = np.maximum(ee * ff - ef * ef, 1e-30)
    v, w = (ff * ge - ef * gf) / scale, (ee * gf - ef * ge) / scale
    weights = np.stack([1 - v - w, v, w], axis=1)
    distance = np.linalg.norm(queries - (weights[:, :, None] * corners).sum(axis=1), axis=1)
    distance[(weights < 0).any(axis=1)] = np.inf
    for start in range(3):
        end = (start + 1) % 3
        edge = corners[:, end] - corners[:, start]
        along = ((queries - corners[:, start]) * edge).sum(axis=1) / np.maximum((edge * edge).sum(axis=1), 1e-30)
        along = np.clip(along, 0, 1)
        reach = np.linalg.norm(queries - corners[:, start] - along[:, None] * edge, axis=1)
        better = reach < distance
        distance[better] = reach[better]
        weights[better] = 0
        weights[better, start] = 1 - along[better]
        weights[better, end] = along[better]
    return distance, weights


def closest(queries, points, faces, candidates=8):
    samples, owners = surface_samples(points, faces)
    candidates = min(candidates, len(samples))
    _, found = cKDTree(samples).query(queries, candidates, workers=-1)
    tried = np.sort(owners[found].reshape(len(queries), candidates), axis=1)
    distance = np.full(len(queries), np.inf)
    weights = np.zeros((len(queries), 3))
    owner = np.zeros(len(queries), dtype=np.int64)
    for turn in range(candidates):
        fresh = np.nonzero((turn == 0) | (tried[:, turn] != tried[:, turn - 1]))[0]
        face = tried[fresh, turn]
        reach, share = project(queries[fresh], points[faces[face]])
        better = reach < distance[fresh]
        distance[fresh[better]] = reach[better]
        weights[fresh[better]] = share[better]
        owner[fresh[better]] = face[better]
    return distance, owner, weights


def scatter(points, normals, faces, count, seed):
    rng = np.random.default_rng(seed)
    area = np.linalg.norm(facets(points, faces), axis=1)
    face = rng.choice(len(faces), count, p=area / area.sum())
    root, along = np.sqrt(rng.random(count)), rng.random(count)
    weights = np.stack([1 - root, root * (1 - along), root * along], axis=1)
    return (weights[:, :, None] * points[faces[face]]).sum(axis=1), shade_at(normals, faces[face], weights), face


def fit_normals(points, normals, faces, scan_points, scan_normals, scan_faces, samples=SAMPLES):
    places, target, _ = scatter(scan_points, scan_normals, scan_faces, samples, seed=9)
    _, owner, weights = closest(places, points, faces, candidates=6)
    corner = faces[owner]
    same_side = (shade_at(normals, corner, weights) * target).sum(axis=1) > 0.5
    rows = np.repeat(np.arange(samples), 3)
    blend = csr_matrix(((weights * same_side[:, None]).ravel(), (rows, corner.ravel())), shape=(samples, len(points)))
    system = blend.T @ blend
    diagonal = system.diagonal()
    hold = STIFFNESS * np.median(diagonal[diagonal > 0])
    system = system + hold * identity(len(points), format="csr")
    fitted = np.zeros_like(normals)
    for axis in range(3):
        wanted = blend.T @ (target[:, axis] * same_side) + hold * normals[:, axis]
        fitted[:, axis], _ = cg(system, wanted, x0=normals[:, axis], rtol=1e-6, maxiter=200)
        residual = np.linalg.norm(system @ fitted[:, axis] - wanted) / max(np.linalg.norm(wanted), 1e-30)
        if residual > RESIDUAL:
            raise RuntimeError(f"the normals did not settle: residual {residual:.1e}")
    return unit(fitted)


def numbers(array, places):
    return " ".join(f"{x:.{places}f}" for x in array.ravel())


def write_rib(path, points, normals, faces):
    with open(path, "w") as out:
        out.write(
            f"## statue: {len(points)} vertices, {len(faces)} triangles; "
            "generated by tools/stl2rib.py\n"
        )
        out.write("PointsPolygons [" + " ".join(["3"] * len(faces)) + "] [")
        out.write(" ".join(map(str, faces.ravel())) + "]\n")
        out.write('"P" [' + numbers(points, 4) + "]\n")
        out.write('"N" [' + numbers(normals, 4) + "]\n")


def main(argv):
    if len(argv) < 3:
        print("usage: python3 -I tools/stl2rib.py STL OUTDIR [TRIANGLES]", file=sys.stderr)
        return 2
    stl, outdir = argv[1], argv[2]
    target = int(argv[3]) if len(argv) > 3 else TRIANGLES
    scan_points, scan_normals, scan_faces = load(stl)
    thinned = decimate(scan_points, scan_normals, scan_faces, target)
    if abs(len(thinned) - target) > 0.01 * target:
        print(f"warning: {len(thinned)} triangles is more than 1% from the target {target}", file=sys.stderr)
    relaxed = relax(scan_points, scan_normals, thinned, scan_faces)
    kept, faces = np.unique(relaxed, return_inverse=True)
    faces = faces.reshape(-1, 3)
    points = scan_points[kept]
    normals = fit_normals(points, scan_normals[kept], faces, scan_points, scan_normals, scan_faces)
    write_rib(f"{outdir}/statue.rib", points, normals, faces)
    print(f"{len(points)} vertices, {len(faces)} triangles")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
