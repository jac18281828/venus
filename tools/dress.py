"""Cut a loose sundress to the statue as RIB geometry, leaving the statue untouched.

usage: uv run python -I tools/dress.py STATUE.rib OUT.rib

Reads the statue's mesh, and takes the body's centre, the skirt's profile and any carving in the
skirt's way from points spread every SURFACE_STEP over its triangles, so the cut follows the marble
and not where the mesh happens to put its vertices. It splits the skin around the bodice into torso,
arms and hair: a flood over the mesh from seeds on the bare torso, on the arms and hands where they
stand clear of it, and on the hair behind it, each region stopping at the creases where they meet.
Where no crease parts two regions, as where an arm joins the flank or the shoulder smoothly, the
skin goes to the nearer seed over the mesh, a step around the figure counting three times a step up
or down, so each region runs up and down the figure from its seeds before it spreads round. The
bodice is the torso alone, sliced every 0.05 from y 12.4 to the top edge: in each direction from the
slice's centre the cloth meets the torso skin, or its convex hull where the arm hides the skin, then
is smoothed from above, held from dipping under the skin above CONFORM_FROM so the waist keeps no
crease, and stands BODICE_GAP proud of it; across the cups it carries no further ease. Where an arm
lies over the side, the cloth comes in to meet the arm's inner surface, ARM_CLEAR off it, smoothed
outward over PULL_ROUNDS passes so it bends to the arm without a kink, and never closer than
ARM_SQUEEZE to any skin it meets. Past the crease it runs on under the arm for TUCK_COLUMNS
from the last torso skin, sinking TUCK_DROP a column, never above the neckline nor out through the
arm, so the arm hides its edge and no skin shows between them. The neckline is a sweetheart cut, one
pattern mirrored about her midline at 188 degrees: a plunge at y 15.86 that rises to a rounded cup at 16.28 over each breast,
holds it to 66 degrees from the midline, falls to the armpit at 82 and climbs to the back at 16.65.
Each cup is then fitted to her: where the breast stands proud of the under-bust it lifts to stay
CUP_MARGIN above the breast's fullest height, and from HOLLOW_FROM degrees outward, HOLLOW_LEFT on
her left where her arm lies against her chest so the cup's fall meets the arm behind the crease
instead of in front of it, it drops below the crease where the arm meets the torso, so the side of
the dress ends at the armpit and the arm stays outside it. From y 12.5 the bodice blends into the
skirt, which flares from the waist at y 13.8 in an A-line to a hem that rises and falls around the
figure, with folds, a wave, and a drift toward -x, the way the hair blows. From TRIM_FROM to TRIM_TO
degrees, where the wave hangs longest, the hem is trimmed to one smooth curve that leaves and meets
the rest of the hem at its own slope, and the folds run on below y HEM instead of turning plumb there
and hooking. The skirt follows the skin without the arms, so it hugs the hips under the hands instead
of swelling round a forearm the scan fuses to the belly. Where the statue's own carving below the hip,
such as the marble drapery behind her legs, would pass through the cloth within LIFT above the hem,
the hem lifts over it by HEM_CLEAR, tapering across NOTCH columns either side; anywhere else it would, the cloth eases out
locally to clear it by CLOTH_GAP. The skirt is rebuilt until nothing below the hip passes through
it. Below the hip the skirt holds the hip's width and centre, and both settle into it smoothly
across SETTLE rows of the profile, up to 1.8 above the hip, so the cloth bends from the body into
the A-line without a crease. Each grid column's rows start at the neckline and, over the top
RAMP_ROWS of the rows, blend into rows spaced from the neckline smoothed around the figure
(NECK_SMOOTH columns wide) and the hem, so a step in the neckline stays at the top and the bodice
below it keeps no fold. The smoothing is wide so the rows under the bust run nearly level: rows that
slant with the neckline leave fine stripes down the mesh between the rows the cage holds.

Writes one Catmull-Clark SubdivisionMesh of quads with "P". The cloth is designed as a grid of points and
the cage holds every CAGE_ROWS-th row of it, each vertex moved off the cloth so that the smooth surface,
not the cage, passes through the designed points: a cage of the points themselves would shrink toward
the skin. "interpolateboundary" keeps the neckline and the hem, the cage's two open edges, where they
are cut.
"""
import heapq
import importlib.util
import math
import os
import sys

