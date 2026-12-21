"""Find pages that were already imported: a rescan or a second export of the same page (#95).

The file hash (profiles.file_hash) only catches the very same file. This compares the ink: two pages are the same page when,
after shifting, scaling and turning one onto the other, nearly every point of each lies on the other. Writing the same
text a second time does not do that, because letters land elsewhere. Deterministic; no review step.
"""
import numpy as np
from scipy.spatial import cKDTree

STEP = 1.0                  # pt between the points taken along a stroke
TOL = 1.5                   # pt: a point counts as lying on the other page within this distance (assumption)
SAME = 0.9                  # share of points of both pages that must do so (assumption)
RULE_WIDTH, RULE_HEIGHT = 40, 3   # pt: a stroke this wide and flat is a line of the paper, not writing (assumption)
MIN_POINTS = 200            # a page with less ink than this (a few letters) is not judged
RADII = (30, 20, 12, 8, 6, 4, 3, 2.5, 2, 2, 1.5, 1.5)   # pt: matching radius of the successive alignment steps


def points(strokes, step=STEP):
    """Points (N, 2) about `step` pt apart along all strokes of a page."""
    out = []
    for s in strokes:
        s = np.asarray(s, float)
        if len(s) == 0 or (np.ptp(s[:, 0]) >= RULE_WIDTH and np.ptp(s[:, 1]) <= RULE_HEIGHT):
            continue                        # printed rules would make any two pages of one sheet look alike
        out.append(s[:1])
        for a, b in zip(s[:-1], s[1:]):
            k = max(1, int(np.ceil(np.hypot(*(b - a)) / step)))
            out.append(a + (b - a) * np.linspace(0, 1, k + 1)[1:, None])
    return np.concatenate(out) if out else np.empty((0, 2))


def align(moving, fixed, tree):
    """`moving` shifted, scaled, turned and sheared (an affine map) onto `fixed`, starting from their bounding boxes."""
    (a0, a1), (b0, b1) = (np.percentile(p, (1, 99), axis=0) for p in (moving, fixed))
    scale = np.clip(np.linalg.norm(b1 - b0) / max(np.linalg.norm(a1 - a0), 1e-9), 0.8, 1.25)
    start = (moving - (a0 + a1) / 2) * scale + (b0 + b1) / 2
    homogeneous = np.column_stack([start, np.ones(len(start))])
    out = start
    for radius in RADII:
        dist, i = tree.query(out, distance_upper_bound=radius)
        near = np.isfinite(dist)
        if near.sum() < 10:
            break
        out = homogeneous @ np.linalg.lstsq(homogeneous[near], fixed[i[near]], rcond=None)[0]
    return out


def similarity(a, b):
    """0..1: the smaller of the two shares of points of one page that lie on the other one, after alignment."""
    A, B = points(a), points(b)
    if min(len(A), len(B)) < MIN_POINTS:
        return 0.0
    tree = cKDTree(A)
    moved = align(B, A, tree)
    on_a = np.mean(tree.query(moved)[0] <= TOL)
    on_b = np.mean(cKDTree(moved).query(A)[0] <= TOL)
    return float(min(on_a, on_b))


def find(new_pages, old_pages):
    """{new page: (key of the old page, similarity)} for every new page that is an old one again.

    new_pages: {page: strokes}; old_pages: {any key: strokes}."""
    found = {}
    for page, strokes in sorted(new_pages.items()):
        scored = [(similarity(old, strokes), key) for key, old in old_pages.items()]
        if scored:
            score, key = max(scored, key=lambda x: x[0])
            if score >= SAME:
                found[page] = (key, score)
    return found
