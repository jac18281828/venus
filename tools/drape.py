"""Let the lace veil fall in natural folds over her hair and shoulders.

    uv run python -I tools/drape.py STATUE.rib VEIL_DRAPED.rib

The veil starts as tools/lace.py hangs it, a flat round cloth centred on her crown, and settles
under gravity for STEPS steps. Each point holds its distance to its neighbours on the flat cloth, so
the cloth keeps its size and the slack gathers into folds. In front of her face, within FACE_HELD of
FACE, it stays as tools/lace.py hung it, and lets go by FACE_FREE. The marble holds the cloth off by
SKIN, or DRESSED where the dress lies between. The thin locks behind her would slip through the net,
so their convex hull holds it up. It takes about a minute, and stops with an error past TIME_LIMIT.
"""

import os
import sys
import time

import numpy as np
from scipy.spatial import ConvexHull, cKDTree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import dress  # noqa: E402
import lace  # noqa: E402

BACK = 15.2
FACE = np.radians(-65)
FACE_HELD = np.radians(50)
FACE_FREE = np.radians(95)
HOLD = 0.2

STEPS = 1100
STEP = 1 / 120
SWEEPS = 5
GRAVITY = 30.0
DAMPING = 0.985
TOP_SPEED = 4.0
FRICTION = 0.5
SHEAR = 0.35
BEND = 0.10
TIME_LIMIT = 300

SKIN = 0.05
DRESSED = 0.12
DRESS_TOP = 16.6
NEAR = 0.6
LOCKS_ABOVE = 17.0
LOCKS_BEYOND = 2.0
LOCKS = 0.11


def threads(flat):
    """Pairs of points, grouped so that no point is twice in a group, with rest length and stiffness."""
    rows, cols = flat.shape[:2]
    index = np.arange(rows * cols).reshape(rows, cols)
    right, far = np.roll(index, -1, axis=1), np.roll(index, -2, axis=1)
    pairs = []
    for k in range(2):
        up, down = np.arange(k, rows - 1, 2), np.arange(k, rows - 1, 2) + 1
        pairs += [(index[up], index[down], 1.0), (index[1:, k::2], right[1:, k::2], 1.0)]
        pairs += [(index[up], right[down], SHEAR), (right[up], index[down], SHEAR)]
    for k in range(4):
        up = np.arange(k, rows - 2, 4)
        pairs += [(index[up], index[up + 2], BEND), (index[2:, k::4], far[2:, k::4], BEND)]
    flat = flat.reshape(-1, 2)
    return [(a.ravel(), b.ravel(), np.linalg.norm(flat[a.ravel()] - flat[b.ravel()], axis=1), s) for a, b, s in pairs]


def settle(points, flat, held, statue, normals):
    points = points.copy()
    home = points.copy()
    free = held < 1
    mass = free.astype(float)
    tree = cKDTree(statue)
    crown = statue[statue[:, 1].argmax()]
    outward = np.hypot(statue[:, 0] - crown[0], statue[:, 2] - crown[2])
    locks = statue[(statue[:, 1] > LOCKS_ABOVE) & (outward > LOCKS_BEYOND)]
    planes = np.unique(ConvexHull(locks).equations.round(6), axis=0)
    low, high = locks.min(axis=0) - LOCKS, locks.max(axis=0) + LOCKS
    pairs = threads(flat)
    speed = np.zeros_like(points)
    points[free] += np.random.default_rng(1).normal(0, 0.004, (free.sum(), 3))
    deadline = time.monotonic() + TIME_LIMIT
    for _ in range(STEPS):
        if time.monotonic() > deadline:
            raise TimeoutError(f"the veil did not settle in {TIME_LIMIT} s")
        before = points.copy()
        speed[free, 1] -= GRAVITY * STEP
        speed *= DAMPING
        speed *= np.minimum(1, TOP_SPEED / np.maximum(np.linalg.norm(speed, axis=1, keepdims=True), 1e-9))
        points += speed * STEP
        for _ in range(SWEEPS):
            for a, b, rest, stiffness in pairs:
                gap = points[b] - points[a]
                length = np.sqrt((gap * gap).sum(axis=1))
                pull = stiffness * (length - rest) / np.maximum(length, 1e-9) / np.maximum(mass[a] + mass[b], 1)
                points[a] += (mass[a] * pull)[:, None] * gap
                points[b] -= (mass[b] * pull)[:, None] * gap
        points += (HOLD * held)[:, None] * (home - points)
        points[~free] = home[~free]
        distance, nearest = tree.query(points)
        away = normals[nearest]
        height = ((points - statue[nearest]) * away).sum(axis=1)
        wanted = np.where(points[:, 1] > DRESS_TOP, SKIN, DRESSED)
        touching = free & (height < wanted) & (distance < NEAR)
        points[touching] += away[touching] * (wanted - height)[touching, None]
        close = np.flatnonzero(free & (points > low).all(axis=1) & (points < high).all(axis=1))
        if len(close):
            heights = points[close] @ planes[:, :3].T + planes[:, 3]
            face = heights.argmax(axis=1)
            depth = LOCKS - heights[np.arange(len(close)), face]
            caught = depth > 0
            points[close[caught]] += planes[face[caught], :3] * depth[caught, None]
            away[close[caught]] = planes[face[caught], :3]
            touching[close[caught]] = True
        move = points - before
        slide = move - (move * away).sum(axis=1, keepdims=True) * away
        points[touching] -= FRICTION * slide[touching]
        speed = (points - before) / STEP
    return points, float(np.sqrt((speed**2).sum(axis=1).mean()))


def main(argv):
    if len(argv) != 3:
        print("usage: uv run python -I tools/drape.py STATUE.rib VEIL_DRAPED.rib", file=sys.stderr)
        return 2
    statue, normals = dress.read_mesh(argv[1])[:2]
    (field, flat), (edge, chart) = lace.veil(statue, back=BACK)
    rows = len(field)
    hung = np.concatenate([field, edge[1:]])[:, :-1]
    reach = np.linalg.norm(flat[:, :-1], axis=2) * lace.VEIL_CELL
    steps = np.arange(1, len(edge))[:, None] * lace.EDGE / (len(edge) - 1)
    reach = np.concatenate([reach, reach[-1] + steps])
    angles = np.linspace(0, 2 * np.pi, lace.COLUMNS, endpoint=False) + np.pi / 2
    round_cloth = reach[..., None] * np.stack([np.cos(angles), np.sin(angles)], axis=-1)
    off_face = np.abs(np.angle(np.exp(1j * (angles - FACE))))
    loose = np.clip((off_face - FACE_HELD) / (FACE_FREE - FACE_HELD), 0, 1)
    held = np.broadcast_to((1 - loose) ** 2, hung.shape[:2]).copy()
    held[0] = 1
    near = statue[:, 1] > lace.VEIL_BACK - 2
    points, speed = settle(hung.reshape(-1, 3), round_cloth, held.ravel(), statue[near], normals[near])
    cloth = lace.closed(points.reshape(hung.shape))
    lace.write(argv[2], "veil_draped", [(cloth[:rows], flat), (cloth[rows - 1:], chart)], tool="drape")
    print(f"settled to {speed:.3f} units a second")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