import numpy as np


def sibling(name):
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), name + ".py")
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


stl2rib = sibling("stl2rib")

TOP = 16.55
WAIST = 13.8
HIP = 11.0
HEM = 7.6
BINS = 180
EASE = 0.04
FLARE = 2.6
SKIRT_BELOW = 12.5
STEP = 0.05
SKIN_CELL = 0.09
SURFACE_STEP = 0.03
REGION = (12.0, 17.3)
SKIN = 0.03
CLEAR = 0.2
BARE_BELOW = 14.0
BARE_AT = 14.6
ARMS_BELOW = 15.2
HAIR_ABOVE = 16.2
SIDEWAYS = 3.0
SETTLE = 3
SETTLE_BELOW = 2.0
LIFT = 1.5
HEM_CLEAR = 0.15
NOTCH = 10
CLOTH_GAP = 0.03
PASSES = 6
PUSH_YS = np.arange(5.0, 14.0, 0.05)
TORSO, ARM, HAIR = 0, 1, 2
MIDLINE = math.radians(188)
V_Y, PEAK_Y, ARMPIT_Y, BACK_Y = 15.86, 16.28, 15.15, 16.65
RISE, PLATEAU, ARMPIT_AT, BACK_AT = 32.0, 66.0, 82.0, 125.0
CUP_ROWS = (14.5, 16.9)
UNDER_BUST = 14.9
BUST_PROUD = 0.3
BUST_RAMP = 0.15
CUP_MARGIN = 0.06
ARMPIT_ABOVE = 14.5
ARMPIT_GAP = 0.05
HOLLOW_FROM = 67.0
HOLLOW_LEFT = 82.0
BODICE_GAP = 0.07
CONFORM_FROM = 14.0
CONFORM_OVER = 0.4
SNUG_FROM = 15.0
SNUG_OVER = 0.5
ARM_TUCK_ABOVE = 14.5
ARM_CLEAR = 0.0
PULL_ROUNDS = 12
ARM_SQUEEZE = 0.02
TUCK_COLUMNS = 5
TUCK_DROP = 0.025
RAMP_ROWS = 0.2
NECK_SMOOTH = 24
TRIM_FROM = 282.0
TRIM_TO = 348.0
CAGE_ROWS = 2


def read_mesh(path):
    arrays = {}
    with open(path) as f:
        for line in f:
            for name in ('"P"', '"N"'):
                if line.startswith(name + " ["):
                    body = line.split("[", 1)[1].rsplit("]", 1)[0]
                    arrays[name.strip('"')] = np.array(body.split(), dtype=float).reshape(-1, 3)
            if line.startswith("PointsPolygons"):
                counts, indices = line.split("] [")
                if set(counts.split("[")[1].split()) != {"3"}:
                    raise ValueError("not all triangles in " + path)
                arrays["F"] = np.array(indices.rsplit("]", 1)[0].split(), dtype=int).reshape(-1, 3)
    if not {"P", "N", "F"} <= arrays.keys():
        raise ValueError("no P, N or PointsPolygons in " + path)
    return arrays["P"], arrays["N"], arrays["F"]


def smooth_circular(values, width):
    kernel = np.exp(-0.5 * (np.arange(-3 * width, 3 * width + 1) / width) ** 2)
    kernel /= kernel.sum()
    padded = np.concatenate([values[-3 * width:], values, values[: 3 * width]])
    return np.convolve(padded, kernel, mode="same")[3 * width: -3 * width]


def slice_profile(points, y, fixed=None, thickness=0.08):
    slab = points[np.abs(points[:, 1] - y) < thickness][:, [0, 2]]
    centre = np.median(slab, axis=0) if fixed is None else fixed
    angles = (np.arange(BINS) + 0.5) * 2 * math.pi / BINS
    radii = np.zeros(BINS)
    for _ in range(6 if fixed is None else 1):
        offset = slab - centre
        theta = np.mod(np.arctan2(offset[:, 0], offset[:, 1]), 2 * math.pi)
        radius = np.hypot(offset[:, 0], offset[:, 1])
        bin_of = (theta / (2 * math.pi) * BINS).astype(int) % BINS
        radii = np.full(BINS, np.inf)
        np.minimum.at(radii, bin_of, radius)
        known = np.isfinite(radii)
        radii = np.interp(np.arange(BINS), np.nonzero(known)[0], radii[known], period=BINS)
        boundary = np.stack([np.sin(angles) * radii, np.cos(angles) * radii], axis=1) + centre
        if fixed is None:
            centre = boundary.mean(axis=0)
    return centre, smooth_circular(radii, 2)


