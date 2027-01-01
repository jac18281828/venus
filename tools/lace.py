"""Cut the lace overskirt and the face veil that she wears with the sundress.

    uv run python -I tools/lace.py STATUE.rib DRESS.rib OVERSKIRT.rib VEIL.rib

OVERSKIRT is DRESS from the waist down, lifted off it by PUSH at the waist and more toward a hem
that stops short of the dress's own. VEIL hangs from her crown: going down, each level reaches at
least as far out as everything above it, as cloth does, so it falls plumb from her brow past her
face. It is short in front and long behind, and ripples more the further it hangs.

Each garment is a run of subdivision meshes joined edge to edge, and "st" tells the lace shader
where on the cloth a point lies, in net cells. The field holds the pattern. The edging, EDGE deep,
counts s along the hem and t up from it, plus 1000. The overskirt's waistband counts the same way
plus 2000. The overskirt's field is s around her and t up her, in cells that widen with the skirt;
the veil's is a flat round cloth centred on her crown.
"""

import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import dress  # noqa: E402

COLUMNS = 240
EDGE = 0.54
EDGE_CELL = 0.12
EDGE_CHART = 1000
BAND = 0.12
BAND_CHART = 2000
REPEAT = 30

WAIST_ROW = 14
HEM_ROW = 54
PUSH = 0.06
FLARE = 0.20
RIPPLE = 0.07
RIPPLES = 13
SKIRT_CELLS = 120

VEIL_CELL = 0.11
VEIL_GAP = 0.06
VEIL_STEP = 0.06
VEIL_FRONT = 17.0
VEIL_BACK = 14.3
VEIL_ROWS = 64
PLEATS = 15
PLEAT = 0.09


def read_dress(path):
    with open(path) as f:
        text = f.read()
    points = np.array(text.split('"P" [')[1].split("]")[0].split(), dtype=float)
    return points.reshape(-1, COLUMNS, 3)


def along(line):
    steps = np.linalg.norm(np.diff(line, axis=0), axis=2)
    return np.concatenate([np.zeros((1, line.shape[1])), np.cumsum(steps, axis=0)])


def resample(line, lengths, wanted):
    out = np.empty((len(wanted), line.shape[1], 3))
    for j in range(line.shape[1]):
        for k in range(3):
            out[:, j, k] = np.interp(wanted[:, j], lengths[:, j], line[:, j, k])
    return out


def closed(grid):
    return np.concatenate([grid, grid[:, :1]], axis=1)


def strip(line, base):
    """Points of a band whose last row is its free edge, with its chart."""
    line = closed(line)
    up = along(line[::-1])[::-1]
    step = np.linalg.norm(np.diff(line[-1], axis=0), axis=1)
    reach = np.concatenate([[0], np.cumsum(step)])
    cells = REPEAT * max(1, round(reach[-1] / EDGE_CELL / REPEAT))
    s = np.broadcast_to(reach / reach[-1] * cells, up.shape)
    return line, np.stack([s, base + up / EDGE_CELL], axis=-1)


def overskirt(cloth):
    body = cloth[WAIST_ROW:HEM_ROW]
    fall = np.linspace(0, 1, len(body))[:, None]
    centre = body.mean(axis=1, keepdims=True)
    out = body - centre
    out[..., 1] = 0
    out /= np.linalg.norm(out, axis=2, keepdims=True)
    phi = np.linspace(0, 2 * np.pi, COLUMNS, endpoint=False)[None]
    lift = PUSH + FLARE * fall**0.8 + RIPPLE * fall * (1 + np.sin(RIPPLES * phi + 2 * fall))
    line = body + out * lift[..., None]
    lengths = along(line)
    total = lengths[-1]
    band = resample(line, lengths, np.linspace(0, 1, 3)[:, None] * np.full(COLUMNS, BAND))
    edge = resample(line, lengths, total - EDGE + np.linspace(0, 1, 6)[:, None] * np.full(COLUMNS, EDGE))
    rows = np.linspace(0, 1, 2 * len(body))[:, None]
    field = closed(resample(line, lengths, BAND + rows * (total - EDGE - BAND)))

    height = line[..., 1].mean(axis=1)
    radius = np.linalg.norm((line - line.mean(axis=1, keepdims=True))[..., [0, 2]], axis=2).mean(axis=1)
    slant = np.hypot(np.diff(height), np.diff(radius)) / ((radius[1:] + radius[:-1]) / 2)
    climb = np.concatenate([[0], np.cumsum(slant)])
    climb = (climb[-1] - climb) * SKIRT_CELLS / (2 * np.pi)
    above, below = height[0] - height[5], height[-6] - height[-1]
    height = np.concatenate([[height[0] + 3 * above], height, [height[-1] - 3 * below]])
    climb = np.concatenate([[climb[0] + 3 * (climb[0] - climb[5])], climb, [climb[-1] - 3 * (climb[-6] - climb[-1])]])
    t = np.interp(field[..., 1], height[::-1], climb[::-1])
    s = np.broadcast_to(np.linspace(0, SKIRT_CELLS, COLUMNS + 1), t.shape)
    return [strip(band[::-1], BAND_CHART), (field, np.stack([s, t], axis=-1)), strip(edge, EDGE_CHART)]