def steady_centres(points, ys):
    raw = np.array([slice_profile(points, y)[0] for y in ys])
    keep = np.ones(len(ys), bool)
    fit = np.zeros_like(raw)
    for _ in range(3):
        for axis in range(2):
            coeffs = np.polyfit(ys[keep], raw[keep, axis], 2)
            fit[:, axis] = np.polyval(coeffs, ys)
        keep = np.hypot(*(raw - fit).T) < 0.2
    return fit


def thinned(points, cell=SKIN_CELL):
    keys = np.floor(points / cell).astype(np.int64)
    _, first = np.unique(keys, axis=0, return_index=True)
    return points[np.sort(first)]


def build_profiles(points, ys, skin=None):
    points = thinned(points)
    skin = points if skin is None else thinned(skin)
    centres = steady_centres(points, ys)
    radii = np.array([slice_profile(skin, y, c)[1] for y, c in zip(ys, centres)])
    tight = radii.copy()
    for shift in (-1, 1):
        tight = np.maximum(tight, np.roll(radii, shift, axis=1))
    stacked = np.pad(tight, ((1, 1), (0, 0)), mode="edge")
    tight = np.maximum.reduce([stacked[k: k + len(radii)] for k in range(3)])
    wide = radii.copy()
    for shift in (-3, -2, -1, 1, 2, 3):
        wide = np.maximum(wide, np.roll(radii, shift, axis=1))
    stacked = np.pad(wide, ((3, 3), (0, 0)), mode="edge")
    wide = np.maximum.reduce([stacked[k: k + len(radii)] for k in range(7)])
    snug = np.clip((ys - (WAIST - 0.8)) / 0.8, 0, 1)[:, None]
    radii = wide * (1 - snug) + tight * snug
    for column in range(BINS):
        radii[:, column] = np.convolve(np.pad(radii[:, column], 2, mode="edge"), np.ones(5) / 5, "valid")
    return centres, radii


def lookup(ys, table, y):
    y = np.clip(y, ys[0], ys[-1])
    upper = np.clip(np.searchsorted(ys, y), 1, len(ys) - 1)
    lower = upper - 1
    w = (y - ys[lower]) / (ys[upper] - ys[lower])
    return table[lower] * (1 - w) + table[upper] * w


def strapless(phi):
    return TOP + 0.12 * np.cos(phi)


def from_midline(phi):
    return np.degrees(np.abs(np.mod(np.asarray(phi, float) - MIDLINE + math.pi, 2 * math.pi) - math.pi))


def sweetheart(phi):
    t = from_midline(phi)
    rise = V_Y + (PEAK_Y - V_Y) * np.sin(np.clip(t / RISE, 0, 1) * math.pi / 2)
    dome = PEAK_Y - 0.04 * ((t - RISE) / (PLATEAU - RISE)) ** 2
    fall = np.clip((t - PLATEAU) / (ARMPIT_AT - PLATEAU), 0, 1)
    down = ARMPIT_Y + (dome - ARMPIT_Y) * 0.5 * (1 + np.cos(fall * math.pi))
    climb = np.clip((t - ARMPIT_AT) / (BACK_AT - ARMPIT_AT), 0, 1)
    back = ARMPIT_Y + (BACK_Y - ARMPIT_Y) * 0.5 * (1 - np.cos(climb * math.pi))
    return np.where(t < RISE, rise, np.where(t < PLATEAU, dome, np.where(t < ARMPIT_AT, down, back)))


def top_edge(neckline, phi):
    column = np.mod(np.asarray(phi, float) / (2 * math.pi) * BINS, BINS)
    return np.minimum(strapless(phi), np.interp(column, np.arange(BINS + 1), np.append(neckline, neckline[0])))


def fit_neckline(points, faces, label, ys, centres):
    near = label[faces]
    seam = np.unique(faces[(near == TORSO).any(1) & (near == ARM).any(1)].ravel())
    seam = seam[(points[seam, 1] > ARMPIT_ABOVE) & (points[seam, 1] < TOP + 0.8)]
    hub = np.array([lookup(ys, centres, y) for y in points[seam, 1]])
    phi = np.mod(np.arctan2(points[seam, 0] - hub[:, 0], points[seam, 2] - hub[:, 1]), 2 * math.pi)
    column = (phi / (2 * math.pi) * BINS).astype(int) % BINS
    crease = np.full(BINS, np.inf)
    np.minimum.at(crease, column, points[seam, 1] - ARMPIT_GAP)
    angles = np.arange(BINS) * 2 * math.pi / BINS
    cut = np.minimum(sweetheart(angles), strapless(angles))
    torso = faces[(label[faces] == TORSO).any(1)]
    rows = np.arange(*CUP_ROWS, STEP)
    radii = np.array([raycast(section(points, torso, r), lookup(ys, centres, r), angles) for r in rows])
    radii = np.where(np.isfinite(radii), radii, -1)
    apex = rows[np.argmax(radii, axis=0)]
    proud = radii.max(axis=0) - radii[np.argmin(np.abs(rows - UNDER_BUST))]
    weight = np.clip((proud - BUST_PROUD) / BUST_RAMP, 0, 1)
    front = from_midline(angles) < ARMPIT_AT
    need = np.where(front & (weight > 0), apex + CUP_MARGIN, -np.inf)
    fitted = np.maximum(cut, cut + weight * np.maximum(need - cut, 0))
    her_left = np.mod(angles - MIDLINE, 2 * math.pi) > math.pi
    crease = np.where(from_midline(angles) >= np.where(her_left, HOLLOW_LEFT, HOLLOW_FROM), crease, np.inf)
    fitted = np.minimum(fitted, crease)
    return np.minimum(smooth_circular(fitted, 1), crease)


def section(points, faces, y):
    height = points[:, 1] - y
    height = np.where(height == 0, 1e-9, height)
    above = height[faces] > 0
    cut = faces[above.any(1) & ~above.all(1)]
    h = height[cut]
    ends, crossing = [], []
    with np.errstate(divide="ignore", invalid="ignore"):
        for i, j in ((0, 1), (1, 2), (2, 0)):
            w = h[:, i] / (h[:, i] - h[:, j])
            ends.append(points[cut[:, i]] + (points[cut[:, j]] - points[cut[:, i]]) * w[:, None])
            crossing.append((h[:, i] > 0) != (h[:, j] > 0))
    ends = np.stack(ends, 1)[:, :, [0, 2]]
    order = np.argsort(~np.stack(crossing, 1), axis=1, kind="stable")[:, :2]
    return np.take_along_axis(ends, order[:, :, None], 1)


def raycast(segments, centre, angles):
    ray = np.stack([np.sin(angles), np.cos(angles)], axis=1)[:, None]
    a = segments[None, :, 0] - centre
    e = segments[None, :, 1] - segments[None, :, 0]
    with np.errstate(divide="ignore", invalid="ignore"):
        den = e[..., 0] * ray[..., 1] - e[..., 1] * ray[..., 0]
        t = (e[..., 0] * a[..., 1] - e[..., 1] * a[..., 0]) / den
        s = (ray[..., 0] * a[..., 1] - ray[..., 1] * a[..., 0]) / den
    t = np.where((t > 0) & (s >= 0) & (s <= 1), t, np.inf)
    return t.min(axis=1)


def convex_hull(points):
    unique = sorted(set(map(tuple, points.round(6).tolist())))

    def chain(seq):
        kept = []
        for p in seq:
            while len(kept) >= 2 and (
                (kept[-1][0] - kept[-2][0]) * (p[1] - kept[-2][1])
                - (kept[-1][1] - kept[-2][1]) * (p[0] - kept[-2][0])
            ) <= 0:
                kept.pop()
            kept.append(p)
        return kept

    ring = np.array(chain(unique)[:-1] + chain(unique[::-1])[:-1])
    return np.stack([ring, np.roll(ring, -1, axis=0)], axis=1)