def reach_of(points, axis, angles):
    hull = points
    rays = np.stack([np.cos(angles), np.sin(angles)], axis=1)
    a = hull - axis
    b = np.roll(a, -1, axis=0)
    e = b - a
    cross = rays[:, :1] * e[None, :, 1] - rays[:, 1:] * e[None, :, 0]
    safe = np.where(np.abs(cross) < 1e-12, 1.0, cross)
    far = (a[:, 0] * e[:, 1] - a[:, 1] * e[:, 0])[None] / safe
    where = (a[None, :, 0] * rays[:, 1:] - a[None, :, 1] * rays[:, :1]) / safe
    hit = (np.abs(cross) >= 1e-12) & (far > 0) & (where >= -1e-9) & (where <= 1 + 1e-9)
    return np.where(hit, far, 0).max(axis=1)


def veil(statue, back=VEIL_BACK):
    top = statue[statue[:, 1].argmax()]
    axis = top[[0, 2]]
    angles = np.linspace(0, 2 * np.pi, COLUMNS, endpoint=False) + np.pi / 2
    levels = np.arange(top[1], VEIL_BACK - VEIL_STEP, -VEIL_STEP)
    reach = np.zeros((len(levels), COLUMNS))
    hull = axis[None]
    for i, y in enumerate(levels[1:], 1):
        ring = statue[(statue[:, 1] <= levels[i - 1]) & (statue[:, 1] > y)][:, [0, 2]]
        hull = np.concatenate([hull, ring])
        if len(hull) > 2:
            hull = dress.convex_hull(hull)[:, 0]
            reach[i] = reach_of(hull, axis, angles)
    smooth = np.maximum(np.stack([dress.smooth_circular(r, 6) for r in reach]), reach - 0.5 * VEIL_GAP)
    hung = np.cumsum(np.diff(reach, axis=0, prepend=0) < 0.25 * VEIL_STEP, axis=0) * VEIL_STEP
    wave = 1 + 0.7 * np.sin(PLEATS * angles) + 0.3 * np.sin(7 * angles + 1.3)
    smooth = smooth + VEIL_GAP + PLEAT * np.clip(hung / 2.5, 0, 1) * wave
    line = np.empty((len(levels), COLUMNS, 3))
    line[..., 0] = axis[0] + smooth * np.cos(angles)
    line[..., 1] = levels[:, None] + VEIL_GAP
    line[..., 2] = axis[1] + smooth * np.sin(angles)
    crown = np.broadcast_to(np.array([axis[0], top[1] + VEIL_GAP, axis[1]]), (1, COLUMNS, 3)).copy()
    crown[..., 0] += 0.02 * np.cos(angles)
    crown[..., 2] += 0.02 * np.sin(angles)
    line = np.concatenate([crown, line[1:]])

    lengths = along(line)
    hem = (VEIL_FRONT + back) / 2 - (VEIL_FRONT - back) / 2 * np.sin(angles)
    total = np.array([np.interp(-hem[j], -line[:, j, 1], lengths[:, j]) for j in range(COLUMNS)])
    rows = np.linspace(0, 1, VEIL_ROWS)[:, None]
    wanted = rows * (total - EDGE)
    field = closed(resample(line, lengths, wanted))
    edge = resample(line, lengths, total - EDGE + np.linspace(0, 1, 6)[:, None] * np.full(COLUMNS, EDGE))
    flat = closed(wanted[..., None] * np.stack([np.cos(angles), np.sin(angles)], axis=-1)[None]) / VEIL_CELL
    return [(field, flat), strip(edge, EDGE_CHART)]


def write(path, name, parts, tool="lace"):
    with open(path, "w") as out:
        out.write(f"## {name}: {len(parts)} meshes joined edge to edge; generated by tools/{tool}.py\n")
        for points, chart in parts:
            if not (np.isfinite(points).all() and np.isfinite(chart).all()):
                raise ValueError(f"{name} has a point that is not finite")
            rows, cols = points.shape[:2]
            first = (np.arange(rows - 1)[:, None] * cols + np.arange(cols - 1)).ravel()
            faces = np.stack([first, first + 1, first + cols + 1, first + cols], axis=1)
            out.write('SubdivisionMesh "catmull-clark" [' + " ".join(["4"] * len(faces)) + "]\n")
            out.write("  [" + " ".join(map(str, faces.ravel())) + "]\n")
            out.write('  ["interpolateboundary"] [0 0] [] []\n')
            out.write('"P" [' + " ".join(f"{x:.4f}" for x in points.ravel()) + "]\n")
            out.write('"st" [' + " ".join(f"{x:.3f}" for x in chart.ravel()) + "]\n")


def main(argv):
    if len(argv) != 5:
        print("usage: uv run python -I tools/lace.py STATUE.rib DRESS.rib OVERSKIRT.rib VEIL.rib", file=sys.stderr)
        return 2
    statue = dress.read_mesh(argv[1])[0]
    write(argv[3], "overskirt", overskirt(read_dress(argv[2])))
    write(argv[4], "veil", veil(statue))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