def label_skin(points, normals, faces, ys, centres):
    lo, hi = REGION
    y = points[:, 1]
    inside = (y > lo) & (y < hi)
    faces = faces[inside[faces].all(1)]
    rows = np.arange(lo + STEP, hi - STEP / 2, STEP)
    hubs = np.array([lookup(ys, centres, r) for r in rows])
    angles = np.arange(BINS) * 2 * math.pi / BINS
    nearest = np.array([raycast(section(points, faces, r), c, angles) for r, c in zip(rows, hubs)])
    row = np.clip(np.round((y - rows[0]) / STEP).astype(int), 0, len(rows) - 1)
    offset = points[:, [0, 2]] - hubs[row]
    phi = np.mod(np.arctan2(offset[:, 0], offset[:, 1]), 2 * math.pi)
    column = np.round(phi / (2 * math.pi) * BINS).astype(int) % BINS
    proud = np.hypot(offset[:, 0], offset[:, 1]) - nearest[row, column]
    facing = np.cos(phi)
    front, back = facing < -math.cos(0.6), facing > math.cos(0.6)
    label = np.full(len(points), -1)
    on_skin = inside & (np.abs(proud) < SKIN)
    bare = (y < BARE_BELOW) | (np.abs(y - BARE_AT) < STEP) | (front & (y < TOP)) | (back & (y < HAIR_ABOVE))
    label[on_skin & bare] = TORSO
    label[inside & (proud > CLEAR) & (y < ARMS_BELOW)] = ARM
    label[inside & (proud > CLEAR) & back & (y > HAIR_ABOVE)] = HAIR
    edges = np.unique(np.sort(np.concatenate([faces[:, [0, 1]], faces[:, [1, 2]], faces[:, [2, 0]]]), axis=1), axis=0)
    step = points[edges[:, 1]] - points[edges[:, 0]]
    turn = normals[edges[:, 1]] - normals[edges[:, 0]]
    crease = np.maximum(0, -(turn * step).sum(1)) / np.maximum((step * step).sum(1), 1e-12)
    pairs = np.concatenate([edges, edges[:, ::-1]])
    cost = np.concatenate([crease, crease])
    order = np.argsort(pairs[:, 0], kind="stable")
    length = np.concatenate([np.hypot(step[:, 1], SIDEWAYS * np.hypot(step[:, 0], step[:, 2]))] * 2)
    target, cost, length = pairs[order, 1].tolist(), cost[order].tolist(), length[order].tolist()
    start = np.searchsorted(pairs[order, 0], np.arange(len(points) + 1)).tolist()
    level = [(math.inf, math.inf)] * len(points)
    settled = [False] * len(points)
    kinds = label.tolist()
    heap = [(0.0, 0.0, v, kinds[v]) for v in np.nonzero(label >= 0)[0].tolist()]
    heapq.heapify(heap)
    while heap:
        height, walked, v, kind = heapq.heappop(heap)
        if settled[v]:
            continue
        settled[v] = True
        kinds[v] = kind
        for e in range(start[v], start[v + 1]):
            u = target[e]
            reach = (max(height, cost[e]), walked + length[e])
            if not settled[u] and reach < level[u]:
                level[u] = reach
                heapq.heappush(heap, (*reach, u, kind))
    return np.array(kinds)


def spread(table):
    for _ in range(PULL_ROUNDS):
        blurred = table
        for axis in (0, 1):
            blurred = (np.roll(blurred, 1, axis=axis) + 2 * blurred + np.roll(blurred, -1, axis=axis)) / 4
        table = np.maximum(table, blurred)
    return table


def bodice_profiles(points, faces, label, ys, centres, neckline):
    torso = faces[(label[faces] == TORSO).any(1)]
    rows = np.arange(SKIRT_BELOW - 2 * STEP, TOP + 0.3, STEP)
    angles = np.arange(BINS) * 2 * math.pi / BINS
    def hugging(r):
        centre = lookup(ys, centres, r)
        cut = section(points, torso, r)
        hull = raycast(convex_hull(cut.reshape(-1, 2)), centre, angles)
        skin = raycast(cut, centre, angles)
        return np.where(np.isfinite(skin), skin, hull), np.isfinite(skin)

    hugged = [hugging(r) for r in rows]
    radii = np.array([h[0] for h in hugged])
    on_skin = np.array([h[1] for h in hugged])
    skin = np.where(on_skin, radii, 0)
    for column, phi in enumerate(angles):
        edge = np.searchsorted(rows, top_edge(neckline, phi))
        radii[edge + 1:, column] = radii[edge, column]
        skin[edge + 1:, column] = 0
    raw = radii.copy()
    radii = np.maximum(raw, np.array([smooth_circular(row, 2) for row in radii]))
    kernel = np.exp(-0.5 * (np.arange(-6, 7) / 2) ** 2)
    kernel /= kernel.sum()

    def down_rows(table):
        return np.array([np.convolve(np.pad(c, 6, mode="edge"), kernel, "valid") for c in table.T]).T

    smooth = down_rows(radii)
    conform = np.clip((rows - CONFORM_FROM) / CONFORM_OVER, 0, 1)[:, None]
    conform = conform * conform * (3 - 2 * conform)
    fitted = smooth + conform * np.maximum(raw - smooth, 0) + BODICE_GAP
    arm = np.nonzero((label == ARM) & (points[:, 1] > ARM_TUCK_ABOVE) & (points[:, 1] < rows[-1]))[0]
    hub = np.array([lookup(ys, centres, y) for y in points[arm, 1]])
    offset = points[arm][:, [0, 2]] - hub
    angle = np.mod(np.arctan2(offset[:, 0], offset[:, 1]), 2 * math.pi)
    column = np.round(angle / (2 * math.pi) * BINS).astype(int) % BINS
    row = np.clip(np.round((points[arm, 1] - rows[0]) / STEP).astype(int), 0, len(rows) - 1)
    under = np.full(fitted.shape, np.inf)
    np.minimum.at(under, (row, column), np.hypot(offset[:, 0], offset[:, 1]))
    inner = under.copy()
    for axis in (0, 1):
        under = np.minimum.reduce([np.roll(under, k, axis=axis) for k in (-1, 0, 1)])
    cap = under - EASE - ARM_CLEAR
    pull = np.maximum(fitted - cap, 0)
    cloth = fitted - spread(pull)
    floor = skin
    for _ in range(TUCK_COLUMNS):
        beside = np.maximum(np.roll(floor, 1, axis=1), np.roll(floor, -1, axis=1)) - TUCK_DROP
        floor = np.where(floor > 0, floor, np.minimum(beside, inner - EASE - ARM_SQUEEZE))
    lift = np.where(floor > 0, np.maximum(floor + ARM_SQUEEZE - cloth, 0), 0)
    return rows, cloth + spread(lift)


def settle(ys, table):
    below = int(round(SETTLE_BELOW / (ys[1] - ys[0])))
    body = np.concatenate([ys[0] - (ys[1] - ys[0]) * np.arange(below, 0, -1), ys])
    table = np.concatenate([np.repeat(table[:1], below, axis=0), table])
    kernel = np.exp(-0.5 * (np.arange(-3 * SETTLE, 3 * SETTLE + 1) / SETTLE) ** 2)
    kernel /= kernel.sum()
    pad = 3 * SETTLE
    smoothed = np.array([np.convolve(np.pad(c, pad, mode="edge"), kernel, "valid") for c in table.T]).T
    keep = np.clip((body - ys[0] - 0.6) / 1.2, 0, 1)
    keep = (keep * keep * (3 - 2 * keep))[:, None]
    return body, smoothed * (1 - keep) + table * keep


def wave_hem(phi):
    return HEM + 0.55 * np.sin(3 * phi + 1.0) + 0.3 * np.sin(5 * phi + 2.2) + 0.25 * np.cos(phi - 2.4)


def hung_hem(phi):
    y = wave_hem(phi)
    s = np.clip((WAIST - y) / (WAIST - HEM), 0, 1)
    return y + 0.25 * s ** 2 * np.sin(7 * phi + 3 * s)


def base_hem(phi):
    start, end = math.radians(TRIM_FROM), math.radians(TRIM_TO)
    span = end - start
    t = (np.mod(phi, 2 * math.pi) - start) / span
    y0, y1 = hung_hem(start), hung_hem(end)
    m0, m1 = (span * (hung_hem(a + 1e-4) - hung_hem(a - 1e-4)) / 2e-4 for a in (start, end))
    curve = (y0 * (1 + 2 * t) * (1 - t) ** 2 + m0 * t * (1 - t) ** 2
             + y1 * t ** 2 * (3 - 2 * t) - m1 * t ** 2 * (1 - t))
    return wave_hem(phi) + np.where((t > 0) & (t < 1), curve - hung_hem(phi), 0)


def axis(ys, centres, y):
    y = np.atleast_1d(y)
    s = np.clip((WAIST - y) / (WAIST - HEM), 0, 1)
    body, centres = settle(ys, centres)
    x, z = (np.interp(y, body, column) for column in centres.T)
    return x - 1.1 * s**2, z


def drape(body, centres, radii, rows, bodice, neckline, hems, push, around, down):
    verts = np.zeros((down + 1, around, 3))
    tops = np.array([top_edge(neckline, j * 2 * math.pi / around) for j in range(around)])
    smooth_tops = smooth_circular(tops, NECK_SMOOTH)
    ramp = np.clip(np.arange(down + 1) / (RAMP_ROWS * down), 0, 1)
    ramp = ramp * ramp * (3 - 2 * ramp)
    for j in range(around):
        phi = j * 2 * math.pi / around
        bin_f = (phi / (2 * math.pi) * BINS) % BINS
        lo = int(bin_f) % BINS
        hi = (lo + 1) % BINS
        w = bin_f - int(bin_f)
        hem = hems[j]
        trimmed = TRIM_FROM < math.degrees(phi) < TRIM_TO
        top = tops[j]
        for i in range(down + 1):
            t = i / down
            y = (1 - ramp[i]) * (top - t * (top - hem)) + ramp[i] * (smooth_tops[j] - t * (smooth_tops[j] - hem))
            r_body = lookup(body, radii[:, lo] * (1 - w) + radii[:, hi] * w, max(y, body[0]))
            blend = np.clip((y - SKIRT_BELOW) / (WAIST - SKIRT_BELOW), 0, 1)
            cup = np.clip((y - SNUG_FROM) / SNUG_OVER, 0, 1)
            ease = EASE * (1 - cup * cup * (3 - 2 * cup))
            if blend > 0:
                blend = blend * blend * (3 - 2 * blend)
                r_bodice = lookup(rows, bodice[:, lo] * (1 - w) + bodice[:, hi] * w, y)
                r_body = r_body * (1 - blend) + r_bodice * blend
            centre = lookup(body, centres, max(y, body[0]))
            s = np.clip((WAIST - y) / (WAIST - HEM), 0, None if trimmed else 1)
            radius = r_body + ease + FLARE * s ** 1.25
            radius += 0.22 * s * math.sin(9 * phi + 4 * s) + 0.35 * s ** 2 * math.sin(5 * phi - 3 * s + 0.6)
            radius += 0.12 * s ** 2 * math.sin(17 * phi + 7 * s)
            radius += np.interp(y, PUSH_YS, push[j])
            drift = -1.1 * s ** 2
            verts[i, j] = [
                centre[0] + math.sin(phi) * radius + drift,
                y + 0.25 * s ** 2 * math.sin(7 * phi + 3 * s),
                centre[1] + math.cos(phi) * radius,
            ]
    return verts


def poking(points, ys, centres, verts):
    around = verts.shape[1]
    cloth_y = verts[::-1, :, 1]
    ax, az = axis(ys, centres, cloth_y.ravel())
    cloth_r = np.hypot(verts[::-1, :, 0] - ax.reshape(cloth_y.shape), verts[::-1, :, 2] - az.reshape(cloth_y.shape))
    under = points[(points[:, 1] < HIP) & (points[:, 1] > cloth_y[0].min())]
    px, pz = axis(ys, centres, under[:, 1])
    column = np.round(np.arctan2(under[:, 0] - px, under[:, 2] - pz) % (2 * math.pi) / (2 * math.pi) * around).astype(int) % around
    reach = np.hypot(under[:, 0] - px, under[:, 2] - pz)
    found = []
    order = np.argsort(column, kind="stable")
    ends = np.searchsorted(column[order], np.arange(around + 1))
    for j in np.unique(column):
        mine = order[ends[j]:ends[j + 1]]
        y = under[mine, 1]
        inside = y >= cloth_y[0, j]
        excess = reach[mine] - np.interp(y, cloth_y[:, j], cloth_r[:, j])
        hit = inside & (excess > -CLOTH_GAP)
        found += [(j, yy, ex) for yy, ex in zip(y[hit], excess[hit])]
    return found


def dress(points, normals, faces, around=240, down=120):
    ys = np.arange(HIP, TOP + 0.01, 0.2)
    marble, owner = stl2rib.surface_samples(points, faces, SURFACE_STEP)
    centres, _ = build_profiles(marble, ys)
    label = label_skin(points, normals, faces, ys, centres)
    _, radii = build_profiles(marble, ys, marble[(label[faces] != ARM).all(axis=1)[owner]])
    body, radii = settle(ys, radii)
    _, settled = settle(ys, centres)
    neckline = fit_neckline(points, faces, label, ys, centres)
    rows, bodice = bodice_profiles(points, faces, label, ys, centres, neckline)
    hems = base_hem(np.arange(around) * 2 * math.pi / around)
    push = np.zeros((around, len(PUSH_YS)))
    lifted = False
    for _ in range(PASSES):
        verts = drape(body, settled, radii, rows, bodice, neckline, hems, push, around, down)
        found = poking(marble, ys, centres, verts)
        if not found:
            return verts
        near = [(j, y) for j, y, _ in found if y < hems[j] + LIFT]
        if near and not lifted:
            need = np.zeros(around)
            for j, y in near:
                need[j] = max(need[j], y + HEM_CLEAR - hems[j])
            lift = np.zeros(around)
            for k in np.nonzero(need)[0]:
                gap = np.abs((np.arange(around) - k + around // 2) % around - around // 2)
                lift = np.maximum(lift, need[k] * np.cos(np.clip(gap / NOTCH, 0, 1) * math.pi / 2) ** 2)
            hems = hems + lift
            lifted = True
            continue
        bumps = np.zeros_like(push)
        for j, y, excess in found:
            gap = np.abs((np.arange(around) - j + around // 2) % around - around // 2)
            bump = (excess + 2 * CLOTH_GAP) * np.exp(-0.5 * (gap[:, None] / 2.0) ** 2 - 0.5 * ((PUSH_YS[None] - y) / 0.15) ** 2)
            bumps = np.maximum(bumps, bump)
        push = push + bumps
    raise RuntimeError("the skirt still meets the statue after %d passes" % PASSES)


def cage(grid):
    grid = grid[::CAGE_ROWS]
    rows, cols = grid.shape[:2]
    down = (4 * np.eye(rows) + np.eye(rows, k=1) + np.eye(rows, k=-1)) / 6
    down[[0, -1]] = np.eye(rows)[[0, -1]]
    ring = np.eye(cols)
    around = (4 * ring + np.roll(ring, 1, axis=0) + np.roll(ring, -1, axis=0)) / 6
    solved = np.linalg.solve(down, grid.reshape(rows, -1)).reshape(grid.shape)
    return np.linalg.solve(around, solved.transpose(1, 0, 2).reshape(cols, -1)).reshape(cols, rows, 3).transpose(1, 0, 2)


def quads(rows, cols):
    corner = np.arange((rows - 1) * cols).reshape(rows - 1, cols)
    beside = np.roll(corner, -1, axis=1)
    return np.stack([corner, beside, beside + cols, corner + cols], axis=2).reshape(-1, 4)


def main(argv):
    if len(argv) != 3:
        print("usage: uv run python -I tools/dress.py STATUE.rib OUT.rib", file=sys.stderr)
        return 2
    verts = cage(dress(*read_mesh(argv[1])))
    faces = quads(*verts.shape[:2])
    verts = verts.reshape(-1, 3)
    with open(argv[2], "w") as out:
        out.write(f"## dress: {len(verts)} vertices, {len(faces)} quads; generated by tools/dress.py\n")
        out.write('SubdivisionMesh "catmull-clark" [' + " ".join(["4"] * len(faces)) + "]\n")
        out.write("  [" + " ".join(map(str, faces.ravel())) + "]\n")
        out.write('  ["interpolateboundary"] [0 0] [] []\n')
        out.write('"P" [' + " ".join(f"{x:.4f}" for x in verts.ravel()) + "]\n")
    print(len(verts), "vertices,", len(faces), "quads")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
